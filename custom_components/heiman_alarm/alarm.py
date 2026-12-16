# DISCLAIMER: NOT A SAFETY DEVICE. FOR EDUCATIONAL PURPOSES ONLY. USE AT YOUR OWN RISK.
# Do not rely on this code to protect life or property. It is not a substitute for
# certified, interlinked smoke/CO alarms. Provided "as is" without warranty of any kind.
"""Linking engine: when one alarm triggers, sound all the others."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
import json
import logging
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import (
    ATTR_ENTITY_ID,
    ATTR_SUPPORTED_FEATURES,
    STATE_ON,
)
from homeassistant.core import CALLBACK_TYPE, Event, EventStateChangedData, HomeAssistant, callback
from homeassistant.helpers import device_registry as dr, entity_registry as er
from homeassistant.helpers.event import async_call_later, async_track_state_change_event
import homeassistant.util.dt as dt_util

from .const import (
    CONF_AUTO_SILENCE,
    CONF_DURATION,
    CONF_SIRENS,
    CONF_SKIP_SOURCE,
    CONF_TEST_DURATION,
    CONF_TRIGGERS,
    CONF_Z2M_BASE_TOPIC,
    CONF_Z2M_DEVICES,
    CONF_Z2M_MODE,
    DEFAULT_AUTO_SILENCE,
    DEFAULT_DURATION,
    DEFAULT_SKIP_SOURCE,
    DEFAULT_TEST_DURATION,
    DEFAULT_Z2M_BASE_TOPIC,
    DEFAULT_Z2M_MODE,
    EVENT_CLEARED,
    EVENT_SILENCED,
    EVENT_TRIGGERED,
    SIREN_FEATURE_DURATION,
)

_LOGGER = logging.getLogger(__name__)

# Re-send the "sound" command this many seconds before the device's own timer runs out,
# so sirens keep going for as long as smoke is still detected.
REARM_MARGIN = 5


class HeimanAlarmGroup:
    """A group of linked alarms (one config entry)."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self.hass = hass
        self.entry = entry
        self.name: str = entry.title

        self.enabled: bool = True
        self.sounding: bool = False
        self.silenced: bool = False
        self.testing: bool = False
        self.triggered_by: list[str] = []
        self.last_triggered: str | None = None
        self.last_source: str | None = None

        self._listeners: list[Callable[[], None]] = []
        self._unsubs: list[CALLBACK_TYPE] = []
        self._rearm_unsub: CALLBACK_TYPE | None = None
        self._test_unsub: CALLBACK_TYPE | None = None

    # ------------------------------------------------------------------ config
    @property
    def _opts(self) -> dict[str, Any]:
        return {**self.entry.data, **self.entry.options}

    @property
    def triggers(self) -> list[str]:
        return list(self._opts.get(CONF_TRIGGERS, []))

    @property
    def sirens(self) -> list[str]:
        return list(self._opts.get(CONF_SIRENS, []))

    @property
    def z2m_devices(self) -> list[str]:
        return [d.strip() for d in self._opts.get(CONF_Z2M_DEVICES, []) if d and d.strip()]

    @property
    def duration(self) -> int:
        return int(self._opts.get(CONF_DURATION, DEFAULT_DURATION))

    @property
    def test_duration(self) -> int:
        return int(self._opts.get(CONF_TEST_DURATION, DEFAULT_TEST_DURATION))

    @property
    def auto_silence(self) -> bool:
        return bool(self._opts.get(CONF_AUTO_SILENCE, DEFAULT_AUTO_SILENCE))

    @property
    def skip_source(self) -> bool:
        return bool(self._opts.get(CONF_SKIP_SOURCE, DEFAULT_SKIP_SOURCE))

    @property
    def alarm_active(self) -> bool:
        """True while any member reports an alarm."""
        return bool(self.triggered_by)

    # --------------------------------------------------------------- listeners
    @callback
    def async_add_listener(self, update: Callable[[], None]) -> CALLBACK_TYPE:
        self._listeners.append(update)

        @callback
        def remove() -> None:
            if update in self._listeners:
                self._listeners.remove(update)

        return remove

    @callback
    def _notify(self) -> None:
        for update in list(self._listeners):
            update()

    # --------------------------------------------------------------- lifecycle
    async def async_start(self) -> None:
        self._unsubs.append(
            async_track_state_change_event(self.hass, self.triggers, self._handle_state_change)
        )
        # Pick up alarms that are already active (e.g. after a restart)
        active = [e for e in self.triggers if self._is_on(e)]
        if active:
            self.triggered_by = active
            self.last_source = active[0]
            if self.enabled:
                await self._async_sound(exclude_source=active[0] if len(active) == 1 else None)
        self._notify()

    async def async_stop(self) -> None:
        for unsub in self._unsubs:
            unsub()
        self._unsubs.clear()
        self._cancel_rearm()
        if self._test_unsub:
            self._test_unsub()
            self._test_unsub = None

    def _is_on(self, entity_id: str) -> bool:
        state = self.hass.states.get(entity_id)
        return state is not None and state.state == STATE_ON

    # ------------------------------------------------------------ state events
    @callback
    def _handle_state_change(self, event: Event[EventStateChangedData]) -> None:
        entity_id = event.data["entity_id"]
        old = event.data["old_state"]
        new = event.data["new_state"]
        new_on = new is not None and new.state == STATE_ON
        old_on = old is not None and old.state == STATE_ON

        if new_on and not old_on:
            self.hass.async_create_task(self.async_trigger(entity_id))
        elif old_on and not new_on:
            self.hass.async_create_task(self._async_member_cleared(entity_id))

    # ----------------------------------------------------------------- actions
    async def async_trigger(self, source: str | None = None) -> None:
        """A member went into alarm (or a manual trigger)."""
        first = not self.triggered_by
        if source and source not in self.triggered_by:
            self.triggered_by.append(source)
        self.last_source = source
        self.last_triggered = dt_util.utcnow().isoformat()
        self.silenced = False

        _LOGGER.warning("%s: alarm triggered by %s", self.name, source or "manual trigger")
        self.hass.bus.async_fire(
            EVENT_TRIGGERED,
            {
                "entry_id": self.entry.entry_id,
                "group": self.name,
                "source": source,
                "source_name": self._friendly(source),
                "triggered_by": list(self.triggered_by),
                "linking_enabled": self.enabled,
            },
        )

        if self.enabled and (first or not self.sounding):
            # Only skip the source's own sounder on the first trigger - once a second
            # detector goes off, everything should be sounding anyway.
            await self._async_sound(exclude_source=source if first else None)
        self._notify()

    async def _async_member_cleared(self, entity_id: str) -> None:
        if entity_id in self.triggered_by:
            self.triggered_by.remove(entity_id)
        if not self.triggered_by:
            _LOGGER.info("%s: all detectors clear", self.name)
            self.hass.bus.async_fire(
                EVENT_CLEARED, {"entry_id": self.entry.entry_id, "group": self.name}
            )
            if self.auto_silence and self.sounding:
                await self.async_silence(reason="cleared")
            self.silenced = False
        self._notify()

    async def async_silence(self, reason: str = "manual") -> None:
        """Stop every sounder in the group. Stays silent until a new trigger."""
        self._cancel_rearm()
        if self._test_unsub:
            self._test_unsub()
            self._test_unsub = None
        self.testing = False
        await self._async_stop_all()
        self.sounding = False
        if reason == "manual" and self.triggered_by:
            self.silenced = True
        self.hass.bus.async_fire(
            EVENT_SILENCED,
            {"entry_id": self.entry.entry_id, "group": self.name, "reason": reason},
        )
        self._notify()

    async def async_test(self) -> None:
        """Sound everything briefly so you can check the links work."""
        if self.sounding:
            return
        self.testing = True
        self._notify()
        await self._async_sound(
            exclude_source=None, duration=self.test_duration, rearm=False, kind="test"
        )

        async def _end(_now: Any) -> None:
            self._test_unsub = None
            if self.testing and not self.alarm_active:
                await self._async_stop_all()
                self.sounding = False
            self.testing = False
            self._notify()

        self._test_unsub = async_call_later(self.hass, self.test_duration, _end)

    async def async_set_enabled(self, enabled: bool) -> None:
        self.enabled = enabled
        if not enabled and self.sounding and not self.testing:
            await self.async_silence(reason="disabled")
        elif enabled and self.alarm_active and not self.sounding and not self.silenced:
            await self._async_sound(exclude_source=None)
        self._notify()

    # ------------------------------------------------------------- sound/stop
    def _cancel_rearm(self) -> None:
        if self._rearm_unsub:
            self._rearm_unsub()
            self._rearm_unsub = None

    def _schedule_rearm(self, exclude_source: str | None) -> None:
        self._cancel_rearm()
        delay = max(self.duration - REARM_MARGIN, 10)

        async def _rearm(_now: Any) -> None:
            self._rearm_unsub = None
            if self.sounding and self.alarm_active and self.enabled and not self.silenced:
                _LOGGER.debug("%s: alarm still active, re-sounding", self.name)
                await self._async_sound(exclude_source=exclude_source)
            elif self.sounding and not self.alarm_active:
                # Nothing is detecting any more but auto-silence is off: let the
                # device timers run out naturally.
                self.sounding = False
                self._notify()

        self._rearm_unsub = async_call_later(self.hass, delay, _rearm)

    def _device_of(self, entity_id: str | None) -> dr.DeviceEntry | None:
        if not entity_id:
            return None
        ent = er.async_get(self.hass).async_get(entity_id)
        if not ent or not ent.device_id:
            return None
        return dr.async_get(self.hass).async_get(ent.device_id)

    def _friendly(self, entity_id: str | None) -> str | None:
        if not entity_id:
            return None
        state = self.hass.states.get(entity_id)
        return state.name if state else entity_id

    async def _async_sound(
        self,
        exclude_source: str | None,
        duration: int | None = None,
        rearm: bool = True,
        kind: str = "alarm",
    ) -> None:
        duration = duration or self.duration
        src_device = self._device_of(exclude_source) if self.skip_source else None
        src_names = (
            {n.lower() for n in (src_device.name, src_device.name_by_user) if n}
            if src_device
            else set()
        )

        calls = []
        for entity_id in self.sirens:
            if src_device and (dev := self._device_of(entity_id)) and dev.id == src_device.id:
                continue
            calls.append(self._sound_entity(entity_id, duration, kind, exclude_source))
        for name in self.z2m_devices:
            if name.lower() in src_names:
                continue
            calls.append(self._z2m_publish(name, self._opts.get(CONF_Z2M_MODE, DEFAULT_Z2M_MODE), duration))

        self.sounding = True
        results = await asyncio.gather(*calls, return_exceptions=True)
        for res in results:
            if isinstance(res, Exception):
                _LOGGER.error("%s: failed to sound an alarm: %s", self.name, res)
        if rearm:
            self._schedule_rearm(exclude_source)
        self._notify()

    async def _async_stop_all(self) -> None:
        calls = [self._stop_entity(e) for e in self.sirens]
        calls += [self._z2m_publish(n, "stop", 0) for n in self.z2m_devices]
        results = await asyncio.gather(*calls, return_exceptions=True)
        for res in results:
            if isinstance(res, Exception):
                _LOGGER.error("%s: failed to stop an alarm: %s", self.name, res)

    async def _sound_entity(
        self, entity_id: str, duration: int, kind: str = "alarm", source: str | None = None
    ) -> None:
        domain = entity_id.split(".", 1)[0]
        data: dict[str, Any] = {ATTR_ENTITY_ID: entity_id}
        if domain == "script":
            # Scripts let anything be a sounder, e.g. an Alexa / Google announcement.
            data["variables"] = {
                "kind": kind,  # "alarm" or "test"
                "group": self.name,
                "source": source or self.last_source,
                "source_name": self._friendly(source or self.last_source),
                "duration": duration,
            }
            await self.hass.services.async_call("script", "turn_on", data, blocking=True)
            return
        if domain == "siren":
            state = self.hass.states.get(entity_id)
            features = state.attributes.get(ATTR_SUPPORTED_FEATURES, 0) if state else 0
            if features & SIREN_FEATURE_DURATION:
                data["duration"] = duration
        await self.hass.services.async_call(domain, "turn_on", data, blocking=True)

    async def _stop_entity(self, entity_id: str) -> None:
        domain = entity_id.split(".", 1)[0]
        await self.hass.services.async_call(
            domain, "turn_off", {ATTR_ENTITY_ID: entity_id}, blocking=True
        )

    async def _z2m_publish(self, name: str, mode: str, duration: int) -> None:
        """Send a Zigbee2MQTT IAS warning command to a Heiman device."""
        if "mqtt" not in self.hass.config.components:
            raise RuntimeError(f"MQTT is not set up, cannot reach Zigbee2MQTT device '{name}'")
        from homeassistant.components import mqtt  # noqa: PLC0415

        base = self._opts.get(CONF_Z2M_BASE_TOPIC, DEFAULT_Z2M_BASE_TOPIC).strip("/")
        warning: dict[str, Any] = {"mode": mode}
        if mode != "stop":
            warning.update({"level": "very_high", "strobe": True, "duration": duration})
        await mqtt.async_publish(
            self.hass, f"{base}/{name}/set", json.dumps({"warning": warning})
        )

    # ------------------------------------------------------------- attributes
    def as_attributes(self) -> dict[str, Any]:
        return {
            "heiman_alarm_group": True,
            "entry_id": self.entry.entry_id,
            "trigger_entities": self.triggers,
            "siren_entities": self.sirens,
            "z2m_devices": self.z2m_devices,
            "triggered_by": list(self.triggered_by),
            "last_source": self.last_source,
            "last_triggered": self.last_triggered,
            "sounding": self.sounding,
            "silenced": self.silenced,
            "testing": self.testing,
            "linking_enabled": self.enabled,
        }

# DISCLAIMER: NOT A SAFETY DEVICE. FOR EDUCATIONAL PURPOSES ONLY. USE AT YOUR OWN RISK.
# Do not rely on this code to protect life or property. It is not a substitute for
# certified, interlinked smoke/CO alarms. Provided "as is" without warranty of any kind.
"""Heiman Linked Alarms: interconnect Heiman smoke/CO/gas alarms in Home Assistant."""

from __future__ import annotations

import logging
from pathlib import Path

import voluptuous as vol

from homeassistant.components.frontend import add_extra_js_url
from homeassistant.components.http import StaticPathConfig
from homeassistant.config_entries import ConfigEntry, ConfigEntryState
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.typing import ConfigType

from .alarm import HeimanAlarmGroup
from .const import (
    ATTR_ENTRY_ID,
    CARD_FILENAME,
    CARD_URL,
    DOMAIN,
    PLATFORMS,
    SERVICE_SILENCE,
    SERVICE_TEST,
    SERVICE_TRIGGER,
    VERSION,
)

_LOGGER = logging.getLogger(__name__)

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

type HeimanConfigEntry = ConfigEntry[HeimanAlarmGroup]

SERVICE_SCHEMA = vol.Schema({vol.Optional(ATTR_ENTRY_ID): cv.string})


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Serve the Lovelace card and register services."""
    card_path = Path(__file__).parent / "www" / CARD_FILENAME
    await hass.http.async_register_static_paths(
        [StaticPathConfig(CARD_URL, str(card_path), cache_headers=False)]
    )
    add_extra_js_url(hass, f"{CARD_URL}?v={VERSION}")

    def _groups(call: ServiceCall) -> list[HeimanAlarmGroup]:
        entries = [
            e for e in hass.config_entries.async_entries(DOMAIN)
            if e.state is ConfigEntryState.LOADED
        ]
        if entry_id := call.data.get(ATTR_ENTRY_ID):
            entries = [e for e in entries if e.entry_id == entry_id]
            if not entries:
                raise ServiceValidationError(f"No Heiman alarm group with entry_id {entry_id}")
        return [e.runtime_data for e in entries]

    async def silence(call: ServiceCall) -> None:
        for group in _groups(call):
            await group.async_silence()

    async def test(call: ServiceCall) -> None:
        for group in _groups(call):
            await group.async_test()

    async def trigger(call: ServiceCall) -> None:
        for group in _groups(call):
            await group.async_trigger(None)

    hass.services.async_register(DOMAIN, SERVICE_SILENCE, silence, SERVICE_SCHEMA)
    hass.services.async_register(DOMAIN, SERVICE_TEST, test, SERVICE_SCHEMA)
    hass.services.async_register(DOMAIN, SERVICE_TRIGGER, trigger, SERVICE_SCHEMA)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: HeimanConfigEntry) -> bool:
    group = HeimanAlarmGroup(hass, entry)
    entry.runtime_data = group
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    await group.async_start()
    entry.async_on_unload(entry.add_update_listener(_async_reload))
    return True


async def async_unload_entry(hass: HomeAssistant, entry: HeimanConfigEntry) -> bool:
    await entry.runtime_data.async_stop()
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def _async_reload(hass: HomeAssistant, entry: HeimanConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)

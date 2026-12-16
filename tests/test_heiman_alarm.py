"""Tests for the Heiman Linked Alarms integration."""

from __future__ import annotations

import json
from datetime import timedelta

import pytest
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
    async_mock_service,
)

from homeassistant import config_entries
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import device_registry as dr, entity_registry as er
import homeassistant.util.dt as dt_util

from custom_components.heiman_alarm.const import DOMAIN


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    yield


def _setup_devices(hass: HomeAssistant):
    """Two Heiman detectors, each with a smoke sensor and a ZHA siren on the same device."""
    src = MockConfigEntry(domain="zha")
    src.add_to_hass(hass)
    dev_reg = dr.async_get(hass)
    ent_reg = er.async_get(hass)
    for room in ("hallway", "kitchen", "lounge"):
        dev = dev_reg.async_get_or_create(
            config_entry_id=src.entry_id, identifiers={("zha", room)}, name=f"{room} smoke"
        )
        ent_reg.async_get_or_create(
            "binary_sensor", "zha", f"{room}_smoke", device_id=dev.id, suggested_object_id=f"{room}_smoke"
        )
        ent_reg.async_get_or_create(
            "siren", "zha", f"{room}_siren", device_id=dev.id, suggested_object_id=f"{room}_siren"
        )
        hass.states.async_set(f"binary_sensor.{room}_smoke", "off", {"device_class": "smoke"})
        hass.states.async_set(f"siren.{room}_siren", "off", {"supported_features": 16 | 1 | 2})


async def _setup_entry(hass: HomeAssistant, **opts) -> MockConfigEntry:
    data = {
        "trigger_entities": ["binary_sensor.hallway_smoke", "binary_sensor.kitchen_smoke", "binary_sensor.lounge_smoke"],
        "siren_entities": ["siren.hallway_siren", "siren.kitchen_siren", "siren.lounge_siren"],
        "z2m_devices": [],
        "z2m_base_topic": "zigbee2mqtt",
        "z2m_mode": "emergency",
        "duration": 120,
        "test_duration": 5,
        "auto_silence": True,
        "skip_source": True,
    }
    data.update(opts)
    entry = MockConfigEntry(domain=DOMAIN, title="House alarms", data=data)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


async def test_config_flow(hass: HomeAssistant) -> None:
    _setup_devices(hass)
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    assert result["type"] is FlowResultType.FORM

    # no sounders -> error
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"name": "House", "trigger_entities": ["binary_sensor.hallway_smoke"]}
    )
    assert result["errors"] == {"base": "no_sounders"}

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {"name": "House", "trigger_entities": ["binary_sensor.hallway_smoke"], "siren_entities": ["siren.kitchen_siren"]},
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "House"
    await hass.async_block_till_done()
    assert hass.states.get("binary_sensor.house").state == "off"


async def test_linked_trigger_skips_source_and_auto_silences(hass: HomeAssistant) -> None:
    _setup_devices(hass)
    on = async_mock_service(hass, "siren", "turn_on")
    off = async_mock_service(hass, "siren", "turn_off")
    events = []
    hass.bus.async_listen(f"{DOMAIN}_triggered", events.append)
    await _setup_entry(hass)

    group = hass.states.get("binary_sensor.house_alarms")
    assert group.state == "off"
    assert group.attributes["heiman_alarm_group"] is True

    hass.states.async_set("binary_sensor.kitchen_smoke", "on", {"device_class": "smoke"})
    await hass.async_block_till_done()

    sounded = sorted(c.data["entity_id"] for c in on)
    assert sounded == ["siren.hallway_siren", "siren.lounge_siren"]  # kitchen skipped (its own siren)
    assert all(c.data["duration"] == 120 for c in on)
    assert hass.states.get("binary_sensor.house_alarms").state == "on"
    assert hass.states.get("binary_sensor.house_alarms").attributes["triggered_by"] == ["binary_sensor.kitchen_smoke"]
    assert len(events) == 1 and events[0].data["source"] == "binary_sensor.kitchen_smoke"

    # second detector -> no duplicate sound burst
    hass.states.async_set("binary_sensor.lounge_smoke", "on", {"device_class": "smoke"})
    await hass.async_block_till_done()
    assert len(on) == 2

    # re-arm while smoke persists
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=120))
    await hass.async_block_till_done()
    assert len(on) == 4

    # all clear -> auto silence
    hass.states.async_set("binary_sensor.kitchen_smoke", "off", {"device_class": "smoke"})
    hass.states.async_set("binary_sensor.lounge_smoke", "off", {"device_class": "smoke"})
    await hass.async_block_till_done()
    assert sorted(c.data["entity_id"] for c in off) == ["siren.hallway_siren", "siren.kitchen_siren", "siren.lounge_siren"]
    st = hass.states.get("binary_sensor.house_alarms")
    assert st.state == "off" and st.attributes["sounding"] is False


async def test_silence_button_and_service(hass: HomeAssistant) -> None:
    _setup_devices(hass)
    on = async_mock_service(hass, "siren", "turn_on")
    off = async_mock_service(hass, "siren", "turn_off")
    entry = await _setup_entry(hass)

    hass.states.async_set("binary_sensor.hallway_smoke", "on", {"device_class": "smoke"})
    await hass.async_block_till_done()
    assert len(on) == 2

    await hass.services.async_call("button", "press", {"entity_id": "button.house_alarms_silence"}, blocking=True)
    await hass.async_block_till_done()
    assert len(off) == 3
    st = hass.states.get("binary_sensor.house_alarms")
    assert st.attributes["silenced"] is True and st.attributes["sounding"] is False

    # silenced: no re-arm
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=300))
    await hass.async_block_till_done()
    assert len(on) == 2

    # a NEW detector going off re-sounds even after silence
    hass.states.async_set("binary_sensor.lounge_smoke", "on", {"device_class": "smoke"})
    await hass.async_block_till_done()
    assert len(on) == 5

    await hass.services.async_call(DOMAIN, "silence", {"entry_id": entry.entry_id}, blocking=True)
    assert len(off) == 6


async def test_linking_disabled(hass: HomeAssistant) -> None:
    _setup_devices(hass)
    on = async_mock_service(hass, "siren", "turn_on")
    async_mock_service(hass, "siren", "turn_off")
    await _setup_entry(hass)

    await hass.services.async_call("switch", "turn_off", {"entity_id": "switch.house_alarms_linking_enabled"}, blocking=True)
    hass.states.async_set("binary_sensor.hallway_smoke", "on", {"device_class": "smoke"})
    await hass.async_block_till_done()
    assert len(on) == 0
    assert hass.states.get("binary_sensor.house_alarms").state == "on"  # still reports the alarm

    # turning linking back on while smoke is present sounds everything
    await hass.services.async_call("switch", "turn_on", {"entity_id": "switch.house_alarms_linking_enabled"}, blocking=True)
    await hass.async_block_till_done()
    assert len(on) == 3


async def test_test_button(hass: HomeAssistant) -> None:
    _setup_devices(hass)
    on = async_mock_service(hass, "siren", "turn_on")
    off = async_mock_service(hass, "siren", "turn_off")
    await _setup_entry(hass)

    await hass.services.async_call("button", "press", {"entity_id": "button.house_alarms_test"}, blocking=True)
    await hass.async_block_till_done()
    assert len(on) == 3 and all(c.data["duration"] == 5 for c in on)
    assert hass.states.get("binary_sensor.house_alarms").attributes["testing"] is True

    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=6))
    await hass.async_block_till_done()
    assert len(off) == 3
    assert hass.states.get("binary_sensor.house_alarms").attributes["testing"] is False


async def test_zigbee2mqtt(hass: HomeAssistant, mqtt_mock) -> None:
    hass.states.async_set("binary_sensor.hallway_smoke", "off", {"device_class": "smoke"})
    hass.states.async_set("binary_sensor.kitchen_smoke", "off", {"device_class": "smoke"})
    await _setup_entry(
        hass,
        trigger_entities=["binary_sensor.hallway_smoke", "binary_sensor.kitchen_smoke"],
        siren_entities=[],
        z2m_devices=["Hallway Smoke", "Kitchen Smoke"],
        z2m_mode="fire",
    )
    hass.states.async_set("binary_sensor.hallway_smoke", "on", {"device_class": "smoke"})
    await hass.async_block_till_done()
    calls = mqtt_mock.async_publish.call_args_list
    topics = sorted(c.args[0] for c in calls)
    assert topics == ["zigbee2mqtt/Hallway Smoke/set", "zigbee2mqtt/Kitchen Smoke/set"]
    payload = json.loads(calls[0].args[1])
    assert payload["warning"]["mode"] == "fire" and payload["warning"]["duration"] == 120

    mqtt_mock.async_publish.reset_mock()
    hass.states.async_set("binary_sensor.hallway_smoke", "off", {"device_class": "smoke"})
    await hass.async_block_till_done()
    stops = [json.loads(c.args[1]) for c in mqtt_mock.async_publish.call_args_list]
    assert stops and all(s == {"warning": {"mode": "stop"}} for s in stops)


async def test_card_is_served(hass: HomeAssistant, hass_client) -> None:
    _setup_devices(hass)
    await _setup_entry(hass)
    client = await hass_client()
    resp = await client.get("/heiman_alarm/heiman-alarm-card.js")
    assert resp.status == 200
    assert "heiman-alarm-card" in await resp.text()


async def test_script_sounder(hass: HomeAssistant) -> None:
    """A script (e.g. an Alexa announcement) can be used as a sounder."""
    _setup_devices(hass)
    hass.states.async_set("script.alexa_smoke_announce", "off")
    async_mock_service(hass, "siren", "turn_on")
    async_mock_service(hass, "siren", "turn_off")
    script_on = async_mock_service(hass, "script", "turn_on")
    script_off = async_mock_service(hass, "script", "turn_off")
    await _setup_entry(hass, siren_entities=["siren.hallway_siren", "script.alexa_smoke_announce"])

    await hass.services.async_call("button", "press", {"entity_id": "button.house_alarms_test"}, blocking=True)
    await hass.async_block_till_done()
    assert len(script_on) == 1
    assert script_on[0].data["entity_id"] == "script.alexa_smoke_announce"
    assert script_on[0].data["variables"]["kind"] == "test"
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=6))
    await hass.async_block_till_done()
    assert len(script_off) == 1

    hass.states.async_set("binary_sensor.kitchen_smoke", "on", {"device_class": "smoke", "friendly_name": "Kitchen Smoke"})
    await hass.async_block_till_done()
    v = script_on[-1].data["variables"]
    assert v["kind"] == "alarm" and v["source"] == "binary_sensor.kitchen_smoke" and v["source_name"] == "Kitchen Smoke"

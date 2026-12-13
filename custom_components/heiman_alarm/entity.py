# DISCLAIMER: NOT A SAFETY DEVICE. FOR EDUCATIONAL PURPOSES ONLY. USE AT YOUR OWN RISK.
# Do not rely on this code to protect life or property. It is not a substitute for
# certified, interlinked smoke/CO alarms. Provided "as is" without warranty of any kind.
"""Base entity for Heiman alarm groups."""

from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity import Entity

from .alarm import HeimanAlarmGroup
from .const import DOMAIN, VERSION


class HeimanGroupEntity(Entity):
    """Entity attached to a linked-alarm group's virtual device."""

    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(self, group: HeimanAlarmGroup, key: str) -> None:
        self.group = group
        self._attr_unique_id = f"{group.entry.entry_id}_{key}"
        self._attr_translation_key = key
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, group.entry.entry_id)},
            name=group.name,
            manufacturer="Heiman Linked Alarms",
            model="Linked alarm group",
            sw_version=VERSION,
            entry_type=DeviceEntryType.SERVICE,
        )

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(self.group.async_add_listener(self.async_write_ha_state))

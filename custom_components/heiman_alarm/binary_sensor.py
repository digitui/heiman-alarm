# DISCLAIMER: NOT A SAFETY DEVICE. FOR EDUCATIONAL PURPOSES ONLY. USE AT YOUR OWN RISK.
# Do not rely on this code to protect life or property. It is not a substitute for
# certified, interlinked smoke/CO alarms. Provided "as is" without warranty of any kind.
"""Group alarm state sensor - this is what the card reads."""

from __future__ import annotations

from typing import Any

from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import HeimanConfigEntry
from .entity import HeimanGroupEntity


async def async_setup_entry(
    hass: HomeAssistant, entry: HeimanConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    async_add_entities([HeimanAlarmSensor(entry.runtime_data)])


class HeimanAlarmSensor(HeimanGroupEntity, BinarySensorEntity):
    """On while any linked detector is in alarm."""

    _attr_device_class = BinarySensorDeviceClass.SAFETY
    _attr_name = None  # use the group (device) name

    def __init__(self, group) -> None:
        super().__init__(group, "alarm")

    @property
    def is_on(self) -> bool:
        return self.group.alarm_active

    @property
    def icon(self) -> str:
        if self.group.alarm_active:
            return "mdi:fire-alert"
        if not self.group.enabled:
            return "mdi:link-variant-off"
        return "mdi:smoke-detector-variant"

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return self.group.as_attributes()

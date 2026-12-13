# DISCLAIMER: NOT A SAFETY DEVICE. FOR EDUCATIONAL PURPOSES ONLY. USE AT YOUR OWN RISK.
# Do not rely on this code to protect life or property. It is not a substitute for
# certified, interlinked smoke/CO alarms. Provided "as is" without warranty of any kind.
"""Switch to turn linking on/off (e.g. while cooking)."""

from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.const import STATE_OFF
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.restore_state import RestoreEntity

from . import HeimanConfigEntry
from .entity import HeimanGroupEntity


async def async_setup_entry(
    hass: HomeAssistant, entry: HeimanConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    async_add_entities([LinkingSwitch(entry.runtime_data)])


class LinkingSwitch(HeimanGroupEntity, SwitchEntity, RestoreEntity):
    _attr_icon = "mdi:link-variant"

    def __init__(self, group) -> None:
        super().__init__(group, "linking")

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        if (last := await self.async_get_last_state()) and last.state == STATE_OFF:
            self.group.enabled = False

    @property
    def is_on(self) -> bool:
        return self.group.enabled

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self.group.async_set_enabled(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self.group.async_set_enabled(False)

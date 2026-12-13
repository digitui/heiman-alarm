# DISCLAIMER: NOT A SAFETY DEVICE. FOR EDUCATIONAL PURPOSES ONLY. USE AT YOUR OWN RISK.
# Do not rely on this code to protect life or property. It is not a substitute for
# certified, interlinked smoke/CO alarms. Provided "as is" without warranty of any kind.
"""Silence and Test buttons."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import HeimanConfigEntry
from .entity import HeimanGroupEntity


async def async_setup_entry(
    hass: HomeAssistant, entry: HeimanConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    group = entry.runtime_data
    async_add_entities([SilenceButton(group), TestButton(group)])


class SilenceButton(HeimanGroupEntity, ButtonEntity):
    _attr_icon = "mdi:volume-off"

    def __init__(self, group) -> None:
        super().__init__(group, "silence")

    async def async_press(self) -> None:
        await self.group.async_silence()


class TestButton(HeimanGroupEntity, ButtonEntity):
    _attr_icon = "mdi:bullhorn-variant"

    def __init__(self, group) -> None:
        super().__init__(group, "test")

    async def async_press(self) -> None:
        await self.group.async_test()

"""One-shot car commands as buttons. Flash (find the car) is enabled; the horn is created DISABLED — a car that does not
allow it answers "refused" (reason "role") in the body result sensor."""
from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.util import slugify

from . import AdcConfigEntry, controls
from .sensor import device_info

# (key, command, icon, enabled by default)
BUTTONS = (
    ("flash", "flash", "mdi:car-light-high", True),
    ("horn", "horn", "mdi:bullhorn", False),
)


async def async_setup_entry(hass: HomeAssistant, entry: AdcConfigEntry,
                            async_add_entities: AddEntitiesCallback) -> None:
    async_add_entities(CarButton(entry, *b) for b in BUTTONS)


class CarButton(ButtonEntity):
    _attr_should_poll = False
    _attr_has_entity_name = True

    def __init__(self, entry: AdcConfigEntry, key: str, cmd: str, icon: str, enabled: bool) -> None:
        self._entry, self._cmd = entry, cmd
        self.entity_id = f"button.{slugify(entry.title)}_{key}"
        self._attr_unique_id = f"{entry.entry_id}_{key}"
        self._attr_translation_key = key
        self._attr_icon = icon
        self._attr_device_info = device_info(entry)
        self._attr_entity_registry_enabled_default = enabled

    @property
    def available(self) -> bool:
        return self._entry.runtime_data.connected

    async def async_press(self) -> None:
        await controls.send(self._entry.runtime_data, self._cmd, {})

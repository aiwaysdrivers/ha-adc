"""Preconditioning settings as numbers: how long (1–10 min, the car's own limit) and the seat heating level (1–3).

Settings only — changing them sends nothing (the next start uses them); restored after a restart."""
from __future__ import annotations

from homeassistant.components.number import NumberMode, RestoreNumber
from homeassistant.const import EntityCategory, UnitOfTime
from homeassistant.core import HomeAssistant
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.util import slugify

from . import AdcConfigEntry, controls
from .const import SIGNAL_PAGE
from .sensor import device_info


async def async_setup_entry(hass: HomeAssistant, entry: AdcConfigEntry,
                            async_add_entities: AddEntitiesCallback) -> None:
    async_add_entities([
        PreconNumber(entry, "precon_minutes", "minutes", controls.MINUTES_MIN, controls.MINUTES_MAX,
                     UnitOfTime.MINUTES, "mdi:timer-outline", enabled=True),
        PreconNumber(entry, "precon_seat_level", "seat_level", 1, 3, None, "mdi:car-seat-heater", enabled=False),
    ])


class PreconNumber(RestoreNumber):
    _attr_should_poll = False
    _attr_has_entity_name = True
    _attr_entity_category = EntityCategory.CONFIG
    _attr_mode = NumberMode.BOX
    _attr_native_step = 1

    def __init__(self, entry: AdcConfigEntry, key: str, attr: str, lo: int, hi: int, unit: str | None, icon: str,
                 enabled: bool) -> None:
        self._entry, self._attr = entry, attr
        self.entity_id = f"number.{slugify(entry.title)}_{key}"
        self._attr_unique_id = f"{entry.entry_id}_{key}"
        self._attr_translation_key = key
        self._attr_device_info = device_info(entry)
        self._attr_native_min_value, self._attr_native_max_value = lo, hi
        self._attr_native_unit_of_measurement = unit
        self._attr_icon = icon
        self._attr_entity_registry_enabled_default = enabled

    @property
    def native_value(self) -> float:
        return getattr(controls.settings(self._entry.runtime_data), self._attr)

    async def async_added_to_hass(self) -> None:
        if (last := await self.async_get_last_number_data()) is not None and last.native_value is not None:
            v = int(last.native_value)
            if self._attr_native_min_value <= v <= self._attr_native_max_value:
                setattr(controls.settings(self._entry.runtime_data), self._attr, v)
        self.async_on_remove(async_dispatcher_connect(          # a start from the page brought its own settings
            self.hass, SIGNAL_PAGE.format(self._entry.entry_id), self.async_write_ha_state))

    async def async_set_native_value(self, value: float) -> None:
        setattr(controls.settings(self._entry.runtime_data), self._attr, int(value))
        self.async_write_ha_state()

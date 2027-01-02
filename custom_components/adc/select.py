"""Seat heating for the next preconditioning: off · driver · passenger · both (level: number …_precon_seat_level).

Created DISABLED — not every car has seat heaters; a car without them ignores the command.
While a precondition runs, a change is sent at once (seat.set / seat.off into the running session); otherwise it is
only remembered for the next start. Restored after a restart."""
from __future__ import annotations

from homeassistant.components.select import SelectEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.restore_state import RestoreEntity
from homeassistant.util import slugify

from . import AdcConfigEntry, controls
from .const import SIGNAL_PAGE
from .sensor import device_info


async def async_setup_entry(hass: HomeAssistant, entry: AdcConfigEntry,
                            async_add_entities: AddEntitiesCallback) -> None:
    async_add_entities([PreconSeats(entry)])


class PreconSeats(SelectEntity, RestoreEntity):
    _attr_should_poll = False
    _attr_has_entity_name = True
    _attr_translation_key = "precon_seats"
    _attr_entity_category = EntityCategory.CONFIG
    _attr_icon = "mdi:car-seat-heater"
    _attr_options = list(controls.SEATS)
    _attr_entity_registry_enabled_default = False

    def __init__(self, entry: AdcConfigEntry) -> None:
        self._entry = entry
        self.entity_id = f"select.{slugify(entry.title)}_precon_seats"
        self._attr_unique_id = f"{entry.entry_id}_precon_seats"
        self._attr_device_info = device_info(entry)

    @property
    def current_option(self) -> str:
        return controls.settings(self._entry.runtime_data).seats

    async def async_added_to_hass(self) -> None:
        if (last := await self.async_get_last_state()) is not None and last.state in controls.SEATS:
            controls.settings(self._entry.runtime_data).seats = last.state
        self.async_on_remove(async_dispatcher_connect(          # a start from the page brought its own settings
            self.hass, SIGNAL_PAGE.format(self._entry.entry_id), self.async_write_ha_state))

    async def async_select_option(self, option: str) -> None:
        client = self._entry.runtime_data
        s = controls.settings(client)
        before, s.seats = controls.seats_of(s.seats), option
        if controls.gate(client) == "laeuft":
            now = controls.seats_of(option)
            dropped = {k: before[k] and not now[k] for k in now}
            if any(dropped.values()):                    # a stop (never rate-limited) — it names the seats
                await controls.send(client, "seat.off", dropped)
            if any(now.values()):
                await controls.send(client, "seat.set", {"level": s.seat_level, **now})
        self.async_write_ha_state()

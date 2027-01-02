"""Preconditioning as a climate entity: `climate.<car>_precon`.

* On (heat_cool) = precon.start with the target temperature, the duration (number …_precon_minutes) and the seat heating
  (select …_precon_seats + number …_precon_seat_level) — refused with the reason when the car cannot accept it.
* Off = precon.stop.
* Target temperature: stored for the next start; while a precondition runs it is sent at once (climate.set).
* The mode follows the CAR (precon_status "laeuft" = a remote session), not the button — so a start that the car does
  not confirm shows off again, and a session started elsewhere (the ADC app) shows on.
"""
from __future__ import annotations

from typing import Any

from homeassistant.components.climate import ClimateEntity, ClimateEntityFeature, HVACAction, HVACMode
from homeassistant.const import ATTR_TEMPERATURE, PRECISION_HALVES, UnitOfTemperature
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.restore_state import RestoreEntity
from homeassistant.util import slugify
from homeassistant.util.unit_conversion import TemperatureConverter

from . import AdcConfigEntry, controls, vehicle
from .const import SIGNAL_CONNECTION, SIGNAL_PAGE, SIGNAL_STATE
from .sensor import device_info


async def async_setup_entry(hass: HomeAssistant, entry: AdcConfigEntry,
                            async_add_entities: AddEntitiesCallback) -> None:
    async_add_entities([PreconClimate(entry)])


# Home Assistant 2026.11 renamed the temperatures an entity reports (native_…); the old names stop working in 2027.11
NATIVE = hasattr(ClimateEntity, "native_target_temperature")


class PreconClimate(ClimateEntity, RestoreEntity):
    _attr_should_poll = False
    _attr_has_entity_name = True
    _attr_translation_key = "precon"
    _attr_icon = "mdi:car-defrost-front"
    _attr_hvac_modes = [HVACMode.OFF, HVACMode.HEAT_COOL]
    _attr_supported_features = (ClimateEntityFeature.TARGET_TEMPERATURE | ClimateEntityFeature.TURN_ON
                                | ClimateEntityFeature.TURN_OFF)
    _attr_precision = PRECISION_HALVES
    _attr_target_temperature_step = controls.TEMP_STEP
    _attr_min_temp = controls.TEMP_MIN
    _attr_max_temp = controls.TEMP_MAX

    def __init__(self, entry: AdcConfigEntry) -> None:
        self._entry = entry
        self.entity_id = f"climate.{slugify(entry.title)}_precon"
        self._attr_unique_id = f"{entry.entry_id}_precon"
        self._attr_device_info = device_info(entry)

    @property
    def _client(self):
        return self._entry.runtime_data

    @property
    def available(self) -> bool:
        return self._client.connected

    @property
    def hvac_mode(self) -> HVACMode:
        return HVACMode.HEAT_COOL if controls.gate(self._client) == "laeuft" else HVACMode.OFF

    @property
    def hvac_action(self) -> HVACAction:
        st = self._client.vstate
        if self.hvac_mode is HVACMode.OFF:
            return HVACAction.OFF
        if vehicle.get(st, "climate.running") != 1:
            return HVACAction.IDLE
        cabin = self._cabin()
        return HVACAction.HEATING if cabin is None or self._target() >= cabin else HVACAction.COOLING

    def _cabin(self) -> float | None:
        return vehicle._num(vehicle.get(self._client.vstate, "climate.cabin_c"))

    def _target(self) -> float:
        return controls.settings(self._client).target

    if NATIVE:
        _attr_native_temperature_unit = UnitOfTemperature.CELSIUS
        native_current_temperature = property(_cabin)
        native_target_temperature = property(_target)
    else:
        _attr_temperature_unit = UnitOfTemperature.CELSIUS
        current_temperature = property(_cabin)
        target_temperature = property(_target)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """The gate (why Start is or is not possible) and what the next start sends — for cards."""
        s = controls.settings(self._client)
        return {"precon_status": controls.gate(self._client), "minutes": s.minutes, "seats": s.seats,
                "seat_level": s.seat_level}

    async def async_added_to_hass(self) -> None:
        if (last := await self.async_get_last_state()) is not None:
            t = vehicle._num(last.attributes.get(ATTR_TEMPERATURE))
            # HA restores the displayed value, while the car expects half degrees Celsius.
            if t is not None and self.hass.config.units.temperature_unit == UnitOfTemperature.FAHRENHEIT:
                t = TemperatureConverter.convert(t, UnitOfTemperature.FAHRENHEIT, UnitOfTemperature.CELSIUS)
                t = round(t * 2) / 2
            if t is not None and controls.TEMP_MIN <= t <= controls.TEMP_MAX:
                controls.settings(self._client).target = t
        for signal in (SIGNAL_STATE, SIGNAL_CONNECTION, SIGNAL_PAGE):
            self.async_on_remove(async_dispatcher_connect(
                self.hass, signal.format(self._entry.entry_id), self._on_change))

    @callback
    def _on_change(self, *_: Any) -> None:
        self.async_write_ha_state()

    async def async_set_hvac_mode(self, hvac_mode: HVACMode) -> None:
        if hvac_mode == HVACMode.OFF:
            await self.async_turn_off()
        else:
            await self.async_turn_on()

    async def async_turn_on(self) -> None:
        controls.require_ready(self.hass, self._client)
        await controls.send(self._client, "precon.start", controls.settings(self._client).start_request())

    async def async_turn_off(self) -> None:
        await controls.send(self._client, "precon.stop", {})

    async def async_set_temperature(self, **kwargs: Any) -> None:
        t = kwargs.get(ATTR_TEMPERATURE)
        if t is None:
            return
        t = min(controls.TEMP_MAX, max(controls.TEMP_MIN, round(float(t) * 2) / 2))
        controls.settings(self._client).target = t
        if controls.gate(self._client) == "laeuft":
            await controls.send(self._client, "climate.set", {"setpoint": t})
        self.async_write_ha_state()

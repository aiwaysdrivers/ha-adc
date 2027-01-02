"""Result sensors: the state is the car's last answer to OUR command (sent/accepted/done/refused/failed),
the attributes are that answer as the car sent it (reason, bcm_fail_text, utc_ms …) plus cmd and ts_ms — and, when it did
not succeed, `reason_text` = the reason in words (reasons.py), for the card and for automations, and `reason_key` = the same
as a word the page translates.
Entity ids are SET from the car name: sensor.<car>_precon_result, sensor.<car>_body_result … Not left to HA: it would put
the device name in front of every id as well (sensor.aiways_u5_adc_aiways_u5_precon_result)."""
from __future__ import annotations

from typing import Any

from homeassistant.components.sensor import RestoreSensor, SensorEntity
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.restore_state import RestoreEntity
from homeassistant.util import dt as dt_util, slugify

from . import AdcConfigEntry
from homeassistant.const import EntityCategory

from . import reasons, vehicle
from .const import CONF_DEVICE, CONF_MODE, CONF_UNIT, DOMAIN, MODE_E2E, SIGNAL_RESULT, SIGNAL_STATE

_BULK = ("rows", "answers", "header")        # long payloads stay out of the attributes
# without this HA would show 12.62 V as "13 V"
_PRECISION = {"V": 2, "A": 2, "bar": 2, "°C": 1, "km": 0, "%": 0, "km/h": 0, "mV": 0, "mA": 0}


def device_info(entry: AdcConfigEntry) -> DeviceInfo:
    if entry.data.get(CONF_MODE) == MODE_E2E:
        unit = entry.data[CONF_UNIT]
        model = f"ADC T-Box — end-to-end ({entry.data[CONF_DEVICE].get('role') or '?'})"
        serial = " ".join(unit[i:i + 4] for i in range(0, 16, 4))   # the T-Box id as the head unit shows it
    else:
        model, serial = "ADC T-Box — HMAC", None
    return DeviceInfo(identifiers={(DOMAIN, entry.unique_id or entry.entry_id)}, name=f"{entry.title} (ADC)",
                      manufacturer="AiwaysDriversCommunity", model=model, serial_number=serial)


async def async_setup_entry(hass: HomeAssistant, entry: AdcConfigEntry,
                            async_add_entities: AddEntitiesCallback) -> None:
    async_add_entities([ResultSensor(entry, "precon", "mdi:air-conditioner"),
                        ResultSensor(entry, "body", "mdi:car-door-lock"),
                        ResultSensor(entry, "status", "mdi:car-info"),
                        *(StateSensor(entry, f) for f in vehicle.SENSORS)])


class ResultSensor(SensorEntity, RestoreEntity):
    _attr_should_poll = False
    _attr_has_entity_name = True

    def __init__(self, entry: AdcConfigEntry, kind: str, icon: str) -> None:
        self._entry = entry
        self._kind = kind
        self._attr_translation_key = f"{kind}_result"      # names: translations/<lang>.json
        self.entity_id = f"sensor.{slugify(entry.title)}_{kind}_result"
        self._attr_unique_id = f"{entry.entry_id}_{kind}_result"
        self._attr_icon = icon
        self._attr_device_info = device_info(entry)
        self._attrs: dict[str, Any] = {}

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return self._attrs

    async def async_added_to_hass(self) -> None:
        if (last := await self.async_get_last_state()) is not None and last.state not in ("unknown", "unavailable"):
            self._attr_native_value = last.state
            self._attrs = {k: v for k, v in last.attributes.items() if k not in ("friendly_name", "icon")}
        self.async_on_remove(async_dispatcher_connect(
            self.hass, SIGNAL_RESULT.format(self._entry.entry_id, self._kind), self._on_result))

    @callback
    def _on_result(self, result: dict) -> None:
        self._attr_native_value = result.get("result", "unknown")
        self._attrs = {k: v for k, v in result.items() if k not in _BULK}
        # HA lock class: on = unlocked; the entity (whatever it is called) keeps the last known state while the car sleeps
        name = er.async_get(self.hass).async_get_entity_id("binary_sensor", DOMAIN, f"{self._entry.entry_id}_state_lock")
        lock = self.hass.states.get(name) if name else None
        unlocked = {"on": True, "off": False}.get(lock.state) if lock else None
        if why := reasons.text(result, self.hass.config.language, unlocked):
            self._attrs["reason_text"] = why
            self._attrs["reason_key"] = reasons.key(result, unlocked)
        self.async_write_ha_state()


class StateSensor(RestoreSensor):
    """One field of the car's own state (vehicle.py). While the car sleeps the T-Box reports most fields as null (it only
    sends fresh values) — the sensor then KEEPS its last real value (also across restarts); attribute `since` = when that value last changed."""
    _attr_should_poll = False
    _attr_has_entity_name = True

    def __init__(self, entry: AdcConfigEntry, field: vehicle.Field) -> None:
        self._entry, self._f = entry, field
        self._attr_translation_key = field.key             # names: translations/<lang>.json (field.name = en)
        self.entity_id = f"sensor.{slugify(entry.title)}_{field.key}"
        self._attr_unique_id = f"{entry.entry_id}_state_{field.key}"
        self._attr_device_info = device_info(entry)
        self._attr_native_unit_of_measurement = field.unit
        self._attr_device_class = field.device_class
        self._attr_state_class = field.state_class
        if field.icon:
            self._attr_icon = field.icon
        if field.diagnostic:
            self._attr_entity_category = EntityCategory.DIAGNOSTIC
        self._attr_suggested_display_precision = _PRECISION.get(field.unit)
        self._since: str | None = None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {"since": self._since} if self._since else {}

    async def async_added_to_hass(self) -> None:
        if (last := await self.async_get_last_sensor_data()) is not None:
            value = last.native_value
            if self._f.conv is vehicle._int and (as_int := vehicle._int(value)) is not None:
                value = as_int                   # stored as 0.0 by a version before 0.4.0
            self._attr_native_value = value
        if (st := await self.async_get_last_state()) is not None:
            self._since = st.attributes.get("since")
        self.async_on_remove(async_dispatcher_connect(
            self.hass, SIGNAL_STATE.format(self._entry.entry_id), self._on_state))
        self._on_state()

    @callback
    def _on_state(self) -> None:
        value = self._f.conv(vehicle.get(self._entry.runtime_data.vstate, self._f.path))
        if value is not None:
            if value != self._attr_native_value or self._since is None:
                self._since = dt_util.utcnow().isoformat(timespec="seconds")
            self._attr_native_value = value
        self.async_write_ha_state()

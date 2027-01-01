"""The integration's own broker connection (not the car's: the car's presence is its availability topic)."""
from __future__ import annotations

from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.restore_state import RestoreEntity
from homeassistant.util import slugify

from . import AdcConfigEntry
from . import vehicle
from .const import SIGNAL_CONNECTION, SIGNAL_STATE
from .sensor import device_info


async def async_setup_entry(hass: HomeAssistant, entry: AdcConfigEntry,
                            async_add_entities: AddEntitiesCallback) -> None:
    async_add_entities([BrokerSensor(entry), CarOnline(entry),
                        *(StateBinary(entry, *b) for b in vehicle.BINARY)])


class BrokerSensor(BinarySensorEntity):
    _attr_should_poll = False
    _attr_has_entity_name = True
    _attr_device_class = BinarySensorDeviceClass.CONNECTIVITY
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, entry: AdcConfigEntry) -> None:
        self._entry = entry
        self._attr_translation_key = "broker"
        self.entity_id = f"binary_sensor.{slugify(entry.title)}_broker"   # set: see sensor.py
        self._attr_unique_id = f"{entry.entry_id}_broker"
        self._attr_device_info = device_info(entry)

    @property
    def is_on(self) -> bool:
        return self._entry.runtime_data.connected

    @property
    def extra_state_attributes(self) -> dict[str, str]:
        """login: own (the server made it for this device) / setup string (its account, until then) / hmac."""
        return {"login": self._entry.runtime_data.login}

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(async_dispatcher_connect(
            self.hass, SIGNAL_CONNECTION.format(self._entry.entry_id), self._on_change))

    @callback
    def _on_change(self, _up: bool) -> None:
        self.async_write_ha_state()


class CarOnline(BinarySensorEntity):
    """The car itself on the broker (<base>/availability, retained)."""
    _attr_should_poll = False
    _attr_has_entity_name = True
    _attr_device_class = BinarySensorDeviceClass.CONNECTIVITY

    def __init__(self, entry: AdcConfigEntry) -> None:
        self._entry = entry
        self._attr_translation_key = "online"
        self.entity_id = f"binary_sensor.{slugify(entry.title)}_online"
        self._attr_unique_id = f"{entry.entry_id}_car_online"
        self._attr_device_info = device_info(entry)

    @property
    def is_on(self) -> bool | None:
        return self._entry.runtime_data.car_online

    @property
    def available(self) -> bool:
        """Only while OUR broker connection is up: without it the car's presence is not known. Never a stale
        "connected" — a reset or a release removes this Home Assistant's login, and the car's Will is then NOT published
        (mosquitto 2.1.2 drops both at its reload), so the last value would stay "online"."""
        return self._entry.runtime_data.connected

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(async_dispatcher_connect(
            self.hass, SIGNAL_STATE.format(self._entry.entry_id), self.async_write_ha_state))
        self.async_on_remove(async_dispatcher_connect(
            self.hass, SIGNAL_CONNECTION.format(self._entry.entry_id), self._on_connection))

    @callback
    def _on_connection(self, _up: bool) -> None:
        self.async_write_ha_state()


class StateBinary(BinarySensorEntity, RestoreEntity):
    """One flag of the car's own state (vehicle.BINARY); keeps its last real value while the car sleeps (null)."""
    _attr_should_poll = False
    _attr_has_entity_name = True

    def __init__(self, entry: AdcConfigEntry, key: str, name: str, path: str, dclass: str | None, conv) -> None:
        self._entry, self._path, self._conv = entry, path, conv
        self._attr_translation_key = key                   # names: translations/<lang>.json (name = en)
        self.entity_id = f"binary_sensor.{slugify(entry.title)}_{key}"
        self._attr_unique_id = f"{entry.entry_id}_state_{key}"
        self._attr_device_info = device_info(entry)
        self._attr_device_class = dclass
        if key in vehicle.BINARY_DIAGNOSTIC:
            self._attr_entity_category = EntityCategory.DIAGNOSTIC
        if (icon := vehicle.BINARY_ICON.get(key)) is not None:
            self._attr_icon = icon
        self._attrs = vehicle.BINARY_ATTRS.get(key)       # attributes from the same value, set with it
        if self._attrs is not None:
            self._attr_extra_state_attributes = {}
        self._attr_is_on = None

    async def async_added_to_hass(self) -> None:
        if (last := await self.async_get_last_state()) is not None and last.state in ("on", "off"):
            self._attr_is_on = last.state == "on"
            if self._attrs is not None:
                self._attr_extra_state_attributes = {k: v for k, v in last.attributes.items()
                                                     if k not in ("friendly_name", "icon", "device_class")}
        self.async_on_remove(async_dispatcher_connect(
            self.hass, SIGNAL_STATE.format(self._entry.entry_id), self._on_state))
        self._on_state()

    @callback
    def _on_state(self) -> None:
        raw = vehicle.get(self._entry.runtime_data.vstate, self._path)
        value = self._conv(raw)
        if value is not None:
            self._attr_is_on = value
            if self._attrs is not None:
                self._attr_extra_state_attributes = self._attrs(raw)
        self.async_write_ha_state()

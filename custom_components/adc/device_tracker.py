"""The car's position: the T-Box publishes it retained on …/pos, encrypted with the data key of the enrolled devices — only
while position sharing is switched on (off by default). This Home Assistant is one of those devices, so it decrypts it here;
the broker never sees a coordinate.

* Sharing is off · parked · track, and every position says `"parked": true|false` (attribute `parked`). "parked": the parked
  place, and at a drive's start ONE marker `parked:false` without coordinates. "track": the current fix every 60 s while
  driving, the parked fix while parked. So:
  - coordinates → shown (the parked place; while driving only in "track");
  - parked:false WITHOUT coordinates → state `driving`, no place (the parked one is no longer true);
  - parked:true without a fix (a garage) → no place: where it stands now is not known;
  - no `parked` field (older T-Box software): `fix` 0 keeps the last position and only updates the fix attributes.
* An empty retained message (sharing switched off) clears the position.
* The last position is restored after a restart (the retained message also comes back at the next connect).
* gps_accuracy = HDOP × 5 m — an estimate (a typical GNSS range error).
Entity id: device_tracker.<car> (set from the car name, like the result sensors)."""
from __future__ import annotations

from typing import Any

from homeassistant.components.device_tracker import SourceType, TrackerEntity
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.restore_state import RestoreEntity
from homeassistant.util import slugify

from . import AdcConfigEntry
from .const import CONF_MODE, MODE_E2E, SIGNAL_POSITION
from .sensor import device_info

HDOP_TO_M = 5.0
DRIVING = "driving"                 # the state while a parked-mode car drives (translations: Unterwegs / Driving)
_KEEP = ("fix", "sats", "hdop", "alt_m", "speed_kmh", "utc_ms")
_RESTORE = (*_KEEP, "parked")


async def async_setup_entry(hass: HomeAssistant, entry: AdcConfigEntry,
                            async_add_entities: AddEntitiesCallback) -> None:
    if entry.data.get(CONF_MODE) == MODE_E2E:        # HMAC mode holds no data key: nothing to decrypt
        async_add_entities([CarPosition(entry)])


class CarPosition(TrackerEntity, RestoreEntity):
    _attr_should_poll = False
    _attr_has_entity_name = True
    _attr_translation_key = "position"
    _attr_icon = "mdi:car"

    def __init__(self, entry: AdcConfigEntry) -> None:
        self._entry = entry
        self.entity_id = f"device_tracker.{slugify(entry.title)}"
        self._attr_unique_id = f"{entry.entry_id}_position"
        self._attr_device_info = device_info(entry)
        self._lat: float | None = None
        self._lon: float | None = None
        self._acc = 0.0
        self._where: str | None = None              # the state: DRIVING, else None (lat/lon → zone)
        self._attrs: dict[str, Any] = {}

    @property
    def source_type(self) -> SourceType:
        return SourceType.GPS

    @property
    def latitude(self) -> float | None:
        return self._lat

    @property
    def longitude(self) -> float | None:
        return self._lon

    @property
    def state(self) -> str | None:
        """On the road without coordinates has no zone: said here (location_name goes away in Home Assistant 2027.7)."""
        return self._where if self._where is not None else super().state

    @property
    def location_accuracy(self) -> float:
        return self._acc

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return self._attrs

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        if (last := await self.async_get_last_state()) is not None:
            a = last.attributes
            if a.get("latitude") is not None and a.get("longitude") is not None:
                self._lat, self._lon = float(a["latitude"]), float(a["longitude"])
                self._acc = float(a.get("gps_accuracy") or 0)
                self._attrs = {k: a[k] for k in _RESTORE if k in a}
            elif last.state == DRIVING:
                self._where = DRIVING
                self._attrs = {k: a[k] for k in _RESTORE if k in a}
        self.async_on_remove(async_dispatcher_connect(
            self.hass, SIGNAL_POSITION.format(self._entry.entry_id), self._on_position))
        if self._entry.runtime_data.position is not None:     # arrived before the platform was set up
            self._on_position(self._entry.runtime_data.position)

    @callback
    def _on_position(self, pos: dict | None) -> None:
        if pos is None:                                    # sharing switched off
            self._lat = self._lon = self._where = None
            self._acc, self._attrs = 0.0, {"gps": "off"}
        else:
            self._attrs = {k: pos.get(k) for k in _KEEP}
            parked = pos.get("parked") if isinstance(pos.get("parked"), bool) else None   # None: older T-Box software
            if parked is not None:
                self._attrs["parked"] = parked
            if pos.get("fix") and pos.get("lat") is not None and pos.get("lon") is not None:
                self._lat, self._lon = float(pos["lat"]), float(pos["lon"])
                self._acc, self._where = round(float(pos.get("hdop") or 1) * HDOP_TO_M, 1), None
            elif parked is not None:                       # no coordinates: driving (marker / no fix) or parked unseen
                self._lat = self._lon = None
                self._acc, self._where = 0.0, (None if parked else DRIVING)
        self.async_write_ha_state()

"""A push message when the car's 12 V battery gets low.

The rules are dvbhannes's (Aiways U5 Klima & Dashboard): below `warning` one warning, below `critical` one more, above `recovery`
the all-clear, and in between nothing changes. The last level is kept over a restart, so nothing is said twice; another phone
starts from the beginning, and so does switching it off and on. Off until somebody chooses a phone on the page.

The car's 12 V value changes only when the car reports — at once on a change of its state, else every 10 minutes, more seldom
while it sleeps. So every report is looked at (not a sensor, which could be renamed or switched off), and the message says when
the value was measured."""
from __future__ import annotations

import asyncio
from datetime import datetime, timedelta
import logging
from math import isfinite
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.event import async_track_time_interval
from homeassistant.helpers.storage import Store

from . import ui, vehicle, words
from .const import DOMAIN, SIGNAL_STATE

_LOGGER = logging.getLogger(__name__)
OPTION = "battery"                          # entry.options[OPTION]: {"notify", "critical", "warning", "recovery"}
OFF = "off"
PHONES = "mobile_app_"                      # notify actions of the Home Assistant app
LIMITS = {"critical": 12.2, "warning": 12.5, "recovery": 12.6}
RETRY = timedelta(minutes=5)                # the phone's notify action may come later than we do after a start

_TEXT = {
    "de": {"title": "{car}: 12-V-Batterie", "warning": "Spannung niedrig: {volts}, gemessen {time}",
           "critical": "Spannung kritisch: {volts}, gemessen {time}",
           "normal": "Spannung wieder in Ordnung: {volts}, gemessen {time}"},
    "en": {"title": "{car}: 12 V battery", "warning": "Voltage low: {volts}, measured {time}",
           "critical": "Voltage critical: {volts}, measured {time}",
           "normal": "Voltage back to normal: {volts}, measured {time}"},
    "da": {"title": "{car}: 12 V-batteri", "warning": "Lav spænding: {volts}, målt {time}",
           "critical": "Kritisk spænding: {volts}, målt {time}",
           "normal": "Spændingen er normal igen: {volts}, målt {time}"},
    "nl": {"title": "{car}: 12V-accu", "warning": "Spanning laag: {volts}, gemeten {time}",
           "critical": "Spanning kritiek: {volts}, gemeten {time}",
           "normal": "Spanning weer normaal: {volts}, gemeten {time}"},
    "fr": {"title": "{car} : batterie 12 V", "warning": "Tension faible : {volts} (mesure : {time})",
           "critical": "Tension critique : {volts} (mesure : {time})",
           "normal": "Tension de nouveau normale : {volts} (mesure : {time})"},
    "he": {"title": "{car}: מצבר 12 וולט", "warning": "מתח נמוך: {volts}, נמדד {time}",
           "critical": "מתח קריטי: {volts}, נמדד {time}", "normal": "המתח חזר לתקין: {volts}, נמדד {time}"},
    "sl": {"title": "{car}: 12 V akumulator", "warning": "Nizka napetost: {volts}, izmerjeno {time}",
           "critical": "Kritična napetost: {volts}, izmerjeno {time}",
           "normal": "Napetost je spet normalna: {volts}, izmerjeno {time}"},
}


def settings(entry: ConfigEntry) -> dict[str, Any]:
    return {"notify": OFF, **LIMITS, **entry.options.get(OPTION, {})}


def valid(critical: float, warning: float, recovery: float) -> bool:
    return 0 < critical < warning < recovery <= 20


def next_level(volts: float, old: str, limits: dict[str, Any]) -> str:
    """dvbhannes's steps: normal → warning → critical, and back to normal only above `recovery`."""
    if not isfinite(volts) or volts < 0:
        return old
    if volts < limits["critical"]:
        return "critical"
    if volts < limits["warning"] and old == "normal":
        return "warning"
    return "normal" if volts > limits["recovery"] else old


def reading(st: Any) -> tuple[float, datetime | None] | None:
    """(volts, when measured) of the car's last report; None = it does not say."""
    volts = vehicle.get(st, "battery_mv")
    if isinstance(volts, bool) or not isinstance(volts, (int, float)):
        return None
    return round(volts / 1000, 2), vehicle.stand_12v(st)


class BatteryWatch:
    """One car's warning."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self.hass, self.entry = hass, entry
        self._store: Store[dict[str, str]] = Store(hass, 1, f"{DOMAIN}.{entry.entry_id}.battery")
        self._said: dict[str, str] = {}              # {"level", "notify"}: what was said last, and to which phone
        self._lock = asyncio.Lock()

    async def async_start(self) -> None:
        self._said = await self._store.async_load() or {}
        self.entry.async_on_unload(async_dispatcher_connect(
            self.hass, SIGNAL_STATE.format(self.entry.entry_id), self._on_report))
        self.entry.async_on_unload(async_track_time_interval(self.hass, self.async_check, RETRY))

    async def _on_report(self) -> None:
        await self.async_check()

    async def async_check(self, _now: datetime | None = None) -> None:
        """Compare the last report with the level said last; say a new one once. Not sent = nothing remembered, so the next
        report or the next 5 minutes try again."""
        async with self._lock:
            s = settings(self.entry)
            got = reading(self.entry.runtime_data.vstate)
            if s["notify"] == OFF:
                if self._said:                       # switched on again, it starts from the beginning
                    self._said = {}
                    await self._store.async_save(self._said)
                return
            if got is None:
                return
            old = self._said.get("level", "normal") if self._said.get("notify") == s["notify"] else "normal"
            if (level := next_level(got[0], old, s)) == old:
                return
            if not self.hass.services.has_service("notify", s["notify"]):
                _LOGGER.info("%s: 12 V %s, but %s is not there (yet)", self.entry.title, level, s["notify"])
                return
            lang = words.language(self.hass, _TEXT)
            t = _TEXT[lang]
            page = ui.page_url(self.hass, self.entry)
            try:
                await self.hass.services.async_call("notify", s["notify"], {
                    "title": t["title"].format(car=self.entry.title),
                    "message": t[level].format(volts=words.volts(got[0], lang), time=words.when_short(self.hass, got[1])),
                    # at once, even on a phone that dozes; a later one replaces it; a tap opens the page
                    "data": {"priority": "high", "ttl": 0, "tag": f"{DOMAIN}_12v_{self.entry.entry_id}", "url": page,
                             "clickAction": page},
                }, blocking=True)
            except Exception:                        # noqa: BLE001 — whatever a notify action raises: try again later
                _LOGGER.exception("%s: the 12 V message was not sent", self.entry.title)
                return
            self._said = {"level": level, "notify": s["notify"]}
            await self._store.async_save(self._said)

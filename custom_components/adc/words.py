"""What the server itself writes (repairs, push messages): in Home Assistant's language, with its way of writing numbers and times."""
from __future__ import annotations

from collections.abc import Container
from datetime import datetime

from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

from . import reasons

_POINT = ("en", "he")                     # 12.41 V; everybody else here writes 12,41 V
_DATE = {"de": "%d.%m.%Y", "da": "%d.%m.%Y", "fr": "%d/%m/%Y", "he": "%d.%m.%Y", "nl": "%d-%m-%Y", "sl": "%d. %m. %Y"}     # else 2026-12-12
_TIME = {"da": "kl. %H.%M"}               # else 17:00


def language(hass: HomeAssistant, known: Container[str] | None = None) -> str:
    """"de", "en", … — English when there are no texts in Home Assistant's language (`known` = those there are)."""
    lang = reasons.language_code(hass.config.language)
    return lang if known is None or lang in known else "en"


def when(hass: HomeAssistant, t: datetime | None) -> str:
    """A moment in a text: in Home Assistant's time zone, as its language writes it; "?" when the unit did not say."""
    if t is None:
        return "?"
    lang = language(hass)
    return dt_util.as_local(t).strftime(f"{_DATE.get(lang, '%Y-%m-%d')} {_TIME.get(lang, '%H:%M')}")


def when_short(hass: HomeAssistant, t: datetime | None) -> str:
    """The same, only the time of day when it is today."""
    if t is not None and dt_util.as_local(t).date() == dt_util.now().date():
        return dt_util.as_local(t).strftime(_TIME.get(language(hass), "%H:%M"))
    return when(hass, t)


def volts(v: float, lang: str) -> str:
    """As a text in `lang` writes it. In one written from right to left the number has to keep its own direction, else its unit
    stands in front of it."""
    text = f"{v:.2f} V" if lang in _POINT else f"{v:.2f} V".replace(".", ",")
    return f"\u2066{text}\u2069" if lang == "he" else text

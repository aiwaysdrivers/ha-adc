"""The short code.

At the car: T-Box page → "Add a device" → "Home Assistant" shows a 12-character code for ≤ 10 min. The T-Box has left its
`OAE1:` text at the community's server ("the gate") under that code; the gate gives it out ONCE (it is deleted by the
fetch), then the flow goes on with that text. Whoever holds the code within those minutes can pair — exactly like whoever sees the car's QR
— so neither the code nor the OAE1 is ever logged.

Every wrong code counts toward this address's failures at the gate (20 per hour, then 429 for everything), so a code
that cannot be one is refused HERE, before anything is sent."""
from __future__ import annotations

import asyncio

import aiohttp

from .const import GATE_PAIR_FETCH_URL, GATE_TIMEOUT_S
from .e2e import CHECK_SYMBOLS

ALPHABET = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"   # Crockford base32 — the gate's CODE_ALPHABET (no I L O U)
_READ_AS = str.maketrans("ILO", "110")          # Crockford's reading rule: I and L are 1, O is 0 (none is in the alphabet)
OAE1_PREFIX = "OAE1:"


class GateError(Exception):
    """The fetch failed; the text is the config flow's error key."""


def short_code(text: str) -> str | None:
    """What was typed → the 12 characters the gate keeps, or None when it cannot be a code.
    Like the gate's normalise_code (case, dashes and spaces ignored) — plus the reading rule, so a 0 read as O still
    works. The result is always a form the gate's own normaliser accepts unchanged."""
    c = "".join(ch for ch in text.upper() if ch not in "- \t\r\n").translate(_READ_AS)
    return c if len(c) == 12 and all(ch in ALPHABET for ch in c) else None


def app_code(text: str) -> bool:
    """True when what was typed has the shape of the code printed under the car's QR (e2e.code_text: 16 characters + a
    check symbol, XXXX-XXXX-XXXX-XXXX-X). That code is for the ADC app; Home Assistant cannot pair with it alone (no
    broker login, no T-Box id). Judged by the shape only, so a typo in it still gets the hint; never sent anywhere."""
    c = "".join(ch for ch in text.upper() if ch not in "- \t\r\n").translate(_READ_AS)
    return len(c) == 17 and all(ch in ALPHABET for ch in c[:16]) and c[16] in CHECK_SYMBOLS


def shown(code: str) -> str:
    """XXXX-XXXX-XXXX, as the car shows it."""
    return f"{code[0:4]}-{code[4:8]}-{code[8:12]}"


async def fetch(session: aiohttp.ClientSession, code: str, url: str = GATE_PAIR_FETCH_URL) -> str:
    """POST {"short": code} → the car's OAE1 text. Raises GateError(<error key>):
    short_unknown (404: unknown, already used and expired look alike), short_rate (429), short_unreachable (no
    connection / timeout), short_gate (anything else)."""
    try:
        async with session.post(url, json={"short": shown(code)},
                                timeout=aiohttp.ClientTimeout(total=GATE_TIMEOUT_S)) as resp:
            status = resp.status
            try:
                body = await resp.json(content_type=None)
            except (ValueError, aiohttp.ContentTypeError):
                body = None
    except (aiohttp.ClientError, asyncio.TimeoutError, TimeoutError) as err:
        raise GateError("short_unreachable") from err
    if status == 404:
        raise GateError("short_unknown")
    if status == 429:
        raise GateError("short_rate")
    if status == 400:
        raise GateError("short_invalid")
    if status != 200 or not isinstance(body, dict) or body.get("ok") is not True:
        raise GateError("short_gate")
    qr = body.get("qr")
    if not isinstance(qr, str) or not qr.startswith(OAE1_PREFIX):
        raise GateError("short_gate")
    return qr

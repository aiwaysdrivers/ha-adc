"""The T-Box's command channel, free of Home Assistant imports so it can be tested on its own.

HMAC mode (the car's shared command key): every command is published to ``oa/v1/<owner>/<vehicle>/cmd`` as

    <64 hex HMAC-SHA-256(key, JSON)> "\\n" <JSON>
    JSON = {"v":1,"id":"…","ts":<UTC ms>,"ctr":<int>,"cmd":"…","args":{…}}   (compact separators)

The counter must rise strictly per car; the wall clock in ms keeps several senders apart. The car answers on
``…/evt`` with the same ``id``: ``accepted``/``refused`` at once, a session answers again when it ends.

``validate()`` applies the same rules as the T-Box, so a bad value is refused here with a readable reason.
Commands that open, close or lock the car are not offered: a car does not take them over the internet.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import re
import secrets
import time

PRECON_CMDS = ("precon.start", "precon.stop", "climate.set", "hv.topup", "seat.set", "seat.off")
BODY_CMDS = ("flash", "horn")
STOP_CMDS = ("precon.stop", "seat.off")          # never rate-limited (the car exempts stops too)
READ_CMDS = ("status", "schedule.list")
STORE_CMDS = ("schedule.set", "schedule.delete")  # kept in the T-Box, nothing moves in the car: no rate limit there either
FINAL_RESULTS = ("refused", "done", "failed")


def kind_of(cmd: str) -> str:
    """Which result sensor a command reports to."""
    if cmd in BODY_CMDS:
        return "body"
    if cmd in PRECON_CMDS:
        return "precon"
    if cmd == "status":
        return "status"
    return "other"


def next_ctr(last: int, now_ms: int | None = None) -> int:
    """Strictly increasing; the clock in ms stays above every other sender's high-water mark."""
    now_ms = int(time.time() * 1000) if now_ms is None else now_ms
    return max(now_ms, last + 1)


def envelope(key: bytes, cmd: str, args: dict, ctr: int, now_ms: int | None = None,
             rid: str | None = None) -> tuple[str, bytes]:
    """Return (request id, signed payload)."""
    rid = rid or "h" + secrets.token_hex(4)
    body = json.dumps({"v": 1, "id": rid, "ts": int(time.time() * 1000) if now_ms is None else now_ms,
                       "ctr": ctr, "cmd": cmd, "args": args}, separators=(",", ":"))
    return rid, (hmac.new(key, body.encode(), hashlib.sha256).hexdigest() + "\n" + body).encode()


def parse_key(text: str) -> bytes:
    """The car's command key as hex (≥ 32 bytes)."""
    key = bytes.fromhex(text.strip())
    if len(key) < 32:
        raise ValueError("key shorter than 32 bytes")
    return key


def _is_int(v) -> bool:
    return isinstance(v, int) and not isinstance(v, bool)


class CommandError(ValueError):
    """Keep validation independent of Home Assistant while allowing it to translate user errors."""

    def __init__(self, key: str, message: str, **placeholders: str) -> None:
        super().__init__(message)
        self.key = key
        self.placeholders = placeholders


def _setpoint(v, name):
    if v == "keep":
        return "keep"
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not 16 <= v <= 32 or round(v * 2) != v * 2:
        raise CommandError("invalid_temperature", f"{name} {v!r}: 16-32 °C in 0.5 steps, or 'keep'")
    return int(v) if float(v).is_integer() else float(v)


def _seats_sel(d):
    drv, pas = d.get("driver", False), d.get("passenger", False)
    if not isinstance(drv, bool) or not isinstance(pas, bool):
        raise ValueError("driver/passenger must be true/false")
    if not (drv or pas):
        raise CommandError("no_seat", "no seat selected")
    return {"driver": drv, "passenger": pas}


def _seat_heat(d):
    lvl = d.get("level")
    if not _is_int(lvl) or not 1 <= lvl <= 3:
        raise ValueError(f"seat level {lvl!r}: 1-3")
    return {"level": lvl, **_seats_sel(d)}


def _schedule_id(v):
    if not _is_int(v) or not 1 <= v <= 4:
        raise ValueError(f"schedule {v!r}: 1-4")
    return v


def validate(cmd: str, req: dict) -> dict:
    """Return the args to send, or raise ValueError — the same rules as the T-Box's."""
    if cmd in BODY_CMDS or cmd in READ_CMDS or cmd == "precon.stop":
        return {}
    if cmd == "precon.start":
        m = req.get("minutes")
        if not _is_int(m) or not 1 <= m <= 10:
            raise ValueError(f"minutes {m!r}: 1-10")
        out = {"minutes": m}
        if req.get("climate") is not None:
            out["climate"] = _setpoint(req["climate"], "climate")
        if req.get("seats") is not None:
            if not isinstance(req["seats"], dict):
                raise ValueError("seats must be an object")
            out["seats"] = _seat_heat(req["seats"])
        if "climate" not in out and "seats" not in out:
            raise CommandError("no_setting", "nothing to do: give climate and/or seats")
        return out
    if cmd == "climate.set":
        return {"setpoint": _setpoint(req.get("setpoint"), "setpoint")}
    if cmd == "hv.topup":
        m = req.get("minutes")
        if not _is_int(m) or not 1 <= m <= 30:
            raise ValueError(f"minutes {m!r}: 1-30")
        return {"minutes": m}
    if cmd == "seat.set":
        return _seat_heat(req)
    if cmd == "seat.off":
        return _seats_sel(req)
    if cmd == "schedule.set":
        days, at = req.get("days"), req.get("at")
        if not isinstance(days, str) or not re.fullmatch(r"(?=.*1)[01]{7}", days):
            raise ValueError(f"days {days!r}: 7 times 0 or 1, Monday first, at least one day")
        if not isinstance(at, str) or not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", at):
            raise ValueError(f"time {at!r}: HH:MM")
        on = req.get("on", True)
        if not isinstance(on, bool):
            raise ValueError("on must be true/false")
        return {"id": _schedule_id(req.get("id")), "on": on, "days": days, "at": at, **validate("precon.start", req)}
    if cmd == "schedule.delete":
        return {"id": _schedule_id(req.get("id"))}
    raise ValueError(f"command not offered: {cmd!r}")

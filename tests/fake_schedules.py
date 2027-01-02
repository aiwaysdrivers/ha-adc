"""The T-Box's schedules for the tests: the same rules, the same refusals, the same lines as the T-Box's software has (its command
parser, its scheduler with four places, its Central European clock). Ported from it rule by rule, so the tests cannot pass on
something the car would refuse. No Home Assistant imports."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
import math

PLACES = 4
FIRE_WINDOW_S = 5 * 60                          # a schedule still fires this long after its time, never later


class Refused(Exception):
    """str() = the reason the T-Box answers with."""


def whole(v, lo: int, hi: int) -> int | None:
    """A JSON number without a fraction in lo..hi (true/false is no number)."""
    ok = isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) and float(v).is_integer()
    return int(v) if ok and lo <= v <= hi else None


def flag(args: dict, key: str, default: bool) -> bool:
    if key not in args:
        return default
    if not isinstance(args[key], bool):
        raise Refused("bad_argument")
    return args[key]


def setpoint(v) -> str:
    """°C → the line's text. Not a number = bad_argument; outside 16-32 or not a 0.5 step = invalid."""
    if v == "keep":
        return "keep"
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        raise Refused("bad_argument")
    x10 = round(v * 10)
    if abs(x10 / 10 - v) > 1e-9 or not 0 <= x10 <= 1000:
        raise Refused("bad_argument")
    if not 160 <= x10 <= 320 or x10 % 5:
        raise Refused("invalid")
    return f"{x10 // 10}.{x10 % 10}"


def heat(v) -> str:
    if v is None:
        return "-"
    if not isinstance(v, dict) or (level := whole(v.get("level"), 0, 255)) is None:
        raise Refused("bad_argument")
    driver, passenger = flag(v, "driver", False), flag(v, "passenger", False)
    if not 1 <= level <= 3 or not (driver or passenger):
        raise Refused("invalid")
    return f"{level}:{'both' if driver and passenger else 'driver' if driver else 'passenger'}"


def precon(args: dict) -> tuple[str, str, int]:
    """(climate, seats, minutes) of a start or a schedule, or the T-Box's refusal."""
    climate = "-" if args.get("climate") is None else setpoint(args["climate"])
    seats = heat(args.get("seats"))
    if (minutes := whole(args.get("minutes"), 1, 10)) is None:
        raise Refused("bad_argument")
    if climate == "-" and seats == "-":
        raise Refused("invalid")
    return climate, seats, minutes


def last_sunday(year: int, month: int) -> datetime:
    d = datetime(year, month, 31, 1, tzinfo=timezone.utc)
    return d - timedelta(days=(d.weekday() + 1) % 7)


class Schedules:
    """`zone` as in the T-Box's configuration: europe-central (nobody sets another one), utc or ±HH:MM."""

    def __init__(self, zone: str = "europe-central") -> None:
        self.zone = zone
        self.rows: dict[int, dict] = {}
        self.fired: dict[int, datetime] = {}

    # ---- the three commands -------------------------------------------------------------------------------------------
    def handle(self, cmd: str, args, now: datetime | None = None) -> tuple[str, str | None, dict | None]:
        """→ (stage, reason, data) as the T-Box answers."""
        args = args if isinstance(args, dict) else {}
        try:
            if cmd == "schedule.list":
                return "done", None, {"schedules": self.block(now)}
            if cmd == "schedule.delete":
                if (i := whole(args.get("id"), 0, 255)) is None:
                    raise Refused("bad_argument")
                if self.rows.pop(i, None) is None:
                    raise Refused("no_such_schedule")
                self.fired.pop(i, None)
                return "done", None, None
            return "done", None, {"schedule": self.set(args)}
        except Refused as err:
            return "refused", str(err), None

    def set(self, a: dict) -> str:
        if (i := whole(a.get("id"), 0, 255)) is None:
            raise Refused("bad_argument")
        on = flag(a, "on", True)
        days = a.get("days")
        if not isinstance(days, str) or len(days) != 7 or set(days) - {"0", "1"}:
            raise Refused("bad_argument")
        h, sep, m = a["at"].partition(":") if isinstance(a.get("at"), str) else ("", "", "")
        if not (sep and h.isdigit() and m.isdigit() and int(h) < 24 and int(m) < 60):
            raise Refused("bad_argument")
        once = flag(a, "once", False)
        climate, seats, minutes = precon(a)
        if not 1 <= i <= PLACES or "1" not in days:
            raise Refused("bad_schedule")
        self.rows[i] = {"on": on, "days": days, "min": int(h) * 60 + int(m), "climate": climate, "seats": seats,
                        "minutes": minutes, "once": once}
        self.fired.pop(i, None)
        return self.line(i)

    # ---- what it says ---------------------------------------------------------------------------------------------------
    def line(self, i: int) -> str:
        r = self.rows[i]
        return (f"id={i} on={int(r['on'])} days={r['days']} at={r['min'] // 60:02}:{r['min'] % 60:02} climate={r['climate']} "
                f"seats={r['seats']} minutes={r['minutes']}{' once=1' if r['once'] else ''}")

    def lines(self) -> list[str]:
        return [self.line(i) for i in sorted(self.rows)]

    def block(self, now: datetime | None = None) -> dict:
        """The state's `schedules`."""
        nxt = self.next_due(now or datetime.now(timezone.utc))
        return {"list": self.lines(), "zone": self.zone, "next_id": nxt and nxt[0],
                "next_utc_ms": nxt and int(nxt[1].timestamp() * 1000)}

    # ---- the clock ------------------------------------------------------------------------------------------------------
    def offset(self, utc: datetime) -> timedelta:
        if self.zone == "utc":
            return timedelta()
        if self.zone == "europe-central":
            summer = last_sunday(utc.year, 3) <= utc < last_sunday(utc.year, 10)
            return timedelta(hours=2 if summer else 1)
        h, m = self.zone[1:].split(":")
        return timedelta(hours=int(h), minutes=int(m)) * (-1 if self.zone[0] == "-" else 1)

    def moment(self, local: datetime) -> datetime:
        """The car's wall clock → the moment. A time the spring change skips comes an hour later, one that comes twice in
        autumn counts once, the first time."""
        a, b = (local - self.offset(local + timedelta(days=d)) for d in (-1, 1))
        fits = [u for u in (a, b) if u + self.offset(u) == local]
        return min(fits) if fits else max(a, b)

    def _runs(self, now: datetime, first: int, last: int):
        """(id, moment) of every occurrence of an enabled schedule on the local days today+first … today+last."""
        today = (now + self.offset(now)).replace(hour=0, minute=0, second=0, microsecond=0)
        for i, r in sorted(self.rows.items()):
            for d in range(first, last + 1):
                day = today + timedelta(days=d)
                if r["on"] and r["days"][day.weekday()] == "1":
                    yield i, self.moment(day + timedelta(minutes=r["min"]))

    def next_due(self, now: datetime) -> tuple[int, datetime] | None:
        return min((x for x in self._runs(now, 0, 7) if x[1] > now), key=lambda x: x[1], default=None)

    def due(self, now: datetime) -> list[int]:
        """The schedules that start now: once per occurrence; a `once` one switches itself off."""
        out = []
        for i, at in list(self._runs(now, -1, 0)):
            if 0 <= (now - at).total_seconds() < FIRE_WINDOW_S and self.fired.get(i) != at:
                self.fired[i] = at
                out.append(i)
                if self.rows[i]["once"]:
                    self.rows[i]["on"] = False
        return out

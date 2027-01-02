"""The weekly schedule: the T-Box's own schedules (four at most) and the week the page shows. Free of Home Assistant imports
so it can be tested on its own.

The T-Box starts them by itself: they work without Home Assistant and without the internet. It says each one as a line

    id=1 on=1 days=1111100 at=07:15 climate=21.5 seats=2:driver minutes=10

days = Monday first · climate = °C, `keep` (what the car had last) or `-` · seats = level:driver|passenger|both or `-` ·
` once=1` at the end = the next occurrence only, then it switches itself off: the phone app's timer, always at place 4. `at`
is the T-Box's clock (the answer's `zone`): Central European Time unless the T-Box is configured otherwise.

The page (after dvbhannes's weekly timer) has one time per weekday and one setting for all days, so days with the same time
share one schedule. What does not fit that — a timer, a second time on a day, other settings — is shown below the week, and
saving the week never touches it.
"""
from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
import re
from typing import Any

PLACES = (1, 2, 3, 4)
TIMER_PLACE = 4                       # the phone app's timer always goes here, whatever is in it
NO_DAY = (None,) * 7

_LINE = re.compile(r"id=([1-4]) on=([01]) days=([01]{7}) at=((?:[01]\d|2[0-3]):[0-5]\d) climate=(-|keep|\d\d(?:\.\d)?) "
                   r"seats=(-|([1-3]):(driver|passenger|both)) minutes=(\d{1,2})( once=1)?")


class ScheduleError(Exception):
    """str() = the reason for the page: changed, too_many, unreadable."""

    def __init__(self, why: str, **info: Any) -> None:
        super().__init__(why)
        self.info = info


@dataclass(frozen=True)
class Item:
    """One schedule in the car."""
    line: str
    id: int | None = None                       # None: not even its place can be read
    known: bool = False                         # False: a line this version cannot read — shown as it is, never touched
    on: bool = False
    days: str = "0000000"
    at: str = ""
    climate: float | str | None = None          # °C, "keep", None = no climate
    seats: str = "off"                          # off · driver · passenger · both
    level: int = 0
    minutes: int = 0
    once: bool = False

    @property
    def over(self) -> bool:
        """A timer that has run: its place is free again."""
        return self.known and self.once and not self.on

    @property
    def settings(self) -> tuple:
        return self.on, self.climate, self.seats, self.level, self.minutes


@dataclass(frozen=True)
class Week:
    """What the page edits: one time per weekday (Monday first, None = that day off), one setting for all."""
    on: bool
    climate: float
    minutes: int
    seats: str = "off"
    level: int = 0
    days: tuple[str | None, ...] = NO_DAY


def parse(line: str) -> Item:
    if (m := _LINE.fullmatch(line)) is None:
        place = re.search(r"\bid=([1-4])\b", line)
        return Item(line, int(place[1]) if place else None)
    climate: float | str | None = {"-": None, "keep": "keep"}.get(m[5], m[5])
    if climate not in (None, "keep"):
        climate = float(m[5])
    return Item(line, int(m[1]), True, m[2] == "1", m[3], m[4], climate, m[8] or "off", int(m[7] or 0), int(m[9]),
                m[10] is not None)


def split(items: Iterable[Item]) -> tuple[list[Item], list[Item]]:
    """(the schedules that make up the page's week, all others). The first weekly one decides the setting."""
    week: list[Item] = []
    others: list[Item] = []
    busy: set[int] = set()
    for it in items:
        days = {i for i, d in enumerate(it.days) if d == "1"}
        if (it.known and not it.once and isinstance(it.climate, float) and not days & busy
                and (not week or it.settings == week[0].settings)):
            week.append(it)
            busy |= days
        else:
            others.append(it)
    return week, others


def week_of(items: list[Item]) -> Week | None:
    """The week these schedules (split's first list) make up; None = there is none."""
    if not items:
        return None
    days: list[str | None] = [None] * 7
    for it in items:
        for i, d in enumerate(it.days):
            if d == "1":
                days[i] = it.at
    first = items[0]
    assert isinstance(first.climate, float)
    return Week(first.on, first.climate, first.minutes, first.seats, first.level, tuple(days))


def times(days: Iterable[str | None]) -> list[tuple[str, str]]:
    """The different times of a week with their days: [("07:15", "1111100"), …], by the first day of each."""
    out: dict[str, list[str]] = {}
    for i, at in enumerate(days):
        if at:
            out.setdefault(at, ["0"] * 7)[i] = "1"
    return [(at, "".join(d)) for at, d in out.items()]


def _args(place: int, at: str, days: str, w: Week) -> dict:
    out: dict[str, Any] = {"id": place, "on": w.on, "days": days, "at": at, "climate": w.climate, "minutes": w.minutes}
    if w.seats != "off" and w.level:
        out["seats"] = {"level": w.level, "driver": w.seats in ("driver", "both"),
                        "passenger": w.seats in ("passenger", "both")}
    return out


def changes(current: list[str], shown: list[str], want: Week) -> list[tuple[str, dict]]:
    """The commands that turn the car's schedules into `want`: (command, arguments). `shown` = what the page had on the
    screen: if the car holds something else by now, nothing is written — so nothing the page did not show is ever
    overwritten or deleted. Only the week's own places, free ones and a timer that has run are used."""
    if current != shown:
        raise ScheduleError("changed")
    mine, others = split(parse(x) for x in current)
    if any(it.id is None for it in others):
        raise ScheduleError("unreadable")
    over = {it.id for it in others if it.over}
    free = [p for p in PLACES if p not in {it.id for it in others} - over]
    wanted = times(want.days)
    if len(wanted) > len(free):
        raise ScheduleError("too_many", max=len(free), n=len(wanted))
    held = {it.id: it for it in mine}
    place: dict[str, int] = {}
    for it in mine:                                  # a time stays where it is
        if it.id is not None and it.at not in place and any(at == it.at for at, _ in wanted):
            place[it.at] = it.id
    rest = sorted((p for p in free if p not in place.values()),
                  key=lambda p: (p not in held, p in over, p == TIMER_PLACE, p))
    out: list[tuple[str, dict]] = []
    for at, days in wanted:
        if at not in place:
            place[at] = rest.pop(0)
        it = held.get(place[at])
        if it is None or (it.at, it.days, it.settings) != (at, days, _settings(want)):
            out.append(("schedule.set", _args(place[at], at, days, want)))
    out += [("schedule.delete", {"id": i}) for i in held if i not in place.values()]
    return out


def _settings(w: Week) -> tuple:
    heated = w.seats != "off" and w.level > 0
    return w.on, w.climate, w.seats if heated else "off", w.level if heated else 0, w.minutes


def holds(lines: list[str], was: list[str], todo: list[tuple[str, dict]], want: Week) -> bool:
    """Read back: did the car do `todo` (from `changes`), and is the rest of the week as it `was`? Place by place — not by asking
    which week the list makes up now: a schedule that stood beside the week may look like a part of it afterwards."""
    now = {it.id: it for it in map(parse, lines)}
    for cmd, args in todo:
        it = now.get(args["id"])
        if cmd == "schedule.delete":
            if it is not None:
                return False
        elif it is None or it.once or (it.at, it.days, it.settings) != (args["at"], args["days"], _settings(want)):
            return False
    touched = {args["id"] for _, args in todo}
    return all(it.line in lines for it in split(parse(x) for x in was)[0] if it.id not in touched)


# ---- the clock --------------------------------------------------------------------------------------------------------
def _last_sunday(year: int, month: int) -> datetime:
    last = date(year, month, 31)                     # March and October have 31 days
    last -= timedelta(days=(last.weekday() + 1) % 7)
    return datetime(last.year, last.month, last.day, 1, tzinfo=timezone.utc)


def zone_offset(zone: Any, now: datetime) -> int | None:
    """Minutes east of UTC of the T-Box's zone at `now`; None = a zone this version does not know. Central European Time by
    the same rule the T-Box uses: summer time from the last Sunday of March to the last Sunday of October, 01:00 UTC."""
    if zone == "utc":
        return 0
    if zone == "europe-central":
        return 120 if _last_sunday(now.year, 3) <= now < _last_sunday(now.year, 10) else 60
    if isinstance(zone, str) and (m := re.fullmatch(r"([+-])(\d\d):(\d\d)", zone)):
        return (1 if m[1] == "+" else -1) * (int(m[2]) * 60 + int(m[3]))
    return None


# ---- for the page -------------------------------------------------------------------------------------------------------
def lines_of(block: Any) -> list[str] | None:
    """The state's / the answer's `schedules` → its lines; None = the T-Box has said nothing about schedules."""
    got = block.get("list") if isinstance(block, dict) else None
    return [x for x in got if isinstance(x, str)] if isinstance(got, list) else None


def page(block: Any, now: datetime, here_min: int) -> dict | None:
    """Everything the page shows: the week, the other schedules, when the next one starts, the car's clock and how far it is
    from Home Assistant's (`here_min`, minutes east of UTC)."""
    if (lines := lines_of(block)) is None:
        return None
    mine, others = split(parse(x) for x in lines)
    w = week_of(mine)
    due = block.get("next_utc_ms")
    return {
        "lines": lines,
        "week": None if w is None else {"on": w.on, "climate": w.climate, "minutes": w.minutes, "seats": w.seats,
                                        "level": w.level, "days": list(w.days)},
        "others": [{"line": it.line, "known": it.known, "on": it.on, "days": it.days, "at": it.at, "climate": it.climate,
                    "minutes": it.minutes, "seats": it.seats, "level": it.level, "once": it.once, "over": it.over}
                   for it in others],
        "next": due if isinstance(due, (int, float)) and not isinstance(due, bool) else None,
        "zone": block.get("zone"), "zone_min": zone_offset(block.get("zone"), now), "here_min": here_min,
    }

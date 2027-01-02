"""What became of a start by the car's own schedule.

The T-Box starts its schedules by itself and sends no paired device a result for them. So this looks at what every state says anyway:

* A start was due when the next one was at T and a state at or after T names another, or none — and the schedule that was due is still
  the same (one for `once` has switched itself off). Otherwise somebody has just changed the schedule.
* The T-Box's session for it is called "scheduled precondition". The climate runs in it: it ran. The session is over without that, or there
  is no running climate WATCH_S after T: it did not.
* The reason is known only as far as a state shows it: the gate's word (not locked, car on …) at T, or else at the end of the attempt — the
  values of a sleeping car are fresh only then.

Only what was seen is said. Nothing when Home Assistant was off at T, had no connection or could not reach the car, when no state came
within WATCH_S, or when another session had the car.

One day the T-Box may tell it by itself (`schedules.last` in its state). That would take the place of this watch: the page needs `at`, `ran` and
`why`, wherever they come from."""
from __future__ import annotations

from dataclasses import dataclass
import logging
import time
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import CALLBACK_TYPE, HomeAssistant, callback
from homeassistant.helpers.dispatcher import async_dispatcher_connect, async_dispatcher_send
from homeassistant.helpers.event import async_call_later
from homeassistant.helpers.storage import Store

from . import schedule, vehicle, words
from .const import DOMAIN, SIGNAL_CONNECTION, SIGNAL_PAGE, SIGNAL_STATE

_LOGGER = logging.getLogger(__name__)
WATCH_S = 90                                 # a start that is going to run does so well within this
OURS = "scheduled precondition"              # the T-Box's name for its session of a schedule
# the gate's words that are a reason for no start (not: ready, running, unknown)
OBSTACLES = ("fahrzeug_an", "faehrt", "nicht_in_p", "motorhaube_offen", "soc_niedrig", "bms_fehler", "nicht_verriegelt")


@dataclass(frozen=True)
class Due:
    """The schedule that comes next: when (UTC ms) and its line in the car."""
    at: int
    line: str

    @property
    def once(self) -> bool:
        return schedule.parse(self.line).once


@dataclass
class Start:
    """A start that was due a moment ago and is being watched."""
    due: Due
    why: str | None                          # the obstacle at T
    seen: bool = False                       # the T-Box's session for it was there


def _lines(block: Any) -> dict[int | None, str]:
    return {schedule.parse(x).id: x for x in schedule.lines_of(block) or []}


def due_of(block: Any) -> Due | None:
    """The state's `schedules` → what comes next; None = nothing, or the T-Box does not say which."""
    if not isinstance(block, dict) or not isinstance(at := block.get("next_utc_ms"), (int, float)):
        return None
    line = _lines(block).get(block.get("next_id"))
    return Due(int(at), line) if line else None


def was_due(due: Due, utc_ms: float, block: Any) -> bool:
    """Does this state, taken at `utc_ms`, show that the start at `due.at` was due a moment ago — and not that somebody changed the
    schedule?"""
    if not due.at <= utc_ms <= due.at + WATCH_S * 1000 or not isinstance(block, dict) or block.get("next_utc_ms") == due.at:
        return False
    now = _lines(block).get(schedule.parse(due.line).id)
    return now == (due.line.replace(" on=1 ", " on=0 ") if due.once else due.line)


def not_yet(due: Due, utc_ms: float, block: Any) -> bool:
    """Its time has come, but this state still names it as the next one: the T-Box has not got to it yet."""
    return utc_ms <= due.at + WATCH_S * 1000 and isinstance(block, dict) and block.get("next_utc_ms") == due.at


def obstacle(st: dict) -> str | None:
    """What the gate would say against a start if no session were there."""
    word = vehicle.precon_status({**st, "session": None, "remote": 0})
    return word if word in OBSTACLES else None


def own_session(st: dict) -> bool:
    session = st.get("session")
    return isinstance(session, dict) and session.get("why") == OURS


def climate_runs(st: dict) -> bool:
    """In the schedule's own session — not the air conditioning of somebody who sits in the car."""
    return own_session(st) and st["session"].get("running") is True and vehicle.get(st, "climate.running") == 1


class TimerWatch:
    """One car's timer starts. `last` = what became of the newest one: {"at": UTC ms, "ran", "why": the gate's word or None}."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self.hass, self.entry = hass, entry
        self.last: dict[str, Any] | None = None
        self._store: Store[dict[str, Any]] = Store(hass, 1, f"{DOMAIN}.{entry.entry_id}.timer")
        self._due: Due | None = None                     # what comes next, by the last state
        self._blind = True                               # no connection, or the car is out of reach
        self._start: Start | None = None
        self._time_up: CALLBACK_TYPE | None = None

    async def async_start(self) -> None:
        self.last = await self._store.async_load()
        for signal in (SIGNAL_STATE, SIGNAL_CONNECTION):
            self.entry.async_on_unload(async_dispatcher_connect(self.hass, signal.format(self.entry.entry_id), self._look))
        self.entry.async_on_unload(self._stop)
        self._look()

    @callback
    def _look(self, *_: Any) -> None:
        """Every state, and every change of who can be reached."""
        client = self.entry.runtime_data
        if not (client.connected and client.car_online):
            self._blind = True
            self._stop()                                 # what becomes of it now is not seen
            return
        st = client.vstate
        if not isinstance(st, dict) or not isinstance(utc := st.get("utc_ms"), (int, float)):
            return
        block, now = st.get("schedules"), time.time() * 1000
        if self._blind:
            self._blind = False
            if self._due is not None and self._due.at <= now:
                self._due = None                         # its time came while nobody could see it
        if self._start is not None:
            self._follow(st)
        if (due := self._due) is not None and utc >= due.at and not not_yet(due, utc, block):
            self._due = None
            if was_due(due, utc, block):
                self._stop()
                self._start = Start(due, obstacle(st))
                self._time_up = async_call_later(self.hass, max(0.0, WATCH_S - (utc - due.at) / 1000), self._over)
                self._follow(st)
        # a state from before (kept by the server) may still name a time that is over
        nxt = due_of(block)
        self._due = nxt if nxt is not None and (self._due is not None or nxt.at > now) else None

    @callback
    def _follow(self, st: dict) -> None:
        """Another state while a start is being watched: does the climate run, or is its session over?"""
        start = self._start
        assert start is not None
        if climate_runs(st):
            self._stop()
            self._tell(start.due, True, None)
        elif own_session(st):
            start.seen = True
        elif start.seen:
            why = start.why or (obstacle(st) if self._time_up else None)      # what comes later than WATCH_S was not the reason
            self._stop()
            self._tell(start.due, False, why)
        elif st.get("session") is not None:
            self._stop()                                 # something else has the car

    @callback
    def _over(self, _now: Any) -> None:
        """WATCH_S are over without a running climate. If the session is still there, the climate may yet come: _follow would say so."""
        self._time_up = None
        start = self._start
        assert start is not None
        if start.seen or not start.due.once:             # one for `once` without a session: somebody may just have switched it off
            self._tell(start.due, False, start.why)
        if not start.seen:
            self._start = None

    @callback
    def _stop(self) -> None:
        self._start = None
        if self._time_up is not None:
            self._time_up()
            self._time_up = None

    @callback
    def _tell(self, due: Due, ran: bool, why: str | None) -> None:
        if (new := {"at": due.at, "ran": ran, "why": why}) == self.last:
            return
        self.last = new
        _LOGGER.info("%s: the timer's start at %s: %s", self.entry.title, words.when(self.hass, vehicle.ms_time(due.at)),
                     "ran" if ran else f"did not start ({why or 'the car does not say why'})")
        self.entry.async_create_task(self.hass, self._store.async_save(new), "adc timer")
        async_dispatcher_send(self.hass, SIGNAL_PAGE.format(self.entry.entry_id))

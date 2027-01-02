"""What became of a start by the car's own schedule: read from the states the T-Box sends around that time, as the real one sent them on
2027-01-02 (timer.py). The simulated car's clock runs as the test says; nothing waits."""
from __future__ import annotations

from datetime import timedelta

import pytest
from pytest_homeassistant_custom_component.common import async_fire_time_changed

from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

from custom_components.adc import timer
from test_ha_client import BASE, paho  # noqa: F401  (the fixture)
from test_ha_page import PARKED, car, now_ms  # noqa: F401  (the fixture)

WEEK = 7 * 86400_000
DAILY = "id=1 on=1 days=0100000 at=06:45 climate=21.5 seats=- minutes=10"
ONCE = "id=4 on=1 days=0010000 at=07:30 climate=21.5 seats=- minutes=10 once=1"                 # the phone app's
AGREED = {"why": "scheduled precondition", "running": False, "guardian": False}                  # the T-Box's session for a schedule
RUNS = {**AGREED, "running": True}
BUTTON = {"why": "remote precondition", "running": True, "guardian": False}


class Car:
    """The states around a timer start at `t`, a minute from now."""

    def __init__(self, hass: HomeAssistant, fixture, paho) -> None:  # noqa: F811
        self.hass, self.paho = hass, paho
        self.unit, self.entry, self._state, self.page = fixture
        self.t = now_ms() + 60_000

    async def says(self, after_s: float, session: dict | None = None, *, lines=(DAILY,), nxt: int | None = -1, climate: int = 0,
                   **more) -> None:
        """The state `after_s` seconds after T. What comes next: this start before T, its next week after it, or `nxt`."""
        at = (self.t if after_s < 0 else self.t + WEEK) if nxt == -1 else nxt
        place = int(lines[0][3]) if lines and at else None
        await self._state({**PARKED, "utc_ms": int(self.t + after_s * 1000), "session": session, "remote": int(bool(session)),
                           "climate": {"running": climate}, **more,
                           "schedules": {"list": list(lines), "zone": "europe-central", "next_id": place, "next_utc_ms": at}})

    async def later(self, s: float) -> None:
        async_fire_time_changed(self.hass, dt_util.utcnow() + timedelta(seconds=s))
        await self.hass.async_block_till_done()

    async def reachable(self, how: str) -> None:
        self.paho.last.deliver(f"{BASE}/availability", how)
        await self.hass.async_block_till_done()

    @property
    def told(self) -> tuple | None:
        """(did it run, the reason) of the start at T; None = nothing was said about it."""
        last = self.entry.runtime_data.timer_watch.last
        return (last["ran"], last["why"]) if last and last["at"] == self.t else None


@pytest.fixture
async def timed(hass: HomeAssistant, car, paho) -> Car:  # noqa: F811
    c = Car(hass, car, paho)
    await c.says(-600)
    return c


async def test_it_ran(hass: HomeAssistant, timed: Car) -> None:
    await timed.page.open()
    await timed.says(0.9, AGREED)
    await timed.says(4, RUNS)                                            # the car is awake, the climate not yet on
    assert timed.told is None
    await timed.says(8, RUNS, climate=1)
    assert timed.told == (True, None)
    got = await timed.page.next()
    while got["timer"] is None:
        got = await timed.page.next()
    assert got["timer"] == {"at": timed.t, "ran": True, "why": None}     # the open page knows it at once
    await timed.says(605)
    await timed.later(100)
    assert timed.told == (True, None)                                    # its end changes nothing


async def test_it_did_not_run(hass: HomeAssistant, timed: Car) -> None:
    """As on the bench: 1.6 s of a session, then ready again, and no word why."""
    await timed.says(0.9, AGREED)
    assert timed.told is None
    await timed.says(2.5)
    assert timed.told == (False, None)


async def test_a_start_refused_before_it_got_a_session(hass: HomeAssistant, timed: Car) -> None:
    await timed.says(0.9)
    await timed.later(60)
    assert timed.told is None                                            # the T-Box may only just be about to begin
    assert (await timed.page.open())["timer"] is None
    await timed.later(91)
    assert timed.told == (False, None)
    assert (await timed.page.next())["timer"] == {"at": timed.t, "ran": False, "why": None}      # no state brought this: the page is told


async def test_the_session_begins_a_moment_after_the_time_has_moved(hass: HomeAssistant, timed: Car) -> None:
    await timed.says(0.2)
    await timed.says(2.3, AGREED)
    await timed.says(9, RUNS, climate=1)
    assert timed.told == (True, None)


async def test_a_state_that_still_names_the_time_when_it_has_come(hass: HomeAssistant, timed: Car) -> None:
    timed.t = now_ms() - 500
    timed.entry.runtime_data.timer_watch._due = timer.Due(timed.t, DAILY)            # known from before
    await timed.says(0.2, nxt=timed.t)
    await timed.says(2.3, AGREED)
    await timed.says(9, RUNS, climate=1)
    assert timed.told == (True, None)


async def test_a_state_that_names_it_for_too_long(hass: HomeAssistant, timed: Car) -> None:
    """Later than WATCH_S nobody can say what became of it."""
    timed.t = now_ms() - 500
    timed.entry.runtime_data.timer_watch._due = timer.Due(timed.t, DAILY)
    await timed.says(0.2, nxt=timed.t)
    await timed.says(91, nxt=timed.t)
    assert timed.entry.runtime_data.timer_watch._due is None
    await timed.says(92)
    await timed.later(91)
    assert timed.told is None


@pytest.mark.parametrize(("values", "why"), [
    ({"body": {"locked": False}}, "nicht_verriegelt"), ({"power": 3}, "fahrzeug_an"), ({"gear_raw": 3}, "nicht_in_p"),
    ({"hv_soc_low": 1}, "soc_niedrig"), ({"power": None}, None)])
async def test_the_gate_says_why(hass: HomeAssistant, timed: Car, values: dict, why: str | None) -> None:
    await timed.says(0.9, AGREED, **values)
    await timed.says(6, **{**values, "body": {"locked": True}} if "body" in values else values)     # locked again by then: it was not at T
    assert timed.told == (False, why)


async def test_a_sleeping_car_shows_it_only_when_it_is_awake(hass: HomeAssistant, timed: Car) -> None:
    await timed.says(0.9, AGREED, bus_asleep=True, body={"locked": None})
    await timed.says(6, body={"locked": False})
    assert timed.told == (False, "nicht_verriegelt")


async def test_somebody_sits_in_the_car_with_the_air_conditioning_on(hass: HomeAssistant, timed: Car) -> None:
    """The climate runs, but not for the timer: the T-Box refuses its start."""
    await timed.says(0.9, AGREED, power=3, climate=1)
    await timed.says(2.5, power=3, climate=1)
    assert timed.told == (False, "fahrzeug_an")


async def test_a_climate_that_comes_late(hass: HomeAssistant, timed: Car) -> None:
    await timed.says(0.9, AGREED)
    await timed.says(5, RUNS)
    await timed.later(91)
    assert timed.told == (False, None)                                   # 90 s without it
    await timed.says(100, RUNS, climate=1)
    assert timed.told == (True, None)                                    # it came after all


async def test_somebody_gets_in_long_after_the_start_has_failed(hass: HomeAssistant, timed: Car) -> None:
    """The session goes on without a climate; at its end, minutes later, the car is on: that was not the reason."""
    await timed.says(0.9, AGREED)
    await timed.says(5, RUNS)
    await timed.later(91)
    await timed.says(400, power=3)
    assert timed.told == (False, None)


@pytest.mark.parametrize("after_s", [-0.5, 0.4])
@pytest.mark.parametrize(("lines", "nxt"), [
    ((DAILY.replace("06:45", "07:00"),), 900_000), ((DAILY.replace("on=1", "on=0"),), None), ((), None),
    ((DAILY.replace("0100000", "0010000"),), 86400_000)])
async def test_the_user_changes_the_schedule_at_that_moment(hass: HomeAssistant, timed: Car, lines, nxt, after_s) -> None:
    """Another time, switched off, deleted, another day: the next start moves, but none was due."""
    await timed.says(after_s, lines=lines, nxt=nxt and timed.t + nxt)
    await timed.later(91)
    assert timed.told is None
    if nxt == 900_000:                                                   # the new time counts from now on
        await timed.says(900.9, AGREED, lines=lines)
        await timed.says(905, lines=lines)
        assert timed.entry.runtime_data.timer_watch.last == {"at": timed.t + nxt, "ran": False, "why": None}


async def test_the_phone_apps_timer_switches_itself_off(hass: HomeAssistant, timed: Car) -> None:
    off = ONCE.replace("on=1", "on=0")
    await timed.says(-60, lines=(ONCE,))
    await timed.says(0.9, AGREED, lines=(off,), nxt=None)
    await timed.says(8, RUNS, lines=(off,), nxt=None, climate=1)
    assert timed.told == (True, None)


async def test_the_phone_apps_timer_switched_off_by_hand_at_that_moment(hass: HomeAssistant, timed: Car) -> None:
    """Its line looks the same then, but the T-Box has no session for it: nothing is said."""
    await timed.says(-60, lines=(ONCE,))
    await timed.says(0.4, lines=(ONCE.replace("on=1", "on=0"),), nxt=None)
    await timed.later(91)
    assert timed.told is None


async def test_another_session_has_the_car(hass: HomeAssistant, timed: Car) -> None:
    """Somebody has pressed Start a moment before: the T-Box skips the timer, and the page shows that start."""
    await timed.says(0.9, BUTTON)
    await timed.says(8, BUTTON, climate=1)
    await timed.later(91)
    assert timed.told is None


async def test_home_assistant_was_off_at_that_moment(hass: HomeAssistant, timed: Car) -> None:
    assert await hass.config_entries.async_unload(timed.entry.entry_id)
    await hass.async_block_till_done()
    assert await hass.config_entries.async_setup(timed.entry.entry_id)
    await timed.says(0.9, AGREED)                                        # what the server kept for it
    await timed.reachable("online")
    await timed.says(8, RUNS, climate=1)
    await timed.later(91)
    assert timed.told is None


async def test_home_assistant_restarts_while_it_is_watching(hass: HomeAssistant, timed: Car) -> None:
    await timed.says(0.9, AGREED)
    for _ in range(2):                                                   # nor does the watch of before write anything for the next start
        assert await hass.config_entries.async_reload(timed.entry.entry_id)
        await hass.async_block_till_done()
        await timed.says(2.5)
        await timed.reachable("online")
        await timed.later(91)
        assert timed.told is None


async def test_what_was_seen_is_kept_over_a_restart_and_goes_with_the_car(hass: HomeAssistant, timed: Car, hass_storage) -> None:
    await timed.says(0.9, AGREED, body={"locked": False})
    await timed.says(6)
    assert await hass.config_entries.async_reload(timed.entry.entry_id)
    await hass.async_block_till_done()
    assert timed.told == (False, "nicht_verriegelt")
    key = f"adc.{timed.entry.entry_id}.timer"
    assert key in hass_storage
    await hass.config_entries.async_remove(timed.entry.entry_id)
    assert key not in hass_storage


@pytest.mark.parametrize("who", ["car", "server"])
async def test_out_of_reach_at_that_moment(hass: HomeAssistant, timed: Car, who: str) -> None:
    client = timed.entry.runtime_data
    await (timed.reachable("offline") if who == "car" else hass.async_add_executor_job(timed.paho.last.disconnect))
    await hass.async_block_till_done()
    timed.t = now_ms() - 30_000                                          # … and its time passes
    client.timer_watch._due = timer.Due(timed.t, DAILY)                  # known from before
    await timed.says(-600)                                               # the last state the server kept still names it
    if who == "car":
        await timed.reachable("online")
    else:
        client._set_connected(True)
        await hass.async_block_till_done()
    await timed.says(20, RUNS, climate=1)
    await timed.later(91)
    assert timed.told is None


async def test_back_in_time(hass: HomeAssistant, timed: Car) -> None:
    """Out of reach for a while, but there again before the time comes."""
    await timed.reachable("offline")
    await timed.reachable("online")
    await timed.says(0.9, AGREED)
    await timed.says(2.5)
    assert timed.told == (False, None)


async def test_the_car_is_lost_while_it_is_being_watched(hass: HomeAssistant, timed: Car) -> None:
    await timed.says(0.9, AGREED)
    await timed.reachable("offline")
    await timed.later(91)
    await timed.reachable("online")
    await timed.says(120)
    assert timed.told is None


async def test_the_first_state_comes_too_late(hass: HomeAssistant, timed: Car) -> None:
    """Ten minutes later nobody can say what happened."""
    await timed.says(600)
    await timed.later(91)
    assert timed.told is None


def test_a_t_box_that_says_less() -> None:
    """Without the next start, or without its place: nothing to watch, and no fault."""
    for block in (None, {}, {"list": [DAILY]}, {"list": [DAILY], "next_utc_ms": 5}, {"list": [], "next_id": 1, "next_utc_ms": 5},
                  {"list": [DAILY], "next_id": 1, "next_utc_ms": None}):
        assert timer.due_of(block) is None, block
    assert timer.due_of({"list": [DAILY], "next_id": 1, "next_utc_ms": 5}) == timer.Due(5, DAILY)

"""schedule.py against the T-Box's own rules (fake_schedules.py): what the page's week becomes in the car, what it never touches, and
what the page is told. No Home Assistant needed (collected with its tests)."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
import importlib.util
from pathlib import Path
import sys

import pytest

from fake_schedules import Schedules

ADC = Path(__file__).resolve().parent.parent / "custom_components" / "adc"


def load(name: str):
    spec = importlib.util.spec_from_file_location(f"adc_{name}", ADC / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[f"adc_{name}"] = mod
    spec.loader.exec_module(mod)
    return mod


schedule, channel = load("schedule"), load("channel")
Week, ScheduleError = schedule.Week, schedule.ScheduleError
NOW = datetime(2027, 1, 1, 12, 0, tzinfo=timezone.utc)                  # a Friday
TIMER = {"id": 4, "days": "0010000", "at": "07:30", "climate": 21.5, "minutes": 10, "once": True}   # the phone app's


def week(*days, on=True, climate=21.5, minutes=10, seats="off", level=0):
    return Week(on, climate, minutes, seats, level, tuple(days) + (None,) * (7 - len(days)))


def car(*rows) -> Schedules:
    c = Schedules()
    for r in rows:
        assert c.handle("schedule.set", r)[0] == "done", r
    return c


def save(c: Schedules, want, shown=None) -> list:
    """What Home Assistant does: the page's list, the changes, each through our own check and then the car's; afterwards it is read back."""
    was = c.lines()
    todo = schedule.changes(was, was if shown is None else shown, want)
    for cmd, args in todo:
        assert c.handle(cmd, channel.validate(cmd, args))[0] == "done", (cmd, args)
    assert schedule.holds(c.lines(), was, todo, want)
    return todo


def test_equal_times_share_one_schedule() -> None:
    c = car()
    want = week(*["07:15"] * 5, "09:00", "09:00", seats="driver", level=2)
    assert [x[0] for x in save(c, want)] == ["schedule.set"] * 2
    assert c.lines() == ["id=1 on=1 days=1111100 at=07:15 climate=21.5 seats=2:driver minutes=10",
                         "id=2 on=1 days=0000011 at=09:00 climate=21.5 seats=2:driver minutes=10"]
    assert schedule.page(c.block(NOW), NOW, 60)["week"] == {
        "on": True, "climate": 21.5, "minutes": 10, "seats": "driver", "level": 2, "days": ["07:15"] * 5 + ["09:00"] * 2}


def test_only_what_changes_is_written() -> None:
    c = car()
    save(c, week(*["07:15"] * 5, "09:00", "09:00"))
    assert save(c, week(*["07:15"] * 5, "09:00", "09:00")) == []                 # nothing to do
    todo = save(c, week(*["07:15"] * 5, "10:00", "10:00"))                        # only the weekend moves, in its own place
    assert todo == [("schedule.set", {"id": 2, "on": True, "days": "0000011", "at": "10:00", "climate": 21.5, "minutes": 10})]
    todo = save(c, week("06:30", *["07:15"] * 4, "10:00", "10:00"))               # 07:15 stays where it is, 06:30 gets a new place
    assert [(x[1]["id"], x[1]["at"], x[1]["days"]) for x in todo] == [(3, "06:30", "1000000"), (1, "07:15", "0111100")]
    todo = save(c, week("06:30"))                                                 # the times that are gone free their places
    assert todo == [("schedule.delete", {"id": 1}), ("schedule.delete", {"id": 2})] and len(c.lines()) == 1


def test_switched_off_keeps_the_times_in_the_car() -> None:
    c = car()
    save(c, week("07:15", "07:15"))
    save(c, week("07:15", "07:15", on=False))
    assert c.lines() == ["id=1 on=0 days=1100000 at=07:15 climate=21.5 seats=- minutes=10"]
    assert c.next_due(NOW) is None and schedule.page(c.block(NOW), NOW, 60)["week"]["on"] is False
    save(c, week())                                                               # no day at all: nothing stays
    assert c.lines() == []


def test_four_times_at_most_and_said_with_numbers() -> None:
    c = car()
    save(c, week("06:00", "07:00", "08:00", "09:00"))
    assert len(c.lines()) == 4
    with pytest.raises(ScheduleError, match="too_many") as err:
        schedule.changes(c.lines(), c.lines(), week("06:00", "07:00", "08:00", "09:00", "10:00"))
    assert err.value.info == {"max": 4, "n": 5}


def test_a_timer_of_the_phone_app_is_shown_and_left_alone() -> None:
    c = car(TIMER)
    page = schedule.page(c.block(NOW), NOW, 60)
    assert page["week"] is None and [o["line"] for o in page["others"]] == c.lines()
    assert (page["others"][0]["once"], page["others"][0]["over"]) == (True, False)
    save(c, week("06:00", "07:00", "08:00"))
    assert c.lines()[3] == "id=4 on=1 days=0010000 at=07:30 climate=21.5 seats=- minutes=10 once=1"
    with pytest.raises(ScheduleError, match="too_many") as err:                   # its place is taken: three are left
        schedule.changes(c.lines(), c.lines(), week("06:00", "07:00", "08:00", "09:00"))
    assert err.value.info == {"max": 3, "n": 4}
    save(c, week())                                                               # an empty week leaves it, too
    assert c.lines() == ["id=4 on=1 days=0010000 at=07:30 climate=21.5 seats=- minutes=10 once=1"]


def test_what_the_week_cannot_show_is_shown_apart_and_left_alone() -> None:
    """Weekly schedules another device made with the temperature the car had last ("keep"), or for the seats only."""
    c = car({"id": 1, "days": "1000000", "at": "07:15", "climate": "keep", "minutes": 10},
            {"id": 2, "days": "0100000", "at": "07:15", "seats": {"level": 1, "driver": True}, "minutes": 10})
    before, page = c.lines(), schedule.page(c.block(NOW), NOW, 60)
    assert page["week"] is None and [(o["climate"], o["seats"]) for o in page["others"]] == [("keep", "off"), (None, "driver")]
    save(c, week(None, None, "06:00"))
    assert c.lines()[:2] == before and len(c.lines()) == 3


def test_a_seat_without_a_level_is_no_seat_heating() -> None:
    c = car()
    save(c, week("07:15", seats="driver"))
    assert c.lines() == ["id=1 on=1 days=1000000 at=07:15 climate=21.5 seats=- minutes=10"]


def test_the_place_of_a_timer_that_has_run_is_free_but_used_last() -> None:
    c = car(TIMER)
    assert c.due(datetime(2027, 1, 6, 6, 30, tzinfo=timezone.utc)) == [4]         # Wednesday 07:30 Central European Time
    assert c.lines()[0].startswith("id=4 on=0 ") and schedule.page(c.block(NOW), NOW, 60)["others"][0]["over"] is True
    save(c, week("06:00", "07:00", "08:00"))
    assert [line[:4] for line in c.lines()] == ["id=1", "id=2", "id=3", "id=4"] and "once=1" in c.lines()[3]
    save(c, week("06:00", "07:00", "08:00", "09:00"))
    assert "once=1" not in c.lines()[3]


def test_other_settings_and_a_second_time_on_a_day_stay() -> None:
    c = car({"id": 1, "days": "1111100", "at": "07:00", "climate": 21, "minutes": 10},
            {"id": 2, "days": "0000011", "at": "09:00", "climate": 19, "minutes": 10},        # another temperature
            {"id": 3, "days": "1000000", "at": "17:00", "climate": 21, "minutes": 10},        # Monday twice
            {"id": 4, "days": "0000010", "at": "12:00", "seats": {"level": 1, "driver": True}, "minutes": 5})   # only the seat
    page = schedule.page(c.block(NOW), NOW, 60)
    assert page["week"]["days"] == ["07:00"] * 5 + [None, None]
    assert [o["line"][:4] for o in page["others"]] == ["id=2", "id=3", "id=4"]
    before = c.lines()[1:]
    save(c, week(*["06:45"] * 5, climate=21.0))
    assert c.lines()[1:] == before and "at=06:45" in c.lines()[0]


def test_nothing_is_written_when_the_car_changed_meanwhile() -> None:
    """The page showed an empty car; by now the phone app has set something: it must not be lost."""
    c = car(TIMER)
    with pytest.raises(ScheduleError, match="changed"):
        schedule.changes(c.lines(), [], week("06:00", "07:00", "08:00", "09:00"))


def test_a_line_of_newer_software_is_never_touched() -> None:
    new = "id=2 on=1 days=1000000 at=07:00 climate=21.5 seats=- minutes=10 windscreen=1"
    todo = schedule.changes([new], [new], week("06:00", "07:00", "08:00"))
    assert sorted(a["id"] for _, a in todo) == [1, 3, 4]
    assert schedule.page({"list": [new]}, NOW, 60)["others"][0] | {"known": False, "line": new} == \
        schedule.page({"list": [new]}, NOW, 60)["others"][0]
    with pytest.raises(ScheduleError, match="unreadable"):                        # not even its place: hands off
        schedule.changes(["something else"], ["something else"], week("06:00"))


def test_read_back() -> None:
    """Only what the car says counts: a time, a day or a setting that is not as asked for, and one that should be gone."""
    want = week("07:15")
    todo, line = schedule.changes([], [], want), "id=1 on=1 days=1000000 at=07:15 climate=21.5 seats=- minutes=10"
    assert schedule.holds([line], [], todo, want)
    for other in ([], ["something else"], [line + " once=1"], *([line.replace(*x)] for x in (
            ("07:15", "07:16"), ("on=1", "on=0"), ("1000000", "1100000"), ("21.5", "22.0"), ("id=1", "id=2")))):
        assert not schedule.holds(other, [], todo, want), other
    gone = schedule.changes([line], [line], week())
    assert schedule.holds([], [line], gone, week()) and not schedule.holds([line], [line], gone, week())
    two = line.replace("id=1", "id=2").replace("1000000", "0100000").replace("07:15", "08:15")       # not written, but lost meanwhile
    todo = schedule.changes([line, two], [line, two], week("07:20", "08:15"))
    new = line.replace("07:15", "07:20")
    assert schedule.holds([new, two], [line, two], todo, week("07:20", "08:15"))
    assert not schedule.holds([new], [line, two], todo, week("07:20", "08:15"))


@pytest.mark.parametrize(("beside", "want"), [
    ({"days": "0000011", "at": "09:00", "climate": 24}, week()),                                     # no day left: it is the only one now
    ({"days": "0000011", "at": "09:00", "climate": 24}, week(*["07:15"] * 5, climate=24.0)),         # now it has the week's settings
    ({"days": "1000000", "at": "17:00", "climate": 21}, week(None, *["07:15"] * 4, climate=21.0))])  # its day is free now
def test_a_schedule_beside_the_week_that_looks_like_a_part_of_it_afterwards(beside, want) -> None:
    c = car({"id": 1, "days": "1111100", "at": "07:15", "climate": 21, "minutes": 10}, {"id": 2, "minutes": 10, **beside})
    kept = c.lines()[1]
    assert schedule.page(c.block(NOW), NOW, 60)["others"][0]["line"] == kept
    save(c, want)                                                                 # … and is found saved
    assert kept in c.lines()


@pytest.mark.parametrize(("when", "minutes"), [
    ((2026, 3, 29, 0, 59), 60), ((2026, 3, 29, 1, 0), 120), ((2026, 10, 25, 0, 59), 120), ((2026, 10, 25, 1, 0), 60),
    ((2027, 1, 1, 12, 0), 60), ((2027, 7, 1, 12, 0), 120), ((2027, 3, 28, 0, 59), 60), ((2027, 3, 28, 1, 0), 120)])
def test_the_cars_clock_is_central_european_time(when, minutes) -> None:
    now = datetime(*when, tzinfo=timezone.utc)
    assert schedule.zone_offset("europe-central", now) == minutes == Schedules().offset(now).total_seconds() / 60


def test_other_clocks() -> None:
    assert [schedule.zone_offset(z, NOW) for z in ("utc", "+05:30", "-03:00", "mars", None)] == [0, 330, -180, None, None]


def test_the_page_says_nothing_without_a_word_from_the_car() -> None:
    assert [schedule.page(b, NOW, 60) for b in (None, {}, {"list": None}, [])] == [None] * 4
    empty = schedule.page({"list": [], "zone": "europe-central", "next_utc_ms": None}, NOW, 120)
    assert empty == {"lines": [], "week": None, "others": [], "next": None, "zone": "europe-central", "zone_min": 60, "here_min": 120}


# ---- the simulated T-Box itself: the answers the real one gives -----------------------------------------------------------
@pytest.mark.parametrize(("change", "why"), [
    ({"id": 5}, "bad_schedule"), ({"id": 0}, "bad_schedule"), ({"id": "1"}, "bad_argument"), ({"days": "0000000"}, "bad_schedule"),
    ({"days": [1, 1, 1, 1, 1, 0, 0]}, "bad_argument"), ({"days": "11111"}, "bad_argument"), ({"at": "24:00"}, "bad_argument"),
    ({"at": None}, "bad_argument"), ({"climate": 21.3}, "invalid"), ({"climate": 33}, "invalid"), ({"climate": "21"}, "bad_argument"),
    ({"climate": None}, "invalid"), ({"minutes": 11}, "bad_argument"), ({"on": 1}, "bad_argument"), ({"once": "yes"}, "bad_argument"),
    ({"seats": {"level": 4, "driver": True}}, "invalid"), ({"seats": {"level": 2}}, "invalid"), ({"seats": 2}, "bad_argument")])
def test_what_the_t_box_refuses(change, why) -> None:
    good = {"id": 1, "days": "1111100", "at": "07:15", "climate": 21.5, "minutes": 10}
    c = car(good)
    assert c.handle("schedule.set", {**good, **change}) == ("refused", why, None)
    assert c.handle("schedule.delete", {"id": 2}) == ("refused", "no_such_schedule", None)
    if change != {"once": "yes"}:                                                  # we never send `once`
        with pytest.raises(ValueError):                                            # and our own check is not laxer than the car's
            channel.validate("schedule.set", {**good, **change})


def test_the_simulated_t_box_keeps_the_real_ones_time() -> None:
    """The moments the T-Box's own tests have: summer and winter, the hour that is skipped, the hour that comes twice, a late tick."""
    def fired(at: str, start: datetime, minutes: int) -> list[str]:
        c = car({"id": 1, "days": "1111111", "at": at, "climate": 21.5, "minutes": 10})
        ticks = (start + timedelta(minutes=m) for m in range(minutes))
        return [f"{t:%d. %H:%M}" for t in ticks if c.due(t)]
    utc = timezone.utc
    assert fired("07:15", datetime(2026, 10, 15, 5, 0, tzinfo=utc), 60) == ["15. 05:15"]
    assert fired("07:15", datetime(2026, 12, 1, 5, 0, tzinfo=utc), 120) == ["01. 06:15"]
    assert fired("02:30", datetime(2026, 3, 28, 23, 0, tzinfo=utc), 240) == ["29. 01:30"]
    assert fired("02:30", datetime(2026, 10, 24, 23, 0, tzinfo=utc), 240) == ["25. 00:30"]
    assert fired("07:00", datetime(2026, 12, 1, 6, 4, tzinfo=utc), 1) == ["01. 06:04"]            # four minutes late: still
    assert fired("07:00", datetime(2026, 12, 1, 6, 5, tzinfo=utc), 60) == []                         # five: missed, not made up for

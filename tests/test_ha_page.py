"""The page "Aiways U5" from Home Assistant's side: its entry in the menu, what it is told about a car, and its commands — over the
real WebSocket API, with the simulated T-Box behind the client."""
from __future__ import annotations

import asyncio
from datetime import timedelta
import json
import re
import time
from unittest.mock import AsyncMock, patch

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry, MockModule, async_capture_events, mock_integration

from homeassistant.auth.const import GROUP_ID_USER
from homeassistant.components import frontend
from homeassistant.config_entries import ConfigEntryDisabler
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import device_registry as dr, entity_registry as er, issue_registry as ir
from homeassistant.util import dt as dt_util

from custom_components.adc import ui
from custom_components.adc.const import DOMAIN
from test_ha_client import BASE, OWNER, paho  # noqa: F401  (the fixture)
from test_ha_controls import SESSION, sent, setup_car

ALL = ["status", "precon.start", "precon.stop", "climate.set", "seat.set", "seat.off", "flash", "schedule.list", "schedule.set",
       "schedule.delete"]
PARKED = {"power": 1, "bus_asleep": False, "gear_raw": 1, "body": {"locked": True}, "battery_mv": 12830}
WEEK = {"on": True, "climate": 21.5, "minutes": 10, "days": ["07:15"] * 5 + [None, None]}
TIMER = {"id": 4, "days": "0010000", "at": "07:30", "climate": 21.5, "minutes": 10, "once": True}     # the phone app's


def device_of(hass: HomeAssistant, entry) -> str:
    return next(d.id for d in dr.async_entries_for_config_entry(dr.async_get(hass), entry.entry_id))


def now_ms() -> int:
    return int(time.time() * 1000)


class Page:
    """A browser's connection."""

    def __init__(self, hass, ws, device: str) -> None:
        self.hass, self.ws, self.device = hass, ws, device
        self.told: list[dict] = []                   # events that came while a result was waited for

    async def call(self, type_: str, **data) -> dict:
        await self.ws.send_json_auto_id({"type": type_, "device_id": self.device, **data})
        while (msg := await self._read())["type"] != "result":
            self.told.append(msg["event"])
        await self.hass.async_block_till_done()
        return msg

    async def open(self, **data) -> dict:
        """Subscribe and return the first thing it is told."""
        assert (await self.call("adc/car", **data))["success"]
        return await self.next()

    async def next(self) -> dict:
        return self.told.pop(0) if self.told else (await self._read())["event"]

    async def _read(self) -> dict:
        async with asyncio.timeout(5):
            return await self.ws.receive_json()


@pytest.fixture
async def car(hass: HomeAssistant, paho, hass_ws_client):  # noqa: F811
    """(the T-Box, the entry, set its state, a page): a parked, locked car that is online and reported just now."""
    unit, entry, state = await setup_car(hass, paho, allow=ALL)
    unit.values = {**PARKED, "utc_ms": now_ms()}
    paho.last.deliver(f"{BASE}/availability", "online")
    await state(unit.state())
    yield unit, entry, state, Page(hass, await hass_ws_client(hass), device_of(hass, entry))
    if hass.config_entries.async_get_entry(entry.entry_id) is not None:
        await hass.config_entries.async_unload(entry.entry_id)


def second_car(hass: HomeAssistant) -> MockConfigEntry:
    entry = MockConfigEntry(domain=DOMAIN, title="Second U5", unique_id=f"{OWNER}/car2", data={
        "mode": "hmac", "name": "Second U5", "host": "broker.example", "port": 8884, "username": "u", "password": "p",
        "owner": OWNER, "vehicle": "car2", "hmac_key": "ab" * 32})
    entry.add_to_hass(hass)
    return entry


def menu(hass: HomeAssistant) -> dict | None:
    """The entry as Home Assistant hands it to a browser."""
    panel = hass.data[frontend.DATA_PANELS].get("adc")
    return panel and panel.to_response()


def scripts(hass: HomeAssistant) -> list[str]:
    return sorted(u for u in hass.data[frontend.DATA_EXTRA_MODULE_URL].urls if "adc" in u)


# ---- the menu entry and the cards -------------------------------------------------------------------------------------------
async def test_the_page_is_in_the_menu_with_the_first_car_and_gone_with_the_last(hass: HomeAssistant, car, hass_client) -> None:
    _, entry, _, _ = car
    m = menu(hass)
    assert (m["title"], m["icon"], m["require_admin"], m["show_in_sidebar"]) == ("Aiways U5", "mdi:car-electric", False, True)
    script = m["config"]["_panel_custom"]
    assert script["name"] == "adc-u5-panel" and script["embed_iframe"] is False
    # the page brings its own script: it works in a tab that was open before the integration was there
    assert re.fullmatch(r"/adc_page/[0-9a-f]{12}/adc-u5\.js", script["module_url"])
    assert len(scripts(hass)) == 2 and script["module_url"] in scripts(hass)
    http = await hass_client()
    for url in (*scripts(hass), script["module_url"].replace("adc-u5.js", "adc-u5-texts.js"), "/adc_static/car/u5_front_teal.webp"):
        got = await http.get(url)
        assert got.status == 200 and "max-age" in got.headers["Cache-Control"], url

    other = second_car(hass)
    assert await hass.config_entries.async_setup(other.entry_id)
    changed = async_capture_events(hass, frontend.EVENT_PANELS_UPDATED)
    assert await hass.config_entries.async_reload(entry.entry_id)        # the login changes, paired again: nobody loses the page
    await hass.config_entries.async_remove(other.entry_id)
    await hass.async_block_till_done()
    assert menu(hass) == m and not changed
    await hass.config_entries.async_remove(entry.entry_id)
    await hass.async_block_till_done()
    assert menu(hass) is None and scripts(hass) == [] and len(changed) == 1


async def test_a_car_switched_off_takes_the_page_with_it_and_brings_it_back(hass: HomeAssistant, car) -> None:
    _, entry, _, _ = car
    await hass.config_entries.async_set_disabled_by(entry.entry_id, ConfigEntryDisabler.USER)
    await hass.async_block_till_done()
    assert menu(hass) is None and scripts(hass) == []
    await hass.config_entries.async_set_disabled_by(entry.entry_id, None)
    await hass.async_block_till_done()
    assert menu(hass)["title"] == "Aiways U5" and len(scripts(hass)) == 2


async def test_his_add_on_beside_ours_is_said_as_a_repair(hass: HomeAssistant, car) -> None:
    """Two interfaces and two schedules: a hint with the steps, as long as both are there. His entry is not touched."""
    def hint():
        return ir.async_get(hass).async_get_issue(DOMAIN, "two_interfaces")
    assert hint() is None
    mock_integration(hass, MockModule("u5_climate", async_setup_entry=AsyncMock(return_value=True),
                                      async_unload_entry=AsyncMock(return_value=True)))
    his = MockConfigEntry(domain="u5_climate", title="U5 · my_u5", data={"prefix": "my_u5"})
    await hass.config_entries.async_add(his)
    await hass.async_block_till_done()
    assert (hint().severity, hint().translation_key, hint().is_fixable) == (ir.IssueSeverity.WARNING, "two_interfaces", False)
    await hass.config_entries.async_set_disabled_by(his.entry_id, ConfigEntryDisabler.USER)
    await hass.async_block_till_done()
    assert hint() is None                                                # switched off: nothing runs twice
    await hass.config_entries.async_set_disabled_by(his.entry_id, None)
    await hass.async_block_till_done()
    assert hint() is not None and hass.config_entries.async_get_entry(his.entry_id).data == {"prefix": "my_u5"}
    await hass.config_entries.async_remove(car[1].entry_id)
    await hass.async_block_till_done()
    assert hint() is None                                                # without a car of ours his is none of our business


def test_one_interface_is_offered() -> None:
    """The card picker gets one card of ours; the one before it stays defined for dashboards that have it."""
    www = {p.name: p.read_text(encoding="utf-8") for p in ui.WWW.glob("*.js")}
    offered = re.findall(r'customCards\.push\(\{\s*type: "([\w-]+)"', "".join(www.values()))
    assert offered == ["adc-u5-card"] and "customCards" not in www["adc-car-card.js"]
    assert 'customElements.define("adc-car-card"' in www["adc-car-card.js"]


async def test_what_was_kept_for_a_car_goes_with_it(hass: HomeAssistant, car, hass_storage) -> None:
    _, entry, _, _ = car
    assert f"{DOMAIN}.{entry.entry_id}.e2e" in hass_storage
    await hass.config_entries.async_remove(entry.entry_id)
    assert not [k for k in hass_storage if k.startswith(f"{DOMAIN}.{entry.entry_id}")]


# ---- what the page is told --------------------------------------------------------------------------------------------------
async def test_the_page_gets_a_car_and_every_change(hass: HomeAssistant, car) -> None:
    unit, entry, state, page = car
    got = await page.open()
    assert (got["ready"], got["name"], got["connected"], got["online"]) == (True, "My U5", True, True)
    assert got["settings"] == {"climate": 21.0, "minutes": 10, "seats": "off", "level": 1}
    assert got["schedule"]["lines"] == [] and got["schedule"]["zone"] == "europe-central" and got["paint"] is None
    assert got["battery"] | {"notify": "off", "critical": 12.2, "warning": 12.5, "recovery": 12.6, "volts": 12.83} == got["battery"]
    unit.schedules.set({**TIMER})                                       # the phone app sets its timer: the T-Box reports at once
    await state(unit.state())
    assert (await page.next())["schedule"]["others"][0]["at"] == "07:30"
    await state({**unit.state(), "range_km": 200})                       # nothing of the page's: no message
    await state({**unit.state(), "car": {"line": "U5", "paint": "WP01"}})
    assert (await page.next())["paint"] == "aubergine"                   # the paint its owner confirmed in the ADC app
    await hass.config_entries.async_reload(entry.entry_id)              # paired again: the same page goes on
    assert (await page.next())["ready"] is False
    assert (await page.next())["ready"] is True


async def test_an_unknown_device_and_a_user_who_may_only_look(hass: HomeAssistant, car, hass_ws_client,
                                                              hass_read_only_access_token) -> None:
    unit, _, _, page = car
    page.device = "nothing"
    assert (await page.call("adc/car"))["error"]["code"] == "no_car"
    guest = Page(hass, await hass_ws_client(hass, hass_read_only_access_token), device_of(hass, car[1]))
    assert (await guest.open())["name"] == "My U5"
    n = len(unit.log)
    for cmd, data in (("adc/do", {"action": "stop"}), ("adc/schedule/save", {"shown": [], **WEEK}), ("adc/paint", {"paint": "teal"}),
                      ("adc/schedule/delete", {"line": "x"}), ("adc/battery/save", {"notify": "off", "critical": 1, "warning": 2,
                                                                                   "recovery": 3})):
        assert (await guest.call(cmd, **data))["error"]["code"] == "unauthorized", cmd
    assert len(unit.log) == n


async def test_a_user_who_is_no_administrator(hass: HomeAssistant, car, hass_ws_client) -> None:
    """Everything but the message to somebody's phone."""
    unit, entry, _, _ = car
    user = await hass.auth.async_create_user("Steffi", group_ids=[GROUP_ID_USER])
    token = hass.auth.async_create_access_token(await hass.auth.async_create_refresh_token(user, "https://example.com/app"))
    steffi = Page(hass, await hass_ws_client(hass, token), device_of(hass, entry))
    assert (await steffi.open())["ready"] and (await steffi.call("adc/do", action="start"))["success"]
    assert (await steffi.call("adc/schedule/save", shown=[], **WEEK))["success"] and (await steffi.call("adc/paint", paint="teal"))["success"]
    limits = {"critical": 12.2, "warning": 12.5, "recovery": 12.6}
    assert (await steffi.call("adc/battery/save", notify="off", **limits))["error"]["code"] == "unauthorized"


# ---- asking the car once, when the page is opened ------------------------------------------------------------------------------
@pytest.mark.parametrize(("age_s", "online", "ask", "asked"), [
    (10, "online", True, 0), (90, "online", True, 1), (None, "online", True, 1), (90, "offline", True, 0), (90, "online", False, 0)])
async def test_opening_the_page_asks_for_a_fresh_state_once(hass: HomeAssistant, car, paho, age_s, online, ask, asked) -> None:  # noqa: F811
    """Only when the last report is older than a minute and the car is there; a preview in the card picker never asks."""
    unit, _, state, page = car
    paho.last.deliver(f"{BASE}/availability", online)
    await state({**unit.state(), "utc_ms": None if age_s is None else now_ms() - age_s * 1000, "range_km": 100})
    unit.values = {**PARKED, "utc_ms": now_ms(), "range_km": 244}
    await page.open(ask=ask)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert len(sent(unit, "status")) == asked
    assert float(hass.states.get("sensor.my_u5_range").state) == (244 if asked else 100)
    await page.open(ask=ask)                                             # opened again: the report is fresh now
    await hass.async_block_till_done(wait_background_tasks=True)
    assert len(sent(unit, "status")) == asked


async def test_a_car_paired_before_schedules_existed_says_so(hass: HomeAssistant, car) -> None:
    """The T-Box answers "role": known as soon as the page is opened, and when saving."""
    unit, _, _, page = car
    unit.allow = [c for c in ALL if not c.startswith("schedule.")]
    assert (await page.open(ask=True))["may_schedule"] is None
    await hass.async_block_till_done(wait_background_tasks=True)
    assert (await page.next())["may_schedule"] is False
    assert (await page.call("adc/schedule/save", shown=[], **WEEK))["error"]["code"] == "pair_again"
    unit.allow = [*ALL[:-2]]                                             # may read, but not change
    assert (await page.call("adc/schedule/save", shown=[], **WEEK))["error"]["code"] == "pair_again"
    assert sent(unit, "schedule.list") and (await page.open())["may_schedule"] is False      # a list it may read changes nothing about that


async def test_schedules_the_t_box_does_not_allow_yet(hass: HomeAssistant, car) -> None:
    """"not_enabled" says nothing about the pairing: the reason is told, and the next visit asks again."""
    unit, _, _, page = car
    with patch.object(unit.schedules, "handle", lambda *_: ("refused", "not_enabled", None)):
        assert (await page.open(ask=True))["may_schedule"] is None
        await hass.async_block_till_done(wait_background_tasks=True)
        err = (await page.call("adc/schedule/save", shown=[], **WEEK))["error"]
        assert (err["code"], err["message"]) == ("refused", "not_enabled")
        assert hass.config_entries.async_entries(DOMAIN)[0].runtime_data.may_schedule is None
    await page.call("adc/car", ask=True)                                 # allowed by now
    await hass.async_block_till_done(wait_background_tasks=True)
    assert hass.config_entries.async_entries(DOMAIN)[0].runtime_data.may_schedule is True
    assert (await page.call("adc/schedule/save", shown=[], **WEEK))["success"]


async def test_three_tabs_opened_together_ask_once(hass: HomeAssistant, car, paho) -> None:  # noqa: F811
    unit, _, state, page = car
    await state({**unit.state(), "utc_ms": now_ms() - 600_000})
    before = len(paho.last.sent)
    with patch.object(paho, "unit", None):                               # the car takes its time
        for _ in range(3):
            await page.open(ask=True)
        await hass.async_block_till_done()
        asked = [json.loads(json.loads(payload)["p"])["cmd"] for _, payload in paho.last.sent[before:]]
        assert sorted(asked) == ["schedule.list", "status"]


async def test_nobody_waits_for_a_car_that_is_unloaded(hass: HomeAssistant, car, paho) -> None:  # noqa: F811
    _, entry, _, _ = car
    with patch.object(paho, "unit", None):
        waiting = hass.async_create_background_task(entry.runtime_data.async_ask("status"), "test")
        await asyncio.sleep(0)
        assert await hass.config_entries.async_unload(entry.entry_id)
        assert (await asyncio.wait_for(waiting, 2))["result"] == "sent"


async def test_whether_it_may_is_asked_once_per_start(hass: HomeAssistant, car) -> None:
    unit, _, _, page = car
    for _ in range(3):
        await page.open(ask=True)
        await hass.async_block_till_done(wait_background_tasks=True)
    assert len(sent(unit, "schedule.list")) == 1


# ---- the buttons ----------------------------------------------------------------------------------------------------------------
async def test_start_without_seat_heating(hass: HomeAssistant, car) -> None:
    unit, _, _, page = car
    answer = await page.call("adc/do", action="start", climate=23.5, minutes=7)
    assert sent(unit, "precon.start") == [{"minutes": 7, "climate": 23.5}]
    result = hass.states.get("sensor.my_u5_precon_result")
    assert result.attributes["id"] == answer["result"]["id"]             # the page follows its own start by this
    # the last settings are the car's settings: the climate entity and the duration show them
    assert hass.states.get("climate.my_u5_precon").attributes["temperature"] == 23.5
    assert hass.states.get("number.my_u5_precon_minutes").state == "7"


async def test_start_with_seat_heating_stop_flash_and_refresh(hass: HomeAssistant, car) -> None:
    unit, _, state, page = car
    await page.call("adc/do", action="start", climate=21, minutes=10, seats="both", level=2)
    assert sent(unit, "precon.start") == [{"minutes": 10, "climate": 21, "seats": {"level": 2, "driver": True, "passenger": True}}]
    await page.call("adc/do", action="start", climate=21, minutes=10, seats="driver", level=0)          # a seat without a level = off
    assert sent(unit, "precon.start")[-1] == {"minutes": 10, "climate": 21}
    await state({**SESSION, "schedules": {}})
    assert (await page.call("adc/do", action="stop"))["success"] and sent(unit, "precon.stop") == [{}]
    assert (await page.call("adc/do", action="flash"))["success"] and sent(unit, "flash") == [{}]
    assert (await page.call("adc/do", action="refresh"))["success"] and sent(unit, "status") == [{}]


async def test_a_start_the_car_cannot_take_is_not_sent(hass: HomeAssistant, car) -> None:
    unit, _, state, page = car
    await state({**unit.state(), "body": {"locked": False}})
    err = (await page.call("adc/do", action="start", climate=21, minutes=10))["error"]
    assert (err["code"], err["translation_placeholders"]) == ("not_possible", {"status": "nicht_verriegelt"})
    assert sent(unit, "precon.start") == []


@pytest.fixture
def arrivals(car) -> list[tuple[str, float]]:
    """Every command of the page in the car, with its time."""
    unit, out = car[0], []
    real = unit.run

    def run(dev, ctr, cmd, args):
        out.append((cmd, time.monotonic()))
        return real(dev, ctr, cmd, args)
    with patch.object(unit, "run", run):
        yield out


async def test_a_command_right_after_another_one_waits_its_turn(hass: HomeAssistant, car, arrivals, hass_ws_client) -> None:
    """The page asks before each command, so a second tap is meant: it goes out a moment later. Three tabs at once: one by one."""
    tabs = [car[3], *[Page(hass, await hass_ws_client(hass), car[3].device) for _ in range(2)]]
    client = car[1].runtime_data

    async def save() -> None:                                            # writing the counter takes a moment on a real disk
        await asyncio.sleep(0.05)
    with patch("custom_components.adc.client.MIN_INTERVAL_S", 0.4), patch.object(client, "_save", save):
        got = await asyncio.gather(*(tab.call("adc/do", action=x) for tab, x in zip(tabs, ("flash", "flash", "start"))))
        assert [x["success"] for x in got] == [True] * 3 and sorted(x for x, _ in arrivals) == ["flash", "flash", "precon.start"]
        times = [t for _, t in arrivals]
        assert all(b - a >= 0.39 for a, b in zip(times, times[1:]))
        # the entity has nobody who asks first: it keeps its guard
        with pytest.raises(ServiceValidationError) as err:
            await hass.services.async_call("button", "press", {"entity_id": "button.my_u5_flash"}, blocking=True)
        assert err.value.translation_key == "command_interval" and len(arrivals) == 3


async def test_a_stop_and_a_question_never_wait(hass: HomeAssistant, car, arrivals) -> None:
    unit, _, state, page = car
    with patch("custom_components.adc.client.MIN_INTERVAL_S", 60):
        for action in ("flash", "stop", "refresh"):
            assert (await page.call("adc/do", action=action))["success"], action
        await state({**unit.state(), "body": {"locked": False}})             # nor does a start that is hopeless anyway
        assert (await page.call("adc/do", action="start"))["error"]["code"] == "not_possible"
    assert [x for x, _ in arrivals] == ["flash", "precon.stop", "status"]


async def test_the_car_is_looked_at_again_right_before_a_start_that_waited(hass: HomeAssistant, car, arrivals) -> None:
    unit, _, state, page = car
    with patch("custom_components.adc.client.MIN_INTERVAL_S", 0.4):
        await page.call("adc/do", action="flash")
        start = asyncio.create_task(page.call("adc/do", action="start", climate=25))
        await asyncio.sleep(0.1)
        await state({**unit.state(), "body": {"locked": False}})              # somebody unlocks the car meanwhile
        err = (await start)["error"]
    assert (err["code"], err["translation_placeholders"]) == ("not_possible", {"status": "nicht_verriegelt"})
    assert [x for x, _ in arrivals] == ["flash"] and hass.states.get("climate.my_u5_precon").attributes["temperature"] == 21


async def test_a_flash_under_way_is_waited_for(hass: HomeAssistant, car, paho, arrivals) -> None:  # noqa: F811
    """The T-Box is busy until it has looked for the lamps, longer than our 5 seconds; but not waited for without end."""
    unit, entry, _, page = car
    client = entry.runtime_data
    with patch("custom_components.adc.client.BODY_S", 0.6), patch.object(paho, "unit", None):
        await page.call("adc/do", action="flash")                        # no answer yet
        began = time.monotonic()
        with patch.object(paho, "unit", unit):
            assert (await page.call("adc/do", action="flash"))["success"]
        assert 0.3 < time.monotonic() - began < 1.5 and len(arrivals) == 1
    assert not client.turn_lock.locked()


async def test_no_server(hass: HomeAssistant, car, paho) -> None:  # noqa: F811
    _, _, _, page = car
    paho.last.disconnect()
    await hass.async_block_till_done()
    for action in ("stop", "flash", "start"):
        assert (await page.call("adc/do", action=action))["error"]["code"] == "no_server", action


# ---- the schedules ----------------------------------------------------------------------------------------------------------------
async def test_a_week_is_saved_in_the_car_and_read_back(hass: HomeAssistant, car) -> None:
    unit, _, _, page = car
    await page.open()
    assert (await page.call("adc/schedule/save", shown=[], **WEEK, seats="driver", level=1))["success"]
    assert unit.schedules.lines() == ["id=1 on=1 days=1111100 at=07:15 climate=21.5 seats=1:driver minutes=10"]
    assert [x.split(" ")[0] for x in unit.log[-3:]] == ["schedule.list", "schedule.set", "schedule.list"]
    got = await page.next()                                              # the page shows what the car says
    while not got["schedule"]["lines"]:
        got = await page.next()
    assert got["schedule"]["week"]["days"] == WEEK["days"] and got["may_schedule"] is True
    shown = got["schedule"]["lines"]
    assert (await page.call("adc/schedule/save", shown=shown, **{**WEEK, "days": [None] * 7}))["success"]
    assert unit.schedules.lines() == []


async def test_a_week_is_saved_beside_a_schedule_of_other_settings(hass: HomeAssistant, car) -> None:
    """All days off: what stood beside the week is the only one left, and that is no reason to say "not saved"."""
    unit, _, _, page = car
    unit.schedules.set({"id": 1, "days": "1111100", "at": "07:15", "climate": 21, "minutes": 10})
    unit.schedules.set({"id": 2, "days": "0000011", "at": "09:00", "climate": 24, "minutes": 10})
    kept = unit.schedules.line(2)
    assert (await page.call("adc/schedule/save", shown=unit.schedules.lines(), **{**WEEK, "days": [None] * 7}))["success"]
    assert unit.schedules.lines() == [kept]


async def test_what_the_page_did_not_show_is_not_overwritten(hass: HomeAssistant, car) -> None:
    unit, _, _, page = car
    unit.schedules.set({**TIMER})                                        # set after the page was drawn
    times = ["06:00", "07:00", "08:00", "09:00"]
    err = (await page.call("adc/schedule/save", shown=[], **{**WEEK, "days": times + [None] * 3}))["error"]
    assert err["code"] == "changed" and unit.schedules.lines() == [unit.schedules.line(4)]
    err = (await page.call("adc/schedule/save", shown=unit.schedules.lines(), **{**WEEK, "days": times + [None] * 3}))["error"]
    assert (err["code"], err["translation_placeholders"]) == ("too_many", {"max": "3", "n": "4"})
    assert sent(unit, "schedule.set") == sent(unit, "schedule.delete") == []
    # deleting one: only the line that was shown
    assert (await page.call("adc/schedule/delete", line="id=4 on=1 days=0000001 at=07:30"))["error"]["code"] == "changed"
    assert (await page.call("adc/schedule/delete", line=unit.schedules.line(4)))["success"]
    assert unit.schedules.lines() == []


async def test_saving_that_fails(hass: HomeAssistant, car, paho) -> None:  # noqa: F811
    """Refused by the car, stopped halfway, answered "done" without doing it, no answer at all: never "saved"."""
    unit, _, _, page = car
    real, calls = unit.schedules.handle, []

    def second_one_fails(cmd, args, now=None):
        calls.append(cmd)
        second = cmd == "schedule.set" and calls.count(cmd) == 2
        return ("refused", "bad_schedule", None) if second else real(cmd, args, now)
    two = {**WEEK, "days": ["07:15", "08:15"] + [None] * 5}
    with patch.object(unit.schedules, "handle", second_one_fails):
        err = (await page.call("adc/schedule/save", shown=[], **two))["error"]
    assert (err["code"], err["message"]) == ("halfway", "bad_schedule")
    assert hass.config_entries.async_entries(DOMAIN)[0].runtime_data.schedules["list"] == [unit.schedules.line(1)]
    shown = unit.schedules.lines()
    with patch.object(unit.schedules, "set", lambda a: "id=1"):
        assert (await page.call("adc/schedule/save", shown=shown, **WEEK))["error"]["code"] == "not_saved"
    with patch("custom_components.adc.client.RESULT_WAIT_S", 0.01), patch.object(paho, "unit", None):
        assert (await page.call("adc/schedule/save", shown=shown, **WEEK))["error"]["code"] == "no_answer"
    assert unit.schedules.lines() == shown


@pytest.mark.parametrize("bad", [{"days": ["07:15"]}, {"days": ["7:15"] + [None] * 6}, {"days": ["24:00"] + [None] * 6},
                                 {"climate": 40}, {"minutes": 11}, {"level": 4}, {"seats": "rear"}])
async def test_nonsense_never_reaches_the_car(hass: HomeAssistant, car, bad) -> None:
    unit, _, _, page = car
    n = len(unit.log)
    assert (await page.call("adc/schedule/save", shown=[], **{**WEEK, **bad}))["error"]["code"] == "invalid_format"
    assert len(unit.log) == n


# ---- the paint ------------------------------------------------------------------------------------------------------------------
async def test_the_paint_is_kept_for_the_car(hass: HomeAssistant, car) -> None:
    unit, entry, state, page = car
    await state({**unit.state(), "car": {"line": "U5", "paint": "WW01"}})
    assert (await page.open())["paint"] == "white"
    assert (await page.call("adc/paint", paint="teal"))["success"]
    assert (await page.next())["paint"] == "teal" and entry.options["paint"] == "teal"                # chosen here wins
    assert (await page.call("adc/paint", paint="pink"))["error"]["code"] == "invalid_format"


def test_the_clock_difference_is_home_assistants() -> None:
    """here_min is taken from Home Assistant's own time zone."""
    assert dt_util.now().utcoffset() in (timedelta(hours=-8), timedelta(hours=-7))                     # the harness: US/Pacific


async def test_every_entity_has_a_word_of_its_own(hass: HomeAssistant, car) -> None:
    """The page finds an entity by its translation key, whatever it is called: so no key may appear twice."""
    keys = [e.translation_key for e in er.async_entries_for_config_entry(er.async_get(hass), car[1].entry_id)]
    assert None not in keys and len(keys) == len(set(keys)) > 80

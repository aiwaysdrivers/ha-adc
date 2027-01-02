"""What the page (www/adc-u5.js) asks the integration for. The car's values are its entities; only what has no entity goes through
here: the schedules in the T-Box, the 12 V warning, the paint, and a start with all its settings at once.

* `adc/car` (a subscription): all of that for one car and what became of its timer's last start, again whenever it changes. Opening the
  page asks the car once for its state when the last report is old (client.async_ask_once).
* `adc/do`: start, stop, flash, refresh → the request's id, which the result sensors carry.
* `adc/schedule/save`, `adc/schedule/delete`: written to the T-Box, then read back.
* `adc/battery/save`, `adc/paint`: kept in the config entry.

A car is named by its device. Who may not control the car in Home Assistant may not do it here; the 12 V warning goes to somebody's
phone, so only an administrator sets it. An error's `code` is a word the page has a text for."""
from __future__ import annotations

from collections.abc import Callable
from functools import wraps
import logging
from typing import Any

import voluptuous as vol

from homeassistant.auth.permissions.const import POLICY_CONTROL, POLICY_READ
from homeassistant.components import websocket_api
from homeassistant.config_entries import ConfigEntry, ConfigEntryState
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import Unauthorized
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.dispatcher import async_dispatcher_connect, async_dispatcher_send
from homeassistant.util import dt as dt_util

from . import battery, channel, controls, schedule, ui, vehicle
from .client import AdcClient
from .const import DOMAIN, SIGNAL_CONNECTION, SIGNAL_PAGE, SIGNAL_STATE

_LOGGER = logging.getLogger(__name__)
PAINTS = ("aubergine", "teal", "black", "white")
# the factory's paint code (the state's `car` block, set by the owner in the ADC app): its second letter is the colour; only these two
# of our four pictures are factory paints — another paint shows no picture of its own, so none is claimed
_FACTORY_PAINT = {"W": "white", "P": "aubergine"}
_DO = {"start": "precon.start", "stop": "precon.stop", "flash": "flash", "refresh": "status"}
_TIME = vol.Match(r"^([01]\d|2[0-3]):[0-5]\d$")
_TEMP = vol.All(vol.Coerce(float), vol.Range(min=controls.TEMP_MIN, max=controls.TEMP_MAX))
_MINUTES = vol.All(vol.Coerce(int), vol.Range(min=controls.MINUTES_MIN, max=controls.MINUTES_MAX))
_SEATS = {vol.Optional("seats", default="off"): vol.In(controls.SEATS),
          vol.Optional("level", default=0): vol.All(vol.Coerce(int), vol.Range(min=0, max=3))}     # 0 = off


class PageError(Exception):
    """A reason the page has a text for; `info` = the numbers in it, `said` = the T-Box's own word."""

    def __init__(self, code: str, said: str | None = None, **info: Any) -> None:
        super().__init__(said or code)
        self.code, self.info = code, {k: str(v) for k, v in info.items()}


@callback
def async_register(hass: HomeAssistant) -> None:
    for command in (ws_car, ws_do, ws_schedule_save, ws_schedule_delete, ws_battery_save, ws_paint):
        websocket_api.async_register_command(hass, command)


# ---- which car, and who asks ------------------------------------------------------------------------------------------------
def _entry(hass: HomeAssistant, connection: websocket_api.ActiveConnection, device_id: str, policy: str) -> ConfigEntry:
    """The car of this device, if the user may see (POLICY_READ) or control (POLICY_CONTROL) its preconditioning."""
    entry = next((e for e in hass.config_entries.async_entries(DOMAIN) if ui.device_id(hass, e) == device_id), None)
    if entry is None:
        raise PageError("no_car")
    climate = er.async_get(hass).async_get_entity_id("climate", DOMAIN, f"{entry.entry_id}_precon")
    user = connection.user
    if not (user.is_admin or climate and user.permissions.check_entity(climate, policy)):
        raise Unauthorized(entity_id=climate, permission=policy)
    return entry


def _client(entry: ConfigEntry) -> AdcClient:
    if entry.state is not ConfigEntryState.LOADED:
        raise PageError("not_ready")
    return entry.runtime_data


def _paint(entry: ConfigEntry, client: AdcClient | None) -> str | None:
    """The paint chosen on the page, else the one the owner confirmed for the car in the ADC app; None = not known."""
    if (chosen := entry.options.get("paint")) in PAINTS:
        return chosen
    code = vehicle.get(client.vstate, "car.paint") if client else None
    return _FACTORY_PAINT.get(code[1:2]) if isinstance(code, str) else None


def car_data(hass: HomeAssistant, entry: ConfigEntry) -> dict[str, Any]:
    """Everything of one car that is no entity."""
    client = entry.runtime_data if entry.state is ConfigEntryState.LOADED else None
    now = dt_util.now()
    out: dict[str, Any] = {"ready": client is not None, "name": entry.title, "paint": _paint(entry, client),
                           "battery": battery.settings(entry), "connected": False, "online": None, "schedule": None,
                           "may_schedule": None, "settings": None, "timer": None}
    if client is None:
        return out
    s, got = controls.settings(client), battery.reading(client.vstate)
    offset = now.utcoffset()
    return {**out, "connected": client.connected, "online": client.car_online if client.connected else None,
            "schedule": schedule.page(client.schedules, dt_util.utcnow(), int(offset.total_seconds() // 60) if offset else 0),
            "may_schedule": client.may_schedule, "timer": client.timer_watch and client.timer_watch.last,
            "settings": {"climate": s.target, "minutes": s.minutes, "seats": s.seats, "level": s.seat_level},
            "battery": {**out["battery"], "volts": got and got[0], "measured": got and got[1] and got[1].isoformat()}}


@callback
def _changed(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Tell every open page and the control entities."""
    async_dispatcher_send(hass, SIGNAL_PAGE.format(entry.entry_id))


def _answers(handler: Callable) -> Callable:
    """Run a command in the background; its PageError becomes an error answer with the code."""
    @wraps(handler)
    async def run(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
        try:
            result = await handler(hass, connection, msg)
        except PageError as err:
            connection.send_error(msg["id"], err.code, str(err), translation_key=err.code, translation_domain=DOMAIN,
                                  translation_placeholders=err.info)
        else:
            connection.send_result(msg["id"], result)
    return websocket_api.async_response(run)


# ---- the subscription -------------------------------------------------------------------------------------------------------
@websocket_api.websocket_command({vol.Required("type"): "adc/car", vol.Required("device_id"): str,
                                  vol.Optional("ask", default=False): bool})
@callback
def ws_car(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    """`ask` = the page was opened (not the preview in the card picker): ask the car once if its last report is old."""
    try:
        entry = _entry(hass, connection, msg["device_id"], POLICY_READ)
    except PageError as err:
        connection.send_error(msg["id"], err.code, str(err))
        return
    last: dict[str, Any] = {}

    @callback
    def send(*_: Any) -> None:
        if (now := car_data(hass, entry)) != last.get("sent"):
            last["sent"] = now
            connection.send_message(websocket_api.event_message(msg["id"], now))

    offs = [async_dispatcher_connect(hass, s.format(entry.entry_id), send) for s in (SIGNAL_STATE, SIGNAL_CONNECTION, SIGNAL_PAGE)]
    offs.append(entry.async_on_state_change(send))      # paired again, switched off and on: the page stays open

    @callback
    def stop() -> None:
        for off in offs:
            off()

    connection.subscriptions[msg["id"]] = stop
    connection.send_result(msg["id"])
    send()
    if msg["ask"] and entry.state is ConfigEntryState.LOADED:
        entry.async_create_background_task(hass, entry.runtime_data.async_ask_once(), "adc ask once")


# ---- commands to the car ----------------------------------------------------------------------------------------------------
@websocket_api.websocket_command({
    vol.Required("type"): "adc/do", vol.Required("device_id"): str, vol.Required("action"): vol.In(_DO),
    vol.Optional("climate"): _TEMP, vol.Optional("minutes"): _MINUTES, **_SEATS})
@_answers
async def ws_do(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> dict[str, str]:
    """One button. A start takes its settings along; they become the car's settings in Home Assistant, so the climate entity and the
    next visit show what was used last. A command right after another one waits its turn for a few seconds; a stop never waits."""
    entry = _entry(hass, connection, msg["device_id"], POLICY_CONTROL)
    client, cmd = _client(entry), _DO[msg["action"]]
    if cmd in (*channel.STOP_CMDS, *channel.READ_CMDS):
        return {"id": await _send(client, cmd, {})}
    if cmd == "precon.start":
        _ready(client)                              # hopeless: said at once
    async with client.turn_lock:
        await client.async_turn()
        if cmd != "precon.start":
            return {"id": await _send(client, cmd, {})}
        _ready(client)                              # … and again, a few seconds may have passed
        s = controls.settings(client)
        s.target, s.minutes = msg.get("climate", s.target), msg.get("minutes", s.minutes)
        s.seats = msg["seats"] if msg["level"] else "off"
        s.seat_level = msg["level"] or s.seat_level
        _changed(hass, entry)                       # the entities show the new settings
        return {"id": await _send(client, cmd, s.start_request())}


def _ready(client: AdcClient) -> None:
    """Never start what the car cannot take."""
    if (status := controls.gate(client)) != "bereit":
        raise PageError("not_possible", status, status=status)


async def _send(client: AdcClient, cmd: str, req: dict[str, Any]) -> str:
    try:
        return await client.async_send(cmd, req)
    except ValueError as err:                       # our own check
        raise PageError("refused", str(err)) from err
    except ConnectionError as err:
        raise PageError("no_server", str(err)) from err


async def _ask(client: AdcClient, cmd: str, req: dict[str, Any] | None = None) -> dict[str, Any]:
    """One question to the T-Box, or the reason why there is no answer."""
    try:
        answer = await client.async_ask(cmd, req)
    except ValueError as err:
        raise PageError("refused", str(err)) from err
    except ConnectionError as err:
        raise PageError("no_server", str(err)) from err
    if answer.get("result") == "done":
        return answer
    if answer.get("result") == "sent":
        raise PageError("no_answer")
    why = str(answer.get("reason"))
    raise PageError("pair_again" if why == "role" else "refused", why)


# ---- the schedules in the T-Box -----------------------------------------------------------------------------------------------
async def _lines(client: AdcClient) -> list[str]:
    await _ask(client, "schedule.list")
    if (lines := schedule.lines_of(client.schedules)) is None:
        raise PageError("refused", "no list in the answer")
    return lines


@websocket_api.websocket_command({
    vol.Required("type"): "adc/schedule/save", vol.Required("device_id"): str, vol.Required("shown"): [str],
    vol.Required("on"): bool, vol.Required("days"): vol.All([vol.Any(None, _TIME)], vol.Length(min=7, max=7)),
    vol.Required("climate"): _TEMP, vol.Required("minutes"): _MINUTES, **_SEATS})
@_answers
async def ws_schedule_save(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    """Make the car's schedules the week of the page. First read what the car has: if that is not what the page showed (`shown`),
    nothing is written. Afterwards read it again: saved is only what the car says it has."""
    entry = _entry(hass, connection, msg["device_id"], POLICY_CONTROL)
    client = _client(entry)
    heated = msg["seats"] != "off" and msg["level"] > 0
    want = schedule.Week(msg["on"], msg["climate"], msg["minutes"], msg["seats"] if heated else "off",
                         msg["level"] if heated else 0, tuple(msg["days"]))
    async with client.schedule_lock:
        try:
            was = await _lines(client)
            todo = schedule.changes(was, msg["shown"], want)
        except schedule.ScheduleError as err:
            raise PageError(str(err), **err.info) from err
        written = 0
        try:
            for cmd, req in todo:
                await _ask(client, cmd, req)
                written += 1
        except PageError as err:
            if written:                             # some are in the car, some are not: show what it has now
                await _read_again(client)
                raise PageError("halfway", str(err)) from err
            raise
        if todo and not schedule.holds(await _lines(client), was, todo, want):
            raise PageError("not_saved")


async def _read_again(client: AdcClient) -> None:
    try:
        await _ask(client, "schedule.list")
    except PageError as err:
        _LOGGER.info("the schedules were not read again: %s", err)


@websocket_api.websocket_command({vol.Required("type"): "adc/schedule/delete", vol.Required("device_id"): str,
                                  vol.Required("line"): str})
@_answers
async def ws_schedule_delete(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    """Delete one schedule that is not part of the week — only while the car still has exactly the line the page showed."""
    entry = _entry(hass, connection, msg["device_id"], POLICY_CONTROL)
    client = _client(entry)
    place = schedule.parse(msg["line"]).id
    async with client.schedule_lock:
        if place is None or msg["line"] not in await _lines(client):
            raise PageError("changed")
        await _ask(client, "schedule.delete", {"id": place})
        await _lines(client)


# ---- kept in Home Assistant -----------------------------------------------------------------------------------------------------
@websocket_api.websocket_command({
    vol.Required("type"): "adc/battery/save", vol.Required("device_id"): str, vol.Required("notify"): str,
    **{vol.Required(k): vol.Coerce(float) for k in battery.LIMITS}})
@websocket_api.require_admin
@_answers
async def ws_battery_save(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    """Who gets the 12 V warning, and when. The last value is looked at right away."""
    entry = _entry(hass, connection, msg["device_id"], POLICY_CONTROL)
    client = _client(entry)
    limits = {k: msg[k] for k in battery.LIMITS}
    if not battery.valid(**limits):
        raise PageError("limits")
    phone = msg["notify"]
    if phone != battery.OFF and not (phone.startswith(battery.PHONES) and hass.services.has_service("notify", phone)):
        raise PageError("no_phone")
    hass.config_entries.async_update_entry(entry, options={**entry.options, battery.OPTION: {"notify": phone, **limits}})
    _changed(hass, entry)
    if client.battery_watch is not None:
        await client.battery_watch.async_check()


@websocket_api.websocket_command({vol.Required("type"): "adc/paint", vol.Required("device_id"): str,
                                  vol.Required("paint"): vol.In(PAINTS)})
@_answers
async def ws_paint(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    """Which picture the page shows for this car, on every device."""
    entry = _entry(hass, connection, msg["device_id"], POLICY_CONTROL)
    hass.config_entries.async_update_entry(entry, options={**entry.options, "paint": msg["paint"]})
    _changed(hass, entry)


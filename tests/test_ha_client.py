"""The integration's client inside Home Assistant 2026.7.2's test harness, paho replaced by a fake that hands every
request on …/e2e/req to tests/fake_unit.py and its signed answers back through the client's real callbacks: services →
signed commands → result sensors, key.get at start, a role refusal, a re-key, a refusal without a counter (ends what
waits, starts the re-pairing), and the HMAC mode's evt matching."""
from __future__ import annotations

import asyncio
from datetime import timedelta
import json
import time
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest
from paho.mqtt.packettypes import PacketTypes
from paho.mqtt.reasoncodes import ReasonCode
from pytest_homeassistant_custom_component.common import (MockConfigEntry, async_fire_time_changed,
                                                             mock_restore_cache_with_extra_data)

from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import Event, HomeAssistant, State, callback
from homeassistant.helpers import issue_registry as ir
from homeassistant.util import dt as dt_util

from custom_components.adc import channel, e2e
from custom_components.adc.const import DOMAIN, POS_WAIT_S
from fake_unit import FakeUnit, compact

OWNER, BASE = "own1", "oa/v1/own1/car1"


class FakePaho:
    """The paho client as the integration uses it; `unit` answers what arrives on its …/e2e/req."""

    unit: FakeUnit | None = None
    last: FakePaho | None = None

    def __init__(self, callback_api_version, client_id, clean_session, protocol) -> None:
        self.client_id, self.clean = client_id, clean_session
        self.subs: list[str] = []
        self.sent: list[tuple[str, bytes]] = []
        FakePaho.last = self

    def username_pw_set(self, username, password) -> None:
        self.login = (username, password)

    def tls_set_context(self, context) -> None:
        pass

    def reconnect_delay_set(self, **kwargs) -> None:
        pass

    def connect_async(self, host, port, keepalive) -> None:
        self.host = (host, port)

    def loop_start(self) -> None:
        self.on_connect(self, None, None, ReasonCode(PacketTypes.CONNACK, "Success"), None)

    def subscribe(self, topic, qos) -> tuple[int, int]:
        self.subs.append(topic)
        if (on_subscribe := getattr(self, "on_subscribe", None)) is not None:     # BrokerSession awaits its SUBACK
            on_subscribe(self, None, 1, [ReasonCode(PacketTypes.SUBACK, "Granted QoS 1")], None)
        return 0, 1

    def publish(self, topic, payload, qos) -> SimpleNamespace:
        self.sent.append((topic, payload))
        if self.unit is not None and topic == f"{self.unit.base}/e2e/req":
            for t, p in self.unit.handle(payload):
                self.deliver(t, p)
        return SimpleNamespace(rc=0)

    def deliver(self, topic: str, payload: str) -> None:
        if topic in self.subs:
            self.on_message(self, None, SimpleNamespace(topic=topic, payload=payload.encode()))

    def disconnect(self) -> None:
        if (on_disconnect := getattr(self, "on_disconnect", None)) is not None:   # BrokerSession sets none
            on_disconnect(self, None, None, ReasonCode(PacketTypes.DISCONNECT, "Normal disconnection"), None)

    def loop_stop(self) -> None:
        pass


@pytest.fixture
def paho():
    with patch("custom_components.adc.client.mqtt.Client", FakePaho), \
         patch("custom_components.adc.client.MIN_INTERVAL_S", 0):
        yield FakePaho
    FakePaho.unit = FakePaho.last = None


def enrolled(unit: FakeUnit) -> e2e.Device:
    """A device enrolled on `unit` the way the config flow does it."""
    unit.secret = bytes(10)
    dv = e2e.Device.new(unit.pub, unit.base, "Home Assistant")
    dv.answer(json.loads(unit.handle(dv.enrol_car(bytes(10)))[0][1]))
    return dv


def states_of(hass: HomeAssistant, entity_id: str) -> list:
    seen: list = []

    @callback                    # a plain function would run in the executor: the order of the states would be random
    def record(event: Event) -> None:
        if event.data["entity_id"] == entity_id and event.data["new_state"] is not None:
            seen.append(event.data["new_state"].state)
    hass.bus.async_listen("state_changed", record)
    return seen


async def test_end_to_end_client(hass: HomeAssistant, paho, hass_storage) -> None:
    unit = FakeUnit(BASE, None)
    dv = enrolled(unit)
    paho.unit = unit
    entry = MockConfigEntry(domain=DOMAIN, title="Test U5", unique_id=f"{OWNER}/car1", data={
        "mode": "e2e", "host": "broker.example", "port": 8884, "username": "u", "password": "p", "owner": OWNER,
        "vehicle": "car1", "unit": unit.id, "device": dv.state()})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    fake = paho.last
    assert fake.client_id == f"ha-adc-{dv.dev}" and fake.clean is False and fake.subs == [f"{BASE}/state", f"{BASE}/availability", f"{BASE}/e2e/rsp/{dv.dev}", f"{BASE}/pos"]
    assert hass.states.get("binary_sensor.test_u5_broker").state == "on"
    assert unit.log[-1].startswith("key.get {} by ")       # at start: a missed re-key would come back
    dev_info = entry.runtime_data.device

    precon = states_of(hass, "sensor.test_u5_precon_result")
    stored = []                                              # the stored counter at the moment the request leaves
    send = fake.publish
    fake.publish = lambda topic, payload, qos: (
        stored.append(hass_storage[f"{DOMAIN}.{entry.entry_id}.e2e"]["data"]["ctr"]), send(topic, payload, qos))[1]
    resp = await hass.services.async_call(DOMAIN, "precon_start", {"temperature": 21, "minutes": 10},
                                          blocking=True, return_response=True)
    await hass.async_block_till_done()
    fake.publish = send
    assert stored == [dev_info.ctr]                          # persisted BEFORE it left
    assert resp["cmd"] == "precon.start" and resp["id"] == f"e2e-{dv.dev}-{dev_info.ctr}"
    assert precon == ["sent", "accepted", "done"]
    s = hass.states.get("sensor.test_u5_precon_result")
    assert (s.attributes["cmd"], s.attributes["reason"]) == ("precon.start", "time_up")
    assert unit.log[-1] == f'precon.start {compact({"minutes": 10, "climate": 21})} by {dv.dev} ctr {dev_info.ctr}'

    # flash is not in the integration's default allow list: the unit answers role (a result WITH the counter)
    await hass.services.async_call(DOMAIN, "body_command", {"command": "flash"}, blocking=True)
    await hass.async_block_till_done()
    s = hass.states.get("sensor.test_u5_body_result")
    assert (s.state, s.attributes["reason"], s.attributes["cmd"]) == ("refused", "role", "flash")

    # "refresh status": the T-Box ANSWERS with its state and publishes nothing for it (a read) — the answer is the new state
    now = int(time.time() * 1000)
    fake.deliver(*unit.engine_result(dv.dev, dev_info.ctr, "status", "done", None, {"state": {"utc_ms": now, "range_km": 244, "power": 3}}))
    await hass.async_block_till_done()
    assert float(hass.states.get("sensor.test_u5_range").state) == 244
    assert hass.states.get("sensor.test_u5_last_update").state not in ("unknown", "unavailable")
    # a refused one (or one without a state) leaves the values alone
    fake.deliver(*unit.engine_result(dv.dev, dev_info.ctr, "status", "refused", "role", {"state": {"range_km": 1}}))
    fake.deliver(*unit.engine_result(dv.dev, dev_info.ctr, "status", "done"))
    await hass.async_block_till_done()
    assert float(hass.states.get("sensor.test_u5_range").state) == 244

    # a revocation elsewhere: the new epoch is unwrapped and kept
    for topic, payload in unit.rekey():
        fake.deliver(topic, payload)
    await hass.async_block_till_done()
    assert dev_info.epoch == 2 and bytes.fromhex(dev_info.data_key) == unit.data_key

    # a forged answer — OUR unit's id, signed with another key — is ignored
    impostor = FakeUnit(BASE, None)
    impostor.id, impostor.devices = unit.id, unit.devices
    fake.deliver(*impostor.engine_result(dv.dev, dev_info.ctr, "flash", "done", "confirmed"))
    await hass.async_block_till_done()
    assert hass.states.get("sensor.test_u5_body_result").state == "refused"

    # the unit no longer knows this device: refused WITHOUT a counter → the waiting command ends, re-pairing starts
    unit.devices.clear()
    await hass.services.async_call(DOMAIN, "precon_stop", {}, blocking=True)
    await hass.async_block_till_done()
    s = hass.states.get("sensor.test_u5_precon_result")
    assert (s.state, s.attributes["reason"], s.attributes["cmd"]) == ("refused", "not_enrolled", "precon.stop")
    flows = hass.config_entries.flow.async_progress_by_handler(DOMAIN)
    assert [f["context"]["source"] for f in flows] == ["reauth"]

    # the counter and the key survive a restart of the entry (persisted before sending)
    ctr = dev_info.ctr
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    again = entry.runtime_data.device
    assert again.ctr >= ctr and again.epoch == 2 and again.data_key == dev_info.data_key
    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_hmac_client(hass: HomeAssistant, paho) -> None:
    key = "ab" * 32
    entry = MockConfigEntry(domain=DOMAIN, title="Aiways U5", unique_id=f"{OWNER}/car1", data={
        "mode": "hmac", "name": "Aiways U5", "host": "broker.example", "port": 8884, "username": "u",
        "password": "p", "owner": OWNER, "vehicle": "car1", "hmac_key": key})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    fake = paho.last
    assert fake.subs == [f"{BASE}/state", f"{BASE}/availability", f"{BASE}/evt"] and fake.client_id == f"ha-adc-{entry.entry_id[:16]}"
    resp = await hass.services.async_call(DOMAIN, "body_command", {"command": "flash"}, blocking=True,
                                          return_response=True)
    topic, payload = fake.sent[-1]
    sent = json.loads(payload.decode().split("\n", 1)[1])
    assert topic == f"{BASE}/cmd" and sent["id"] == resp["id"]
    assert payload == channel.envelope(bytes.fromhex(key), "flash", {}, sent["ctr"], sent["ts"], resp["id"])[1]
    # another sender's answer is ignored; ours lands in the sensor
    fake.deliver(f"{BASE}/evt", compact({"id": "hzzzz", "result": "done", "reason": "confirmed"}))
    fake.deliver(f"{BASE}/evt", compact({"id": resp["id"], "result": "done", "reason": "confirmed"}))
    await hass.async_block_till_done()
    s = hass.states.get("sensor.aiways_u5_body_result")
    assert (s.state, s.attributes["reason"], s.attributes["id"]) == ("done", "confirmed", resp["id"])
    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_own_login_upgrade(hass: HomeAssistant, paho) -> None:
    """An entry paired on the setup string's account with its own login still pending. At start the client
    asks (acct.set); on the server's notice it PROVES <owner>.<device> and the entry switches to it (reload) — the string's
    account is gone from the entry, and acct.set never reached the result sensors."""
    made: dict = {}
    unit = FakeUnit(BASE, None, own_logins=True, mediator=lambda user, acct: (made.__setitem__(user, acct), (True, None))[1])
    dv = enrolled(unit)
    paho.unit = unit
    pw = e2e.new_password()
    acct = e2e.acct_of(pw)
    entry = MockConfigEntry(domain=DOMAIN, title="Test U5", unique_id=f"{OWNER}/car1", data={
        "mode": "e2e", "host": "broker.example", "port": 8884, "username": "dev-login", "password": "pw",
        "client_id": "c" * 32, "owner": OWNER, "vehicle": "car1", "unit": unit.id, "device": dv.state(),
        "own_login": {"password": pw, "acct": acct}})
    entry.add_to_hass(hass)
    own = f"{OWNER}.{dv.dev}"
    with patch("custom_components.adc.client.AdcClient._login_works", AsyncMock(return_value=True)) as works:
        # NOT asserted: async_setup's result races with the switch's reload, which may already be unloading the entry
        # when HA checks the state (first entry of a domain: async_setup_component awaits more after the setup)
        await hass.config_entries.async_setup(entry.entry_id)
        for _ in range(100):                     # acct.set, the switch and the reload are background tasks
            await hass.async_block_till_done(wait_background_tasks=True)
            if entry.state is ConfigEntryState.LOADED and entry.data["username"] == own and paho.last.login[0] == own:
                break
            await asyncio.sleep(0.02)
    assert entry.state is ConfigEntryState.LOADED
    assert works.await_args.args == (f"{OWNER}.{dv.dev}", pw)
    assert made == {f"{OWNER}.{dv.dev}": acct}                     # the server got the KEPT hash
    assert (entry.data["username"], entry.data["password"]) == (f"{OWNER}.{dv.dev}", pw)
    assert "own_login" not in entry.data
    fake = paho.last                                               # the client after the reload
    assert (fake.login, fake.client_id) == ((f"{OWNER}.{dv.dev}", pw), "c" * 32)
    assert fake.subs == [f"{BASE}/state", f"{BASE}/availability", f"{BASE}/e2e/rsp/{dv.dev}", f"{BASE}/pos"]               # nothing pending any more
    assert hass.states.get("binary_sensor.test_u5_broker").attributes["login"] == "own"
    assert hass.states.get("sensor.test_u5_precon_result").state == "unknown"
    assert [line.split(" ", 1)[0] for line in unit.log].count("acct.set") == 1
    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_own_login_not_proved_keeps_the_working_login(hass: HomeAssistant, paho) -> None:
    unit = FakeUnit(BASE, None, own_logins=True)
    dv = enrolled(unit)
    paho.unit = unit
    pw = e2e.new_password()
    entry = MockConfigEntry(domain=DOMAIN, title="Test U5", unique_id=f"{OWNER}/car1", data={
        "mode": "e2e", "host": "broker.example", "port": 8884, "username": "dev-login", "password": "pw",
        "client_id": "c" * 32, "owner": OWNER, "vehicle": "car1", "unit": unit.id, "device": dv.state(),
        "own_login": {"password": pw, "acct": e2e.acct_of(pw)}})
    entry.add_to_hass(hass)
    with patch("custom_components.adc.client.AdcClient._login_works", AsyncMock(return_value=False)) as works:
        assert await hass.config_entries.async_setup(entry.entry_id)
        for _ in range(100):                     # the chain crosses callbacks + executor writes: wait for the outcome
            await hass.async_block_till_done(wait_background_tasks=True)
            if works.await_count:
                break
            await asyncio.sleep(0.02)
        await hass.async_block_till_done(wait_background_tasks=True)
        assert works.await_count == 1
        # the unit gives a device's request up after 10 min: while pending, HA asks again every 6 h, not only at start
        async_fire_time_changed(hass, dt_util.utcnow() + timedelta(hours=6, seconds=1))
        for _ in range(100):
            await hass.async_block_till_done(wait_background_tasks=True)
            if works.await_count == 2:
                break
            await asyncio.sleep(0.02)
        await hass.async_block_till_done(wait_background_tasks=True)
    assert works.await_count == 2 and [line.split(" ", 1)[0] for line in unit.log].count("acct.set") == 2
    # the start's and the 6-h acct.set both carry the STORED hash (same password, same salt)
    assert unit.devices[dv.dev]["acct"] == entry.data["own_login"]["acct"]
    assert all(c.args == (f"{OWNER}.{dv.dev}", pw) for c in works.await_args_list)
    assert entry.data["username"] == "dev-login" and "own_login" in entry.data
    assert hass.states.get("binary_sensor.test_u5_broker").attributes["login"] == "setup string"
    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_hmac_precon_stop_of_older_software(hass: HomeAssistant, paho) -> None:
    """Older T-Box software: precon.stop answers ONLY `accepted`; the
    session's end comes as done/stopped under the START's id. HA must not wait for a stop-done: the precon sensor ends at
    the start's done · stopped (the dashboard: "beendet"), and the stop never turns into "no answer"."""
    entry = MockConfigEntry(domain=DOMAIN, title="Aiways U5", unique_id=f"{OWNER}/car1", data={
        "mode": "hmac", "name": "Aiways U5", "host": "broker.example", "port": 8884, "username": "u",
        "password": "p", "owner": OWNER, "vehicle": "car1", "hmac_key": "ab" * 32})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    fake, evt = paho.last, f"{BASE}/evt"
    seen = states_of(hass, "sensor.aiways_u5_precon_result")
    start = await hass.services.async_call(DOMAIN, "precon_start", {"temperature": 21, "minutes": 10},
                                           blocking=True, return_response=True)
    fake.deliver(evt, compact({"id": start["id"], "result": "accepted"}))
    await hass.async_block_till_done()          # answers come through call_soon_threadsafe, as from paho's thread
    stop = await hass.services.async_call(DOMAIN, "precon_stop", {}, blocking=True, return_response=True)
    fake.deliver(evt, compact({"id": stop["id"], "result": "accepted"}))
    await hass.async_block_till_done()
    fake.deliver(evt, compact({"id": start["id"], "result": "done", "reason": "stopped", "stop_attempts": 1, "ran_s": 42}))
    await hass.async_block_till_done()
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=31))      # past the 30-s no-answer wait
    await hass.async_block_till_done()
    s = hass.states.get("sensor.aiways_u5_precon_result")
    assert (s.state, s.attributes["reason"], s.attributes["cmd"], s.attributes["id"]) == (
        "done", "stopped", "precon.start", start["id"])
    assert seen == ["sent", "accepted", "sent", "accepted", "done"]               # no "sent · no answer" afterwards
    assert await hass.config_entries.async_unload(entry.entry_id)


def sealed_pos(unit: FakeUnit, plain: dict, epoch: int | None = None, key: bytes | None = None) -> str:
    """A position as the T-Box seals it: AES-GCM under the data key, aad = "oa-e2e/1 pos" ‖ unit id ‖ BE32(epoch)."""
    import base64
    import os
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    e = unit.epoch if epoch is None else epoch
    n = os.urandom(12)
    aad = b"oa-e2e/1 pos" + unit.id.encode() + e.to_bytes(4, "big")
    c = AESGCM(key or unit.data_key).encrypt(n, compact(plain).encode(), aad)
    b = lambda r: base64.urlsafe_b64encode(r).rstrip(b"=").decode()
    return compact({"v": 1, "unit": unit.id, "e": e, "k": "x", "n": b(n), "c": b(c)})


async def test_position_tracker(hass: HomeAssistant, paho) -> None:
    unit = FakeUnit(BASE, None)
    dv = enrolled(unit)
    paho.unit = unit
    entry = MockConfigEntry(domain=DOMAIN, title="Test U5", unique_id=f"{OWNER}/car1", data={
        "mode": "e2e", "host": "broker.example", "port": 8884, "username": "u", "password": "p", "owner": OWNER,
        "vehicle": "car1", "unit": unit.id, "device": dv.state()})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    fake, tid = paho.last, "device_tracker.test_u5"
    assert hass.states.get(tid).state == "unknown"

    fix = {"utc_ms": 1, "fix": 3, "lat": 53.5, "lon": 13.25, "alt_m": 20, "sats": 9, "hdop": 1.2, "speed_kmh": 0}
    fake.deliver(f"{BASE}/pos", sealed_pos(unit, fix))
    await hass.async_block_till_done()
    s = hass.states.get(tid)
    assert (s.attributes["latitude"], s.attributes["longitude"], s.attributes["gps_accuracy"]) == (53.5, 13.25, 6.0)
    assert s.attributes["source_type"] == "gps" and s.attributes["sats"] == 9

    # no fix: the last position stays, the fix attributes follow
    fake.deliver(f"{BASE}/pos", sealed_pos(unit, {"utc_ms": 2, "fix": 0, "lat": None, "lon": None, "alt_m": None,
                                                  "sats": 0, "hdop": None, "speed_kmh": None}))
    await hass.async_block_till_done()
    s = hass.states.get(tid)
    assert (s.attributes["latitude"], s.attributes["fix"]) == (53.5, 0)

    # another epoch and a forged envelope are ignored
    fake.deliver(f"{BASE}/pos", sealed_pos(unit, {**fix, "lat": 1.0}, epoch=unit.epoch + 1))
    fake.deliver(f"{BASE}/pos", sealed_pos(unit, {**fix, "lat": 2.0}, key=bytes(32)))
    await hass.async_block_till_done()
    assert hass.states.get(tid).attributes["latitude"] == 53.5

    # GPS switched off: the empty retained message clears it
    fake.deliver(f"{BASE}/pos", "")
    await hass.async_block_till_done()
    s = hass.states.get(tid)
    assert s.attributes.get("latitude") is None and s.attributes["gps"] == "off"
    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_position_sharing_hint(hass: HomeAssistant, paho) -> None:
    """The repair "position sharing is off — switch it on …" while no …/pos comes."""
    unit = FakeUnit(BASE, None)
    dv = enrolled(unit)
    paho.unit = unit
    entry = MockConfigEntry(domain=DOMAIN, title="My U5", unique_id=f"{OWNER}/car1", data={
        "mode": "e2e", "host": "broker.example", "port": 8884, "username": "u", "password": "p", "owner": OWNER,
        "vehicle": "car1", "unit": unit.id, "device": dv.state()})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    fake, reg, key = paho.last, ir.async_get(hass), (DOMAIN, f"position_off_{entry.entry_id}")
    assert reg.async_get_issue(*key) is None                     # not before the retained message had its chance
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=POS_WAIT_S + 1))
    await hass.async_block_till_done()
    issue = reg.async_get_issue(*key)
    assert issue is not None and issue.translation_key == "position_off" and issue.is_fixable is False
    assert issue.translation_placeholders == {"name": "My U5"}

    # sharing "parked": the switch-off fix arrives → the hint goes, the tracker shows it as the parked position
    parked = {"utc_ms": 1, "fix": 3, "lat": 52.4, "lon": 13.1, "alt_m": 30, "sats": 8, "hdop": 0.9, "speed_kmh": 0,
              "parked": True}
    fake.deliver(f"{BASE}/pos", sealed_pos(unit, parked))
    await hass.async_block_till_done()
    assert reg.async_get_issue(*key) is None
    s = hass.states.get("device_tracker.my_u5")
    assert (s.attributes["latitude"], s.attributes["parked"]) == (52.4, True)

    # a reconnect re-sends the retained position within the wait: no hint
    fake.on_disconnect(fake, None, None, None, None)
    fake.on_connect(fake, None, None, ReasonCode(PacketTypes.CONNACK, "Success"), None)
    fake.deliver(f"{BASE}/pos", sealed_pos(unit, parked))
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=2 * POS_WAIT_S + 2))
    await hass.async_block_till_done()
    assert reg.async_get_issue(*key) is None

    # switched off (the unit clears the retained message) → the hint is back at once
    fake.deliver(f"{BASE}/pos", "")
    await hass.async_block_till_done()
    assert reg.async_get_issue(*key) is not None

    # the car removed from Home Assistant → its hint too
    assert await hass.config_entries.async_remove(entry.entry_id)
    await hass.async_block_till_done()
    assert reg.async_get_issue(*key) is None


async def test_no_position_hint_in_hmac_mode(hass: HomeAssistant, paho) -> None:
    """HMAC mode holds no data key (no tracker): it never says anything about position sharing."""
    entry = MockConfigEntry(domain=DOMAIN, title="Aiways U5", unique_id=f"{OWNER}/car1", data={
        "mode": "hmac", "name": "Aiways U5", "host": "h", "port": 8884, "username": "u", "password": "p",
        "owner": OWNER, "vehicle": "car1", "hmac_key": "00" * 32})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=POS_WAIT_S + 1))
    await hass.async_block_till_done()
    assert ir.async_get(hass).async_get_issue(DOMAIN, f"position_off_{entry.entry_id}") is None
    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_parked_and_driving(hass: HomeAssistant, paho) -> None:
    """Position modes: the parked place, the drive-start marker (parked:false without coordinates → "driving",
    no place), a track fix while driving, parked in a garage without a fix (no place)."""
    unit = FakeUnit(BASE, None)
    dv = enrolled(unit)
    paho.unit = unit
    entry = MockConfigEntry(domain=DOMAIN, title="My U5", unique_id=f"{OWNER}/car1", data={
        "mode": "e2e", "host": "broker.example", "port": 8884, "username": "u", "password": "p", "owner": OWNER,
        "vehicle": "car1", "unit": unit.id, "device": dv.state()})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    fake, tid = paho.last, "device_tracker.my_u5"
    nofix = {"utc_ms": 2, "fix": 0, "lat": None, "lon": None, "alt_m": None, "sats": 0, "hdop": None, "speed_kmh": None}

    fake.deliver(f"{BASE}/pos", sealed_pos(unit, {"parked": True, "utc_ms": 1, "fix": 3, "lat": 52.4, "lon": 13.1,
                                                  "alt_m": 30, "sats": 8, "hdop": 1.0, "speed_kmh": 0}))
    await hass.async_block_till_done()
    s = hass.states.get(tid)
    assert (s.state, s.attributes["latitude"], s.attributes["parked"]) == ("not_home", 52.4, True)

    fake.deliver(f"{BASE}/pos", sealed_pos(unit, {"parked": False, **nofix}))            # the drive starts
    await hass.async_block_till_done()
    s = hass.states.get(tid)
    assert s.state == "driving" and "latitude" not in s.attributes and s.attributes["parked"] is False

    fake.deliver(f"{BASE}/pos", sealed_pos(unit, {"parked": False, "utc_ms": 3, "fix": 3, "lat": 52.5, "lon": 13.2,
                                                  "alt_m": 40, "sats": 9, "hdop": 0.8, "speed_kmh": 50}))   # "track"
    await hass.async_block_till_done()
    s = hass.states.get(tid)
    assert (s.state, s.attributes["latitude"], s.attributes["parked"]) == ("not_home", 52.5, False)

    fake.deliver(f"{BASE}/pos", sealed_pos(unit, {"parked": True, **nofix}))             # parked in a garage
    await hass.async_block_till_done()
    s = hass.states.get(tid)
    assert s.state == "unknown" and "latitude" not in s.attributes and s.attributes["parked"] is True

    fake.deliver(f"{BASE}/pos", sealed_pos(unit, {"parked": False, **nofix}))
    await hass.async_block_till_done()
    assert await hass.config_entries.async_reload(entry.entry_id)                       # "driving" survives a restart
    await hass.async_block_till_done()
    assert hass.states.get(tid).state == "driving"
    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_restored_int_fields(hass: HomeAssistant, paho) -> None:
    """A value stored by an older version comes back as 0.0 — the integer fields show it as 0 at once, not
    only after the car's next real value (it may sleep for days)."""
    unit = FakeUnit(BASE, None)
    dv = enrolled(unit)
    paho.unit = unit
    mock_restore_cache_with_extra_data(hass, [
        (State("sensor.my_u5_vcu_elec_mode", "0.0"), {"native_value": 0.0, "native_unit_of_measurement": None}),
        (State("sensor.my_u5_12v_voltage", "12.47"), {"native_value": 12.47, "native_unit_of_measurement": "V"})])
    entry = MockConfigEntry(domain=DOMAIN, title="My U5", unique_id=f"{OWNER}/car1", data={
        "mode": "e2e", "host": "broker.example", "port": 8884, "username": "u", "password": "p", "owner": OWNER,
        "vehicle": "car1", "unit": unit.id, "device": dv.state()})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert hass.states.get("sensor.my_u5_vcu_elec_mode").state == "0"
    assert hass.states.get("sensor.my_u5_12v_voltage").state == "12.47"          # other fields untouched
    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_connected_services_reset(hass: HomeAssistant, paho) -> None:
    """A reset asked for at the car → the binary sensor on with until/requested + a repair
    with both times in Home Assistant's time zone, written like the ADC app (de / en); a state without the key (older
    T-Box software) changes nothing; restored over a reload; null (an owner device cancelled) → off and the repair goes;
    removing the car removes it too."""
    await hass.config.async_set_time_zone("Europe/Berlin")
    hass.config.language = "de"
    unit = FakeUnit(BASE, None)
    dv = enrolled(unit)
    paho.unit = unit
    entry = MockConfigEntry(domain=DOMAIN, title="My U5", unique_id=f"{OWNER}/car1", data={
        "mode": "e2e", "host": "broker.example", "port": 8884, "username": "u", "password": "p", "owner": OWNER,
        "vehicle": "car1", "unit": unit.id, "device": dv.state()})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    reg = ir.async_get(hass)
    key, eid = (DOMAIN, f"reset_pending_{entry.entry_id}"), "binary_sensor.my_u5_reset_pending"

    async def state(st: dict) -> None:
        paho.last.deliver(f"{BASE}/state", json.dumps(st))           # paho.last: a reload makes a new client
        await hass.async_block_till_done()

    s = hass.states.get(eid)
    assert s.state == "unknown" and s.attributes["icon"] == "mdi:lock-reset" and reg.async_get_issue(*key) is None
    await state({"utc_ms": 1})                                      # older T-Box software: no key → stays unknown
    assert hass.states.get(eid).state == "unknown" and reg.async_get_issue(*key) is None
    await state({"utc_ms": 2, "reset": None})                       # nothing waits
    assert hass.states.get(eid).state == "off" and reg.async_get_issue(*key) is None

    at = 1796832000000                                              # 2026-12-09 16:00 UTC = 17:00 in Berlin
    waiting = {"pending": True, "until_ms": at + 72 * 3600 * 1000, "at_ms": at}
    await state({"utc_ms": 3, "reset": waiting})
    s = hass.states.get(eid)
    assert s.state == "on"
    assert (s.attributes["until"], s.attributes["requested"]) == ("2026-12-12T16:00:00+00:00", "2026-12-09T16:00:00+00:00")
    issue = reg.async_get_issue(*key)
    assert issue is not None and issue.translation_key == "reset_pending" and issue.is_fixable is False
    assert issue.severity == ir.IssueSeverity.WARNING
    assert issue.translation_placeholders == {"name": "My U5", "until": "12.12.2026 17:00",
                                              "requested": "09.12.2026 17:00"}
    hass.config.language = "en"                                     # the app's English way of writing it
    await state({"utc_ms": 4, "reset": waiting})
    assert reg.async_get_issue(*key).translation_placeholders["until"] == "2026-12-12 17:00"

    await state({"utc_ms": 5})                                      # a state without the key changes nothing
    assert hass.states.get(eid).state == "on" and reg.async_get_issue(*key) is not None
    await state({"utc_ms": 6, "reset": {**waiting, "pending": False}})    # pending false = none
    assert hass.states.get(eid).state == "off" and reg.async_get_issue(*key) is None

    await state({"utc_ms": 7, "reset": waiting})
    assert await hass.config_entries.async_reload(entry.entry_id)  # restored before the retained state comes again
    await hass.async_block_till_done()
    s = hass.states.get(eid)
    assert s.state == "on" and s.attributes["until"] == "2026-12-12T16:00:00+00:00"

    await state({"utc_ms": 8, "reset": None})                       # an owner device cancelled it
    s = hass.states.get(eid)
    assert s.state == "off" and "until" not in s.attributes and reg.async_get_issue(*key) is None

    await state({"utc_ms": 9, "reset": waiting})                    # the car removed from Home Assistant → its repair too
    assert reg.async_get_issue(*key) is not None
    assert await hass.config_entries.async_remove(entry.entry_id)
    await hass.async_block_till_done()
    assert reg.async_get_issue(*key) is None


async def test_login_refused(hass: HomeAssistant, paho, caplog) -> None:
    """The server refuses OUR login — after a reset or a release it removes it with the car's (mosquitto 2.1.2: kicked at
    the reload, then "Not authorized" = 135 on every reconnect, the car's Will not
    published). The car's Online is unavailable while we are not connected (never a stale "on"); one log line per streak;
    the repair only after LOGIN_GONE_S of THIS login's refusals in a row; a working login → it goes; the car removed → too."""
    unit = FakeUnit(BASE, None)
    dv = enrolled(unit)
    paho.unit = unit
    entry = MockConfigEntry(domain=DOMAIN, title="My U5", unique_id=f"{OWNER}/car1", data={
        "mode": "e2e", "host": "broker.example", "port": 8884, "username": "u", "password": "p", "owner": OWNER,
        "vehicle": "car1", "unit": unit.id, "device": dv.state()})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    fake, reg = paho.last, ir.async_get(hass)
    key, online = (DOMAIN, f"login_refused_{entry.entry_id}"), "binary_sensor.my_u5_online"
    fake.deliver(f"{BASE}/availability", "online")
    await hass.async_block_till_done()
    assert hass.states.get(online).state == "on"

    def connack(name: str) -> None:
        fake.on_connect(fake, None, None, ReasonCode(PacketTypes.CONNACK, name), None)

    fake.on_disconnect(fake, None, None, None, None)                # kicked at the server's reload
    await hass.async_block_till_done()
    assert hass.states.get(online).state == "unavailable"           # not the stale "on"
    assert hass.states.get("binary_sensor.my_u5_broker").state == "off"
    for _ in range(3):                                               # paho's retries, within LOGIN_GONE_S
        connack("Not authorized")
        fake.on_disconnect(fake, None, None, None, None)
    await hass.async_block_till_done()
    assert reg.async_get_issue(*key) is None
    assert caplog.text.count("the broker refused the connection") == 1      # once per streak, not per retry
    with patch("custom_components.adc.client.LOGIN_GONE_S", 0):
        connack("Server unavailable")                                # not the login's fault: no repair
        await hass.async_block_till_done()
        assert reg.async_get_issue(*key) is None
        connack("Not authorized")
        await hass.async_block_till_done()
    issue = reg.async_get_issue(*key)
    assert issue is not None and issue.translation_key == "login_refused" and issue.is_fixable is False
    assert issue.severity == ir.IssueSeverity.ERROR and issue.translation_placeholders == {"name": "My U5"}

    connack("Success")                                               # the login works again (a server hiccup after all)
    await hass.async_block_till_done()
    assert reg.async_get_issue(*key) is None and hass.states.get(online).state == "on"

    with patch("custom_components.adc.client.LOGIN_GONE_S", 0):      # gone for good: removing the car clears it
        connack("Not authorized")
        await hass.async_block_till_done()
    assert reg.async_get_issue(*key) is not None
    assert await hass.config_entries.async_remove(entry.entry_id)
    await hass.async_block_till_done()
    assert reg.async_get_issue(*key) is None


async def test_car_leaves(hass: HomeAssistant, paho) -> None:
    """Right before a wipe that will happen the car LEAVES — availability "offline", then its retained
    state, pos and e2e/unit cleared (empty); 2 s later the server drops its logins (this HA's too). HA: a PERSISTENT
    "car_left" repair at once; the waiting reset (it ran) and "sharing off" (the position was cleared because it leaves —
    also after a reconnect while left, also when the position came first) go; no login-refused repair on top; a state
    again = back (the repair goes); removing the car removes it."""
    unit = FakeUnit(BASE, None)
    dv = enrolled(unit)
    paho.unit = unit
    entry = MockConfigEntry(domain=DOMAIN, title="My U5", unique_id=f"{OWNER}/car1", data={
        "mode": "e2e", "host": "broker.example", "port": 8884, "username": "u", "password": "p", "owner": OWNER,
        "vehicle": "car1", "unit": unit.id, "device": dv.state()})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    fake, reg, online = paho.last, ir.async_get(hass), "binary_sensor.my_u5_online"

    def issue(kind: str):
        return reg.async_get_issue(DOMAIN, f"{kind}_{entry.entry_id}")

    async def send(topic: str, payload: str) -> None:
        fake.deliver(f"{BASE}/{topic}", payload)
        await hass.async_block_till_done()

    at = 1796832000000
    parked = {"utc_ms": 1, "fix": 3, "lat": 52.4, "lon": 13.1, "alt_m": 30, "sats": 8, "hdop": 0.9, "speed_kmh": 0,
              "parked": True}
    await send("availability", "online")
    await send("pos", sealed_pos(unit, parked))
    await send("state", json.dumps({"utc_ms": 2, "reset": {"pending": True, "until_ms": at + 259200000, "at_ms": at}}))
    assert issue("reset_pending") is not None and issue("position_off") is None and issue("car_left") is None

    # the Leave in the unit's order (uplink.rs publishes(): offline, state, pos, e2e/unit — HA does not read e2e/unit)
    await send("availability", "offline")
    await send("state", "")
    await send("pos", "")
    left = issue("car_left")
    assert left is not None and left.translation_key == "car_left" and left.is_persistent is True
    assert left.severity == ir.IssueSeverity.WARNING and left.translation_placeholders == {"name": "My U5"}
    assert issue("reset_pending") is None and issue("position_off") is None
    assert hass.states.get(online).state == "off"

    # a reconnect while left (the gate unreachable: the logins stay) — no position after it is still no "sharing off"
    fake.on_disconnect(fake, None, None, None, None)
    fake.on_connect(fake, None, None, ReasonCode(PacketTypes.CONNACK, "Success"), None)
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=POS_WAIT_S + 1))
    await hass.async_block_till_done()
    assert issue("position_off") is None and issue("car_left") is not None

    # the gate dropped the logins: refused — no second repair on top of "car_left"
    fake.on_disconnect(fake, None, None, None, None)
    with patch("custom_components.adc.client.LOGIN_GONE_S", 0):
        fake.on_connect(fake, None, None, ReasonCode(PacketTypes.CONNACK, "Not authorized"), None)
        await hass.async_block_till_done()
    assert issue("login_refused") is None and issue("car_left") is not None

    # a state again (the topic in use again): back — the repair goes; then the other order: the position first
    fake.on_connect(fake, None, None, ReasonCode(PacketTypes.CONNACK, "Success"), None)
    await send("state", json.dumps({"utc_ms": 3}))
    assert issue("car_left") is None
    await send("pos", "")                                            # sharing switched off: the hint, as before
    assert issue("position_off") is not None
    await send("state", "")                                          # …then it leaves: that hint goes with it
    assert issue("position_off") is None and issue("car_left") is not None

    assert await hass.config_entries.async_remove(entry.entry_id)
    await hass.async_block_till_done()
    assert issue("car_left") is None

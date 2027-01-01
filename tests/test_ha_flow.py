"""The config flow inside Home Assistant 2026.7.2's test harness. The broker is a fake in front of tests/fake_unit.py
(logins, retained messages, ACL refusals, persistent sessions, a unit that is offline): the setup string's errors,
finding the unit, the T-Box id shown before anything is sent, enrolling, refusals, a late answer, pairing the same car
again, reauth."""
from __future__ import annotations

import asyncio
import hashlib
import json
import logging
from unittest.mock import patch

import aiohttp

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from homeassistant import config_entries
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType

from custom_components.adc import e2e, gate
from custom_components.adc.const import DOMAIN, GATE_PAIR_FETCH_URL
from custom_components.adc.session import SessionError
from fake_unit import FakeUnit, setup_text

OWNER, BASE = "own1", "oa/v1/own1/car1"
SECRET = bytes(range(10))


def match(filt: str, topic: str) -> bool:
    f, t = filt.split("/"), topic.split("/")
    for i, part in enumerate(f):
        if part == "#":
            return True
        if i >= len(t) or part not in ("+", t[i]):
            return False
    return len(f) == len(t)


class FakeBroker:
    """What the flow sees of a broker: logins, retained messages, persistent sessions, the unit behind …/e2e/req."""

    def __init__(self, unit: FakeUnit) -> None:
        self.unit = unit
        self.users = {"dev-login": "pw"}
        self.retained = {unit.unit_topic: unit.unit_message()}
        self.deny: set[str] = set()                   # subscriptions the broker refuses (an ACL)
        self.unit_online = True
        self.held: list = []                          # requests the offline unit gets when it comes back
        self.subs: dict[str, set[str]] = {}           # client id → its filters (kept for a persistent session)
        self.kept: dict[str, list] = {}               # client id → what arrived while it was away
        self.online: dict[str, FakeSession] = {}
        self.sessions: list[FakeSession] = []
        self.published: list[tuple[str, str, str]] = []
        self.forger: FakeUnit | None = None           # answers every request FIRST, with our unit's id and its own key
        self.accts: dict[str, dict] = {}              # logins made by the "mediator" — only the hash is known

    def mediator(self, user: str, acct: dict):
        """The server makes the login <owner>.<device> from the device's hash."""
        self.accts[user] = acct
        return True, None

    def login_ok(self, user: str, password: str) -> bool:
        if user in self.users:
            return self.users[user] == password
        a = self.accts.get(user)
        return a is not None and e2e.b64u(hashlib.pbkdf2_hmac(
            "sha512", password.encode(), e2e.unb64u(a["s"]), a["i"], 64)) == a["h"]

    def may_read(self, user: str, topic: str) -> bool:
        """The enrol login reads only t/e2e/unit + t/e2e/enrol/+; a device login its own topics."""
        base = self.unit.base
        if user.endswith(".enrol"):
            return topic == f"{base}/e2e/unit" or match(f"{base}/e2e/enrol/+", topic)
        if user in self.accts:
            dev = user.split(".", 1)[1]
            return topic in (f"{base}/e2e/unit", f"{base}/e2e/rsp/{dev}", f"{base}/e2e/enrol/{dev}")
        return True

    def session(self, hass, host, port, username, password, client_id=None, clean=True):
        s = FakeSession(self, username, password, client_id or "setup-x", clean)
        self.sessions.append(s)
        return s

    def deliver(self, answers) -> None:
        for topic, payload in answers:
            for cid, filters in self.subs.items():
                if any(match(f, topic) for f in filters):
                    item = (topic, payload.encode())
                    if cid in self.online:
                        self.online[cid].q.append(item)
                    else:
                        self.kept.setdefault(cid, []).append(item)

    def unit_comes_online(self) -> None:
        self.unit_online = True
        for request in self.held:
            self.deliver(self.unit.handle(request))
        self.held.clear()


class FakeSession:
    def __init__(self, broker: FakeBroker, username, password, cid, clean) -> None:
        self.b, self.username, self.password, self.cid, self.clean = broker, username, password, cid, clean
        self.q: list = []

    async def connect(self, timeout=15) -> None:
        if not self.b.login_ok(self.username, self.password):
            raise SessionError("invalid_auth")
        if self.clean:
            self.b.subs.pop(self.cid, None)
            self.b.kept.pop(self.cid, None)
        self.b.online[self.cid] = self
        self.q.extend(self.b.kept.pop(self.cid, []))

    async def subscribe(self, topic, timeout=10) -> bool:
        if topic in self.b.deny or not self.b.may_read(self.username, topic):
            return False
        self.b.subs.setdefault(self.cid, set()).add(topic)
        self.q.extend((t, p.encode()) for t, p in self.b.retained.items() if match(topic, t))
        return True

    def publish(self, topic, payload) -> None:
        self.b.published.append((self.username, self.cid, topic))
        if topic == f"{self.b.unit.base}/e2e/req":
            if self.b.forger is not None:
                self.b.deliver(self.b.forger.handle(payload))
            if self.b.unit_online:
                self.b.deliver(self.b.unit.handle(payload))
            else:
                self.b.held.append(payload)

    async def messages(self, seconds):
        while self.q:
            yield self.q.pop(0)

    async def close(self) -> None:
        self.b.online.pop(self.cid, None)
        if self.clean:
            self.b.subs.pop(self.cid, None)


@pytest.fixture
def unit() -> FakeUnit:
    return FakeUnit(BASE, SECRET)


@pytest.fixture
def broker(unit):
    b = FakeBroker(unit)
    with patch("custom_components.adc.config_flow.BrokerSession", b.session):
        yield b


@pytest.fixture
def no_setup():
    """The flow tests stop at the entry: no client is started."""
    with patch("custom_components.adc.async_setup_entry", return_value=True) as m:
        yield m


def string(unit: FakeUnit, **over) -> str:
    fields = {"v": 1, "h": "broker.example", "p": 8884, "u": "dev-login", "pw": "pw", "o": OWNER, "i": unit.id,
              "k": e2e.code_text(SECRET), "x": 0, "r": "integration"}
    fields.update(over)
    return setup_text({k: v for k, v in fields.items() if v is not None})


async def start(hass: HomeAssistant) -> str:
    """The flow opens on the code field — no menu."""
    r = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    assert r["type"] is FlowResultType.FORM and r["step_id"] == "setup"
    return r["flow_id"]


async def submit(hass: HomeAssistant, fid: str, data: dict):
    return await hass.config_entries.flow.async_configure(fid, data)


async def test_setup_string_errors(hass: HomeAssistant, broker, unit) -> None:
    fid = await start(hass)
    code = e2e.code_text(SECRET)
    typo = code[:-1] + ("1" if code[-1] == "0" else "0")
    # "hello" is neither ADCS1: nor OAE1: ⇒ a short code — and cannot be one (refused here, nothing goes to the gate)
    for text, err in {"hello": "short_invalid", "ADCS1:@@@": "setup_damaged", setup_text({"v": 2}): "setup_version",
                      string(unit, k=typo): "setup_code", string(unit, x=1): "setup_expired",
                      string(unit, i="zz"): "setup_damaged", string(unit, t="oa/v1/other/car1"): "setup_damaged"}.items():
        r = await submit(hass, fid, {"setup": text})
        assert r["type"] is FlowResultType.FORM and r["step_id"] == "setup" and r["errors"] == {"base": err}, text
    assert broker.sessions == [] and unit.log == []        # nothing went to the broker, let alone the unit


async def test_finding_the_unit(hass: HomeAssistant, broker, unit) -> None:
    fid = await start(hass)
    broker.users["dev-login"] = "changed"
    assert (await submit(hass, fid, {"setup": string(unit)}))["errors"] == {"base": "invalid_auth"}
    broker.users["dev-login"] = "pw"
    broker.deny.add(f"oa/v1/{OWNER}/+/e2e/unit")
    assert (await submit(hass, fid, {"setup": string(unit)}))["errors"] == {"base": "unit_topic_denied"}
    broker.deny.clear()
    broker.retained.clear()
    assert (await submit(hass, fid, {"setup": string(unit)}))["errors"] == {"base": "unit_not_found"}
    # a key that does not hash to the id: refused
    broker.retained[unit.unit_topic] = json.dumps({"v": 1, "unit": unit.id, "pub": "11" * 32})
    assert (await submit(hass, fid, {"setup": string(unit)}))["errors"] == {"base": "unit_key_mismatch"}
    # the owner's other car is skipped; with "t" the exact topic is read
    other = FakeUnit("oa/v1/own1/car2", SECRET)
    broker.retained = {other.unit_topic: other.unit_message(), unit.unit_topic: unit.unit_message()}
    for text in (string(unit), string(unit, t=BASE)):
        fid = await start(hass)
        r = await submit(hass, fid, {"setup": text})
        assert r["type"] is FlowResultType.FORM and r["step_id"] == "confirm"
        p = r["description_placeholders"]
        assert p["unit"] == " ".join(unit.id[i:i + 4] for i in range(0, 16, 4))
        assert (p["vehicle"], p["role"]) == ("car1", "integration")
        hass.config_entries.flow.async_abort(fid)
    assert unit.log == [] and other.log == []               # nothing is sent before the confirmation


async def test_enrol_creates_the_entry(hass: HomeAssistant, broker, unit, no_setup) -> None:
    hass.config.location_name = "Musterstraße"
    broker.forger = FakeUnit(BASE, SECRET)                 # knows the code, claims our unit's id — not its key
    broker.forger.id = unit.id
    fid = await start(hass)
    assert (await submit(hass, fid, {"setup": string(unit)}))["step_id"] == "confirm"
    r = await submit(hass, fid, {"name": "Test U5"})
    assert len(broker.forger.devices) == 1                # its answer came first — and was ignored (data key below)
    assert r["type"] is FlowResultType.CREATE_ENTRY and r["title"] == "Test U5"
    d = r["data"]
    assert (d["mode"], d["unit"], d["owner"], d["vehicle"], d["host"], d["port"]) == (
        "e2e", unit.id, OWNER, "car1", "broker.example", 8884)
    assert "setup" not in d and r["result"].unique_id == f"{OWNER}/car1"
    dv = d["device"]
    assert (dv["role"], dv["epoch"], dv["base"]) == ("integration", 1, BASE)
    assert bytes.fromhex(dv["data_key"]) == unit.data_key
    assert unit.devices[dv["dev"]]["name"] == "Home Assistant Musterstrasse"
    # the enrolment ran under the device's PRIVATE client id, persistent — stored, so the integration continues it
    enrol = broker.sessions[-1]
    assert (enrol.cid, enrol.clean) == (d["client_id"], False)
    assert len(bytes.fromhex(d["client_id"])) == 16 and dv["dev"] not in d["client_id"]
    assert d["username"] == "dev-login"                   # older T-Box software: the string's login stays
    # the stored keys work: a command signed with them is accepted and answered
    device = e2e.Device(**dv)
    answers = unit.handle(device.command("status", {}, device.next_ctr()))
    body = device.answer(json.loads(answers[0][1]))
    assert (body["t"], body["stage"]) == ("result", "done")


async def test_refusals_need_a_new_string(hass: HomeAssistant, broker, unit) -> None:
    unit.secret = b"\x01" * 10                            # the unit's pending code is another one
    fid = await start(hass)
    await submit(hass, fid, {"setup": string(unit)})
    r = await submit(hass, fid, {"name": "x"})
    assert (r["step_id"], r["errors"]) == ("setup", {"base": "enrol_mac"})
    assert len(unit.log) == 1                             # exactly one attempt spent
    for state, err in (({"secret": None}, "enrol_no_code"), ({"claimed": False}, "enrol_unclaimed")):
        for k, v in state.items():
            setattr(unit, k, v)
        assert (await submit(hass, fid, {"setup": string(unit)}))["step_id"] == "confirm"
        r = await submit(hass, fid, {"name": "x"})
        assert (r["step_id"], r["errors"]) == ("setup", {"base": err})
    assert len(broker.sessions) == 6                      # find + enrol per string; no hidden re-send


async def test_a_late_answer_is_kept(hass: HomeAssistant, broker, unit, no_setup) -> None:
    broker.unit_online = False
    fid = await start(hass)
    await submit(hass, fid, {"setup": string(unit)})
    r = await submit(hass, fid, {"name": "x"})
    assert (r["step_id"], r["errors"]) == ("confirm", {"base": "no_answer"})
    broker.unit_comes_online()                           # its answer is kept for the device's persistent session
    r = await submit(hass, fid, {"name": "x"})
    assert r["type"] is FlowResultType.CREATE_ENTRY
    # ONE enrolment reached the unit (the retry took the kept answer instead of sending again)
    assert list(unit.devices) == [r["data"]["device"]["dev"]]
    assert len(unit.log) == 1 and unit.log[0].startswith(f"enrolled {r['data']['device']['dev']} ")


async def test_pairing_the_same_car_again_switches_its_entry(hass: HomeAssistant, broker, unit, no_setup) -> None:
    old = MockConfigEntry(domain=DOMAIN, title="Aiways U5", unique_id=f"{OWNER}/car1",
                          data={"mode": "hmac", "name": "Aiways U5", "host": "h", "port": 8884, "username": "u",
                                "password": "p", "owner": OWNER, "vehicle": "car1", "hmac_key": "00" * 32})
    old.add_to_hass(hass)
    fid = await start(hass)
    await submit(hass, fid, {"setup": string(unit)})
    r = await submit(hass, fid, {"name": "ignored"})
    await hass.async_block_till_done()
    assert (r["type"], r["reason"]) == (FlowResultType.ABORT, "paired_again")
    assert old.data["mode"] == "e2e" and old.title == "Aiways U5" and "hmac_key" not in old.data
    assert len(hass.config_entries.async_entries(DOMAIN)) == 1


async def test_reauth(hass: HomeAssistant, broker, unit, no_setup) -> None:
    entry = MockConfigEntry(domain=DOMAIN, title="Test U5", unique_id=f"{OWNER}/car1",
                            data={"mode": "e2e", "unit": unit.id, "device": {"dev": "0" * 16}})
    entry.add_to_hass(hass)
    other = FakeUnit("oa/v1/own1/car2", SECRET)
    broker.retained[other.unit_topic] = other.unit_message()
    r = await entry.start_reauth_flow(hass)
    assert r["step_id"] == "setup"
    r = await submit(hass, r["flow_id"], {"setup": string(other)})
    assert (r["type"], r["reason"]) == (FlowResultType.ABORT, "wrong_car")
    assert other.log == [] and unit.log == []           # refused before anything was sent
    r = await entry.start_reauth_flow(hass)
    r = await submit(hass, r["flow_id"], {"setup": string(unit)})
    assert r["step_id"] == "confirm" and "name" not in r["data_schema"].schema
    r = await submit(hass, r["flow_id"], {})
    await hass.async_block_till_done()
    assert (r["type"], r["reason"]) == (FlowResultType.ABORT, "reauth_successful")
    assert entry.title == "Test U5" and entry.data["device"]["dev"] in unit.devices


# ---- the device's own broker login ---------------------------------------------------------------------
ENROL_LOGIN, ENROL_PW = f"{OWNER}-car1.enrol", "enrol-pw"


@pytest.fixture
def own_server(broker, unit):
    """The T-Box asks for own logins; the string carries the car's enrol-only login."""
    unit.own_logins, unit.mediator = True, broker.mediator
    broker.retained[unit.unit_topic] = unit.unit_message()
    broker.users[ENROL_LOGIN] = ENROL_PW
    return broker


async def test_own_login_enrol_login_gets_its_own_login(hass: HomeAssistant, own_server, unit, no_setup) -> None:
    fid = await start(hass)
    r = await submit(hass, fid, {"setup": string(unit, u=ENROL_LOGIN, pw=ENROL_PW, t=BASE)})
    assert r["step_id"] == "confirm", r.get("errors")
    r = await submit(hass, fid, {"name": "Test U5"})
    assert r["type"] is FlowResultType.CREATE_ENTRY, r.get("errors")
    d, dev = r["data"], r["data"]["device"]["dev"]
    assert d["username"] == f"{OWNER}.{dev}" and d["password"] not in (ENROL_PW, "pw")
    assert own_server.login_ok(d["username"], d["password"])       # the stored password matches the hash the server got
    assert unit.devices[dev]["acct"] == own_server.accts[d["username"]]
    assert unit.log == [f"enrolled {dev} (Home Assistant test home) as integration with acct",
                        f"acct {OWNER}.{dev}: ok"]
    enrol, check = own_server.sessions[-2], own_server.sessions[-1]
    # enrol phase: the enrol login under its OWN private id; then the own login under the stored private id
    assert (enrol.username, check.username, check.cid, check.clean) == (ENROL_LOGIN, d["username"], d["client_id"], False)
    assert enrol.cid != d["client_id"] and dev not in enrol.cid + d["client_id"]
    assert all(user == ENROL_LOGIN and topic == f"{BASE}/e2e/req" for user, _, topic in own_server.published)


async def test_own_login_unit_with_an_owner_account_string(hass: HomeAssistant, own_server, unit, no_setup) -> None:
    """A string with an owner's full account on a T-Box that announces "acct":true: HA still gets its own login,
    so the owner's account is NOT stored in Home Assistant."""
    fid = await start(hass)
    await submit(hass, fid, {"setup": string(unit)})
    r = await submit(hass, fid, {"name": "x"})
    assert r["type"] is FlowResultType.CREATE_ENTRY, r.get("errors")
    assert r["data"]["username"] == f"{OWNER}.{r['data']['device']['dev']}" and r["data"]["password"] != "pw"


async def test_own_login_slow_server_the_retry_reads_the_kept_notice(hass: HomeAssistant, own_server, unit, no_setup) -> None:
    unit.hold_notices = True
    fid = await start(hass)
    await submit(hass, fid, {"setup": string(unit, u=ENROL_LOGIN, pw=ENROL_PW, t=BASE)})
    r = await submit(hass, fid, {"name": "x"})
    assert (r["step_id"], r["errors"]) == ("confirm", {"base": "acct_pending"})
    own_server.deliver(unit.release())                           # the notice comes while HA is not connected
    r = await submit(hass, fid, {"name": "x"})
    assert r["type"] is FlowResultType.CREATE_ENTRY, r.get("errors")
    assert not any("acct.set" in line for line in unit.log) and len(own_server.published) == 1   # nothing sent again


async def test_own_login_server_refused_then_acct_set(hass: HomeAssistant, own_server, unit, no_setup) -> None:
    answers = iter([(False, "rate"), (True, None)])
    unit.mediator = lambda user, acct: (own_server.mediator(user, acct), next(answers))[1]
    fid = await start(hass)
    await submit(hass, fid, {"setup": string(unit, u=ENROL_LOGIN, pw=ENROL_PW, t=BASE)})
    r = await submit(hass, fid, {"name": "x"})
    assert (r["step_id"], r["errors"], r["description_placeholders"]["why"]) == ("confirm", {"base": "acct_failed"},
                                                                                  "rate")
    first = dict(next(iter(unit.devices.values()))["acct"])      # the hash the enrolment carried
    r = await submit(hass, fid, {"name": "x"})            # retry = acct.set over the enrol login, no new code
    assert r["type"] is FlowResultType.CREATE_ENTRY, r.get("errors")
    # the retry carries a hash of the SAME password (a late notice must fit the password HA keeps)
    assert unit.devices[r["data"]["device"]["dev"]]["acct"] == first
    assert own_server.login_ok(r["data"]["username"], r["data"]["password"])
    assert [line.split(" ", 1)[0] for line in unit.log] == ["enrolled", "acct", "acct.set", "acct"]
    assert unit.bad == 0 and len([1 for line in unit.log if line.startswith("enrolled")]) == 1


async def test_own_login_no_mediator_full_account_pairs_on_it(hass: HomeAssistant, own_server, unit, no_setup) -> None:
    """The T-Box asks for own logins, but the server does not answer. A string with a FULL account:
    HA pairs on that account and keeps its own-login material for the integration to ask again."""
    unit.mediator = lambda user, acct: None
    fid = await start(hass)
    await submit(hass, fid, {"setup": string(unit)})
    r = await submit(hass, fid, {"name": "x"})
    assert r["type"] is FlowResultType.CREATE_ENTRY, r.get("errors")
    d, dev = r["data"], r["data"]["device"]["dev"]
    assert (d["username"], d["password"]) == ("dev-login", "pw")
    own = d["own_login"]
    assert own["acct"] == unit.devices[dev]["acct"]           # what the unit got is the hash of the kept password
    assert e2e.acct_of(own["password"], e2e.unb64u(own["acct"]["s"])) == own["acct"]
    assert unit.log[-1] == f"acct {OWNER}.{dev}: no answer"


async def test_own_login_no_mediator_enrol_login_cannot_fall_back(hass: HomeAssistant, own_server, unit, no_setup) -> None:
    unit.mediator = lambda user, acct: None
    fid = await start(hass)
    await submit(hass, fid, {"setup": string(unit, u=ENROL_LOGIN, pw=ENROL_PW, t=BASE)})
    r = await submit(hass, fid, {"name": "x"})
    assert (r["step_id"], r["errors"]) == ("confirm", {"base": "acct_pending"})


# ---- the short code: the gate gives the car's OAE1 ONCE ----------------------------------------
CODE = "K7M2-9QXA-T4PR"


def oae1(unit: FakeUnit, **over) -> str:
    """The car's "Add a device" QR text as the T-Box makes it — what the gate hands out for the short code."""
    q = {"v": 1, "b": {"h": "broker.example", "p": 8884, "pw": ENROL_PW}, "t": BASE, "u": unit.pub,
         "c": e2e.b64u(SECRET), "exp": 0, "r": "integration"}
    q.update(over)
    return e2e.ENROL_QR_PREFIX + e2e.b64u(json.dumps(q, separators=(",", ":")).encode())


def test_short_code_reading() -> None:
    """The gate's normalise_code (case, dashes, spaces) + Crockford's reading rule (I/L = 1, O = 0); never a U."""
    assert gate.short_code(" k7m2 9qxa-t4pr ") == "K7M29QXAT4PR"
    assert gate.short_code("O0IL-LIOO-1234") == "001111001234"
    for bad in ("K7M2-9QXA-T4P", "K7M2-9QXA-T4PRS", "U7M2-9QXA-T4PR", "K7M2-9QXA-T4P!", "", "hello"):
        assert gate.short_code(bad) is None, bad
    assert gate.shown("K7M29QXAT4PR") == CODE


async def test_short_code_pairs(hass: HomeAssistant, own_server, unit, no_setup, aioclient_mock, caplog) -> None:
    caplog.set_level(logging.DEBUG)
    qr = oae1(unit)
    aioclient_mock.post(GATE_PAIR_FETCH_URL, json={"ok": True, "qr": qr})
    fid = await start(hass)
    r = await submit(hass, fid, {"setup": " k7m2 9qxa-t4pr "})          # as somebody types it
    assert r["step_id"] == "confirm", r.get("errors")
    assert [(m, str(u), body) for m, u, body, _ in aioclient_mock.mock_calls] == [
        ("POST", GATE_PAIR_FETCH_URL, {"short": CODE})]
    r = await submit(hass, fid, {"name": "My U5"})
    assert r["type"] is FlowResultType.CREATE_ENTRY, r.get("errors")
    d = r["data"]
    assert d["username"] == f"{OWNER}.{d['device']['dev']}"                # the OAE1's enrol login → its own login
    assert own_server.login_ok(d["username"], d["password"]) and "setup" not in d
    assert aioclient_mock.call_count == 1
    # neither the code nor the pairing text is ever logged
    for secret in (CODE, "K7M29QXAT4PR", qr, qr[5:45]):
        assert secret not in caplog.text


async def test_short_code_errors(hass: HomeAssistant, broker, unit, aioclient_mock) -> None:
    fid = await start(hass)
    for typed in ("K7M2-9QXA-T4P", "U7M2-9QXA-T4PR", "oae1 text without its prefix"):
        r = await submit(hass, fid, {"setup": typed})
        assert (r["step_id"], r["errors"]) == ("setup", {"base": "short_invalid"}), typed
    assert aioclient_mock.call_count == 0          # refused here: each wrong code costs the address one of 20/h
    for kwargs, err in (({"status": 404, "json": {"ok": False, "err": "unknown"}}, "short_unknown"),
                        ({"status": 429, "json": {"ok": False, "err": "rate"}}, "short_rate"),
                        ({"status": 500, "text": "oops"}, "short_gate"),
                        ({"json": {"ok": True, "qr": "ADCS1:not-from-the-gate"}}, "short_gate"),
                        ({"json": {"ok": False}}, "short_gate"),
                        ({"exc": aiohttp.ClientConnectionError()}, "short_unreachable"),
                        ({"exc": asyncio.TimeoutError()}, "short_unreachable")):
        aioclient_mock.clear_requests()
        aioclient_mock.post(GATE_PAIR_FETCH_URL, **kwargs)
        r = await submit(hass, fid, {"setup": CODE})
        assert (r["step_id"], r["errors"]) == ("setup", {"base": err}), (kwargs, r.get("errors"))
    assert broker.sessions == [] and unit.log == []


APP_CODE = e2e.code_text(SECRET)                  # the code under the car's QR (for the ADC app): XXXX-XXXX-XXXX-XXXX-X
APP_TYPO = ("1" if APP_CODE[0] != "1" else "2") + APP_CODE[1:]   # one character off: the shape holds, the check fails


def test_app_code_shape() -> None:
    """The ADC app's code is recognised by its shape (16 characters + a check symbol) — a typo in it too; nothing else."""
    assert e2e.code_parse(APP_CODE) == SECRET and e2e.code_parse(APP_TYPO) is None
    for typed in (APP_CODE, APP_CODE.lower().replace("-", " "), APP_TYPO):
        assert gate.app_code(typed) and gate.short_code(typed) is None, typed
    for other in (CODE, "K7M2-9QXA-T4PR-9QXA", APP_CODE + "X", APP_CODE[:-1], "hello", ""):
        assert not gate.app_code(other), other


async def test_app_code_gets_its_own_hint(hass: HomeAssistant, broker, unit, aioclient_mock) -> None:
    """The code under the car's QR is meant for the ADC app — a hint, nothing sent."""
    fid = await start(hass)
    for typed in (APP_CODE, APP_CODE.lower().replace("-", ""), APP_TYPO):
        r = await submit(hass, fid, {"setup": typed})
        assert (r["step_id"], r["errors"]) == ("setup", {"base": "short_app_code"}), typed
    assert aioclient_mock.call_count == 0 and broker.sessions == [] and unit.log == []


async def test_short_code_is_fetched_once(hass: HomeAssistant, own_server, unit, no_setup, aioclient_mock) -> None:
    """The gate deletes the ticket at the fetch: a retry after a broker problem must not need a new code."""
    aioclient_mock.post(GATE_PAIR_FETCH_URL, json={"ok": True, "qr": oae1(unit)})
    kept = dict(own_server.retained)
    own_server.retained.clear()                                  # the unit is not on the broker (yet)
    fid = await start(hass)
    assert (await submit(hass, fid, {"setup": CODE}))["errors"] == {"base": "unit_not_found"}
    own_server.retained.update(kept)
    r = await submit(hass, fid, {"setup": CODE.lower().replace("-", " ")})   # the same code, typed differently
    assert r["step_id"] == "confirm", r.get("errors")
    assert aioclient_mock.call_count == 1                # asked the gate once
    r = await submit(hass, fid, {"name": "x"})
    assert r["type"] is FlowResultType.CREATE_ENTRY, r.get("errors")


async def test_short_code_refused_by_the_unit_goes_to_the_gate_again(hass: HomeAssistant, own_server, unit,
                                                                     aioclient_mock) -> None:
    unit.secret = b"\x01" * 10                           # the unit's pending code is another one
    aioclient_mock.post(GATE_PAIR_FETCH_URL, json={"ok": True, "qr": oae1(unit)})
    fid = await start(hass)
    assert (await submit(hass, fid, {"setup": CODE}))["step_id"] == "confirm"
    r = await submit(hass, fid, {"name": "x"})
    assert (r["step_id"], r["errors"]) == ("setup", {"base": "enrol_mac"})
    aioclient_mock.clear_requests()
    aioclient_mock.post(GATE_PAIR_FETCH_URL, status=404, json={"ok": False, "err": "unknown"})
    r = await submit(hass, fid, {"setup": CODE})          # the refused code is NOT sent to the unit again …
    assert (r["step_id"], r["errors"]) == ("setup", {"base": "short_unknown"})   # … the gate says: make a new one
    assert aioclient_mock.call_count == 1 and len(unit.log) == 1


async def test_hmac_form_by_keyword(hass: HomeAssistant, broker) -> None:
    """The developer form is not offered; typing "hmac" opens it."""
    fid = await start(hass)
    r = await submit(hass, fid, {"setup": " HMAC "})
    assert r["type"] is FlowResultType.FORM and r["step_id"] == "hmac"
    assert broker.sessions == []

"""The whole path on a REAL broker: a local mosquitto with TLS (a throwaway CA, the server certificate for 127.0.0.1) and
password logins; tests/fake_unit.py on its own paho client; Home Assistant's real config flow, BrokerSession and
AdcClient with paho's real threads. The unit answers the enrolment only AFTER the flow's wait ran out: the retry must
take the answer the broker kept for the device's persistent session, without sending again. Then the entry's client:
the broker sensor, key.get at start, a precon start through accepted → done."""
from __future__ import annotations

import asyncio
import datetime as dt
import ipaddress
import json
import os
import shutil
import signal
import socket
import ssl
import subprocess
import threading
import time
from types import SimpleNamespace
from unittest.mock import patch

import paho.mqtt.client as mqtt
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID

from homeassistant import config_entries
from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import issue_registry as ir

from custom_components.adc import e2e
from custom_components.adc.const import DOMAIN
from fake_unit import FakeUnit, mosq_line, setup_text

MOSQUITTO = shutil.which("mosquitto") or "/opt/homebrew/sbin/mosquitto"
PASSWD = shutil.which("mosquitto_passwd") or "/opt/homebrew/bin/mosquitto_passwd"
OWNER, BASE, SECRET = "own1", "oa/v1/own1/car1", bytes(range(10, 20))
pytestmark = pytest.mark.skipif(not os.path.exists(MOSQUITTO), reason="no local mosquitto")


def _tls(d: str) -> str:
    """A CA and a server certificate for 127.0.0.1 that pass Python's strict default verification."""
    now = dt.datetime.now(dt.UTC)
    ca_key, key = ec.generate_private_key(ec.SECP256R1()), ec.generate_private_key(ec.SECP256R1())
    ca_name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "adc test CA")])
    ski = x509.SubjectKeyIdentifier.from_public_key(ca_key.public_key())
    ca = (x509.CertificateBuilder().subject_name(ca_name).issuer_name(ca_name).public_key(ca_key.public_key())
          .serial_number(x509.random_serial_number()).not_valid_before(now - dt.timedelta(hours=1))
          .not_valid_after(now + dt.timedelta(days=1))
          .add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True)
          .add_extension(x509.KeyUsage(digital_signature=True, content_commitment=False, key_encipherment=False,
                                       data_encipherment=False, key_agreement=False, key_cert_sign=True,
                                       crl_sign=True, encipher_only=False, decipher_only=False), critical=True)
          .add_extension(ski, critical=False)
          .sign(ca_key, hashes.SHA256()))
    cert = (x509.CertificateBuilder().subject_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "127.0.0.1")]))
            .issuer_name(ca_name).public_key(key.public_key()).serial_number(x509.random_serial_number())
            .not_valid_before(now - dt.timedelta(hours=1)).not_valid_after(now + dt.timedelta(days=1))
            .add_extension(x509.SubjectAlternativeName([x509.IPAddress(ipaddress.ip_address("127.0.0.1"))]),
                           critical=False)
            .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
            .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]), critical=False)
            .add_extension(x509.AuthorityKeyIdentifier.from_issuer_subject_key_identifier(ski), critical=False)
            .add_extension(x509.SubjectKeyIdentifier.from_public_key(key.public_key()), critical=False)
            .sign(ca_key, hashes.SHA256()))
    pem = serialization.Encoding.PEM
    for name, data in (("ca.crt", ca.public_bytes(pem)), ("server.crt", cert.public_bytes(pem)),
                       ("server.key", key.private_bytes(pem, serialization.PrivateFormat.TraditionalOpenSSL,
                                                        serialization.NoEncryption()))):
        with open(os.path.join(d, name), "wb") as f:
            f.write(data)
    return os.path.join(d, "ca.crt")


@pytest.fixture
def broker(tmp_path, socket_enabled):
    d = str(tmp_path)
    ca = _tls(d)
    pw = os.path.join(d, "passwd")
    subprocess.run([PASSWD, "-b", "-c", pw, "ha", "ha-pw"], check=True)
    subprocess.run([PASSWD, "-b", pw, "unit", "unit-pw"], check=True)
    acl = os.path.join(d, "acl")
    with open(acl, "w") as f:                          # the server's layout: password + ACL files
        f.write("user ha\ntopic readwrite oa/v1/#\n\nuser unit\ntopic readwrite oa/v1/#\n")
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    conf = os.path.join(d, "mosquitto.conf")
    with open(conf, "w") as f:
        f.write(f"per_listener_settings false\nallow_anonymous false\npassword_file {pw}\nacl_file {acl}\n"
                f"persistence false\nlistener {port} 127.0.0.1\ncafile {ca}\ncertfile {d}/server.crt\n"
                f"keyfile {d}/server.key\nlog_dest file {d}/mosquitto.log\nlog_type all\n")
    proc = subprocess.Popen([MOSQUITTO, "-c", conf])
    for _ in range(50):
        try:
            socket.create_connection(("127.0.0.1", port), timeout=0.2).close()
            break
        except OSError:
            time.sleep(0.1)
    try:
        yield SimpleNamespace(port=port, ca=ca, log=f"{d}/mosquitto.log", passwd=pw, acl=acl, pid=proc.pid)
    finally:
        proc.terminate()
        proc.wait(5)


class UnitOnBroker:
    """The fake unit on the real broker: its own paho client (login "unit"), the retained …/e2e/unit, every request
    answered (the closing result 0.2 s after "accepted"); an enrolment only after `enrol_delay` seconds."""

    def __init__(self, unit: FakeUnit, port: int, ca: str, enrol_delay: float = 0.0) -> None:
        self.unit, self.enrol_delay, self.timers = unit, enrol_delay, []
        self.ready = threading.Event()
        self.c = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="unit-" + unit.id, protocol=mqtt.MQTTv311)
        self.c.username_pw_set("unit", "unit-pw")
        self.c.tls_set_context(ssl.create_default_context(cafile=ca))
        self.c.on_connect = lambda c, u, f, rc, p: (c.subscribe(f"{unit.base}/e2e/req", qos=1),
                                                     c.publish(unit.unit_topic, unit.unit_message(), 1, retain=True))
        self.c.on_subscribe = lambda c, u, mid, rcs, p: self.ready.set()
        self.c.on_message = self._on_message
        self.c.connect("127.0.0.1", port, 30)
        self.c.loop_start()
        assert self.ready.wait(10), "the unit did not get onto the broker"

    def _on_message(self, c, userdata, msg) -> None:
        answers = self.unit.handle(msg.payload)

        def send() -> None:
            for i, (topic, payload) in enumerate(answers):
                if i:
                    time.sleep(0.2)
                c.publish(topic, payload, qos=1)
        if self.enrol_delay and json.loads(msg.payload).get("t") == "enrol":
            t = threading.Timer(self.enrol_delay, send)
            self.timers.append(t)
            t.start()
        else:
            send()

    def stop(self) -> None:
        for t in self.timers:
            t.join(5)
        self.c.disconnect()
        self.c.loop_stop()


async def wait_until(check, seconds: float = 10) -> None:
    end = time.monotonic() + seconds
    while not check():
        assert time.monotonic() < end, "timed out"
        await asyncio.sleep(0.05)


def add_login(b, user: str, acct: dict, rights: list[tuple[str, str]]) -> None:
    """What the server's mediator does: the login's `$7$` line + its per-user `topic` lines, then SIGHUP (the
    broker re-reads both files), wait 1 s."""
    with open(b.passwd, "a") as f:
        f.write(mosq_line(user, acct) + "\n")
    with open(b.acl, "a") as f:
        f.write(f"\nuser {user}\n" + "".join(f"topic {access} {topic}\n" for access, topic in rights))
    os.kill(b.pid, signal.SIGHUP)
    time.sleep(1)


async def test_live_broker(hass: HomeAssistant, broker) -> None:
    port, ca, log = broker.port, broker.ca, broker.log
    ctx = ssl.create_default_context(cafile=ca)
    unit = FakeUnit(BASE, SECRET, allow=["status", "precon.start", "precon.stop", "climate.set", "flash"])
    runner = UnitOnBroker(unit, port, ca, enrol_delay=1.0)
    precon: list = []

    @callback                    # a plain function would run in the executor: the order of the states would be random
    def record(e: Event) -> None:
        if e.data["entity_id"] == "sensor.test_u5_precon_result" and e.data["new_state"]:
            precon.append(e.data["new_state"].state)
    hass.bus.async_listen("state_changed", record)
    try:
        with patch("custom_components.adc.session.get_default_context", lambda: ctx), \
             patch("custom_components.adc.client.get_default_context", lambda: ctx), \
             patch("custom_components.adc.config_flow.ENROL_WAIT_S", 0.5), \
             patch("custom_components.adc.client.MIN_INTERVAL_S", 0):
            r = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
            assert r["step_id"] == "setup"                     # the flow opens on the code field
            text = setup_text({"v": 1, "h": "127.0.0.1", "p": port, "u": "ha", "pw": "ha-pw", "o": OWNER,
                               "i": unit.id, "k": e2e.code_text(SECRET), "x": 0})
            r = await hass.config_entries.flow.async_configure(r["flow_id"], {"setup": text})
            assert r["step_id"] == "confirm", r.get("errors")
            r = await hass.config_entries.flow.async_configure(r["flow_id"], {"name": "Test U5"})
            assert (r["step_id"], r["errors"]) == ("confirm", {"base": "no_answer"})    # the unit is slower
            await asyncio.sleep(1.2)                         # it answers now — to a device that is not connected
            r = await hass.config_entries.flow.async_configure(r["flow_id"], {"name": "Test U5"})
            assert r["type"] is FlowResultType.CREATE_ENTRY, r.get("errors")
            entry = r["result"]
            # ONE enrolment; a re-send would show as "enrol from … refused: no_code" (the code is used up)
            assert [line for line in unit.log if line.startswith("enrol")] == [unit.log[0]]
            assert unit.log[0].startswith("enrolled ") and not any("refused" in line for line in unit.log)

            await hass.async_block_till_done()
            await wait_until(lambda: (s := hass.states.get("binary_sensor.test_u5_broker")) and s.state == "on")
            await wait_until(lambda: any(line.startswith("key.get") for line in unit.log))
            await hass.services.async_call(DOMAIN, "precon_start", {"temperature": 21.5, "minutes": 3},
                                           blocking=True)
            await wait_until(lambda: hass.states.get("sensor.test_u5_precon_result").state == "done")
            assert precon == ["unknown", "sent", "accepted", "done"]       # created, then our command's answers
            await hass.services.async_call(DOMAIN, "body_command", {"command": "flash"}, blocking=True)
            await wait_until(lambda: hass.states.get("sensor.test_u5_body_result").state == "done")
            assert await hass.config_entries.async_unload(entry.entry_id)
    finally:
        runner.stop()
    with open(log) as f:
        text = f.read()
    # the device's PRIVATE client id connected 3× WITHOUT a clean start (c0): the enrolment, its retry, the integration
    cid = entry.data["client_id"]
    connects = [line for line in text.splitlines() if f"as {cid} " in line]
    assert len(connects) == 3 and all("c0" in line for line in connects), "\n".join(connects)
    assert entry.data["device"]["dev"] not in cid


async def test_live_broker_own_login(hass: HomeAssistant, broker) -> None:
    """The own login on the real broker: the string carries the car's ENROL-ONLY login (password + ACL files as on the
    server); the unit's mediator makes the device's own login from HA's acct hash and reloads mosquitto (SIGHUP); HA
    proves that login, stores it instead of the string's, and its client works with it."""
    b = broker
    ctx = ssl.create_default_context(cafile=b.ca)
    enrol_user, enrol_pw = f"{OWNER}-car1.enrol", e2e.new_password()
    add_login(b, enrol_user, e2e.acct_of(enrol_pw), [("write", f"{BASE}/e2e/req"), ("read", f"{BASE}/e2e/unit"),
                                                     ("read", f"{BASE}/e2e/enrol/+")])

    def mediator(user: str, acct: dict):
        dev = user.split(".", 1)[1]
        add_login(b, user, acct, [("write", f"{BASE}/e2e/req"), ("read", f"{BASE}/e2e/unit"),
                                  ("read", f"{BASE}/e2e/rsp/{dev}"), ("read", f"{BASE}/e2e/enrol/{dev}")])
        return True, None

    unit = FakeUnit(BASE, SECRET, own_logins=True, mediator=mediator)
    runner = UnitOnBroker(unit, b.port, b.ca)
    try:
        with patch("custom_components.adc.session.get_default_context", lambda: ctx), \
             patch("custom_components.adc.client.get_default_context", lambda: ctx):
            r = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
            assert r["step_id"] == "setup"                     # the flow opens on the code field
            text = setup_text({"v": 1, "h": "127.0.0.1", "p": b.port, "u": enrol_user, "pw": enrol_pw, "o": OWNER,
                               "i": unit.id, "k": e2e.code_text(SECRET), "x": 0, "t": BASE})
            r = await hass.config_entries.flow.async_configure(r["flow_id"], {"setup": text})
            assert r["step_id"] == "confirm", r.get("errors")
            r = await hass.config_entries.flow.async_configure(r["flow_id"], {"name": "Test U5"})
            assert r["type"] is FlowResultType.CREATE_ENTRY, r.get("errors")
            entry, d = r["result"], r["data"]
            dev = d["device"]["dev"]
            assert (d["username"], unit.log[:2]) == (f"{OWNER}.{dev}", [
                f"enrolled {dev} (Home Assistant test home) as integration with acct", f"acct {OWNER}.{dev}: ok"])

            await hass.async_block_till_done()
            await wait_until(lambda: (s := hass.states.get("binary_sensor.test_u5_broker")) and s.state == "on")
            await wait_until(lambda: any(line.startswith("key.get") for line in unit.log))
            await hass.services.async_call(DOMAIN, "precon_start", {"temperature": 21, "minutes": 3}, blocking=True)
            await wait_until(lambda: hass.states.get("sensor.test_u5_precon_result").state == "done")
            assert await hass.config_entries.async_unload(entry.entry_id)
    finally:
        runner.stop()
    with open(b.log) as f:
        lines = f.read().splitlines()
    # the own login connected under the PRIVATE client id, persistent (the check, then the integration)
    own = [line for line in lines if f"as {d['client_id']} " in line]
    assert len(own) == 2 and all("c0" in line and f"u'{OWNER}.{dev}'" in line for line in own), "\n".join(own)
    assert not any(dev in line.split(" as ", 1)[1].split(" ", 1)[0] for line in lines if " as " in line)


async def test_live_broker_own_login_later(hass: HomeAssistant, broker) -> None:
    """The T-Box asks for own logins, but the server's mediator is NOT there yet. A
    string with a FULL account: HA pairs on it. Then the mediator appears; at HA's next start the client asks again
    (acct.set), proves its own login (real TLS, a throwaway client id) and switches the entry to it."""
    b = broker
    ctx = ssl.create_default_context(cafile=b.ca)
    live = {"mediator": False}

    def mediator(user: str, acct: dict):
        if not live["mediator"]:
            return None                                  # nobody answers the unit's acct.req
        dev = user.split(".", 1)[1]
        add_login(b, user, acct, [("write", f"{BASE}/e2e/req"), ("read", f"{BASE}/e2e/unit"),
                                  ("read", f"{BASE}/e2e/rsp/{dev}"), ("read", f"{BASE}/e2e/enrol/{dev}")])
        return True, None

    unit = FakeUnit(BASE, SECRET, own_logins=True, mediator=mediator)
    runner = UnitOnBroker(unit, b.port, b.ca)
    try:
        with patch("custom_components.adc.session.get_default_context", lambda: ctx), \
             patch("custom_components.adc.client.get_default_context", lambda: ctx), \
             patch("custom_components.adc.config_flow.ACCT_FALLBACK_S", 1):
            r = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
            assert r["step_id"] == "setup"                     # the flow opens on the code field
            text = setup_text({"v": 1, "h": "127.0.0.1", "p": b.port, "u": "ha", "pw": "ha-pw", "o": OWNER,
                               "i": unit.id, "k": e2e.code_text(SECRET), "x": 0, "t": BASE})
            r = await hass.config_entries.flow.async_configure(r["flow_id"], {"setup": text})
            r = await hass.config_entries.flow.async_configure(r["flow_id"], {"name": "Test U5"})
            assert r["type"] is FlowResultType.CREATE_ENTRY, r.get("errors")
            entry, dev = r["result"], r["data"]["device"]["dev"]
            assert entry.data["username"] == "ha" and "own_login" in entry.data
            await hass.async_block_till_done()
            await wait_until(lambda: (s := hass.states.get("binary_sensor.test_u5_broker")) and s.state == "on")
            assert hass.states.get("binary_sensor.test_u5_broker").attributes["login"] == "setup string"
            await wait_until(lambda: sum(line.startswith("acct.set") for line in unit.log) == 1)   # asked; no answer

            live["mediator"] = True                      # now the server answers
            assert await hass.config_entries.async_reload(entry.entry_id)                     # = an HA restart
            await wait_until(lambda: entry.data["username"] == f"{OWNER}.{dev}", 20)
            await wait_until(lambda: (s := hass.states.get("binary_sensor.test_u5_broker")) and s.state == "on"
                             and s.attributes.get("login") == "own", 20)
            assert "own_login" not in entry.data and entry.data["password"] != "ha-pw"
            await hass.services.async_call(DOMAIN, "precon_start", {"temperature": 21, "minutes": 3}, blocking=True)
            await wait_until(lambda: hass.states.get("sensor.test_u5_precon_result").state == "done")
            assert await hass.config_entries.async_unload(entry.entry_id)
    finally:
        runner.stop()
    with open(b.log) as f:
        mine = [line for line in f.read().splitlines() if f"as {entry.data['client_id']} " in line]
    # the private client id: first on the string's account, last on the device's own login — persistent (c0)
    assert "u'ha'" in mine[0] and f"u'{OWNER}.{dev}'" in mine[-1] and all("c0" in line for line in mine), "\n".join(mine)


async def test_live_login_removed(hass: HomeAssistant, broker) -> None:
    """The login removed on the REAL broker: the car's and this Home Assistant's logins leave the password
    file and mosquitto reloads (SIGHUP) → HA is disconnected at once and every reconnect is refused; the car's Online goes
    unavailable at once (never the stale "online"), the repair comes (LOGIN_GONE_S = 0 here). The HA login back → it goes
    — and the retained availability still says "online": the kicked car's Will was NOT published (seen with
    mosquitto 2.1.2; a canary if a broker ever behaves otherwise)."""
    b = broker
    ctx = ssl.create_default_context(cafile=b.ca)
    unit = FakeUnit(BASE, None)
    unit.secret = bytes(10)
    dv = e2e.Device.new(unit.pub, BASE, "Home Assistant")
    dv.answer(json.loads(unit.handle(dv.enrol_car(bytes(10)))[0][1]))
    car = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="unit-car", protocol=mqtt.MQTTv311)
    car.username_pw_set("unit", "unit-pw")
    car.tls_set_context(ctx)
    car.will_set(f"{BASE}/availability", "offline", qos=1, retain=True)
    car.on_connect = lambda c, u, f, rc, p: c.publish(f"{BASE}/availability", "online", qos=1, retain=True)
    car.connect("127.0.0.1", b.port, 30)
    car.loop_start()
    entry = MockConfigEntry(domain=DOMAIN, title="Test U5", unique_id=f"{OWNER}/car1", data={
        "mode": "e2e", "host": "127.0.0.1", "port": b.port, "username": "ha", "password": "ha-pw", "owner": OWNER,
        "vehicle": "car1", "unit": unit.id, "device": dv.state()})
    reg, online = ir.async_get(hass), "binary_sensor.test_u5_online"
    issue = (DOMAIN, f"login_refused_{entry.entry_id}")
    try:
        with patch("custom_components.adc.client.get_default_context", lambda: ctx), \
             patch("custom_components.adc.client.LOGIN_GONE_S", 0):
            entry.add_to_hass(hass)
            assert await hass.config_entries.async_setup(entry.entry_id)
            await hass.async_block_till_done()
            await wait_until(lambda: (s := hass.states.get(online)) and s.state == "on")

            with open(b.passwd) as f:                                  # the gate's unit_release + reload
                keep = [ln for ln in f if not ln.startswith(("ha:", "unit:"))]
            with open(b.passwd, "w") as f:
                f.writelines(keep)
            os.kill(b.pid, signal.SIGHUP)
            await wait_until(lambda: hass.states.get(online).state == "unavailable")
            assert hass.states.get("binary_sensor.test_u5_broker").state == "off"
            await wait_until(lambda: reg.async_get_issue(*issue) is not None, 15)
            assert reg.async_get_issue(*issue).translation_key == "login_refused"

            subprocess.run([PASSWD, "-b", b.passwd, "ha", "ha-pw"], check=True)    # HA's login back, the car's not
            os.kill(b.pid, signal.SIGHUP)
            await wait_until(lambda: reg.async_get_issue(*issue) is None, 40)
            await wait_until(lambda: hass.states.get(online).state == "on")         # the retained "online": no Will
            assert await hass.config_entries.async_unload(entry.entry_id)
    finally:
        car.loop_stop()
        car.disconnect()
    with open(b.log) as f:
        text = f.read()
    assert "disconnected: not authorised" in text                          # the refused reconnects, in the broker's log

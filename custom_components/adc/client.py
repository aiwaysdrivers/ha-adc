"""The integration's own MQTT/TLS connection to the community broker — independent of HA's MQTT integration.

Two modes:
* end-to-end (an enrolled device): commands signed with this device's Ed25519 key on ``…/e2e/req``; the T-Box's signed
  answers on ``…/e2e/rsp/<dev>``. That topic is OURS alone, so every result there belongs to one of our commands —
  also one sent before an HA restart.
* HMAC (a T-Box without an owner): commands signed with the car's shared key on ``…/cmd``; the answers on the shared ``…/evt``,
  matched by request id.

paho runs its network loop in its own thread; every callback hands its work to HA's event loop. The subscription is
made in on_connect (the handler is set before, so nothing that arrives right after the SUBACK is lost) and the session
is persistent (clean_session=False, fixed client id), so answers published while HA restarts are queued by the broker.
"""
from __future__ import annotations

import asyncio
from collections.abc import Callable
from datetime import datetime, timedelta
import json
import logging
import time
from typing import TYPE_CHECKING

import paho.mqtt.client as mqtt

from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.event import async_track_time_interval
from homeassistant.helpers.storage import Store
from homeassistant.util.ssl import get_default_context

from . import channel, e2e, vehicle
from .session import BrokerSession, SessionError
from .const import (
    ACCT_RETRY_S,
    ASK_AFTER_S,
    BODY_S,
    DOMAIN,
    LOGIN_GONE_S,
    MIN_INTERVAL_S,
    PENDING_KEEP_S,
    POS_WAIT_S,
    RESULT_WAIT_S,
    SIGNAL_CONNECTION,
    SIGNAL_PAGE,
    SIGNAL_POSITION,
    SIGNAL_RESULT,
    SIGNAL_STATE,
)

if TYPE_CHECKING:
    from .battery import BatteryWatch
    from .timer import TimerWatch

_LOGGER = logging.getLogger(__name__)
_INTERNAL = ("key.get", "acct.set")        # the key manager's own commands: never shown in the result sensors
# CONNACK refusals that mean "this login": bad user name or password / not authorized (MQTT 3.1.1's 4 / 5 as paho v2 reports
# them; mosquitto 2.1.2 answers a removed login with 135)
_AUTH_REFUSED = (134, 135)


class BrokerError(ConnectionError):
    """Distinguish a missing connection from a rejected publish without parsing log messages."""

    def __init__(self, code: int | None = None) -> None:
        super().__init__("no connection to the broker" if code is None else f"publish failed (rc {code})")
        self.code = code


class AdcClient:
    """One car. `device` = the end-to-end mode, else `key` = the HMAC mode."""

    def __init__(self, hass: HomeAssistant, entry_id: str, host: str, port: int, username: str, password: str,
                 base: str, *, key: bytes | None = None, device: e2e.Device | None = None,
                 client_id: str | None = None, own_login: dict | None = None,
                 on_own_login: Callable[[str, str], None] | None = None,
                 on_revoked: Callable[[], None] | None = None,
                 on_pos_shared: Callable[[bool], None] | None = None,
                 on_login_refused: Callable[[bool], None] | None = None) -> None:
        self.hass = hass
        self.entry_id = entry_id
        self.base = base
        self.device = device
        self.connected = False
        self.left = False                        # the car cleared its retained state: it leaves (_handle_state)
        self.login_refused = False               # our login refused for LOGIN_GONE_S in a row (_handle_refused)
        self._on_login_refused = on_login_refused
        self._refused_since: float | None = None       # a streak of refused CONNACKs (logged once)
        self._refused_auth_since: float | None = None  # … of refusals of THIS login
        self._key = key
        self._on_revoked = on_revoked
        self._username = username
        self._own = own_login                    # pending: {"password","acct"} until the server's login works
        self._on_own_login = on_own_login
        self._acct_asked = False
        self._switching = False
        self._ready = False                      # the entry's setup has finished: only then may a switch reload it
        self._acct_timer: Callable[[], None] | None = None
        self._host, self._port = host, port
        self.vstate: dict | None = None         # the car's last own state (<base>/state)
        self.car_online: bool | None = None     # <base>/availability
        # the T-Box's own schedules as it last said them (in every state and in the answer to schedule.list), and whether it
        # lets THIS Home Assistant read and change them: a pairing made before they were offered gets "role". None = not known
        self.schedules: dict | None = None
        self.may_schedule: bool | None = None
        self.schedule_lock = asyncio.Lock()      # one change of them at a time (websocket.py)
        self.turn_lock = asyncio.Lock()          # one command of the page at a time (async_turn)
        self._asking: set[str] = set()           # questions of the page on their way (async_ask_once)
        self.battery_watch: BatteryWatch | None = None
        self.timer_watch: TimerWatch | None = None
        if device is not None:
            self._store: Store = Store(hass, 1, f"{DOMAIN}.{entry_id}.e2e")
            # the private id the config flow drew — it continues the flow's persistent session; entries made before it
            # existed used ha-adc-<dev>
            client_id = client_id or f"ha-adc-{device.dev}"
        else:
            self._store = Store(hass, 1, f"{DOMAIN}.{entry_id}.ctr")
            client_id = f"ha-adc-{entry_id[:16]}"
        self._ctr = 0                                        # HMAC mode (the device keeps its own)
        self._pending: dict[str, dict] = {}
        self._last_actuation = 0.0
        self._key_asked = False
        self.position: dict | None = None        # the last decrypted position (None = none / sharing switched off)
        # position sharing (off · parked · track), as far as a device can tell: True = a …/pos is there, False = cleared
        # or none after a subscription (see _pos_check), None = not known yet
        self.pos_shared: bool | None = None
        self._on_pos_shared = on_pos_shared
        self._pos_seen = False                   # a …/pos arrived since the last (re)connect
        self._pos_timer: asyncio.TimerHandle | None = None
        self._mqtt = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=client_id,
                                 clean_session=False, protocol=mqtt.MQTTv311)
        self._mqtt.username_pw_set(username, password)
        self._mqtt.tls_set_context(get_default_context())
        self._mqtt.reconnect_delay_set(min_delay=2, max_delay=120)
        self._mqtt.on_connect = self._on_connect
        self._mqtt.on_disconnect = self._on_disconnect
        self._mqtt.on_message = self._on_message

    @property
    def mode(self) -> str:
        return "e2e" if self.device is not None else "hmac"

    @property
    def login(self) -> str:
        """Which broker login this connection uses: the device's own, the setup string's, or the HMAC form's."""
        if self.device is None:
            return "hmac"
        return "own" if self._username == self.device.user else "setup string"

    async def async_start(self) -> None:
        data = await self._store.async_load() or {}
        if (dv := self.device) is not None:
            # what changed since the enrolment (counter, re-keys) — only if it is THIS device's (a new pairing starts over)
            if data.get("dev") == dv.dev:
                dv.ctr = max(dv.ctr, int(data.get("ctr", 0)))
                if int(data.get("epoch", 0)) >= dv.epoch and data.get("data_key"):
                    dv.epoch, dv.data_key = int(data["epoch"]), data["data_key"]
                dv.role = data.get("role") or dv.role
        else:
            self._ctr = int(data.get("ctr", 0))
        self._mqtt.connect_async(self._host, self._port, keepalive=60)
        self._mqtt.loop_start()

    async def async_stop(self) -> None:
        if self._acct_timer is not None:
            self._acct_timer()
            self._acct_timer = None
        if self._pos_timer is not None:
            self._pos_timer.cancel()
            self._pos_timer = None
        for rid, pending in list(self._pending.items()):
            self._drop(rid)
            self._tell(pending, self._silence(pending, rid))      # nobody waits for ever

        def _stop() -> None:
            self._mqtt.disconnect()
            self._mqtt.loop_stop()
        await self.hass.async_add_executor_job(_stop)

    async def _save(self) -> None:
        if (dv := self.device) is not None:
            await self._store.async_save({"dev": dv.dev, "ctr": dv.ctr, "epoch": dv.epoch, "data_key": dv.data_key,
                                          "role": dv.role})
        else:
            await self._store.async_save({"ctr": self._ctr})

    # ---- paho thread -------------------------------------------------------------------------------------------
    def _on_connect(self, client, userdata, flags, reason_code, properties) -> None:
        if reason_code.is_failure:
            self.hass.loop.call_soon_threadsafe(self._handle_refused, str(reason_code),
                                                getattr(reason_code, "value", None) in _AUTH_REFUSED)
            return
        client.subscribe(self.state_topic, qos=1)                    # the car's own state: retained, plain (vehicle.py)
        client.subscribe(self.avail_topic, qos=1)
        if self.device is None:
            client.subscribe(f"{self.base}/evt", qos=1)
        else:
            client.subscribe(self.device.rsp_topic, qos=1)
            client.subscribe(self.pos_topic, qos=1)                 # retained, encrypted for the enrolled devices
            if self._own is not None:
                client.subscribe(self.device.enrol_topic, qos=1)     # notices about our login + acct.set results
        self.hass.loop.call_soon_threadsafe(self._set_connected, True)

    def _on_disconnect(self, client, userdata, flags, reason_code, properties) -> None:
        self.hass.loop.call_soon_threadsafe(self._set_connected, False)

    @property
    def pos_topic(self) -> str:
        return f"{self.base}/pos"

    @property
    def state_topic(self) -> str:
        return f"{self.base}/state"

    @property
    def avail_topic(self) -> str:
        return f"{self.base}/availability"

    def _on_message(self, client, userdata, msg) -> None:
        if msg.topic == self.state_topic:            # never log this payload (identifiers, see vehicle.py)
            try:
                st = json.loads(msg.payload) if msg.payload else None
            except ValueError:
                return
            if st is None or isinstance(st, dict):
                self.hass.loop.call_soon_threadsafe(self._handle_state, st, not msg.payload)
            return
        if msg.topic == self.avail_topic:
            self.hass.loop.call_soon_threadsafe(self._handle_avail, vehicle.online_of(msg.payload))
            return
        if self.device is not None and msg.topic == self.pos_topic:
            data = None
            if msg.payload:                          # empty retained = position sharing switched off
                try:
                    data = json.loads(msg.payload)
                except ValueError:
                    return
            self.hass.loop.call_soon_threadsafe(self._handle_pos, data)
            return
        try:
            data = json.loads(msg.payload)
        except ValueError:
            return
        if isinstance(data, dict):
            self.hass.loop.call_soon_threadsafe(
                self._handle_e2e if self.device is not None else self._handle_result, data)

    # ---- event loop --------------------------------------------------------------------------------------------
    @callback
    def _handle_state(self, st: dict | None, cleared: bool = False) -> None:
        """`cleared` = an EMPTY retained state: the car LEAVES. It sends this only when its connected services are really
        wiped after a reset or a release — availability "offline", then state, pos and e2e/unit cleared; a moment later
        the server drops its logins, this Home Assistant's too. Nothing else clears the state topic. `left` is read by
        the state listener in __init__.py (the repair); a state again = back."""
        if cleared and not self.left:
            self.left = True
            _LOGGER.info("%s: the car left — its connected services are being reset (it cleared its state)", self.base)
        elif isinstance(st, dict):
            self.left = False
            if isinstance(st.get("schedules"), dict):
                self.schedules = st["schedules"]
        self.vstate = st
        async_dispatcher_send(self.hass, SIGNAL_STATE.format(self.entry_id))

    @callback
    def _handle_avail(self, up: bool | None) -> None:
        if up != self.car_online:
            _LOGGER.info("%s: car %s", self.base, {True: "online", False: "offline"}.get(up, "availability unknown"))
        self.car_online = up
        async_dispatcher_send(self.hass, SIGNAL_STATE.format(self.entry_id))

    @callback
    def _handle_refused(self, reason: str, auth: bool) -> None:
        """A refused CONNACK; paho tries again (2 s … 120 s), so it is logged ONCE per streak. THIS login refused for
        LOGIN_GONE_S in a row ⇒ on_login_refused(True): the server no longer has it. After a reset
        or a release the server removes this device's login with the car's. mosquitto 2.1.2 then disconnects both at its
        reload, every reconnect gets "Not authorized", and the car's Will is NOT published, so the car's availability
        alone would go on saying "online"."""
        now = time.monotonic()
        if self._refused_since is None:
            self._refused_since = now
            _LOGGER.warning("%s: the broker refused the connection: %s", self.base, reason)
        if not auth:
            self._refused_auth_since = None          # something else (server unavailable …): not the login's fault
            return
        if self._refused_auth_since is None:
            self._refused_auth_since = now
        if not self.login_refused and now - self._refused_auth_since >= LOGIN_GONE_S:
            self.login_refused = True
            _LOGGER.warning("%s: the broker has refused this login for %d min — it no longer exists on the server",
                            self.base, round((now - self._refused_auth_since) / 60))
            if self._on_login_refused is not None:
                self._on_login_refused(True)

    @callback
    def _set_connected(self, up: bool) -> None:
        if up != self.connected:
            _LOGGER.info("%s: broker %s", self.base, "connected" if up else "disconnected")
        if up:
            self._refused_since = self._refused_auth_since = None
            if self.login_refused:
                self.login_refused = False
                if self._on_login_refused is not None:
                    self._on_login_refused(False)
        self.connected = up
        async_dispatcher_send(self.hass, SIGNAL_CONNECTION.format(self.entry_id), up)
        if up and self.device is not None and not self._key_asked:
            # once per start: a re-key we missed while offline comes back as "rekey", and a revocation shows
            self._key_asked = True
            self.hass.async_create_background_task(self._key_get(), "adc key.get")
        if up and self.device is not None:
            # every (re)connect subscribes …/pos again, and the broker re-sends a retained one right after the SUBACK
            self._pos_seen = False
            if self._pos_timer is not None:
                self._pos_timer.cancel()
            self._pos_timer = self.hass.loop.call_later(POS_WAIT_S, self._pos_check)
        if up:
            self._maybe_acct_set()

    @callback
    def _pos_check(self) -> None:
        """No …/pos within POS_WAIT_S of a subscription ⇒ sharing is off. The T-Box announces the mode nowhere, but while it
        shares its position there is always a retained one: a mode change sends the current message (the parked place, or
        the driving marker), a boot with the car off sends the parked place or parked:true + fix 0. Older T-Box software
        publishes every 60 s while sharing is on."""
        self._pos_timer = None
        if self.connected and not self._pos_seen:
            self._set_pos_shared(False)

    @callback
    def _set_pos_shared(self, shared: bool) -> None:
        if not shared and self.left:
            return                                   # it cleared its position because it leaves — not "sharing off"
        if shared != self.pos_shared:
            _LOGGER.info("%s: position sharing %s", self.base, "on" if shared else "off")
            self.pos_shared = shared
            if self._on_pos_shared is not None:
                self._on_pos_shared(shared)

    @callback
    def ready(self) -> None:
        """Called once the entry's platforms are set up. The own-login switch reloads the entry, so it must never start
        while the entry is still being set up (seen in the test harness: a fast notice made the setup report failure)."""
        self._ready = True
        if self.connected:
            self._maybe_acct_set()

    @callback
    def _maybe_acct_set(self) -> None:
        if self._ready and self._own is not None and not self._acct_asked:
            # paired on the setup string's account — ask (again) for this device's own login: at every start and
            # every ACCT_RETRY_S while it is pending (the T-Box gives a request up after 10 min)
            self._acct_asked = True
            self.hass.async_create_background_task(self._acct_set(), "adc acct.set")
            if self._acct_timer is None:
                self._acct_timer = async_track_time_interval(self.hass, self._acct_again,
                                                             timedelta(seconds=ACCT_RETRY_S))

    @callback
    def _acct_again(self, _now: datetime) -> None:
        if self._own is not None and self.connected and not self._switching:
            self.hass.async_create_background_task(self._acct_set(), "adc acct.set")

    async def _key_get(self) -> None:
        try:
            await self._publish("key.get", {}, actuation=False)
        except ConnectionError as err:
            self._key_asked = False                  # the next connect asks again
            _LOGGER.info("%s: key.get not sent (%s)", self.base, err)

    async def _acct_set(self) -> None:
        assert self._own is not None
        try:
            await self._publish("acct.set", self._own["acct"], actuation=False)
        except ConnectionError as err:
            self._acct_asked = False
            _LOGGER.info("%s: acct.set not sent (%s)", self.base, err)

    @callback
    def _acct_notice(self, body: dict) -> None:
        dv = self.device
        assert dv is not None
        if self._own is None or self._switching or not self._ready:
            return                                   # not ready: the next start asks again
        if body.get("ok") and body.get("user") == dv.user:
            self._switching = True
            self.hass.async_create_background_task(self._switch_login(), "adc own login")
        else:
            _LOGGER.warning("%s: the server did not make the login %s: %s", self.base, body.get("user"), body.get("err"))

    async def _switch_login(self) -> None:
        """Prove <o>.<dev> with a THROWAWAY client id (the private one is in use by this connection) before the entry is
        rewritten to it: a login that does not work must never replace one that does."""
        dv, own = self.device, self._own
        assert dv is not None and own is not None
        try:
            if await self._login_works(dv.user, own["password"]):
                _LOGGER.info("%s: own login %s works — switching to it", self.base, dv.user)
                if self._on_own_login is not None:
                    self._on_own_login(dv.user, own["password"])
            else:
                _LOGGER.warning("%s: the server's login %s does not work yet — asking again at the next start",
                                self.base, dv.user)
        finally:
            self._switching = False

    async def _login_works(self, user: str, password: str) -> bool:
        assert self.device is not None
        session = BrokerSession(self.hass, self._host, self._port, user, password)
        try:
            await session.connect()
        except SessionError:
            return False
        try:
            return await session.subscribe(self.device.rsp_topic)
        finally:
            await session.close()

    @callback
    def _handle_result(self, result: dict) -> None:
        """HMAC mode: an answer on the shared evt topic — ours only if its id is one we sent."""
        if not result.get("id") or (pending := self._pending.get(result["id"])) is None:
            return                                   # another sender's command on the same car
        pending["answered"] = True
        result.setdefault("cmd", pending["cmd"])
        _LOGGER.info("%s: %s id=%s -> %s %s", self.base, pending["cmd"], result["id"], result.get("result"),
                     result.get("reason", ""))
        if result.get("result") in channel.FINAL_RESULTS:
            self._drop(result["id"])    # a start stays pending until its session ends
        self._read_answer(pending["cmd"], result)
        self._tell(pending, result)
        self._report(pending["kind"], result)

    @callback
    def _read_answer(self, cmd: str, answer: dict) -> None:
        """What a read brought. `status`: the T-Box answers with its whole state and publishes nothing for it, so the answer is
        the new state. `schedule.list`: its schedules. Any schedule command says whether this pairing may use them."""
        state = answer.pop("state", None)
        done = answer.get("result") == "done"
        if cmd == "status" and done and isinstance(state, dict):
            self._handle_state(state)
        if cmd.startswith("schedule."):
            why = answer.get("reason") if answer.get("result") == "refused" else None
            if why == "role":
                self.may_schedule = False            # until it is paired again: that makes a new client
            elif why == "not_enabled" and self.may_schedule:
                self.may_schedule = None             # the T-Box may allow it at any time: opening the page asks again
            elif done and self.may_schedule is None:
                self.may_schedule = True
            if cmd == "schedule.list" and done and isinstance(answer.get("schedules"), dict):
                self.schedules = answer["schedules"]
            async_dispatcher_send(self.hass, SIGNAL_PAGE.format(self.entry_id))

    @callback
    def _tell(self, pending: dict | None, answer: dict) -> None:
        """Hand the first answer to whoever waits for it (async_ask)."""
        if pending is not None and (waiter := pending.get("waiter")) is not None and not waiter.done():
            waiter.set_result(answer)

    @callback
    def _handle_e2e(self, msg: dict) -> None:
        """End-to-end mode: one message on our …/e2e/rsp/<dev>, verified with the unit key BEFORE anything is used."""
        dv = self.device
        assert dv is not None
        try:
            body = dv.answer(msg)
        except e2e.E2EError as err:
            _LOGGER.warning("%s: an answer on our topic that is not from our T-Box — ignored (%s)", self.base, err)
            return
        kind = body.get("t")
        if kind == "result":
            self._e2e_result(body)
        elif kind == "refused":
            self._e2e_refused(body)
        elif kind in ("rekey", "enrolled"):
            _LOGGER.info("%s: data key epoch %s, role %s", self.base, dv.epoch, dv.role)
            self.hass.async_create_background_task(self._save(), "adc save")
        elif kind == "acct":
            self._acct_notice(body)

    @callback
    def _handle_pos(self, envelope: dict | None) -> None:
        """Decrypt with the data key. Never logged in plain text. Another epoch = re-keyed or revoked: the next
        key.get / rekey brings the key, and the unit re-seals at once after a new epoch."""
        dv = self.device
        assert dv is not None
        self._pos_seen = True
        self._set_pos_shared(envelope is not None)    # empty retained = switched off; any envelope = sharing is on
        if envelope is None:
            plain = None
        else:
            try:
                plain = dv.position(envelope)
            except Exception as err:                 # a forged or damaged envelope (AES-GCM tag) — never shown
                _LOGGER.warning("%s: a position that does not decrypt — ignored (%s)", self.base, type(err).__name__)
                return
            if plain is None:
                _LOGGER.info("%s: a position under epoch %s, our key is epoch %s", self.base, envelope.get("e"),
                             dv.epoch)
                return
        self.position = plain
        async_dispatcher_send(self.hass, SIGNAL_POSITION.format(self.entry_id), plain)

    @callback
    def _e2e_result(self, body: dict) -> None:
        dv = self.device
        assert dv is not None
        view = e2e.result_view(body)
        rid = view["id"] = f"e2e-{dv.dev}-{body.get('ctr')}"
        pending = self._pending.get(rid)
        if pending is not None:
            pending["answered"] = True
        cmd = view.get("cmd") or (pending or {}).get("cmd") or "?"
        _LOGGER.info("%s: %s id=%s -> %s %s", self.base, cmd, rid, view["result"], view.get("reason") or "")
        if view["result"] in channel.FINAL_RESULTS or "stage" not in body:
            self._drop(rid)             # a start stays pending until its session ends
        self._read_answer(cmd, view)
        self._tell(pending, view)
        if cmd not in _INTERNAL:
            self._report(pending["kind"] if pending else channel.kind_of(cmd), view)
        elif cmd == "acct.set" and view["result"] != "done":
            _LOGGER.warning("%s: acct.set refused: %s", self.base, view.get("reason"))

    @callback
    def _e2e_refused(self, body: dict) -> None:
        """Refused before the command was read (signature, counter, not enrolled …): the answer carries no counter, so
        every command still waiting for its first answer ends with this reason."""
        why = body.get("why")
        _LOGGER.warning("%s: the T-Box refused our %s: %s", self.base, body.get("what"), why)
        if body.get("what") == "cmd":
            for rid, pending in list(self._pending.items()):
                if not pending["answered"]:
                    self._drop(rid)
                    refused = {"result": "refused", "reason": why, "cmd": pending["cmd"], "id": rid, "ts_ms": body.get("ts")}
                    self._tell(pending, refused)
                    if pending["cmd"] not in _INTERNAL:
                        self._report(pending["kind"], refused)
        if why == "not_enrolled" and self._on_revoked is not None:
            _LOGGER.warning("%s: this Home Assistant is no longer enrolled on the T-Box — pair it again", self.base)
            self._on_revoked()

    @callback
    def _drop(self, rid: str) -> None:
        if (pending := self._pending.pop(rid, None)) is not None:
            pending["timer"].cancel()

    @staticmethod
    def _silence(pending: dict, rid: str) -> dict:
        """No answer came: whether the car did it is not known."""
        return {"result": "sent", "reason": f"no answer within {RESULT_WAIT_S} s", "cmd": pending["cmd"], "id": rid,
                "ts_ms": int(time.time() * 1000)}

    @callback
    def _report(self, kind: str, result: dict) -> None:
        async_dispatcher_send(self.hass, SIGNAL_RESULT.format(self.entry_id, kind), result)

    @callback
    def _no_answer(self, rid: str) -> None:
        pending = self._pending.get(rid)
        if pending and not pending["answered"]:
            self._drop(rid)
            _LOGGER.info("%s: %s id=%s -> no answer within %s s", self.base, pending["cmd"], rid, RESULT_WAIT_S)
            silence = self._silence(pending, rid)
            self._tell(pending, silence)
            if pending["cmd"] not in _INTERNAL:
                self._report(pending["kind"], silence)

    async def async_send(self, cmd: str, req: dict, waiter: asyncio.Future[dict] | None = None) -> str:
        """Validate, sign and publish one command. ValueError = refused here; ConnectionError = not sent.
        The same names and arguments in both modes. `waiter` gets the first answer."""
        args = channel.validate(cmd, req)
        actuation = cmd not in (*channel.STOP_CMDS, *channel.READ_CMDS, *channel.STORE_CMDS)
        if actuation and time.time() - self._last_actuation < MIN_INTERVAL_S:
            raise channel.CommandError("command_interval", f"the last command was less than {MIN_INTERVAL_S} s ago",
                                       seconds=str(MIN_INTERVAL_S))
        return await self._publish(cmd, args, actuation, waiter)

    async def async_turn(self) -> None:
        """Wait until the next command may go out, where async_send would refuse it: MIN_INTERVAL_S after the last one — and not while a
        flash of ours is under way, the T-Box would only say "busy". For the page: it asks before each command, so nobody sends one
        twice by accident. Call it with `turn_lock`, and async_send right after it."""
        while True:
            now = time.time()
            left = self._last_actuation + MIN_INTERVAL_S - now
            if left <= 0 and not any(p["kind"] == "body" and now - p["t"] < BODY_S for p in self._pending.values()):
                return
            await asyncio.sleep(max(left, 0.2))

    async def async_ask(self, cmd: str, req: dict | None = None) -> dict:
        """Send one command and wait for its first answer (a read's or a stored schedule's is its only one), in the result
        sensors' words: result = done / accepted / refused / failed — or sent + a reason when the car does not answer."""
        waiter: asyncio.Future[dict] = self.hass.loop.create_future()
        await self.async_send(cmd, req or {}, waiter)
        return await waiter

    async def async_ask_once(self) -> None:
        """Somebody opened the page. The T-Box reports by itself at once on a change, else only every 10 minutes: ask it ONCE for
        its state when its last report is older than ASK_AFTER_S — not on a timer, and only while the car is there. And, once
        per start, whether this pairing may use the schedules (`role` = it has to be paired again)."""
        wanted = []
        if self.connected and self.car_online:
            at = vehicle.ms_time(vehicle.get(self.vstate, "utc_ms"))
            if at is None or time.time() - at.timestamp() > ASK_AFTER_S:
                wanted.append("status")
            if self.may_schedule is None:
                wanted.append("schedule.list")
        for cmd in wanted:
            if cmd in self._asking:
                continue                             # another tab opened the page a moment ago
            self._asking.add(cmd)
            try:
                await self.async_ask(cmd)
            except (ConnectionError, ValueError) as err:
                _LOGGER.info("%s: %s not asked (%s)", self.base, cmd, err)
            finally:
                self._asking.discard(cmd)

    async def _publish(self, cmd: str, args: dict, actuation: bool, waiter: asyncio.Future[dict] | None = None) -> str:
        if not self.connected:
            raise BrokerError()
        now = time.time()
        if (dv := self.device) is not None:
            ctr = dv.next_ctr()
            await self._save()                                     # persisted BEFORE it leaves
            rid, topic, payload = f"e2e-{dv.dev}-{ctr}", dv.req_topic, dv.command(cmd, args, ctr).encode()
        else:
            self._ctr = channel.next_ctr(self._ctr)
            await self._save()                                     # persisted BEFORE it leaves
            rid, payload = channel.envelope(self._key or b"", cmd, args, self._ctr)
            topic = f"{self.base}/cmd"
        info = self._mqtt.publish(topic, payload, qos=1)
        if info.rc != mqtt.MQTT_ERR_SUCCESS:
            raise BrokerError(info.rc)
        if actuation:
            self._last_actuation = now
        kind = channel.kind_of(cmd)
        cutoff = now - PENDING_KEEP_S
        for old in [r for r, p in self._pending.items() if p["t"] < cutoff]:
            self._drop(old)
        self._pending[rid] = {"cmd": cmd, "kind": kind, "t": now, "answered": False, "waiter": waiter,
                              "timer": self.hass.loop.call_later(RESULT_WAIT_S, self._no_answer, rid)}
        if cmd not in _INTERNAL:
            self._report(kind, {"result": "sent", "cmd": cmd, "id": rid, "ts_ms": int(now * 1000), "args": args})
        _LOGGER.info("%s: sent %s id=%s args=%s", self.base, cmd, rid, args)
        return rid

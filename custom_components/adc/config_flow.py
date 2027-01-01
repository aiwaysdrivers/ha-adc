"""Config flow.

ONE field, and the flow opens on it:
* the SHORT code the car shows (T-Box page → "Add a device" → "Home Assistant"; 12 characters, ≤ 10 min) — exchanged
  ONCE at the community's server for the car's `OAE1:` text (gate.py), then the OAE1 way below;
* or the `OAE1:` text of the car's QR, or a setup string (``ADCS1:…``, from the owner's ADC app).
They carry a broker login, the T-Box id and a one-time code. The flow finds the T-Box on the broker, shows its id to
confirm, and enrols this Home Assistant as an end-to-end device — nothing else to type.
Its own login: when the string's login is the car's enrol-only login, or the T-Box announces `"acct":true`, the flow also
chooses this device's OWN broker password, sends only its hash with the enrolment, waits for the server's login
`<owner>.<device>` and stores that instead of the string's login.
Developers: the HMAC mode (broker login + the car's shared command key) for a T-Box without an owner — its form opens
when "hmac" is typed into the field.
"""
from __future__ import annotations

import asyncio
import json
import logging
import secrets
import struct
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import SOURCE_REAUTH, ConfigFlow, ConfigFlowResult
from homeassistant.const import CONF_HOST, CONF_NAME, CONF_PASSWORD, CONF_PORT, CONF_USERNAME
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import TextSelector, TextSelectorConfig, TextSelectorType
from homeassistant.util.ssl import get_default_context

from . import channel, e2e, gate
from .const import (
    ACCT_FALLBACK_S,
    ACCT_WAIT_S,
    CONF_CLIENT_ID,
    CONF_DEVICE,
    CONF_HMAC_KEY,
    CONF_MODE,
    CONF_OWN_LOGIN,
    CONF_OWNER,
    CONF_SETUP,
    CONF_UNIT,
    CONF_VEHICLE,
    DEFAULT_HOST,
    DEFAULT_NAME,
    DEFAULT_PORT,
    DEFAULT_VEHICLE,
    DOMAIN,
    ENROL_WAIT_S,
    MODE_E2E,
    MODE_HMAC,
    UNIT_WAIT_S,
)
from .session import BrokerSession, SessionError

_LOGGER = logging.getLogger(__name__)

_SECRET = TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD))
SCHEMA = vol.Schema({
    vol.Required(CONF_NAME, default=DEFAULT_NAME): str,
    vol.Required(CONF_HOST, default=DEFAULT_HOST): str,
    vol.Required(CONF_PORT, default=DEFAULT_PORT): int,
    vol.Required(CONF_USERNAME): str,
    vol.Required(CONF_PASSWORD): _SECRET,
    vol.Required(CONF_OWNER): str,
    vol.Required(CONF_VEHICLE, default=DEFAULT_VEHICLE): str,
    vol.Required(CONF_HMAC_KEY): _SECRET,
})
SETUP_SCHEMA = vol.Schema({vol.Required(CONF_SETUP): _SECRET})

# the error codes of e2e.setup_parse → the form's error keys
_SETUP_ERRORS = {"prefix": "setup_prefix", "no_enrol_login": "setup_no_enrol_login", "version": "setup_version",
                 "code": "setup_code", "expired": "setup_expired"}
# the T-Box's reasons for refusing an enrolment → the form's error keys
_ENROL_ERRORS = {"mac": "enrol_mac", "no_code": "enrol_no_code", "code_expired": "enrol_code_expired",
                 "unclaimed": "enrol_unclaimed"}


def _mqtt_str(value: str) -> bytes:
    raw = value.encode()
    return struct.pack(">H", len(raw)) + raw


def _mqtt_len(n: int) -> bytes:
    out = bytearray()
    while True:
        byte, n = n % 128, n // 128
        out.append(byte | (0x80 if n else 0))
        if not n:
            return bytes(out)


async def _check_login(host: str, port: int, username: str, password: str) -> str | None:
    """One MQTT 3.1.1 CONNECT over TLS; None = accepted, else an error key."""
    try:
        reader, writer = await asyncio.wait_for(
            asyncio.open_connection(host, port, ssl=get_default_context(), server_hostname=host), 15)
    except (OSError, TimeoutError):
        return "cannot_connect"
    try:
        body = (_mqtt_str("MQTT") + bytes([4, 0x02 | 0x80 | 0x40]) + struct.pack(">H", 30)
                + _mqtt_str("ha-adc-check-" + secrets.token_hex(3)) + _mqtt_str(username) + _mqtt_str(password))
        writer.write(bytes([0x10]) + _mqtt_len(len(body)) + body)
        await writer.drain()
        ack = await asyncio.wait_for(reader.readexactly(4), 15)
        if ack[0] >> 4 != 2:
            return "cannot_connect"
        if ack[3] != 0:
            return "invalid_auth"
        writer.write(b"\xe0\x00")                       # DISCONNECT
        await writer.drain()
        return None
    except (OSError, TimeoutError, asyncio.IncompleteReadError):
        return "cannot_connect"
    finally:
        writer.close()


class AdcConfigFlow(ConfigFlow, domain=DOMAIN):
    """One entry per car (owner/vehicle)."""

    VERSION = 1

    def __init__(self) -> None:
        # all of this lives in memory for the flow only; the setup string, the code and the passwords are SECRET
        self._setup: dict[str, Any] = {}
        self._unit_pub = ""
        self._base = ""
        self._unit_acct = False                      # the T-Box announces own logins ("acct":true in …/e2e/unit)
        self._enrol_login = False                    # the string's login is the car's enrol-only login
        self._asks_login = False                     # this pairing asks the server for the device's own login
        self._device: e2e.Device | None = None       # one per setup string: a retry re-sends the SAME enrolment
        self._client_id = ""                         # the device's private client id — stored with the entry
        self._enrol_cid = ""                         # a separate private one for the enrol login
        self._password = ""                          # the device's own broker password (only its hash travels)
        self._acct: dict | None = None
        self._sent = False
        self._enrolled = False
        self._own_login = False                      # the server's login was confirmed AND tried
        self._own_pending = False                    # paired on the string's FULL account; the client asks again
        self._why = ""
        self._fetched: tuple[str, str] | None = None  # (short code, the OAE1 the gate gave for it) — given out ONCE

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Straight to the code — what every user needs. "hmac" typed into it opens the developer form."""
        return await self.async_step_setup()

    async def async_step_reauth(self, entry_data: dict[str, Any]) -> ConfigFlowResult:
        """The unit no longer knows this device (revoked, or its owner state was reset): pair again."""
        return await self.async_step_setup()

    # ---- end-to-end: the setup string ----------------------------------------------------------------------------
    async def async_step_setup(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            typed = user_input[CONF_SETUP].strip()
            if typed.lower() == "hmac" and self.source != SOURCE_REAUTH:
                return await self.async_step_hmac()
            text, err = await self._setup_text(typed)
            try:
                if err:
                    raise e2e.E2EError(err)
                setup = e2e.setup_parse(text)
            except e2e.E2EError as err:
                _LOGGER.info("setup refused: %s", err)                 # the error code — never the code or the string
                errors["base"] = str(err) if str(err).startswith("short_") else _SETUP_ERRORS.get(str(err),
                                                                                                  "setup_damaged")
            else:
                _LOGGER.info("setup string for T-Box %s: broker %s:%s, owner %s, login %s%s", setup["i"], setup["h"],
                             setup["p"], setup["o"], setup["u"], f", topic {setup['t']}" if "t" in setup else "")
                if not (err := await self._find_unit(setup)):
                    self._setup, self._device, self._sent, self._enrolled = setup, None, False, False
                    self._own_login, self._own_pending, self._why = False, False, ""
                    self._enrol_login = setup["u"] == e2e.enrol_user(self._base)
                    self._asks_login = self._enrol_login or self._unit_acct
                    vehicle = self._base.rsplit("/", 1)[1]
                    await self.async_set_unique_id(f"{setup['o']}/{vehicle}",
                                                   raise_on_progress=self.source != SOURCE_REAUTH)
                    self._abort_if_unique_id_mismatch(reason="wrong_car")   # reauth: before anything is sent
                    return await self.async_step_confirm()
                errors["base"] = err
        return self.async_show_form(step_id="setup", data_schema=SETUP_SCHEMA, errors=errors,
                                    description_placeholders={"why": self._why})

    async def _setup_text(self, typed: str) -> tuple[str, str | None]:
        """The field → (an ADCS1/OAE1 text, None) or ("", an error key). Anything that is not ADCS1:/OAE1: is a short
        code: refused here when it cannot be one (the ADC app's code under the car's QR gets its own hint, because it is easily
        mixed up), else exchanged at the gate for the car's OAE1 — ONCE (the gate deletes it), so the answer is kept for
        this flow: a retry after a broker or unit problem needs no new code."""
        if typed.startswith((e2e.SETUP_PREFIX, e2e.ENROL_QR_PREFIX)):
            return typed, None
        if (code := gate.short_code(typed)) is None:
            return "", "short_app_code" if gate.app_code(typed) else "short_invalid"
        if self._fetched is not None and self._fetched[0] == code:
            return self._fetched[1], None
        try:
            qr = await gate.fetch(async_get_clientsession(self.hass), code)
        except gate.GateError as err:
            _LOGGER.info("short code: no pairing text from the gate (%s)", err)   # the error key — never the code
            return "", str(err)
        self._fetched = (code, qr)
        _LOGGER.info("short code: the gate gave the car's pairing text (once)")
        return qr, None

    async def _find_unit(self, setup: dict[str, Any]) -> str | None:
        """Log in with the string's account, read the retained …/e2e/unit (`t`, else derived from an enrol login, else a
        search over the owner's cars) and keep the T-Box's key ONLY if it hashes to the string's T-Box id. Returns an error key,
        or None (then self._unit_pub / self._base / self._unit_acct are set)."""
        session = BrokerSession(self.hass, setup["h"], setup["p"], setup["u"], setup["pw"])
        try:
            await session.connect()
        except SessionError as err:
            _LOGGER.warning("setup: broker %s:%s — %s", setup["h"], setup["p"], err)
            return str(err)
        try:
            base = e2e.setup_base(setup)
            topic = f"{base}/e2e/unit" if base else f"oa/v1/{setup['o']}/+/e2e/unit"
            if not await session.subscribe(topic):
                _LOGGER.warning("setup: the broker refused the subscription to %s (its ACL for this login)", topic)
                return "unit_topic_denied"
            async for got, payload in session.messages(UNIT_WAIT_S):
                try:
                    announced = json.loads(payload)
                except ValueError:
                    continue                                          # a cleared retained message
                if not isinstance(announced, dict) or announced.get("unit") != setup["i"]:
                    continue                                          # another car of the same owner
                try:
                    self._unit_pub = e2e.check_unit_topic(payload, setup["i"])
                except e2e.E2EError:
                    _LOGGER.warning("the broker's key for T-Box %s does not hash to that id — refused", setup["i"])
                    return "unit_key_mismatch"
                self._base = got.removesuffix("/e2e/unit")
                self._unit_acct = announced.get("acct") is True
                _LOGGER.info("setup: T-Box %s found at %s%s — waiting for the confirmation", setup["i"], self._base,
                             " (own logins: yes)" if self._unit_acct else "")
                return None
            _LOGGER.warning("setup: no retained %s for T-Box %s within %s s", topic, setup["i"], UNIT_WAIT_S)
            return "unit_not_found"
        finally:
            await session.close()

    async def async_step_confirm(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Show the T-Box id (the user compares it with the app / the head unit), then pair."""
        reauth = self.source == SOURCE_REAUTH
        errors: dict[str, str] = {}
        if user_input is not None:
            if self._device is None:
                name = e2e.device_name(f"Home Assistant {self.hass.config.location_name or ''}")
                self._device = e2e.Device.new(self._unit_pub, self._base, name)
                self._client_id, self._enrol_cid = e2e.new_client_id(), e2e.new_client_id()
                if self._asks_login:
                    self._password = e2e.new_password()
                    self._acct = e2e.acct_of(self._password)
            if not (err := await self._pair()):
                return self._finish(self._get_reauth_entry().title if reauth else user_input[CONF_NAME])
            if err.startswith("enrol_"):
                # the T-Box REFUSED this code: sending it again cannot work (and a wrong one costs one of 5 attempts);
                # a short code then goes to the gate again, which says to make a new one
                self._fetched = None
                return self.async_show_form(step_id="setup", data_schema=SETUP_SCHEMA, errors={"base": err},
                                            description_placeholders={"why": self._why})
            errors["base"] = err                     # no answer / no login yet: a retry never sends the code twice
        unit = self._setup["i"]
        schema = vol.Schema({}) if reauth else vol.Schema({vol.Required(CONF_NAME, default=DEFAULT_NAME): str})
        return self.async_show_form(
            step_id="confirm", data_schema=schema, errors=errors,
            description_placeholders={"unit": " ".join(unit[i:i + 4] for i in range(0, 16, 4)),
                                      "vehicle": self._base.rsplit("/", 1)[1],
                                      "role": self._setup.get("r", "?"), "why": self._why})

    async def _pair(self) -> str | None:
        """Enrol with the code's MAC (+ the hash of our own password); then wait for the login the server makes for it.
        A persistent session (a private client id per flow): an answer that comes after a wait is kept by the broker and
        read FIRST by the retry, so nothing is sent twice. None = paired, else an error key."""
        setup, dev = self._setup, self._device
        assert dev is not None
        session = BrokerSession(self.hass, setup["h"], setup["p"], setup["u"], setup["pw"],
                                client_id=self._enrol_cid if self._asks_login else self._client_id, clean=False)
        try:
            await session.connect()
        except SessionError as err:
            _LOGGER.warning("enrol: broker %s:%s — %s", setup["h"], setup["p"], err)
            return str(err)
        try:
            # the enrol-only login may read only …/e2e/enrol/+; a full account reads both
            topics = ([dev.enrol_topic] if self._asks_login else []) + ([] if self._enrol_login else [dev.rsp_topic])
            for topic in topics:
                if not await session.subscribe(topic):
                    _LOGGER.warning("enrol: the broker refused the subscription to %s (its ACL for this login)", topic)
                    return "rsp_topic_denied"
            if self._sent and (got := await self._answers(session, 2)) is not None:
                return self._settle(got)             # the broker kept what came after the last wait
            if not self._enrolled:
                session.publish(dev.req_topic, dev.enrol_car(bytes.fromhex(setup["secret"]),
                                                             acct=self._acct if self._asks_login else None))
                self._sent = True
                _LOGGER.info("enrolling as device %s (%s) on T-Box %s%s", dev.dev, dev.name, dev.unit_id,
                             " with its own login" if self._asks_login else "")
                if (got := await self._answers(session, ENROL_WAIT_S, until_enrolled=True)) is not None:
                    return self._settle(got)
                if not self._enrolled:
                    _LOGGER.warning("enrol: no answer from T-Box %s within %s s", dev.unit_id, ENROL_WAIT_S)
                    return "no_answer"
            else:
                # paired, but the server's login was not confirmed: ask again — no new code needed
                session.publish(dev.req_topic, dev.command("acct.set", self._acct or {}, dev.next_ctr()))
                _LOGGER.info("acct.set for device %s on T-Box %s", dev.dev, dev.unit_id)
            wait = ACCT_WAIT_S if self._enrol_login else ACCT_FALLBACK_S
            if (got := await self._answers(session, wait)) is not None:
                return self._settle(got)
            _LOGGER.warning("enrol: device %s is paired, but no login from the server within %s s", dev.dev, wait)
            return self._settle("acct_pending")
        finally:
            await session.close()

    def _settle(self, got: str) -> str | None:
        """None = paired, else an error key. A device that IS paired but got no own login (none within the wait, refused,
        or not working yet) while the string carries a FULL account: paired on that account — the integration keeps the
        own-login material and asks again (acct.set) until the server confirms; then it switches by itself. The
        enrol-only login cannot fall back: it reads no results."""
        if got in ("acct_pending", "acct_failed", "login_check") and self._enrolled and not self._enrol_login:
            self._own_pending = True
            _LOGGER.warning("device %s paired on the string's login %s (own login: %s %s) — Home Assistant asks again",
                            self._device.dev if self._device else "?", self._setup["u"], got, self._why)
            return None
        return got or None

    async def _answers(self, session: BrokerSession, seconds: float, until_enrolled: bool = False) -> str | None:
        """The unit's answers for up to `seconds`, each verified with the unit key BEFORE use: "" = paired (with the own
        login confirmed and tried, where one is asked for), an error key, or None = nothing decisive yet.
        `until_enrolled`: stop at `enrolled` when a login is still to come, so that the wait for the server's login is
        counted from there (a notice already queued behind it is read first by the next wait)."""
        dev = self._device
        assert dev is not None
        async for topic, payload in session.messages(seconds):
            try:
                body = dev.answer(json.loads(payload))
            except (ValueError, TypeError, AttributeError, e2e.E2EError) as err:
                _LOGGER.warning("an answer on our topic that is not from T-Box %s — ignored (%s)", dev.unit_id, err)
                continue
            kind = body.get("t")
            if kind == "refused" and body.get("what") == "enrol":
                self._why = str(body.get("why"))
                _LOGGER.warning("T-Box %s refused the enrolment: %s", dev.unit_id, self._why)
                return _ENROL_ERRORS.get(self._why, "enrol_refused")
            if kind == "enrolled":
                self._enrolled = True
                _LOGGER.info("enrolled: device %s, role %s, key epoch %s (answer on %s)", dev.dev, dev.role, dev.epoch,
                             topic.rsplit("/", 2)[-2])
                if topic != dev.enrol_topic:
                    return ""                        # older T-Box software ignores acct and answers on rsp/<dev>
                if until_enrolled:
                    return None                      # the server's login follows as an acct notice
                continue
            if kind == "result" and body.get("cmd") == "acct.set" and not body.get("ok"):
                self._why = str(body.get("err"))
                _LOGGER.warning("T-Box %s refused acct.set: %s", dev.unit_id, self._why)
                return "acct_failed"
            if kind == "acct":
                if body.get("ok") and body.get("user") == dev.user:
                    return await self._try_own_login()
                self._why = str(body.get("err"))
                _LOGGER.warning("the server did not make the login for device %s: %s", dev.dev, self._why)
                return "acct_failed"
        return None

    async def _try_own_login(self) -> str:
        """The server made <owner>.<device>: connect with it (the private client id, persistent — the integration continues this
        session) and subscribe the device's own result topic, before anything is stored. "" = works, else an error key."""
        setup, dev = self._setup, self._device
        assert dev is not None
        for attempt in range(3):
            if attempt:
                await asyncio.sleep(1)               # the broker reloads its files just before the notice
            session = BrokerSession(self.hass, setup["h"], setup["p"], dev.user, self._password,
                                    client_id=self._client_id, clean=False)
            try:
                await session.connect()
            except SessionError as err:
                self._why = str(err)
                continue
            try:
                if await session.subscribe(dev.rsp_topic):
                    self._own_login = True
                    _LOGGER.info("own login %s works (connect + %s)", dev.user, dev.rsp_topic)
                    return ""
                self._why = "rsp_topic_denied"
            finally:
                await session.close()
        _LOGGER.warning("the server's login %s does not work yet: %s", dev.user, self._why)
        return "login_check"

    def _finish(self, title: str) -> ConfigFlowResult:
        setup, dev = self._setup, self._device
        assert dev is not None
        user, password = (dev.user, self._password) if self._own_login else (setup["u"], setup["pw"])
        data = {CONF_MODE: MODE_E2E, CONF_HOST: setup["h"], CONF_PORT: setup["p"], CONF_USERNAME: user,
                CONF_PASSWORD: password, CONF_CLIENT_ID: self._client_id, CONF_OWNER: setup["o"],
                CONF_VEHICLE: self._base.rsplit("/", 1)[1], CONF_UNIT: dev.unit_id, CONF_DEVICE: dev.state()}
        if self._own_pending:
            data[CONF_OWN_LOGIN] = {"password": self._password, "acct": self._acct}
        if self.source == SOURCE_REAUTH:
            return self.async_update_reload_and_abort(self._get_reauth_entry(), data=data)
        if entry := self.hass.config_entries.async_entry_for_domain_unique_id(DOMAIN, self.unique_id or ""):
            # the same car again (HMAC → end-to-end after the claim, or a new pairing): same entry, same entity ids
            return self.async_update_reload_and_abort(entry, data=data, reason="paired_again")
        return self.async_create_entry(title=title, data=data)

    # ---- HMAC (developers: a T-Box without an owner) --------------------------------------------------------------------
    async def async_step_hmac(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            try:
                channel.parse_key(user_input[CONF_HMAC_KEY])
            except ValueError:
                errors[CONF_HMAC_KEY] = "invalid_key"
            if not errors:
                if err := await _check_login(user_input[CONF_HOST], user_input[CONF_PORT],
                                             user_input[CONF_USERNAME], user_input[CONF_PASSWORD]):
                    errors["base"] = err
            if not errors:
                await self.async_set_unique_id(f"{user_input[CONF_OWNER]}/{user_input[CONF_VEHICLE]}")
                self._abort_if_unique_id_configured()
                data = {**user_input, CONF_HMAC_KEY: user_input[CONF_HMAC_KEY].strip().lower(), CONF_MODE: MODE_HMAC}
                return self.async_create_entry(title=user_input[CONF_NAME], data=data)
        refill = {k: v for k, v in (user_input or {}).items() if k not in (CONF_PASSWORD, CONF_HMAC_KEY)}
        return self.async_show_form(step_id="hmac", errors=errors,
                                    data_schema=self.add_suggested_values_to_schema(SCHEMA, refill))

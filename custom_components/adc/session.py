"""A short broker session for the config flow (find the unit, enrol): paho in its own thread, messages handed to the event
loop through an asyncio queue, so nothing blocks Home Assistant. The long-running connection is client.py."""
from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
import secrets

import paho.mqtt.client as mqtt

from homeassistant.core import HomeAssistant
from homeassistant.util.ssl import get_default_context

_AUTH_CODES = (4, 5, 134, 135)          # MQTT 3.1.1 CONNACK 4/5 as paho 2 reports them (134/135) — and raw


class SessionError(Exception):
    """str() = a config-flow error key: invalid_auth or cannot_connect."""


class BrokerSession:
    """`client_id` + `clean=False` = a persistent session: the broker keeps what arrives for it while it is away (the
    enrolment uses the device's own client id, so the integration's later connection picks up a late answer)."""

    def __init__(self, hass: HomeAssistant, host: str, port: int, username: str, password: str,
                 client_id: str | None = None, clean: bool = True) -> None:
        self._hass = hass
        self._host, self._port = host, port
        self._queue: asyncio.Queue[tuple[str, bytes]] = asyncio.Queue()
        self._connected: asyncio.Future[bool] = hass.loop.create_future()
        self._subacks: dict[int, asyncio.Future[bool]] = {}
        self._mqtt = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2,
                                 client_id=client_id or "ha-adc-setup-" + secrets.token_hex(4),
                                 clean_session=clean, protocol=mqtt.MQTTv311)
        self._mqtt.username_pw_set(username, password)
        self._mqtt.tls_set_context(get_default_context())
        self._mqtt.on_connect = self._on_connect
        self._mqtt.on_connect_fail = self._on_connect_fail
        self._mqtt.on_subscribe = self._on_subscribe
        self._mqtt.on_message = self._on_message

    # ---- paho thread ---------------------------------------------------------------------------------------------
    def _on_connect(self, client, userdata, flags, reason_code, properties) -> None:
        if reason_code.is_failure:
            err = "invalid_auth" if reason_code.value in _AUTH_CODES else "cannot_connect"
            self._hass.loop.call_soon_threadsafe(self._set_connected, err)
        else:
            self._hass.loop.call_soon_threadsafe(self._set_connected, None)

    def _on_connect_fail(self, client, userdata) -> None:
        """DNS, TCP or TLS (a certificate not valid for the host) — fail at once instead of after the timeout."""
        self._hass.loop.call_soon_threadsafe(self._set_connected, "cannot_connect")

    def _on_subscribe(self, client, userdata, mid, reason_codes, properties) -> None:
        ok = not any(rc.is_failure for rc in reason_codes)
        self._hass.loop.call_soon_threadsafe(self._set_suback, mid, ok)

    def _on_message(self, client, userdata, msg) -> None:
        self._hass.loop.call_soon_threadsafe(self._queue.put_nowait, (msg.topic, msg.payload))

    # ---- event loop ----------------------------------------------------------------------------------------------
    def _set_connected(self, err: str | None) -> None:
        if not self._connected.done():
            if err:
                self._connected.set_exception(SessionError(err))
            else:
                self._connected.set_result(True)

    def _set_suback(self, mid: int, ok: bool) -> None:
        if (fut := self._subacks.get(mid)) is not None and not fut.done():
            fut.set_result(ok)

    async def connect(self, timeout: float = 15) -> None:
        self._mqtt.connect_async(self._host, self._port, keepalive=30)
        self._mqtt.loop_start()
        try:
            await asyncio.wait_for(asyncio.shield(self._connected), timeout)
        except TimeoutError as err:
            await self.close()
            raise SessionError("cannot_connect") from err
        except SessionError:
            await self.close()
            raise

    async def subscribe(self, topic: str, timeout: float = 10) -> bool:
        """True once the broker GRANTED it; a refusal (SUBACK 0x80, e.g. the login's ACL) or no SUBACK = False.
        The future is registered before the loop can run the SUBACK callback, so there is no race."""
        rc, mid = self._mqtt.subscribe(topic, qos=1)
        if rc != mqtt.MQTT_ERR_SUCCESS or mid is None:
            return False
        fut: asyncio.Future[bool] = self._hass.loop.create_future()
        self._subacks[mid] = fut
        try:
            return await asyncio.wait_for(fut, timeout)
        except TimeoutError:
            return False
        finally:
            self._subacks.pop(mid, None)

    def publish(self, topic: str, payload: str) -> None:
        self._mqtt.publish(topic, payload.encode(), qos=1)

    async def messages(self, seconds: float) -> AsyncIterator[tuple[str, bytes]]:
        """Every message until `seconds` have passed (retained ones come right after the SUBACK)."""
        loop = asyncio.get_running_loop()
        end = loop.time() + seconds
        while (left := end - loop.time()) > 0:
            try:
                yield await asyncio.wait_for(self._queue.get(), left)
            except TimeoutError:
                return

    async def close(self) -> None:
        def _stop() -> None:
            self._mqtt.disconnect()
            self._mqtt.loop_stop()
        await self._hass.async_add_executor_job(_stop)

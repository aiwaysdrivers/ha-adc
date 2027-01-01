"""ADC (AiwaysDriversCommunity) — Aiways cars whose T-Box runs the community's ADC software, reached over the community's
MQTT broker.

Two modes, chosen by the config flow:
* end-to-end: this Home Assistant is an enrolled device of the T-Box — set up with ONE short code from the car; every
  command is signed with its own key. A T-Box that has an owner accepts commands only this way.
* HMAC (developers): commands signed with the car's shared command key — for a T-Box that has no owner yet.
"""
from __future__ import annotations

from datetime import datetime
import hashlib
from pathlib import Path

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry, ConfigEntryState
from homeassistant.const import CONF_HOST, CONF_PASSWORD, CONF_PORT, CONF_USERNAME, Platform
from homeassistant.core import HomeAssistant, ServiceCall, ServiceResponse, SupportsResponse, callback
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
import homeassistant.helpers.config_validation as cv
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.typing import ConfigType
from homeassistant.util import dt as dt_util

from . import channel, controls, e2e, vehicle
from .client import AdcClient
from .const import (
    CONF_CLIENT_ID,
    CONF_DEVICE,
    CONF_HMAC_KEY,
    CONF_MODE,
    CONF_OWN_LOGIN,
    CONF_OWNER,
    CONF_VEHICLE,
    DOMAIN,
    ISSUE_CAR_LEFT,
    ISSUE_LOGIN_REFUSED,
    ISSUE_POSITION_OFF,
    ISSUE_RESET_PENDING,
    MODE_E2E,
    SIGNAL_STATE,
)

PLATFORMS = [Platform.BINARY_SENSOR, Platform.BUTTON, Platform.CLIMATE, Platform.DEVICE_TRACKER,
             Platform.NUMBER, Platform.SELECT, Platform.SENSOR]
# the dashboard card shipped with the integration (www/adc-car-card.js + the car pictures), served at this path
CARD_URL = "/adc_static"
CARD_JS = "adc-car-card.js"
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)
ATTR_ENTRY = "config_entry_id"

type AdcConfigEntry = ConfigEntry[AdcClient]

_ENTRY = {vol.Optional(ATTR_ENTRY): cv.string}
_TEMP = vol.All(vol.Coerce(float), vol.Range(min=16, max=32))
SERVICES = {
    # service: (schema, builder → (cmd, request))
    "precon_start": (vol.Schema({**_ENTRY, vol.Optional("temperature"): _TEMP,
                                 vol.Optional("minutes", default=10): vol.All(vol.Coerce(int), vol.Range(min=1, max=10)),
                                 vol.Optional("seat_level"): vol.All(vol.Coerce(int), vol.Range(min=1, max=3)),
                                 vol.Optional("seat_driver", default=False): cv.boolean,
                                 vol.Optional("seat_passenger", default=False): cv.boolean}),
                     lambda d: ("precon.start", {
                         "minutes": d["minutes"],
                         **({"climate": d["temperature"]} if "temperature" in d else {}),
                         **({"seats": {"level": d["seat_level"], "driver": d["seat_driver"],
                                       "passenger": d["seat_passenger"]}} if "seat_level" in d else {})})),
    "precon_stop": (vol.Schema(_ENTRY), lambda d: ("precon.stop", {})),
    # a step into our own running session; the car cannot confirm the seats
    "seat_set": (vol.Schema({**_ENTRY, vol.Required("seat_level"): vol.All(vol.Coerce(int), vol.Range(min=1, max=3)),
                             vol.Optional("seat_driver", default=True): cv.boolean,
                             vol.Optional("seat_passenger", default=False): cv.boolean}),
                 lambda d: ("seat.set", {"level": d["seat_level"], "driver": d["seat_driver"],
                                         "passenger": d["seat_passenger"]})),
    # the T-Box wants the seats named; default both
    "seat_off": (vol.Schema({**_ENTRY, vol.Optional("seat_driver", default=True): cv.boolean,
                             vol.Optional("seat_passenger", default=True): cv.boolean}),
                 lambda d: ("seat.off", {"driver": d["seat_driver"], "passenger": d["seat_passenger"]})),
    "climate_set": (vol.Schema({**_ENTRY, vol.Required("temperature"): _TEMP}),
                    lambda d: ("climate.set", {"setpoint": d["temperature"]})),
    "hv_topup": (vol.Schema({**_ENTRY, vol.Required("minutes"): vol.All(vol.Coerce(int), vol.Range(min=1, max=30))}),
                 lambda d: ("hv.topup", {"minutes": d["minutes"]})),
    "body_command": (vol.Schema({**_ENTRY, vol.Required("command"): vol.In(channel.BODY_CMDS)}),
                     lambda d: (d["command"], {})),
    "status": (vol.Schema(_ENTRY), lambda d: ("status", {})),
}


def _when(hass: HomeAssistant, t: datetime | None) -> str:
    """A time in a repair text: Home Assistant's time zone, written like the ADC app writes it (German 12.12.2026 17:00,
    else 2026-12-12 17:00); "?" when the unit did not say."""
    if t is None:
        return "?"
    german = (hass.config.language or "").lower().startswith("de")
    return dt_util.as_local(t).strftime("%d.%m.%Y %H:%M" if german else "%Y-%m-%d %H:%M")


def _client(hass: HomeAssistant, call: ServiceCall) -> AdcClient:
    loaded = [e for e in hass.config_entries.async_entries(DOMAIN) if e.state is ConfigEntryState.LOADED]
    if ATTR_ENTRY in call.data:
        loaded = [e for e in loaded if e.entry_id == call.data[ATTR_ENTRY]]
    if len(loaded) != 1:
        raise ServiceValidationError(
            "no loaded ADC car" if not loaded else f"{len(loaded)} cars loaded — give {ATTR_ENTRY}")
    return loaded[0].runtime_data


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Register the services once; each call picks its car."""
    for name, (schema, build) in SERVICES.items():
        async def handle(call: ServiceCall, build=build) -> ServiceResponse:
            client = _client(hass, call)
            cmd, req = build(call.data)
            try:
                rid = await client.async_send(cmd, req)
            except ValueError as err:
                raise ServiceValidationError(f"{cmd}: {err}") from err
            except ConnectionError as err:
                raise HomeAssistantError(f"{cmd}: {err}") from err
            return {"id": rid, "cmd": cmd}
        hass.services.async_register(DOMAIN, name, handle, schema=schema, supports_response=SupportsResponse.OPTIONAL)
    await _register_card(hass)
    return True


async def _register_card(hass: HomeAssistant) -> None:
    """Serve the card (custom:adc-car-card) and load it on every dashboard — no resource to add by hand. Skipped where
    Home Assistant runs without its web server (tests)."""
    if getattr(hass, "http", None) is None:
        return
    from homeassistant.components.frontend import add_extra_js_url
    from homeassistant.components.http import StaticPathConfig

    www = Path(__file__).parent / "www"
    # the browser caches /adc_static for a long time: the URL carries the card's content hash, so a changed card is
    # loaded at once after an update (a version alone would miss a card changed without a version bump)
    digest = await hass.async_add_executor_job(lambda: hashlib.sha256((www / CARD_JS).read_bytes()).hexdigest()[:12])
    await hass.http.async_register_static_paths([StaticPathConfig(CARD_URL, str(www), cache_headers=True)])
    add_extra_js_url(hass, f"{CARD_URL}/{CARD_JS}?v={digest}")


async def async_setup_entry(hass: HomeAssistant, entry: AdcConfigEntry) -> bool:
    d = entry.data
    login = (hass, entry.entry_id, d[CONF_HOST], d[CONF_PORT], d[CONF_USERNAME], d[CONF_PASSWORD])

    @callback
    def login_refused(refused: bool) -> None:
        """The server refuses this Home Assistant's login (client.py: LOGIN_GONE_S in a row). Most likely the car's
        connected services were reset or it was released (a sale): the server then removes this device's login with the
        car's, and nothing reaches HA any more — not even the car's "offline" (see client._handle_refused). An
        error, not a warning: nothing works until the car is paired again. Gone when the login works again."""
        issue = ISSUE_LOGIN_REFUSED.format(entry.entry_id)
        if refused:
            if ir.async_get(hass).async_get_issue(DOMAIN, ISSUE_CAR_LEFT.format(entry.entry_id)) is not None:
                return                               # the car said it left: that repair already says what to do
            ir.async_create_issue(hass, DOMAIN, issue, is_fixable=False, is_persistent=False,
                                  severity=ir.IssueSeverity.ERROR, translation_key="login_refused",
                                  translation_placeholders={"name": entry.title})
        else:
            ir.async_delete_issue(hass, DOMAIN, issue)

    if d.get(CONF_MODE) == MODE_E2E:
        device = e2e.Device(**d[CONF_DEVICE])

        @callback
        def own_login(user: str, password: str) -> None:
            """The server's login for this device works — it replaces the setup string's account."""
            data = {k: v for k, v in entry.data.items() if k != CONF_OWN_LOGIN}
            hass.config_entries.async_update_entry(entry, data={**data, CONF_USERNAME: user, CONF_PASSWORD: password})
            hass.config_entries.async_schedule_reload(entry.entry_id)

        @callback
        def pos_shared(shared: bool) -> None:
            """The repair "position sharing is off — switch it on …", until a position comes. Who does not want to share
            ignores it; HA keeps that across restarts (the issue id stays the same)."""
            issue = ISSUE_POSITION_OFF.format(entry.entry_id)
            if shared:
                ir.async_delete_issue(hass, DOMAIN, issue)
            else:
                ir.async_create_issue(hass, DOMAIN, issue, is_fixable=False, is_persistent=False,
                                      severity=ir.IssueSeverity.WARNING, translation_key="position_off",
                                      translation_placeholders={"name": entry.title})

        client = AdcClient(*login, device.base, device=device, client_id=d.get(CONF_CLIENT_ID),
                           own_login=d.get(CONF_OWN_LOGIN), on_own_login=own_login,
                           on_revoked=lambda: entry.async_start_reauth(hass), on_pos_shared=pos_shared,
                           on_login_refused=login_refused)
    else:
        client = AdcClient(*login, f"oa/v1/{d[CONF_OWNER]}/{d[CONF_VEHICLE]}",
                           key=channel.parse_key(d[CONF_HMAC_KEY]), on_login_refused=login_refused)

    @callback
    def reset_notice() -> None:
        """A reset asked for at the car drops every device — this Home Assistant too — 72 h later, unless an owner device
        cancels it in the ADC app (HA cannot). The app shows it only when it is opened; HA says it as a repair, so an
        owner who mostly looks at Home Assistant learns of it in time. Gone when the state's `reset` is null again
        (cancelled); a state without the key (older T-Box software, no state yet) leaves it as it is.
        And the car LEAVING (client.left: it cleared its retained state right before its wipe): HA is no longer paired —
        said as a PERSISTENT repair (the cleared state cannot be seen again after a restart); the waiting reset has run
        and the cleared position is no "sharing off", so both of those go. A state again = back.
        Every state message comes here — the issue registry only stores and announces a change."""
        left = ISSUE_CAR_LEFT.format(entry.entry_id)
        if client.left:
            ir.async_create_issue(hass, DOMAIN, left, is_fixable=False, is_persistent=True,
                                  severity=ir.IssueSeverity.WARNING, translation_key="car_left",
                                  translation_placeholders={"name": entry.title})
            ir.async_delete_issue(hass, DOMAIN, ISSUE_RESET_PENDING.format(entry.entry_id))
            ir.async_delete_issue(hass, DOMAIN, ISSUE_POSITION_OFF.format(entry.entry_id))
            return
        if isinstance(client.vstate, dict):
            ir.async_delete_issue(hass, DOMAIN, left)
        waiting, until, at = vehicle.reset_block(client.vstate)
        issue = ISSUE_RESET_PENDING.format(entry.entry_id)
        if waiting:
            ir.async_create_issue(hass, DOMAIN, issue, is_fixable=False, is_persistent=False,
                                  severity=ir.IssueSeverity.WARNING, translation_key="reset_pending",
                                  translation_placeholders={"name": entry.title, "until": _when(hass, until),
                                                            "requested": _when(hass, at)})
        elif waiting is False:
            ir.async_delete_issue(hass, DOMAIN, issue)

    # before the start: the retained state may come at once
    entry.async_on_unload(async_dispatcher_connect(hass, SIGNAL_STATE.format(entry.entry_id), reset_notice))
    await client.async_start()
    entry.runtime_data = client
    controls.settings(client)                   # the precondition settings the control entities share
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    client.ready()
    return True


async def async_unload_entry(hass: HomeAssistant, entry: AdcConfigEntry) -> bool:
    unloaded = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unloaded:
        await entry.runtime_data.async_stop()
    return unloaded


async def async_remove_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """The car is gone from Home Assistant: so are its hints."""
    ir.async_delete_issue(hass, DOMAIN, ISSUE_POSITION_OFF.format(entry.entry_id))
    ir.async_delete_issue(hass, DOMAIN, ISSUE_RESET_PENDING.format(entry.entry_id))
    ir.async_delete_issue(hass, DOMAIN, ISSUE_LOGIN_REFUSED.format(entry.entry_id))
    ir.async_delete_issue(hass, DOMAIN, ISSUE_CAR_LEFT.format(entry.entry_id))

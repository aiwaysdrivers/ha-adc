"""What the integration adds to Home Assistant's user interface, all by itself: ONE interface for the car, as the page "Aiways U5" in
the menu on the left and as a dashboard card.

* The page (www/adc-u5.js, custom element adc-u5-panel) is a custom panel: Home Assistant loads its script when the page is
  opened, so it also works in a browser tab that was open before the integration was installed.
* The card (custom:adc-u5-card, the same script) needs that script on every page. Home Assistant puts it there only when the page is
  loaded: a tab that was open before needs one reload before a dashboard can show the card (or a visit to our page).
* The card of ADC 0.5 and 0.6 (custom:adc-car-card) is no longer offered, but still there for a dashboard that uses it.
* Everything is there with the first car and gone with the last one. Reloading a car (its login changes, it is paired again) leaves
  it alone: whoever looks at the page right then stays on it.
* dvbhannes's add-on, whose interface this is, beside ours would be a second one, with a schedule of its own that starts the car a
  second time: a repair says how to remove it. Nothing of his is touched.
"""
from __future__ import annotations

import hashlib
import logging
from pathlib import Path

from homeassistant.components import frontend, panel_custom
from homeassistant.components.http import StaticPathConfig
from homeassistant.config_entries import SIGNAL_CONFIG_ENTRY_CHANGED, ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import device_registry as dr, issue_registry as ir
from homeassistant.helpers.dispatcher import async_dispatcher_connect

from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)
WWW = Path(__file__).parent / "www"
STATIC_URL = "/adc_static"                  # the old card and the car pictures
CARD_JS = "adc-car-card.js"
PAGE_JS = "adc-u5.js"
# the page's address is the integration's name: a dashboard's own address always has a dash in it, so none can be in the way
PANEL_PATH = DOMAIN
PANEL_ELEMENT = "adc-u5-panel"
PANEL_TITLE = "Aiways U5"
PANEL_ICON = "mdi:car-electric"
HIS_DOMAIN = "u5_climate"                   # "Aiways U5 Klima & Dashboard"
ISSUE_TWO = "two_interfaces"
_DATA = f"{DOMAIN}_ui"                      # {"card": url, "page": url}


def _digest() -> str:
    h = hashlib.sha256()
    for path in sorted(WWW.glob("*.js")):
        h.update(path.read_bytes())
    return h.hexdigest()[:12]


async def async_serve(hass: HomeAssistant) -> None:
    """Once per start: serve the files. The browser keeps them for a month, so the scripts' address carries their content's
    hash: changed ones are loaded at once after an update. For the page it is part of the PATH, so the file it imports
    (adc-u5-texts.js) gets a new address, too."""
    digest = await hass.async_add_executor_job(_digest)
    page = f"/adc_page/{digest}"
    await hass.http.async_register_static_paths([
        StaticPathConfig(STATIC_URL, str(WWW), cache_headers=True),
        StaticPathConfig(page, str(WWW), cache_headers=True)])
    hass.data[_DATA] = {"card": f"{STATIC_URL}/{CARD_JS}?v={digest}", "page": f"{page}/{PAGE_JS}"}


def _cars(hass: HomeAssistant, domain: str) -> list[ConfigEntry]:
    return hass.config_entries.async_entries(domain, include_ignore=False, include_disabled=False)


@callback
def async_watch_his(hass: HomeAssistant) -> None:
    """Once per start: say it whenever his add-on and a car of ours are set up at the same time, and stop when one is gone."""
    @callback
    def check(_change: str | None = None, entry: ConfigEntry | None = None) -> None:
        if entry is not None and entry.domain not in (DOMAIN, HIS_DOMAIN):
            return
        if _cars(hass, HIS_DOMAIN) and _cars(hass, DOMAIN):
            ir.async_create_issue(hass, DOMAIN, ISSUE_TWO, is_fixable=False, is_persistent=False, severity=ir.IssueSeverity.WARNING,
                                  translation_key=ISSUE_TWO)
        else:
            ir.async_delete_issue(hass, DOMAIN, ISSUE_TWO)

    async_dispatcher_connect(hass, SIGNAL_CONFIG_ENTRY_CHANGED, check)
    check()


async def async_show(hass: HomeAssistant) -> None:
    """A car is set up: the menu entry and the card, unless they are there already."""
    data = hass.data[_DATA]
    for url in data.values():
        frontend.add_extra_js_url(hass, url)         # a set: adding twice is no harm
    if frontend.async_panel_exists(hass, PANEL_PATH):
        return
    await panel_custom.async_register_panel(
        hass, frontend_url_path=PANEL_PATH, webcomponent_name=PANEL_ELEMENT, sidebar_title=PANEL_TITLE,
        sidebar_icon=PANEL_ICON, module_url=data["page"], require_admin=False)


@callback
def async_hide(hass: HomeAssistant, gone: ConfigEntry) -> None:
    """`gone` was removed or switched off: take everything away if it was the last car."""
    if any(e.entry_id != gone.entry_id for e in _cars(hass, DOMAIN)):
        return
    if frontend.async_panel_exists(hass, PANEL_PATH):
        frontend.async_remove_panel(hass, PANEL_PATH)
        for url in hass.data[_DATA].values():
            frontend.remove_extra_js_url(hass, url)


@callback
def device_id(hass: HomeAssistant, entry: ConfigEntry) -> str | None:
    """The car's device: every entry has exactly one. (Asked this way in every version since 2026.7; the registry's other ways
    to get from one to the other are deprecated in 2026.12.)"""
    devices = dr.async_entries_for_config_entry(dr.async_get(hass), entry.entry_id)
    return devices[0].id if devices else None


def page_url(hass: HomeAssistant, entry: ConfigEntry) -> str:
    """The page, opened on this car."""
    device = device_id(hass, entry)
    return f"/{PANEL_PATH}/{device}" if device else f"/{PANEL_PATH}"

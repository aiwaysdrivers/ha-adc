"""The 12 V warning: dvbhannes's levels, said once to the chosen phone, with every report of the car, over a restart."""
from __future__ import annotations

from datetime import UTC, datetime, timedelta
import re

import pytest
from pytest_homeassistant_custom_component.common import async_fire_time_changed, async_mock_service

from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util

from custom_components.adc import battery, words
from test_ha_client import paho  # noqa: F401  (the fixture)
from test_ha_page import car, now_ms  # noqa: F401  (the fixture)

PHONE = "mobile_app_pixel_7"
LIMITS = {"critical": 12.2, "warning": 12.5, "recovery": 12.6}


def test_the_levels() -> None:
    """dvbhannes's own test sequence."""
    level, said = "normal", []
    for v in (12.5, 12.49, 12.22, float("nan"), -1, 12.2, 12.19, 12, 12.3, 12.6, 12.61, 13):
        if (new := battery.next_level(v, level, LIMITS)) != level:
            level = new
            said.append(level)
    assert said == ["warning", "critical", "normal"]
    assert battery.next_level(12.1, "critical", LIMITS) == "critical" == battery.next_level(12.1, "normal", LIMITS)
    assert battery.next_level(12.51, "normal", {**LIMITS, "warning": 12.55}) == "warning"


def test_the_limits_have_an_order() -> None:
    assert battery.valid(**LIMITS)
    for bad in ({"critical": 12.5}, {"warning": 12.6}, {"recovery": 12.4}, {"critical": 0}, {"recovery": 21}):
        assert not battery.valid(**{**LIMITS, **bad}), bad


async def reports(hass, state, *volts) -> None:
    for v in volts:
        await state({"utc_ms": now_ms(), "power": 1, "battery_mv": v, "pm": {"mcu_status_age_s": 0}})
        await hass.async_block_till_done()


async def test_off_until_a_phone_is_chosen(hass: HomeAssistant, car, caplog) -> None:  # noqa: F811
    calls = async_mock_service(hass, "notify", PHONE)
    caplog.set_level("INFO", "custom_components.adc")
    _, entry, state, page = car
    await reports(hass, state, 11000)
    assert calls == [] and battery.settings(entry)["notify"] == "off"
    assert "12 V" not in caplog.text                                     # nothing to do, nothing to say
    assert (await page.call("adc/battery/save", notify=PHONE, **LIMITS))["success"]
    assert len(calls) == 1                                               # the last value is looked at right away
    assert (await page.call("adc/battery/save", notify="off", **LIMITS))["success"]
    await reports(hass, state, 13000, 11000)
    assert len(calls) == 1


async def test_said_once_per_level_and_in_words(hass: HomeAssistant, car) -> None:  # noqa: F811
    calls = async_mock_service(hass, "notify", PHONE)
    hass.config.language = "de"
    _, entry, state, page = car
    er.async_get(hass).async_update_entity("sensor.my_u5_12v_voltage", new_entity_id="sensor.batterie")      # renamed: no matter
    await page.call("adc/battery/save", notify=PHONE, **LIMITS)
    await reports(hass, state, 12830, 12500, 12410, 12390, 12450, None, 12100, 12000, 12300, 12600, 12710)
    assert [c.data["message"].split(",")[0] for c in calls] == ["Spannung niedrig: 12", "Spannung kritisch: 12",
                                                                "Spannung wieder in Ordnung: 12"]
    first = calls[0].data
    assert first["title"] == "My U5: 12-V-Batterie"
    assert re.fullmatch(r"Spannung niedrig: 12,41 V, gemessen \d\d:\d\d", first["message"])
    device = page.device
    assert first["data"] == {"priority": "high", "ttl": 0, "tag": f"adc_12v_{entry.entry_id}", "url": f"/adc/{device}",
                             "clickAction": f"/adc/{device}"}
    hass.config.language = "pt"                                          # a language without texts: English
    await reports(hass, state, 12400)
    assert calls[-1].data["message"].startswith("Voltage low: 12.40 V, measured ")


async def test_an_old_value_says_from_when_it_is(hass: HomeAssistant, car) -> None:  # noqa: F811
    """The car sleeps: its last report is days old, and its controller had stopped measuring before that."""
    calls = async_mock_service(hass, "notify", PHONE)
    _, _, state, page = car
    await page.call("adc/battery/save", notify=PHONE, **LIMITS)
    await state({"utc_ms": now_ms() - 2 * 86400_000, "power": 1, "battery_mv": 12100, "pm": {"mcu_status_age_s": 3600}})
    await hass.async_block_till_done()
    at = dt_util.now() - timedelta(days=2, hours=1)
    assert f"measured {at:%Y-%m-%d %H}:" in calls[0].data["message"]


async def test_kept_over_a_restart_and_told_again_to_another_phone(hass: HomeAssistant, car) -> None:  # noqa: F811
    calls, other = async_mock_service(hass, "notify", PHONE), async_mock_service(hass, "notify", "mobile_app_new")
    _, entry, state, page = car
    await page.call("adc/battery/save", notify=PHONE, **LIMITS)
    await reports(hass, state, 12100)
    assert len(calls) == 1
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    await reports(hass, state, 12050, 12100)
    assert len(calls) == 1                                               # said before the restart
    await page.call("adc/battery/save", notify="mobile_app_new", **LIMITS)
    assert len(other) == 1 and len(calls) == 1
    await reports(hass, state, 12700)
    assert "back to normal" in other[-1].data["message"]


async def test_switched_off_and_on_again_it_starts_from_the_beginning(hass: HomeAssistant, car, hass_storage) -> None:  # noqa: F811
    calls = async_mock_service(hass, "notify", PHONE)
    _, entry, state, page = car
    await page.call("adc/battery/save", notify=PHONE, **LIMITS)
    await reports(hass, state, 12400)
    await page.call("adc/battery/save", notify="off", **LIMITS)
    assert hass_storage[f"adc.{entry.entry_id}.battery"]["data"] == {}   # not remembered over a restart either
    await reports(hass, state, 12800, 12450)
    assert len(calls) == 1
    await page.call("adc/battery/save", notify=PHONE, **LIMITS)
    assert len(calls) == 2 and "Voltage low: 12.45 V" in calls[1].data["message"]


@pytest.mark.parametrize("fails", [True, False])
async def test_a_phone_that_cannot_be_reached_is_told_later(hass: HomeAssistant, car, caplog, fails) -> None:  # noqa: F811
    """After a start the car reports before the phone's notify action is there; or sending fails. Not lost: 5 minutes later."""
    _, entry, state, page = car
    first = async_mock_service(hass, "notify", PHONE, raise_exception=HomeAssistantError("no internet") if fails else None)
    await page.call("adc/battery/save", notify=PHONE, **LIMITS)
    if not fails:
        hass.services.async_remove("notify", PHONE)
    await reports(hass, state, 12100)
    assert len(first) == (1 if fails else 0)
    assert bool([r for r in caplog.records if r.levelname == "ERROR"]) is fails          # not there yet is no fault
    calls = async_mock_service(hass, "notify", PHONE)
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(minutes=5, seconds=1))
    await hass.async_block_till_done()
    assert len(calls) == 1 and "critical" in calls[0].data["message"]


async def test_what_cannot_be_saved(hass: HomeAssistant, car) -> None:  # noqa: F811
    async_mock_service(hass, "notify", PHONE)
    async_mock_service(hass, "notify", "everybody")
    _, entry, _, page = car
    assert (await page.call("adc/battery/save", notify=PHONE, **{**LIMITS, "warning": 12.1}))["error"]["code"] == "limits"
    for who in ("mobile_app_gone", "everybody"):
        assert (await page.call("adc/battery/save", notify=who, **LIMITS))["error"]["code"] == "no_phone"
    assert "battery" not in entry.options


def test_numbers_as_each_language_writes_them() -> None:
    assert [words.volts(12.4, x) for x in ("de", "en", "he")] == ["12,40 V", "12.40 V", "\u206612.40 V\u2069"]


async def test_times_as_each_language_writes_them(hass: HomeAssistant) -> None:
    await hass.config.async_set_time_zone("Europe/Berlin")
    then, short, now = datetime(2026, 12, 12, 16, 5, tzinfo=UTC), {}, {}
    for hass.config.language in ("de", "da", "fr", "he", "nl", "sl", "en", "pt"):
        short[hass.config.language] = words.when_short(hass, then)
        now[hass.config.language] = words.when_short(hass, dt_util.utcnow())
    assert short == {"de": "12.12.2026 17:05", "da": "12.12.2026 kl. 17.05", "fr": "12/12/2026 17:05", "he": "12.12.2026 17:05",
                     "nl": "12-12-2026 17:05", "sl": "12. 12. 2026 17:05", "en": "2026-12-12 17:05", "pt": "2026-12-12 17:05"}
    assert re.fullmatch(r"kl\. \d\d\.\d\d", now["da"]) and re.fullmatch(r"\d\d:\d\d", now["de"])
    assert words.when(hass, None) == "?"


def test_all_seven_languages() -> None:
    assert set(battery._TEXT) == {"de", "en", "da", "nl", "fr", "he", "sl"}
    for lang, t in battery._TEXT.items():
        assert set(t) == {"title", "warning", "critical", "normal"}, lang
        assert "{car}" in t["title"] and all("{volts}" in t[k] and "{time}" in t[k] for k in ("warning", "critical", "normal")), lang

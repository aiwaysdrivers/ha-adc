"""Why a start did not succeed: the words for the unit's reasons, and the attribute the card reads."""
from __future__ import annotations

import pytest

from homeassistant.core import HomeAssistant
from homeassistant.helpers.dispatcher import async_dispatcher_send

from custom_components.adc import reasons
from custom_components.adc.const import SIGNAL_RESULT
from test_ha_client import paho  # noqa: F401  (the fixture)
from test_ha_controls import ASLEEP, setup_car

RESULT = "sensor.my_u5_precon_result"


@pytest.mark.parametrize(("reason", "extra", "unlocked", "want"), [
    ("not_locked", {}, False, "Auto nicht verriegelt"),
    ("not_confirmed", {}, True, "Vom Auto nicht angenommen – zuletzt entriegelt"),
    ("not_confirmed", {}, False, "Vom Auto nicht angenommen"),
    ("not_confirmed", {}, None, "Vom Auto nicht angenommen – oft nicht verriegelt"),
    ("start_failed", {}, None, "Start nicht gesendet – bitte erneut versuchen"),
    ("bcm_refused", {"bcm_fail_text": "brake is pressed"}, False, "Vom Auto abgelehnt: brake is pressed"),
    ("refused: DriverOn", {}, False, "Fahrzeug an"),
    ('refused: Fault("BMS", 2)', {}, False, "Störung am Auto"),
    ("busy_hold", {}, False, "T-Box beschäftigt"),
    ("something_new", {}, False, "something_new"),
])
def test_words(reason, extra, unlocked, want) -> None:
    r = {"result": "failed", "cmd": "precon.start", "reason": reason, **extra}
    assert reasons.text(r, "de", unlocked) == want


def test_no_words_for_a_success_or_a_pending_answer() -> None:
    assert reasons.text({"result": "done", "reason": "handed_over: DriverOn"}, "de") is None
    assert reasons.text({"result": "accepted", "reason": None}, "de") is None
    assert reasons.text({"result": "sent"}, "de") is None
    assert reasons.text({"result": "sent", "reason": "no answer within 30 s"}, "en") == "No answer from the car"


def test_translated_reasons() -> None:
    for words in reasons._TEXT.values():
        assert words.keys() == reasons._TEXT["en"].keys()
    result = {"result": "refused", "reason": "not_locked"}
    assert reasons.text(result, "da-DK") == "Bilen er ikke låst"
    assert reasons.text(result, "fr") == "Car not locked"


async def test_attribute_and_cleared_by_the_next(hass: HomeAssistant, paho) -> None:  # noqa: F811
    """Unlocked, then asleep (lock no longer reported), the start ends not_confirmed."""
    hass.config.language = "de"
    _, entry, state = await setup_car(hass, paho)
    await state({"utc_ms": 1, "bus_asleep": False, "power": 1, "body": {"locked": False}})
    await state({**ASLEEP, "utc_ms": 2, "body": {"locked": None}})

    async def result(**r):
        async_dispatcher_send(hass, SIGNAL_RESULT.format(entry.entry_id, "precon"), {"cmd": "precon.start", **r})
        await hass.async_block_till_done()
        return hass.states.get(RESULT)
    st = await result(result="failed", reason="not_confirmed")
    assert st.state == "failed"
    assert st.attributes["reason"] == "not_confirmed"
    assert st.attributes["reason_text"] == "Vom Auto nicht angenommen – zuletzt entriegelt"
    assert "reason_text" not in (await result(result="accepted", reason=None)).attributes

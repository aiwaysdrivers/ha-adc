"""The car's controls as entities (climate, number, select, button) in Home Assistant's own test harness,
through the same fake paho + fake unit as test_ha_client.py: what each entity sends to the unit, the precondition gate's
refusal, which entities start disabled, and that settings survive a reload."""
from __future__ import annotations

import json

import pytest
import voluptuous as vol
from pytest_homeassistant_custom_component.common import MockConfigEntry

from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import entity_registry as er
from homeassistant.util.unit_system import US_CUSTOMARY_SYSTEM

from custom_components.adc.const import DOMAIN
from fake_unit import FakeUnit
from test_ha_client import BASE, OWNER, enrolled, paho  # noqa: F401  (paho = the fixture)

CAR = "my_u5"
ASLEEP = {"utc_ms": 1, "bus_asleep": True, "power": 1, "climate": {"cabin_c": 8, "running": 0}}
SESSION = {"utc_ms": 2, "bus_asleep": False, "power": 1, "session": {"kind": "precon"}, "remote": 1,
           "climate": {"cabin_c": 12, "running": 1}}


async def setup_car(hass: HomeAssistant, paho, allow: list[str] | None = None):  # noqa: F811
    unit = FakeUnit(BASE, None)
    if allow is not None:
        unit.allow = allow
    dv = enrolled(unit)
    paho.unit = unit
    entry = MockConfigEntry(domain=DOMAIN, title="My U5", unique_id=f"{OWNER}/car1", data={
        "mode": "e2e", "host": "broker.example", "port": 8884, "username": "u", "password": "p", "owner": OWNER,
        "vehicle": "car1", "unit": unit.id, "device": dv.state()})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    async def state(st: dict) -> None:
        paho.last.deliver(f"{BASE}/state", json.dumps(st))
        await hass.async_block_till_done()
    return unit, entry, state


def sent(unit: FakeUnit, cmd: str) -> list[dict]:
    """The args of every `cmd` the unit received (fake_unit logs "<cmd> <args> by <dev> ctr <n>")."""
    out = []
    for line in unit.log:
        if line.startswith(cmd + " {"):
            out.append(json.loads(line[len(cmd) + 1:line.index(" by ")]))
    return out


async def enable(hass: HomeAssistant, entry, *entity_ids: str) -> None:
    reg = er.async_get(hass)
    for eid in entity_ids:
        reg.async_update_entity(eid, disabled_by=None)
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()


async def test_entities_and_defaults(hass: HomeAssistant, paho) -> None:  # noqa: F811
    """Precondition + duration + flash are on; what a car may not allow (horn) or not have (seat heating) starts
    disabled."""
    unit, entry, state = await setup_car(hass, paho)
    reg = er.async_get(hass)
    enabled = {f"climate.{CAR}_precon", f"number.{CAR}_precon_minutes", f"button.{CAR}_flash"}
    disabled = {f"button.{CAR}_horn", f"select.{CAR}_precon_seats", f"number.{CAR}_precon_seat_level"}
    for eid in enabled:
        assert reg.async_get(eid).disabled_by is None, eid
        assert hass.states.get(eid) is not None, eid
    for eid in disabled:
        assert reg.async_get(eid).disabled_by is er.RegistryEntryDisabler.INTEGRATION, eid
        assert hass.states.get(eid) is None, eid
    c = hass.states.get(f"climate.{CAR}_precon")
    assert c.state == "off" and c.attributes["temperature"] == 21 and c.attributes["minutes"] == 10
    assert c.attributes["min_temp"] == 16 and c.attributes["max_temp"] == 32
    assert c.attributes["precon_status"] == "unbekannt"
    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_invalid_seat_action_is_translatable(hass: HomeAssistant, paho) -> None:  # noqa: F811
    unit, entry, _ = await setup_car(hass, paho)
    with pytest.raises(ServiceValidationError) as err:
        await hass.services.async_call(DOMAIN, "seat_off", {"seat_driver": False, "seat_passenger": False}, blocking=True)
    assert err.value.translation_key == "no_seat"
    assert not sent(unit, "seat.off")
    await hass.config_entries.async_unload(entry.entry_id)


async def test_precon_gate_refuses_with_the_reason(hass: HomeAssistant, paho) -> None:  # noqa: F811
    """Never start what the car cannot accept — the reason in HA's language, nothing sent."""
    hass.config.language = "de"
    unit, entry, state = await setup_car(hass, paho)
    eid = f"climate.{CAR}_precon"
    with pytest.raises(ServiceValidationError) as err:                 # no state yet
        await hass.services.async_call("climate", "turn_on", {"entity_id": eid}, blocking=True)
    assert err.value.translation_key == "precon_not_ready"
    assert err.value.translation_placeholders == {"status": "Unbekannt"}
    await state({"utc_ms": 1, "power": 3})                              # the car is on
    with pytest.raises(ServiceValidationError) as err:
        await hass.services.async_call("climate", "set_hvac_mode", {"entity_id": eid, "hvac_mode": "heat_cool"},
                                       blocking=True)
    assert err.value.translation_placeholders == {"status": "Fahrzeug an"}
    assert hass.states.get(eid).attributes["precon_status"] == "fahrzeug_an"
    await state({"utc_ms": 2, "power": 1, "gear_raw": 1, "body": {"locked": False}})   # off, but not locked
    with pytest.raises(ServiceValidationError) as err:
        await hass.services.async_call("climate", "turn_on", {"entity_id": eid}, blocking=True)
    assert err.value.translation_placeholders == {"status": "Nicht verriegelt"}
    assert sent(unit, "precon.start") == []
    await state({"utc_ms": 3, "power": 1, "gear_raw": 1, "body": {"locked": True}})    # locked: it goes out
    await hass.services.async_call("climate", "turn_on", {"entity_id": eid}, blocking=True)
    assert len(sent(unit, "precon.start")) == 1
    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_start_uses_the_settings_and_a_session_shows_on(hass: HomeAssistant, paho) -> None:  # noqa: F811
    unit, entry, state = await setup_car(hass, paho)
    eid = f"climate.{CAR}_precon"
    await state(ASLEEP)                                                 # asleep = ready (the T-Box wakes the car)
    assert hass.states.get(eid).attributes["precon_status"] == "bereit"
    await hass.services.async_call("number", "set_value", {"entity_id": f"number.{CAR}_precon_minutes", "value": 5},
                                   blocking=True)
    await hass.services.async_call("climate", "set_temperature", {"entity_id": eid, "temperature": 23.3},
                                   blocking=True)
    assert sent(unit, "climate.set") == []                              # not running: only remembered
    assert hass.states.get(eid).attributes["temperature"] == 23.5       # rounded to the 0.5 step
    await hass.services.async_call("climate", "turn_on", {"entity_id": eid}, blocking=True)
    assert sent(unit, "precon.start") == [{"minutes": 5, "climate": 23.5}]
    assert hass.states.get(eid).state == "off"                          # the CAR decides: no session reported yet

    await state(SESSION)
    s = hass.states.get(eid)
    assert s.state == "heat_cool" and s.attributes["hvac_action"] == "heating"
    assert s.attributes["current_temperature"] == 12
    await hass.services.async_call("climate", "set_temperature", {"entity_id": eid, "temperature": 20},
                                   blocking=True)
    assert sent(unit, "climate.set") == [{"setpoint": 20.0}]             # running: sent at once
    await hass.services.async_call("climate", "turn_off", {"entity_id": eid}, blocking=True)
    assert sent(unit, "precon.stop") == [{}]

    # settings survive a reload (restore)
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    s = hass.states.get(eid)
    assert s.attributes["temperature"] == 20 and s.attributes["minutes"] == 5
    assert hass.states.get(f"number.{CAR}_precon_minutes").state == "5"
    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_fahrenheit_target_survives_reload(hass: HomeAssistant, paho) -> None:  # noqa: F811
    hass.config.units = US_CUSTOMARY_SYSTEM
    _, entry, _ = await setup_car(hass, paho)
    eid = f"climate.{CAR}_precon"
    await hass.services.async_call("climate", "set_temperature", {"entity_id": eid, "temperature": 72.5}, blocking=True)
    assert hass.states.get(eid).attributes["temperature"] == 72.5
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert hass.states.get(eid).attributes["temperature"] == 72.5
    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_a_restored_fahrenheit_target_is_half_a_degree_celsius_again(hass: HomeAssistant, paho) -> None:  # noqa: F811
    """21.5 °C is shown as 70.5 °F. Read back it is 21.39, and the car takes half degrees only."""
    hass.config.units = US_CUSTOMARY_SYSTEM
    unit, entry, state = await setup_car(hass, paho)
    eid = f"climate.{CAR}_precon"
    await hass.services.async_call("climate", "set_temperature", {"entity_id": eid, "temperature": 70.7}, blocking=True)
    assert hass.states.get(eid).attributes["temperature"] == 70.5
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    paho.last.deliver(f"{BASE}/availability", "online")
    await state({"power": 1, "bus_asleep": False, "gear_raw": 1, "body": {"locked": True}})
    await hass.services.async_call("climate", "turn_on", {"entity_id": eid}, blocking=True)
    assert sent(unit, "precon.start")[0]["climate"] == 21.5
    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_seat_heating(hass: HomeAssistant, paho) -> None:  # noqa: F811
    unit, entry, state = await setup_car(hass, paho, allow=["precon.start", "precon.stop", "seat.set", "seat.off"])
    await enable(hass, entry, f"select.{CAR}_precon_seats", f"number.{CAR}_precon_seat_level")
    sel, lvl = f"select.{CAR}_precon_seats", f"number.{CAR}_precon_seat_level"
    assert hass.states.get(sel).state == "off" and hass.states.get(lvl).state == "1"
    await state(ASLEEP)
    await hass.services.async_call("number", "set_value", {"entity_id": lvl, "value": 3}, blocking=True)
    await hass.services.async_call("select", "select_option", {"entity_id": sel, "option": "both"}, blocking=True)
    assert sent(unit, "seat.set") == []                                 # not running: for the next start
    await hass.services.async_call("climate", "turn_on", {"entity_id": f"climate.{CAR}_precon"}, blocking=True)
    assert sent(unit, "precon.start") == [
        {"minutes": 10, "climate": 21.0, "seats": {"level": 3, "driver": True, "passenger": True}}]
    await state(SESSION)
    # both → driver while running: the passenger seat off (a stop, names the seat), then the driver's on
    await hass.services.async_call("select", "select_option", {"entity_id": sel, "option": "driver"}, blocking=True)
    assert sent(unit, "seat.off") == [{"driver": False, "passenger": True}]
    assert sent(unit, "seat.set") == [{"level": 3, "driver": True, "passenger": False}]
    await hass.services.async_call("select", "select_option", {"entity_id": sel, "option": "off"}, blocking=True)
    assert sent(unit, "seat.off")[-1] == {"driver": True, "passenger": False}
    assert len(sent(unit, "seat.set")) == 1                             # nothing to switch on
    # the action adc.seat_off: both seats unless told otherwise 
    await hass.services.async_call(DOMAIN, "seat_off", {}, blocking=True)
    assert sent(unit, "seat.off")[-1] == {"driver": True, "passenger": True}
    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_buttons(hass: HomeAssistant, paho) -> None:  # noqa: F811
    unit, entry, state = await setup_car(hass, paho, allow=["flash", "horn"])
    await hass.services.async_call("button", "press", {"entity_id": f"button.{CAR}_flash"}, blocking=True)
    assert sent(unit, "flash") == [{}]
    await enable(hass, entry, f"button.{CAR}_horn")
    await hass.services.async_call("button", "press", {"entity_id": f"button.{CAR}_horn"}, blocking=True)
    assert sent(unit, "horn") == [{}]
    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_nothing_opens_or_locks_the_car(hass: HomeAssistant, paho) -> None:  # noqa: F811
    """No entity and no action for doors, windows, tailgate or lock — even when the T-Box would take the command."""
    names = ("doors.lock", "doors.unlock", "trunk.unlock", "windows.open", "windows.close", "sunroof.set")
    unit, entry, state = await setup_car(hass, paho, allow=list(names))
    assert {e.domain for e in er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id)} == {
        "binary_sensor", "button", "climate", "device_tracker", "number", "select", "sensor"}
    before = list(unit.log)
    for cmd in names:
        with pytest.raises(vol.Invalid):
            await hass.services.async_call(DOMAIN, "body_command", {"command": cmd}, blocking=True)
        with pytest.raises(ValueError):
            await entry.runtime_data.async_send(cmd, {})
    assert unit.log == before
    assert await hass.config_entries.async_unload(entry.entry_id)

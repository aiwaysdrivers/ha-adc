"""vehicle.py against a made-up <base>/state. Run: python3 tests/test_vehicle.py"""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "custom_components", "adc"))
import vehicle  # noqa: E402

ST = {"utc_ms": 1796600000000, "battery_mv": 12840, "bus_asleep": True, "power": 0,
      "climate": {"running": 0, "fan_level": 0, "setpoint_c_x10": 215, "cabin_c": 8.3, "outside_c": 2.5},
      "hv_soc_low": 0, "range_km": 312.4, "hv_battery": {"soh_pct": 97},
      "tpms": {"fl": {"press_bar": 2.31, "temp_c": 6, "press_sts": 0, "temp_sts": 0}, "fr": {"press_bar": None, "temp_c": None},
               "rl": {"press_bar": 2.29, "temp_c": 5}, "rr": {"press_bar": 2.3, "temp_c": 5}},
      "batt12": {"soc_pct": 81, "mv": 12830, "ma": -420, "soh": 90, "temp_c": 4, "quiescent_ma": 35},
      "charge": {"hv_connect": 0, "vcu_elec_mode": 0},
      "bms": {"soc": 64, "soc_real": 61, "pack_mv": 351234, "pack_ma": -1250, "cell_mv_min": 3651, "cell_mv_max": 3660,
              "cell_c_min": 3, "cell_c_max": 5, "age_s": 420},
      "speed_kmh": 0.0, "odometer_km": 41234, "modem": {"iccid": "SECRET", "csq": 20, "operator": "X"},
      "faults": {"bms": 0, "vcu": 0, "dcdc": None, "motor": 0}, "pm": {"tier": "dormant", "next_checkin_s": 600, "checkin_failures": 2, "checkins": 7, "mcu_mode": 2.0,
             "mcu_quiet": True, "mcu_wake_src": None, "mcu_setmode": 1},
      "tbox_backup": {"mv": 3830, "temp_c": 2, "ri_x1000": 290, "aged": False, "state": "good", "type": "pack", "on_backup": False},
      "body": {"locked": True, "windows_pct": [0, 0, None, 0], "sunroof_pct": 0,
               "ajar": {"fl": 0, "fr": 1, "rl": 0, "rr": 0, "hood": 0, "trunk": 0}}}

S = {f.key: f.conv(vehicle.get(ST, f.path)) for f in vehicle.SENSORS}
B = {k: c(vehicle.get(ST, p)) for k, _, p, _, c in vehicle.BINARY}
fails = 0
def check(name, got, want):
    global fails
    ok = got == want
    fails += not ok
    print(("ok  " if ok else "FAIL"), name, got, "" if ok else f"(want {want})")

check("hv_soc", S["hv_soc"], 64.0); check("range", S["range"], 312.4); check("odometer", S["odometer"], 41234.0)
check("12v V", S["12v_voltage"], 12.84); check("12v A", S["12v_current"], -0.42)
check("pack V", S["hv_pack_voltage"], 351.2); check("pack A", S["hv_pack_current"], -1.25)
check("setpoint", S["climate_setpoint"], 21.5); check("outside", S["outside_temp"], 2.5)
check("tpms fl", S["tpms_fl"], 2.31); check("tpms fr null", S["tpms_fr"], None); check("window rl null", S["window_rl"], None)
check("locked → lock off", B["lock"], False); check("door fr open", B["door_fr"], True); check("door fl", B["door_fl"], False)
check("asleep → awake off", B["awake"], False); check("hv not connected", B["hv_connected"], False)
check("missing block", vehicle.get({}, "bms.soc"), None); check("bool not a number", vehicle._num(True), None)
check("avail online", vehicle.online_of(b"online"), True); check("avail offline", vehicle.online_of(b"offline"), False)
check("signal %", S["signal"], 65); check("tbox V", S["tbox_backup_voltage"], 3.83); check("tbox mode", S["tbox_mode"], "dormant")
check("ri", S["tbox_backup_ri"], 0.29); check("last update tz", S["last_update"].tzinfo is not None, True)
check("fault off", B["fault"], False); check("tpms ok", B["tpms_warn"], False); check("on backup", B["tbox_on_backup"], False)
check("csq 99 unknown", vehicle._csq_pct(99), None); check("no operator/iccid field", any(f.path in ("modem.operator", "modem.iccid") for f in vehicle.SENSORS), False)
check("asleep status", vehicle.vehicle_status(ST), "Schläft"); check("asleep precon", vehicle.precon_status(ST), "bereit")
check("session wins", vehicle.vehicle_status({**ST, "session": {"why": "x"}}), "Klimatisiert"); check("on precon", vehicle.precon_status({**ST, "bus_asleep": False, "power": 3}), "fahrzeug_an")
AWAKE = {**ST, "bus_asleep": False, "power": 1, "gear_raw": 1, "speed_kmh": 0, "hv_soc_low": 0, "bms": {**ST["bms"], "fault": 0}}
check("awake + locked = ready", vehicle.precon_status({**AWAKE, "body": {**ST["body"], "locked": True}}), "bereit")
check("awake + unlocked = not locked", vehicle.precon_status({**AWAKE, "body": {**ST["body"], "locked": False}}), "nicht_verriegelt")
check("awake, lock unknown = ready", vehicle.precon_status({**AWAKE, "body": {**ST["body"], "locked": None}}), "bereit")
check("asleep = ready, whatever the lock last said", vehicle.precon_status({**AWAKE, "bus_asleep": True, "body": {**ST["body"], "locked": False}}), "bereit")
check("a session on an unlocked car runs on", vehicle.precon_status({**AWAKE, "session": {"why": "x"}, "body": {**ST["body"], "locked": False}}), "laeuft")
check("the car on comes first", vehicle.precon_status({**AWAKE, "power": 3, "body": {**ST["body"], "locked": False}}), "fahrzeug_an")
check("charging", vehicle.vehicle_status({**ST, "charge": {"vcu_elec_mode": 4}}), "Lädt"); check("body moving", vehicle.body_status({**ST, "bus_asleep": False, "speed_kmh": 30}), "faehrt")
check("hv stand", vehicle.stand_hv(ST).timestamp(), 1796600000 - 420.0); check("no state", vehicle.vehicle_status(None), None)
check("vcu mode is an int (HA showed 0.0)", (S["vcu_elec_mode"], type(S["vcu_elec_mode"])), (0, int))
check("fan level int", type(S["fan_level"]), int); check("checkin failures int", (S["tbox_checkin_failures"], type(S["tbox_checkin_failures"])), (2, int))
check("int keeps null", vehicle._int(None), None); check("int not bool", vehicle._int(True), None)
check("mcu run mode int", (S["mcu_mode"], type(S["mcu_mode"])), (2, int)); check("checkins", S["tbox_checkins"], 7)
check("wake src null", S["mcu_wake_src"], None); check("mcu quiet", B["mcu_quiet"], True)
check("configured run mode int", (S["mcu_setmode"], type(S["mcu_setmode"])), (1, int))
check("configured run mode absent on older units", vehicle.get({"pm": {"mcu_mode": 0}}, "pm.mcu_setmode"), None)
# the reset of the connected services
AT = 1796832000000                                                          # 2026-12-09 16:00:00 UTC
WAIT = {"pending": True, "until_ms": AT + 72 * 3600 * 1000, "at_ms": AT}
check("reset: no key = an older unit (unknown)", (vehicle.reset_block(ST), B["reset_pending"]), ((None, None, None), None))
check("reset: null = none", vehicle.reset_pending({**ST, "reset": None}), False)
check("reset waiting", vehicle.reset_pending({**ST, "reset": WAIT}), True)
check("reset attrs", vehicle.reset_attrs({**ST, "reset": WAIT}),
      {"until": "2026-12-12T16:00:00+00:00", "requested": "2026-12-09T16:00:00+00:00"})
check("reset: pending false with a deadline = none", vehicle.reset_pending({**ST, "reset": {**WAIT, "pending": False}}),
      False)
check("reset: pending must be true itself", vehicle.reset_pending({**ST, "reset": {**WAIT, "pending": 1}}), False)
check("reset: no readable deadline = none",
      [vehicle.reset_pending({**ST, "reset": {**WAIT, "until_ms": v}}) for v in (None, 0, -1, "1", True, 1e20, float("nan"))],
      [False] * 7)
check("reset: asked-at missing", vehicle.reset_attrs({**ST, "reset": {"pending": True, "until_ms": AT}}),
      {"until": "2026-12-09T16:00:00+00:00"})
check("reset: none = no attrs", vehicle.reset_attrs({**ST, "reset": None}), {})
check("reset: no state", vehicle.reset_block(None), (None, None, None))
check("unique keys", len({f.key for f in vehicle.SENSORS}) + len({b[0] for b in vehicle.BINARY}),
      len(vehicle.SENSORS) + len(vehicle.BINARY))
print(f"{fails} failure(s)"); sys.exit(1 if fails else 0)

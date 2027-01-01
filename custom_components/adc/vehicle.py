"""The car's own state (`<base>/state`, retained JSON, the same object as a `status` answer's data.state) → entity
values. Free of Home Assistant imports so it can be tested on its own.

Most values are scaled by the T-Box (range_km, odometer_km, outside_c, tpms press_bar …); raw-only fields are converted here (mV → V, mA → A, x10 → °C).
Never log the raw payload: it may carry identifiers (modem block). The `modem` block is not exposed at all.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any, Callable


def get(state: dict | None, path: str) -> Any:
    """'bms.soc' / 'body.windows_pct.0' → the value, or None when any step is missing/null. '.' = the whole state."""
    if path == ".":
        return state
    cur: Any = state
    for part in path.split("."):
        if isinstance(cur, dict):
            cur = cur.get(part)
        elif isinstance(cur, list) and part.isdigit():
            i = int(part)
            cur = cur[i] if i < len(cur) else None
        else:
            return None
        if cur is None:
            return None
    return cur


def _num(v: Any) -> float | None:
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def _scale(f: float, nd: int) -> Callable[[Any], float | None]:
    return lambda v: None if (x := _num(v)) is None else round(x * f, nd)


def _ident(v: Any) -> float | None:
    return _num(v)


def _int(v: Any) -> int | None:
    """A raw integer (a code or a count, no unit): an int, so HA shows "4", not
    "4.0" (without a unit HA ignores the display precision)."""
    x = _num(v)
    return None if x is None else int(round(x))


def _str(v: Any) -> str | None:
    return v if isinstance(v, str) and v else None


def _utc_ms(v: Any) -> datetime | None:
    x = _num(v)
    return None if x is None else datetime.fromtimestamp(x / 1000, tz=timezone.utc)


def _in_s(v: Any) -> datetime | None:
    """`next_checkin_s` (seconds from now, at reception) → a timestamp."""
    x = _num(v)
    return None if x is None else (datetime.now(timezone.utc) + timedelta(seconds=x)).replace(microsecond=0)


def _csq_pct(v: Any) -> float | None:
    """3GPP CSQ 0–31 → %, 99 = unknown."""
    x = _num(v)
    return None if x is None or x > 31 else round(x * 100 / 31)


@dataclass(frozen=True)
class Field:
    key: str            # entity id suffix + unique id suffix
    name: str
    path: str
    unit: str | None = None
    device_class: str | None = None     # HA SensorDeviceClass value
    state_class: str | None = "measurement"
    conv: Callable[[Any], Any] = _ident
    icon: str | None = None
    diagnostic: bool = False


SENSORS: tuple[Field, ...] = (
    Field("hv_soc", "HV SoC", "bms.soc", "%", "battery"),
    Field("hv_soc_real", "HV SoC (real)", "bms.soc_real", "%", None, icon="mdi:battery-heart-variant", diagnostic=True),
    Field("range", "Range", "range_km", "km", "distance"),
    Field("odometer", "Odometer", "odometer_km", "km", "distance", "total_increasing"),
    Field("speed", "Speed", "speed_kmh", "km/h", "speed"),
    Field("hv_pack_voltage", "HV Pack Voltage", "bms.pack_mv", "V", "voltage", conv=_scale(0.001, 1), diagnostic=True),
    Field("hv_pack_current", "HV Pack Current", "bms.pack_ma", "A", "current", conv=_scale(0.001, 2), diagnostic=True),
    Field("hv_cell_min", "HV Cell Min", "bms.cell_mv_min", "mV", "voltage", diagnostic=True),
    Field("hv_cell_max", "HV Cell Max", "bms.cell_mv_max", "mV", "voltage", diagnostic=True),
    Field("hv_cell_temp_min", "HV Cell Temp Min", "bms.cell_c_min", "°C", "temperature", diagnostic=True),
    Field("hv_cell_temp_max", "HV Cell Temp Max", "bms.cell_c_max", "°C", "temperature", diagnostic=True),
    Field("hv_soh", "HV SoH", "hv_battery.soh_pct", "%", None, icon="mdi:battery-heart", diagnostic=True),
    Field("hv_data_age", "HV Data Age", "bms.age_s", "s", "duration", None, diagnostic=True),
    Field("12v_voltage", "12 V Voltage", "battery_mv", "V", "voltage", conv=_scale(0.001, 2)),
    Field("12v_voltage_ibs", "12 V Voltage (IBS)", "batt12.mv", "V", "voltage", conv=_scale(0.001, 2), diagnostic=True),
    Field("12v_current", "12 V Current", "batt12.ma", "A", "current", conv=_scale(0.001, 2), diagnostic=True),
    Field("12v_soc", "12 V SoC (IBS)", "batt12.soc_pct", "%", None, icon="mdi:car-battery", diagnostic=True),
    Field("12v_soh", "12 V SoH", "batt12.soh", "%", None, icon="mdi:car-battery", diagnostic=True),
    Field("12v_temp", "12 V Temperature", "batt12.temp_c", "°C", "temperature", diagnostic=True),
    Field("12v_quiescent", "12 V Quiescent Current", "batt12.quiescent_ma", "mA", "current", diagnostic=True),
    Field("cabin_temp", "Cabin Temperature", "climate.cabin_c", "°C", "temperature"),
    Field("outside_temp", "Outside Temperature", "climate.outside_c", "°C", "temperature"),
    Field("climate_setpoint", "Climate Setpoint", "climate.setpoint_c_x10", "°C", "temperature", None,
          conv=_scale(0.1, 1)),
    Field("fan_level", "Fan Level", "climate.fan_level", None, None, conv=_int, icon="mdi:fan"),
    Field("sunroof", "Sunroof", "body.sunroof_pct", "%", None, None, icon="mdi:car-select"),
    *(Field(f"window_{w}", f"Window {w.upper()}", f"body.windows_pct.{i}", "%", None, None, icon="mdi:car-door")
      for i, w in enumerate(("fl", "fr", "rl", "rr"))),
    *(Field(f"tpms_{w}", f"Tyre {w.upper()}", f"tpms.{w}.press_bar", "bar", "pressure") for w in ("fl", "fr", "rl", "rr")),
    *(Field(f"tpms_{w}_temp", f"Tyre {w.upper()} Temperature", f"tpms.{w}.temp_c", "°C", "temperature", diagnostic=True)
      for w in ("fl", "fr", "rl", "rr")),
    Field("vcu_elec_mode", "VCU Elec Mode", "charge.vcu_elec_mode", None, None, None, conv=_int, icon="mdi:car-cog",
          diagnostic=True),
    Field("dcdc_lv", "DC-DC LV", "charge.dcdc_lv", None, None, conv=_int, icon="mdi:current-dc", diagnostic=True),
    Field("ac_charge_connect", "AC Charge Connect (raw)", "hv_battery.ac_charge_connect", None, None, None,
          conv=_int, icon="mdi:ev-plug-type2", diagnostic=True),
    Field("signal", "Signal", "modem.csq", "%", None, conv=_csq_pct, icon="mdi:signal", diagnostic=True),
    Field("last_update", "Last Update", "utc_ms", None, "timestamp", None, conv=_utc_ms, diagnostic=True),
    Field("tbox_backup_voltage", "T-Box Backup Battery", "tbox_backup.mv", "V", "voltage", conv=_scale(0.001, 2),
          diagnostic=True),
    Field("tbox_backup_temp", "T-Box Backup Temperature", "tbox_backup.temp_c", "°C", "temperature", diagnostic=True),
    Field("tbox_backup_ri", "T-Box Backup Ri", "tbox_backup.ri_x1000", None, None, conv=_scale(0.001, 2),
          icon="mdi:omega", diagnostic=True),
    Field("tbox_backup_state", "T-Box Backup State", "tbox_backup.state", None, None, None, conv=_str,
          icon="mdi:battery-heart-variant", diagnostic=True),
    Field("tbox_backup_type", "T-Box Backup Type", "tbox_backup.type", None, None, None, conv=_str,
          icon="mdi:battery-unknown", diagnostic=True),
    Field("tbox_mode", "T-Box Mode", "pm.tier", None, None, None, conv=_str, icon="mdi:power-sleep", diagnostic=True),
    Field("tbox_next_checkin", "T-Box Next Check-in", "pm.next_checkin_s", None, "timestamp", None, conv=_in_s,
          diagnostic=True),
    Field("tbox_checkin_failures", "T-Box Check-in Failures", "pm.checkin_failures", None, None, "total_increasing",
          conv=_int, icon="mdi:alert-circle-outline", diagnostic=True),
    # raw values of the T-Box's power management, for support: mcu_mode = its controller's state right now (0 running,
    # 1 emergency, 2 listening; higher = asleep), mcu_setmode below = the mode it is set to. The check-in counter may start
    # over at a T-Box restart ⇒ no state class
    Field("tbox_checkins", "T-Box Check-ins", "pm.checkins", None, None, None, conv=_int, icon="mdi:counter",
          diagnostic=True),
    Field("mcu_mode", "MCU State (current, raw)", "pm.mcu_mode", None, None, None, conv=_int, icon="mdi:chip",
          diagnostic=True),
    # 0 running, 1 listening, 2 asleep, 3 automatic; unknown with older T-Box software
    Field("mcu_setmode", "MCU Run Mode (configured, raw)", "pm.mcu_setmode", None, None, None, conv=_int,
          icon="mdi:cog-outline", diagnostic=True),
    Field("mcu_wake_src", "MCU Wake Source (raw)", "pm.mcu_wake_src", None, None, None, conv=_int,
          icon="mdi:bell-ring-outline", diagnostic=True),
)


# ---- derived ----------------------------------------------------------------------------------------------------------
def _session(st: dict) -> bool:
    return st.get("session") is not None or st.get("remote") == 1


def _moving(st: dict) -> bool:
    s = _num(st.get("speed_kmh"))
    return s is not None and s > 0


def _not_in_p(st: dict) -> bool:
    g = _num(st.get("gear_raw"))
    return g is not None and g != 1


def vehicle_status(st: Any) -> str | None:
    if not isinstance(st, dict):
        return None
    if _session(st):
        return "Klimatisiert"
    if get(st, "charge.vcu_elec_mode") == 4:
        return "Lädt"
    if _moving(st):
        return "Fährt"
    if st.get("bus_asleep"):
        return "Schläft"
    if st.get("power") == 3:
        return "An"
    if st.get("power") == 1 and get(st, "hv_battery.ac_charge_connect") == 1:
        return "Angesteckt"
    if st.get("power") == 1:
        return "Geparkt"
    return "unbekannt"


def precon_status(st: Any) -> str | None:
    if not isinstance(st, dict):
        return None
    if _session(st):
        return "laeuft"
    if st.get("bus_asleep"):
        return "bereit"
    if st.get("power") == 3:
        return "fahrzeug_an"
    if _moving(st):
        return "faehrt"
    if _not_in_p(st):
        return "nicht_in_p"
    if get(st, "body.ajar.hood") == 1:
        return "motorhaube_offen"
    if st.get("hv_soc_low") == 1:
        return "soc_niedrig"
    f = _num(get(st, "bms.fault"))
    if f is not None and f > 0:
        return "bms_fehler"
    # The car takes a remote start only while locked (its alarm armed); the start on an unlocked car fails.
    # Unknown (asleep, just woken) = no statement; the T-Box reports every lock change at once.
    if get(st, "body.locked") is False:
        return "nicht_verriegelt"
    if st.get("power") == 1:
        return "bereit"
    return "unbekannt"


def body_status(st: Any) -> str | None:
    if not isinstance(st, dict):
        return None
    if _session(st):
        return "session"
    if st.get("bus_asleep"):
        return "bereit"
    if st.get("power") == 3:
        return "fahrzeug_an"
    if _moving(st):
        return "faehrt"
    if _not_in_p(st):
        return "nicht_in_p"
    if st.get("power") == 1:
        return "bereit"
    return "unbekannt"


def stand_12v(st: Any) -> datetime | None:
    """When battery_mv was measured: utc_ms − pm.mcu_status_age_s (the MCU status freezes while it sleeps)."""
    if not isinstance(st, dict) or st.get("battery_mv") is None or _num(st.get("utc_ms")) is None:
        return None
    age = _num(get(st, "pm.mcu_status_age_s")) or 0
    return datetime.fromtimestamp(st["utc_ms"] / 1000 - age, tz=timezone.utc).replace(microsecond=0)


def stand_hv(st: Any) -> datetime | None:
    """When the BMS values were read: utc_ms − bms.age_s."""
    age, utc = _num(get(st, "bms.age_s")), _num(get(st, "utc_ms"))
    if age is None or utc is None:
        return None
    return datetime.fromtimestamp(utc // 1000 - age, tz=timezone.utc)


DERIVED: tuple[Field, ...] = (
    Field("vehicle_status", "Vehicle Status", ".", None, None, None, conv=vehicle_status, icon="mdi:car-info"),
    Field("precon_status", "Precon Status", ".", None, None, None, conv=precon_status, icon="mdi:air-conditioner"),
    Field("body_status", "Body Status", ".", None, None, None, conv=body_status, icon="mdi:car-door"),
    Field("12v_stand", "12 V Measured", ".", None, "timestamp", None, conv=stand_12v, diagnostic=True),
    Field("hv_stand", "HV Measured", ".", None, "timestamp", None, conv=stand_hv, diagnostic=True),
)
SENSORS = SENSORS + DERIVED


def _flag(test: Callable[[float], bool]) -> Callable[[Any], bool | None]:
    return lambda v: None if (x := _num(v)) is None else test(x)


def _bool(v: Any) -> bool | None:
    return v if isinstance(v, bool) else None


def _not(v: Any) -> bool | None:
    return (not v) if isinstance(v, bool) else None


def _any_nonzero(v: Any) -> bool | None:
    """faults {bms, vcu, dcdc, motor}: on when any reported value is non-zero; None when none is reported."""
    if not isinstance(v, dict):
        return None
    vals = [x for x in (_num(y) for y in v.values()) if x is not None]
    return None if not vals else any(x != 0 for x in vals)


def _tpms_warn(v: Any) -> bool | None:
    """tpms {fl: {press_sts, temp_sts}, …}: on when any status is non-zero (taken as: 0 = ok)."""
    if not isinstance(v, dict):
        return None
    vals = [x for w in v.values() if isinstance(w, dict)
            for x in (_num(w.get("press_sts")), _num(w.get("temp_sts"))) if x is not None]
    return None if not vals else any(x != 0 for x in vals)


# ---- the reset of the connected services --------------------------------------------------------------------------------
_EPOCH = datetime(1970, 1, 1, tzinfo=timezone.utc)
_MS_MAX = 253_402_300_799_999           # 9999-12-31 23:59:59.999 UTC — a datetime holds nothing later


def _ms_time(v: Any) -> datetime | None:
    """UTC ms → an aware datetime; None for anything that is not a readable time (null, ≤ 0, NaN, out of range)."""
    x = _num(v)
    return None if x is None or not 0 < x <= _MS_MAX else _EPOCH + timedelta(milliseconds=x)


def reset_block(st: Any) -> tuple[bool | None, datetime | None, datetime | None]:
    """The state's `reset` → (waiting, until, asked at). A reset asked for at the car (switched on, with the key) waits 72 h
    on a car with an owner; then the T-Box drops EVERY device — this Home Assistant too — and its history, unless an OWNER
    device cancels it in the ADC app (HA cannot).
    * `"reset": null` = nothing waits — a real "no", NOT "asleep";
    * waiting only with `pending: true` AND a readable deadline (`pending: false` = none even with a deadline);
    * no `reset` key = older T-Box software → (None, None, None): unknown, the entity keeps what it had."""
    if not isinstance(st, dict) or "reset" not in st:
        return None, None, None
    r = st["reset"]
    if not isinstance(r, dict) or r.get("pending") is not True or (until := _ms_time(r.get("until_ms"))) is None:
        return False, None, None
    return True, until, _ms_time(r.get("at_ms"))


def reset_pending(st: Any) -> bool | None:
    return reset_block(st)[0]


def reset_attrs(st: Any) -> dict[str, str]:
    """While a reset waits: `until` (when it runs) and `requested` (when it was asked for at the car), ISO 8601 UTC."""
    _waiting, until, at = reset_block(st)
    if until is None:
        return {}
    return {"until": until.isoformat(timespec="seconds"),
            **({"requested": at.isoformat(timespec="seconds")} if at is not None else {})}


# (key, name, path, device_class, conv → True = "on"). HA's lock class: on = UNLOCKED.
BINARY: tuple[tuple[str, str, str, str | None, Callable[[Any], bool | None]], ...] = (
    ("lock", "Lock", "body.locked", "lock", _not),
    *((f"door_{d}", f"Door {d.upper()}", f"body.ajar.{d}", "door", _flag(lambda x: x == 1))  # 1 = open
      for d in ("fl", "fr", "rl", "rr")),
    ("hood", "Bonnet", "body.ajar.hood", "door", _flag(lambda x: x == 1)),
    ("trunk", "Tailgate", "body.ajar.trunk", "door", _flag(lambda x: x == 1)),
    ("awake", "Bus Awake", "bus_asleep", None, _not),
    ("hv_connected", "HV Connected", "charge.hv_connect", "power", _flag(lambda x: x > 1)),
    ("climate_running", "Climate Running", "climate.running", "running", _flag(lambda x: x == 1)),
    ("hv_soc_low", "HV SoC Low", "hv_soc_low", "battery", _flag(lambda x: x != 0)),
    ("fault", "Fault", "faults", "problem", _any_nonzero),
    ("plug", "Charge Cable", "hv_battery.ac_charge_connect", "plug", _flag(lambda x: x > 0)),       # taken as: plugged in
    ("tpms_warn", "Tyre Warning", "tpms", "problem", _tpms_warn),
    ("quiescent_over", "Quiescent Current Over Limit", "batt12.quiescent_over", "problem", _flag(lambda x: x != 0)),
    ("tbox_on_backup", "T-Box On Backup Power", "tbox_backup.on_backup", "problem", _bool),
    ("mcu_quiet", "MCU Quiet", "pm.mcu_quiet", None, _bool),                                      # diagnostic
    # the whole state ("."): a missing key must stay unknown, a null must be "off" (reset_block)
    ("reset_pending", "Connected Services Reset Requested", ".", None, reset_pending),
)
BINARY_DIAGNOSTIC = frozenset({"mcu_quiet"})
BINARY_ICON = {"reset_pending": "mdi:lock-reset"}                          # no device class fits
BINARY_ATTRS: dict[str, Callable[[Any], dict[str, Any]]] = {"reset_pending": reset_attrs}   # from the same value as conv


def online_of(payload: bytes | str) -> bool | None:
    """`<base>/availability` → True/False, None when unknown."""
    t = (payload.decode("utf-8", "replace") if isinstance(payload, bytes) else payload).strip().lower()
    if t in ("online", "1", "true", "on"):
        return True
    if t in ("offline", "0", "false", "off", ""):
        return False
    return None

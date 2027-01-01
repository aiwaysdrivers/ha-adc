#!/usr/bin/env python3
"""Write the "entity" sections of custom_components/adc/translations/{en,de}.json — the entity names (and the states
that have keys) for Home Assistant's own translation mechanism (translation_key = the entity id suffix, so ids and raw
states never change with the language). English = the names in the code (vehicle.py Field.name / BINARY); German = the
table below. Everything else in the two files (config flow, services, issues) is edited by hand.

Run after adding a field:  python3 tools/gen_translations.py   (refuses when a German name is missing)
tests/test_ha_translations.py checks the result."""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent.parent
ADC = ROOT / "custom_components" / "adc"

# the integration's own entities (not in vehicle.py)
OWN_SENSORS = {"precon_result": "Precon Result", "body_result": "Body Result", "status_result": "Status Result"}
OWN_BINARY = {"broker": "Broker", "online": "Online"}
TRACKER = {"position": "Position"}
# the controls: climate, number, select, button
CLIMATE = {"precon": "Preconditioning"}
NUMBERS = {"precon_minutes": "Precon Duration", "precon_seat_level": "Precon Seat Heating Level"}
SELECTS = {"precon_seats": "Precon Seat Heating"}
BUTTONS = {"flash": "Flash Lights", "horn": "Horn"}

DE = {
    # sensor
    "precon_result": "Vorklimatisierung – Ergebnis", "body_result": "Karosserie – Ergebnis",
    "status_result": "Statusabfrage – Ergebnis",
    "hv_soc": "HV-Ladestand", "hv_soc_real": "HV-Ladestand (real)", "range": "Reichweite", "odometer": "Kilometerstand",
    "speed": "Geschwindigkeit", "hv_pack_voltage": "HV-Batteriespannung", "hv_pack_current": "HV-Batteriestrom",
    "hv_cell_min": "HV-Zellspannung min.", "hv_cell_max": "HV-Zellspannung max.",
    "hv_cell_temp_min": "HV-Zelltemperatur min.", "hv_cell_temp_max": "HV-Zelltemperatur max.",
    "hv_soh": "HV-Batteriezustand (SoH)", "hv_data_age": "HV-Datenalter",
    "12v_voltage": "12-V-Spannung", "12v_voltage_ibs": "12-V-Spannung (IBS)", "12v_current": "12-V-Strom",
    "12v_soc": "12-V-Ladestand (IBS)", "12v_soh": "12-V-Batteriezustand (SoH)", "12v_temp": "12-V-Batterietemperatur",
    "12v_quiescent": "12-V-Ruhestrom", "cabin_temp": "Innentemperatur", "outside_temp": "Außentemperatur",
    "climate_setpoint": "Klima-Solltemperatur", "fan_level": "Gebläsestufe", "sunroof": "Schiebedach",
    "window_fl": "Fenster vorne links", "window_fr": "Fenster vorne rechts",
    "window_rl": "Fenster hinten links", "window_rr": "Fenster hinten rechts",
    "tpms_fl": "Reifendruck vorne links", "tpms_fr": "Reifendruck vorne rechts",
    "tpms_rl": "Reifendruck hinten links", "tpms_rr": "Reifendruck hinten rechts",
    "tpms_fl_temp": "Reifentemperatur vorne links", "tpms_fr_temp": "Reifentemperatur vorne rechts",
    "tpms_rl_temp": "Reifentemperatur hinten links", "tpms_rr_temp": "Reifentemperatur hinten rechts",
    "vcu_elec_mode": "VCU-Modus", "dcdc_lv": "DC/DC LV", "ac_charge_connect": "AC-Ladeanschluss (roh)",
    "signal": "Mobilfunksignal", "last_update": "Letzte Aktualisierung",
    "tbox_backup_voltage": "T-Box-Pufferakku", "tbox_backup_temp": "T-Box-Pufferakku Temperatur",
    "tbox_backup_ri": "T-Box-Pufferakku Innenwiderstand", "tbox_backup_state": "T-Box-Pufferakku Zustand",
    "tbox_backup_type": "T-Box-Pufferakku Typ", "tbox_mode": "T-Box-Modus",
    "tbox_next_checkin": "T-Box nächster Check-in", "tbox_checkin_failures": "T-Box Check-in-Fehler",
    "tbox_checkins": "T-Box Check-ins", "mcu_mode": "MCU-Zustand (aktuell, roh)",
    "mcu_setmode": "MCU-Betriebsart (eingestellt, roh)", "mcu_wake_src": "MCU-Weckquelle (roh)",
    "mcu_quiet": "MCU still",
    "vehicle_status": "Fahrzeugstatus", "precon_status": "Vorklimatisierung – Status",
    "body_status": "Karosserie – Status", "12v_stand": "12 V gemessen", "hv_stand": "HV gemessen",
    # binary_sensor
    "broker": "Broker", "online": "Online", "lock": "Schloss",
    "door_fl": "Tür vorne links", "door_fr": "Tür vorne rechts", "door_rl": "Tür hinten links",
    "door_rr": "Tür hinten rechts", "hood": "Motorhaube", "trunk": "Heckklappe", "awake": "Fahrzeugbus wach",
    "hv_connected": "HV verbunden", "climate_running": "Klimaanlage läuft", "hv_soc_low": "HV-Ladestand niedrig",
    "fault": "Störung", "plug": "Ladekabel", "tpms_warn": "Reifenwarnung",
    "quiescent_over": "Ruhestrom über Grenzwert", "tbox_on_backup": "T-Box auf Pufferakku",
    "reset_pending": "Zurücksetzen der vernetzten Dienste angefordert",
    # device_tracker
    "position": "Position",
    # controls
    "precon": "Vorklimatisierung", "precon_minutes": "Vorklimatisierung Dauer",
    "precon_seat_level": "Vorklimatisierung Sitzheizung Stufe", "precon_seats": "Vorklimatisierung Sitzheizung",
    "flash": "Licht blinken", "horn": "Hupe",
}

# raw state → shown text, for the sensors whose states are keys (vehicle_status says "Schläft" etc. itself — its raw
# values are what dashboards compare, and are no valid translation keys)
_RESULT = {"en": {"sent": "Sent", "accepted": "Accepted", "done": "Done", "refused": "Refused", "failed": "Failed"},
           "de": {"sent": "Gesendet", "accepted": "Angenommen", "done": "Erledigt", "refused": "Abgelehnt",
                  "failed": "Fehlgeschlagen"}}
_GATE = {"en": {"bereit": "Ready", "fahrzeug_an": "Car on", "faehrt": "Driving", "nicht_in_p": "Not in P",
                "unbekannt": "Unknown"},
         "de": {"bereit": "Bereit", "fahrzeug_an": "Fahrzeug an", "faehrt": "Fährt", "nicht_in_p": "Nicht in P",
                "unbekannt": "Unbekannt"}}
STATES = {
    "precon_result": _RESULT, "body_result": _RESULT, "status_result": _RESULT,
    "precon_status": {"en": {**_GATE["en"], "laeuft": "Running", "motorhaube_offen": "Bonnet open",
                             "soc_niedrig": "SoC too low", "bms_fehler": "Battery fault",
                             "nicht_verriegelt": "Not locked"},
                      "de": {**_GATE["de"], "laeuft": "Läuft", "motorhaube_offen": "Motorhaube offen",
                             "soc_niedrig": "Ladestand zu niedrig", "bms_fehler": "Batteriefehler",
                             "nicht_verriegelt": "Nicht verriegelt"}},
    "body_status": {"en": {**_GATE["en"], "session": "Session running"},
                    "de": {**_GATE["de"], "session": "Sitzung läuft"}},
    "position": {"en": {"driving": "Driving"}, "de": {"driving": "Unterwegs"}},   # device_tracker DRIVING
    # "… angefordert: Ja" reads better than "An" (no device class fits a reset that waits)
    "reset_pending": {"en": {"on": "Yes", "off": "No"}, "de": {"on": "Ja", "off": "Nein"}},
    "precon_seats": {"en": {"off": "Off", "driver": "Driver", "passenger": "Passenger", "both": "Both"},
                     "de": {"off": "Aus", "driver": "Fahrer", "passenger": "Beifahrer", "both": "Beide"}},
}


def load_vehicle():
    spec = importlib.util.spec_from_file_location("adc_vehicle", ADC / "vehicle.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules["adc_vehicle"] = mod          # dataclasses look the module up while the class is made
    spec.loader.exec_module(mod)
    return mod


def english() -> dict[str, dict[str, str]]:
    v = load_vehicle()
    return {"sensor": {**OWN_SENSORS, **{f.key: f.name for f in v.SENSORS}},
            "binary_sensor": {**OWN_BINARY, **{b[0]: b[1] for b in v.BINARY}},
            "device_tracker": dict(TRACKER), "climate": dict(CLIMATE), "number": dict(NUMBERS),
            "select": dict(SELECTS), "button": dict(BUTTONS)}


def section(lang: str) -> dict:
    out: dict = {}
    missing = []
    for platform, names in english().items():
        out[platform] = {}
        for key, en_name in names.items():
            name = en_name if lang == "en" else DE.get(key)
            if name is None:
                missing.append(f"{platform}.{key}")
                continue
            item: dict = {"name": name}
            if key in STATES:
                item["state"] = STATES[key][lang]
            out[platform][key] = item
    if missing:
        raise SystemExit(f"no German name for: {', '.join(missing)} — add it to DE in {Path(__file__).name}")
    return out


def main() -> None:
    for lang in ("en", "de"):
        path = ADC / "translations" / f"{lang}.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        data["entity"] = section(lang)
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"{path.relative_to(ROOT)}: {sum(len(v) for v in data['entity'].values())} entity names")


if __name__ == "__main__":
    main()

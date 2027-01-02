#!/usr/bin/env python3
"""Write the "entity" sections of custom_components/adc/translations/{en,de,da}.json — the entity names (and the states
that have keys) for Home Assistant's own translation mechanism (translation_key = the entity id suffix, so ids and raw
states never change with the language). English = the names in the code (vehicle.py Field.name / BINARY); other names come from
the tables below. Everything else in the files (config flow, services, issues) is edited by hand.

Run after adding a field:  python3 tools/gen_translations.py   (refuses when a name is missing)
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

DA = {
    "precon_result": "Resultat af forvarmning eller køling", "body_result": "Resultat af karrosserikommando",
    "status_result": "Resultat af statusforespørgsel",
    "hv_soc": "Højvoltsbatteriets ladeniveau", "hv_soc_real": "Højvoltsbatteriets faktiske ladeniveau",
    "range": "Rækkevidde", "odometer": "Kilometertal", "speed": "Hastighed",
    "hv_pack_voltage": "Højvoltsbatteriets spænding", "hv_pack_current": "Højvoltsbatteriets strømstyrke",
    "hv_cell_min": "Laveste cellespænding", "hv_cell_max": "Højeste cellespænding",
    "hv_cell_temp_min": "Laveste celletemperatur", "hv_cell_temp_max": "Højeste celletemperatur",
    "hv_soh": "Højvoltsbatteriets tilstand (SoH)", "hv_data_age": "Alder på højvoltsbatteriets data",
    "12v_voltage": "12 V-spænding", "12v_voltage_ibs": "12 V-spænding (IBS)", "12v_current": "12 V-strømstyrke",
    "12v_soc": "12 V-batteriets ladeniveau (IBS)", "12v_soh": "12 V-batteriets tilstand (SoH)",
    "12v_temp": "12 V-batteriets temperatur", "12v_quiescent": "12 V-batteriets hvilestrøm",
    "cabin_temp": "Kabinetemperatur", "outside_temp": "Udetemperatur",
    "climate_setpoint": "Ønsket kabinetemperatur", "fan_level": "Blæsertrin", "sunroof": "Soltag",
    "window_fl": "Siderude foran til venstre", "window_fr": "Siderude foran til højre",
    "window_rl": "Siderude bagpå til venstre", "window_rr": "Siderude bagpå til højre",
    "tpms_fl": "Dæktryk foran til venstre", "tpms_fr": "Dæktryk foran til højre",
    "tpms_rl": "Dæktryk bagpå til venstre", "tpms_rr": "Dæktryk bagpå til højre",
    "tpms_fl_temp": "Dæktemperatur foran til venstre", "tpms_fr_temp": "Dæktemperatur foran til højre",
    "tpms_rl_temp": "Dæktemperatur bagpå til venstre", "tpms_rr_temp": "Dæktemperatur bagpå til højre",
    "vcu_elec_mode": "VCU-tilstand", "dcdc_lv": "DC/DC-lavspænding", "ac_charge_connect": "AC-ladestik (rå værdi)",
    "signal": "Mobilsignal", "last_update": "Seneste opdatering",
    "tbox_backup_voltage": "T-Box-reservebatteriets spænding", "tbox_backup_temp": "T-Box-reservebatteriets temperatur",
    "tbox_backup_ri": "T-Box-reservebatteriets indre modstand", "tbox_backup_state": "T-Box-reservebatteriets tilstand",
    "tbox_backup_type": "T-Box-reservebatteriets type", "tbox_mode": "T-Box-tilstand",
    "tbox_next_checkin": "Næste kontakt fra T-Box", "tbox_checkin_failures": "Mislykkede kontaktforsøg fra T-Box",
    "tbox_checkins": "Antal henvendelser fra T-Box", "mcu_mode": "Aktuel MCU-tilstand (rå værdi)",
    "mcu_setmode": "Valgt MCU-tilstand (rå værdi)", "mcu_wake_src": "Årsag til MCU-opvågning (rå værdi)",
    "mcu_quiet": "MCU i hvile", "vehicle_status": "Bilens status", "precon_status": "Status for kabineklima",
    "body_status": "Karrosseristatus", "12v_stand": "Seneste måling af 12 V-batteriet",
    "hv_stand": "Seneste måling af højvoltsbatteriet",
    "broker": "MQTT-broker", "online": "Online", "lock": "Centrallås",
    "door_fl": "Venstre fordør", "door_fr": "Højre fordør", "door_rl": "Venstre bagdør", "door_rr": "Højre bagdør",
    "hood": "Motorhjelm", "trunk": "Bagklap", "awake": "Bilens databus er aktiv",
    "hv_connected": "Højvoltsbatteriet er tilsluttet", "climate_running": "Klimaanlægget kører",
    "hv_soc_low": "Lavt ladeniveau på højvoltsbatteriet", "fault": "Fejl", "plug": "Ladekabel",
    "tpms_warn": "Dæktryksadvarsel", "quiescent_over": "Hvilestrøm over grænseværdien",
    "tbox_on_backup": "T-Box kører på reservebatteriet", "reset_pending": "Nulstilling af onlinetjenester anmodet",
    "position": "Placering", "precon": "Kabineklima", "precon_minutes": "Varighed af klimastyring",
    "precon_seat_level": "Varmetrin for sædevarme", "precon_seats": "Sædevarme",
    "flash": "Blink med lygterne", "horn": "Dyt med hornet",
}

NAMES = {"de": DE, "da": DA}

# raw state → shown text, for the sensors whose states are keys (vehicle_status says "Schläft" etc. itself — its raw
# values are what dashboards compare, and are no valid translation keys)
_RESULT = {"en": {"sent": "Sent", "accepted": "Accepted", "done": "Done", "refused": "Refused", "failed": "Failed"},
           "de": {"sent": "Gesendet", "accepted": "Angenommen", "done": "Erledigt", "refused": "Abgelehnt",
                  "failed": "Fehlgeschlagen"},
           "da": {"sent": "Sendt", "accepted": "Accepteret", "done": "Udført", "refused": "Afvist", "failed": "Mislykkedes"}}
_GATE = {"en": {"bereit": "Ready", "fahrzeug_an": "Car on", "faehrt": "Driving", "nicht_in_p": "Not in P",
                "unbekannt": "Unknown"},
         "de": {"bereit": "Bereit", "fahrzeug_an": "Fahrzeug an", "faehrt": "Fährt", "nicht_in_p": "Nicht in P",
                "unbekannt": "Unbekannt"},
         "da": {"bereit": "Klar", "fahrzeug_an": "Bilen er tændt", "faehrt": "Kører", "nicht_in_p": "Ikke i P",
                "unbekannt": "Ukendt"}}
STATES = {
    "precon_result": _RESULT, "body_result": _RESULT, "status_result": _RESULT,
    "precon_status": {"en": {**_GATE["en"], "laeuft": "Running", "motorhaube_offen": "Bonnet open",
                             "soc_niedrig": "SoC too low", "bms_fehler": "Battery fault",
                             "nicht_verriegelt": "Not locked"},
                      "de": {**_GATE["de"], "laeuft": "Läuft", "motorhaube_offen": "Motorhaube offen",
                             "soc_niedrig": "Ladestand zu niedrig", "bms_fehler": "Batteriefehler",
                             "nicht_verriegelt": "Nicht verriegelt"},
                      "da": {**_GATE["da"], "laeuft": "Klimaanlægget kører", "motorhaube_offen": "Motorhjelmen er åben",
                             "soc_niedrig": "Lavt batteriniveau", "bms_fehler": "Batterifejl",
                             "nicht_verriegelt": "Bilen er ikke låst"}},
    "body_status": {"en": {**_GATE["en"], "session": "Session running"},
                    "de": {**_GATE["de"], "session": "Sitzung läuft"},
                    "da": {**_GATE["da"], "session": "Aktiv session"}},
    "position": {"en": {"driving": "Driving"}, "de": {"driving": "Unterwegs"}, "da": {"driving": "Undervejs"}},   # device_tracker DRIVING
    # "… angefordert: Ja" reads better than "An" (no device class fits a reset that waits)
    "reset_pending": {"en": {"on": "Yes", "off": "No"}, "de": {"on": "Ja", "off": "Nein"}, "da": {"on": "Ja", "off": "Nej"}},
    "precon_seats": {"en": {"off": "Off", "driver": "Driver", "passenger": "Passenger", "both": "Both"},
                     "de": {"off": "Aus", "driver": "Fahrer", "passenger": "Beifahrer", "both": "Beide"},
                     "da": {"off": "Fra", "driver": "Fører", "passenger": "Passager", "both": "Begge"}},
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
            name = en_name if lang == "en" else NAMES[lang].get(key)
            if name is None:
                missing.append(f"{platform}.{key}")
                continue
            item: dict = {"name": name}
            if key in STATES:
                item["state"] = STATES[key][lang]
            out[platform][key] = item
    if missing:
        raise SystemExit(f"no {lang} name for: {', '.join(missing)} — add it to {lang.upper()} in {Path(__file__).name}")
    return out


def main() -> None:
    for lang in ("en", *NAMES):
        path = ADC / "translations" / f"{lang}.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        data["entity"] = section(lang)
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"{path.relative_to(ROOT)}: {sum(len(v) for v in data['entity'].values())} entity names")


if __name__ == "__main__":
    main()

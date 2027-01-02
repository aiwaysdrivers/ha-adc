#!/usr/bin/env python3
"""Write the "entity" sections of custom_components/adc/translations/{en,de,da,fr,nl,sl,he}.json — the entity names (and the states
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

FR = {
    "precon_result": "Résultat du préconditionnement", "body_result": "Résultat de la commande de carrosserie",
    "status_result": "Résultat de la demande d’état", "hv_soc": "Niveau de charge de la batterie haute tension",
    "hv_soc_real": "Niveau de charge réel de la batterie haute tension", "range": "Autonomie",
    "odometer": "Kilométrage", "speed": "Vitesse", "hv_pack_voltage": "Tension de la batterie haute tension",
    "hv_pack_current": "Intensité de la batterie haute tension",
    "hv_cell_min": "Tension minimale des cellules haute tension",
    "hv_cell_max": "Tension maximale des cellules haute tension",
    "hv_cell_temp_min": "Température minimale des cellules haute tension",
    "hv_cell_temp_max": "Température maximale des cellules haute tension",
    "hv_soh": "État de santé de la batterie haute tension",
    "hv_data_age": "Ancienneté des données de la batterie haute tension",
    "12v_voltage": "Tension de la batterie 12 V", "12v_voltage_ibs": "Tension de la batterie 12 V (IBS)",
    "12v_current": "Intensité de la batterie 12 V", "12v_soc": "Niveau de charge de la batterie 12 V (IBS)",
    "12v_soh": "État de santé de la batterie 12 V", "12v_temp": "Température de la batterie 12 V",
    "12v_quiescent": "Courant de repos de la batterie 12 V", "cabin_temp": "Température de l’habitacle",
    "outside_temp": "Température extérieure", "climate_setpoint": "Température de consigne",
    "fan_level": "Vitesse de ventilation", "sunroof": "Toit ouvrant", "window_fl": "Vitre avant gauche",
    "window_fr": "Vitre avant droite", "window_rl": "Vitre arrière gauche", "window_rr": "Vitre arrière droite",
    "tpms_fl": "Pression du pneu avant gauche", "tpms_fr": "Pression du pneu avant droit",
    "tpms_rl": "Pression du pneu arrière gauche", "tpms_rr": "Pression du pneu arrière droit",
    "tpms_fl_temp": "Température du pneu avant gauche", "tpms_fr_temp": "Température du pneu avant droit",
    "tpms_rl_temp": "Température du pneu arrière gauche", "tpms_rr_temp": "Température du pneu arrière droit",
    "vcu_elec_mode": "Mode électrique du VCU", "dcdc_lv": "Basse tension du convertisseur CC/CC",
    "ac_charge_connect": "Connexion de charge CA (valeur brute)", "signal": "Signal mobile",
    "last_update": "Dernière mise à jour",
    "tbox_backup_voltage": "Tension de la batterie de secours de la T-Box",
    "tbox_backup_temp": "Température de la batterie de secours de la T-Box",
    "tbox_backup_ri": "Résistance interne de la batterie de secours de la T-Box",
    "tbox_backup_state": "État de la batterie de secours de la T-Box",
    "tbox_backup_type": "Type de batterie de secours de la T-Box", "tbox_mode": "Mode de la T-Box",
    "tbox_next_checkin": "Prochain contact de la T-Box",
    "tbox_checkin_failures": "Échecs de connexion de la T-Box",
    "tbox_checkins": "Nombre de connexions de la T-Box", "mcu_mode": "État actuel du MCU (valeur brute)",
    "mcu_setmode": "Mode de fonctionnement configuré du MCU (valeur brute)",
    "mcu_wake_src": "Source de réveil du MCU (valeur brute)", "vehicle_status": "État du véhicule",
    "precon_status": "État du préconditionnement", "body_status": "État de la carrosserie",
    "12v_stand": "Dernière mesure de la batterie 12 V",
    "hv_stand": "Dernière mesure de la batterie haute tension", "broker": "Courtier MQTT", "online": "En ligne",
    "lock": "Verrouillage", "door_fl": "Porte avant gauche", "door_fr": "Porte avant droite",
    "door_rl": "Porte arrière gauche", "door_rr": "Porte arrière droite", "hood": "Capot", "trunk": "Hayon",
    "awake": "Bus du véhicule actif", "hv_connected": "Batterie haute tension connectée",
    "climate_running": "Climatisation en marche", "hv_soc_low": "Charge de la batterie haute tension faible",
    "fault": "Défaut", "plug": "Câble de recharge", "tpms_warn": "Alerte de pression des pneus",
    "quiescent_over": "Courant de repos supérieur à la limite",
    "tbox_on_backup": "T-Box sur batterie de secours", "mcu_quiet": "MCU au repos",
    "reset_pending": "Réinitialisation des services connectés demandée", "position": "Position",
    "precon": "Préconditionnement", "precon_minutes": "Durée du préconditionnement",
    "precon_seat_level": "Niveau de chauffage des sièges pendant le préconditionnement",
    "precon_seats": "Chauffage des sièges pendant le préconditionnement", "flash": "Faire clignoter les feux",
    "horn": "Actionner le klaxon",
}

NL = {
    "precon_result": "Resultaat klimaatregeling", "body_result": "Resultaat carrosserieopdracht",
    "status_result": "Resultaat statusaanvraag", "hv_soc": "Laadniveau hoogspanningsaccu",
    "hv_soc_real": "Werkelijk laadniveau hoogspanningsaccu", "range": "Actieradius",
    "odometer": "Kilometerstand", "speed": "Snelheid", "hv_pack_voltage": "Spanning hoogspanningsaccu",
    "hv_pack_current": "Stroomsterkte hoogspanningsaccu", "hv_cell_min": "Laagste celspanning",
    "hv_cell_max": "Hoogste celspanning", "hv_cell_temp_min": "Laagste celtemperatuur",
    "hv_cell_temp_max": "Hoogste celtemperatuur", "hv_soh": "Conditie hoogspanningsaccu (SoH)",
    "hv_data_age": "Leeftijd van de hoogspanningsaccugegevens", "12v_voltage": "Spanning 12V-accu",
    "12v_voltage_ibs": "Spanning 12V-accu (IBS)", "12v_current": "Stroomsterkte 12V-accu",
    "12v_soc": "Laadniveau 12V-accu (IBS)", "12v_soh": "Conditie 12V-accu (SoH)",
    "12v_temp": "Temperatuur 12V-accu", "12v_quiescent": "Ruststroom 12V-accu",
    "cabin_temp": "Binnentemperatuur", "outside_temp": "Buitentemperatuur",
    "climate_setpoint": "Gewenste binnentemperatuur", "fan_level": "Ventilatorstand", "sunroof": "Schuifdak",
    "window_fl": "Raam linksvoor", "window_fr": "Raam rechtsvoor", "window_rl": "Raam linksachter",
    "window_rr": "Raam rechtsachter", "tpms_fl": "Bandenspanning linksvoor",
    "tpms_fr": "Bandenspanning rechtsvoor", "tpms_rl": "Bandenspanning linksachter",
    "tpms_rr": "Bandenspanning rechtsachter", "tpms_fl_temp": "Bandentemperatuur linksvoor",
    "tpms_fr_temp": "Bandentemperatuur rechtsvoor", "tpms_rl_temp": "Bandentemperatuur linksachter",
    "tpms_rr_temp": "Bandentemperatuur rechtsachter", "vcu_elec_mode": "Elektrische modus VCU",
    "dcdc_lv": "DC/DC-laagspanning", "ac_charge_connect": "AC-laadaansluiting (ruwe waarde)",
    "signal": "Mobiel signaal", "last_update": "Laatste update",
    "tbox_backup_voltage": "Spanning reserveaccu T-Box", "tbox_backup_temp": "Temperatuur reserveaccu T-Box",
    "tbox_backup_ri": "Interne weerstand reserveaccu T-Box", "tbox_backup_state": "Status reserveaccu T-Box",
    "tbox_backup_type": "Type reserveaccu T-Box", "tbox_mode": "Modus T-Box",
    "tbox_next_checkin": "Volgende aanmelding T-Box", "tbox_checkin_failures": "Mislukte aanmeldingen T-Box",
    "tbox_checkins": "Aanmeldingen T-Box", "mcu_mode": "Huidige MCU-status (ruwe waarde)",
    "mcu_setmode": "Ingestelde MCU-bedrijfsmodus (ruwe waarde)",
    "mcu_wake_src": "Activeringsbron MCU (ruwe waarde)", "vehicle_status": "Voertuigstatus",
    "precon_status": "Status klimaatregeling", "body_status": "Carrosseriestatus", "12v_stand": "12 V gemeten",
    "hv_stand": "Hoogspanning gemeten", "broker": "Broker", "online": "Online", "lock": "Vergrendeling",
    "door_fl": "Portier linksvoor", "door_fr": "Portier rechtsvoor", "door_rl": "Portier linksachter",
    "door_rr": "Portier rechtsachter", "hood": "Motorkap", "trunk": "Achterklep", "awake": "Voertuigbus actief",
    "hv_connected": "Hoogspanning aangesloten", "climate_running": "Klimaatregeling actief",
    "hv_soc_low": "Laadniveau hoogspanningsaccu laag", "fault": "Storing", "plug": "Laadkabel",
    "tpms_warn": "Bandenspanningswaarschuwing", "quiescent_over": "Ruststroom boven grenswaarde",
    "tbox_on_backup": "T-Box werkt op reserveaccu", "mcu_quiet": "MCU in rust",
    "reset_pending": "Reset van online diensten aangevraagd", "position": "Locatie",
    "precon": "Klimaatregeling", "precon_minutes": "Duur klimaatregeling",
    "precon_seat_level": "Stand stoelverwarming bij klimaatregeling",
    "precon_seats": "Stoelverwarming bij klimaatregeling", "flash": "Lichten laten knipperen", "horn": "Claxon",
}

SL = {
    "precon_result": "Rezultat predklimatizacije", "body_result": "Rezultat ukaza za karoserijo",
    "status_result": "Rezultat poizvedbe o stanju", "hv_soc": "Napolnjenost visokonapetostne baterije",
    "hv_soc_real": "Dejanska napolnjenost visokonapetostne baterije", "range": "Doseg",
    "odometer": "Števec kilometrov", "speed": "Hitrost",
    "hv_pack_voltage": "Napetost visokonapetostne baterije", "hv_pack_current": "Tok visokonapetostne baterije",
    "hv_cell_min": "Najnižja napetost celice visokonapetostne baterije",
    "hv_cell_max": "Najvišja napetost celice visokonapetostne baterije",
    "hv_cell_temp_min": "Najnižja temperatura celice visokonapetostne baterije",
    "hv_cell_temp_max": "Najvišja temperatura celice visokonapetostne baterije",
    "hv_soh": "Stanje visokonapetostne baterije (SoH)",
    "hv_data_age": "Starost podatkov visokonapetostne baterije",
    "12v_voltage": "Napetost 12-voltnega akumulatorja",
    "12v_voltage_ibs": "Napetost 12-voltnega akumulatorja (IBS)", "12v_current": "Tok 12-voltnega akumulatorja",
    "12v_soc": "Napolnjenost 12-voltnega akumulatorja (IBS)",
    "12v_soh": "Stanje 12-voltnega akumulatorja (SoH)", "12v_temp": "Temperatura 12-voltnega akumulatorja",
    "12v_quiescent": "Mirovni tok 12-voltnega akumulatorja", "cabin_temp": "Temperatura v kabini",
    "outside_temp": "Zunanja temperatura", "climate_setpoint": "Želena temperatura v kabini",
    "fan_level": "Stopnja ventilatorja", "sunroof": "Strešno okno", "window_fl": "Sprednje levo okno",
    "window_fr": "Sprednje desno okno", "window_rl": "Zadnje levo okno", "window_rr": "Zadnje desno okno",
    "tpms_fl": "Tlak v sprednji levi pnevmatiki", "tpms_fr": "Tlak v sprednji desni pnevmatiki",
    "tpms_rl": "Tlak v zadnji levi pnevmatiki", "tpms_rr": "Tlak v zadnji desni pnevmatiki",
    "tpms_fl_temp": "Temperatura sprednje leve pnevmatike",
    "tpms_fr_temp": "Temperatura sprednje desne pnevmatike",
    "tpms_rl_temp": "Temperatura zadnje leve pnevmatike", "tpms_rr_temp": "Temperatura zadnje desne pnevmatike",
    "vcu_elec_mode": "Električni način VCU", "dcdc_lv": "Nizka napetost pretvornika DC/DC",
    "ac_charge_connect": "Priključek za polnjenje z izmeničnim tokom (surova vrednost)",
    "signal": "Signal mobilnega omrežja", "last_update": "Zadnja posodobitev",
    "tbox_backup_voltage": "Napetost rezervne baterije enote T-Box",
    "tbox_backup_temp": "Temperatura rezervne baterije enote T-Box",
    "tbox_backup_ri": "Notranja upornost rezervne baterije enote T-Box",
    "tbox_backup_state": "Stanje rezervne baterije enote T-Box",
    "tbox_backup_type": "Vrsta rezervne baterije enote T-Box", "tbox_mode": "Način delovanja enote T-Box",
    "tbox_next_checkin": "Naslednja prijava enote T-Box",
    "tbox_checkin_failures": "Neuspele prijave enote T-Box", "tbox_checkins": "Prijave enote T-Box",
    "mcu_mode": "Trenutno stanje MCU (surova vrednost)",
    "mcu_setmode": "Nastavljeni način delovanja MCU (surova vrednost)",
    "mcu_wake_src": "Vir prebujanja MCU (surova vrednost)", "vehicle_status": "Stanje vozila",
    "precon_status": "Stanje predklimatizacije", "body_status": "Stanje karoserije",
    "12v_stand": "Čas meritve 12-voltnega akumulatorja", "hv_stand": "Čas meritve visokonapetostne baterije",
    "broker": "Posrednik", "online": "Povezava", "lock": "Ključavnica", "door_fl": "Sprednja leva vrata",
    "door_fr": "Sprednja desna vrata", "door_rl": "Zadnja leva vrata", "door_rr": "Zadnja desna vrata",
    "hood": "Pokrov motorja", "trunk": "Prtljažna vrata", "awake": "Podatkovno vodilo je aktivno",
    "hv_connected": "Visokonapetostna baterija je priključena", "climate_running": "Klimatska naprava deluje",
    "hv_soc_low": "Nizka napolnjenost visokonapetostne baterije", "fault": "Napaka", "plug": "Polnilni kabel",
    "tpms_warn": "Opozorilo za pnevmatike", "quiescent_over": "Presežen dovoljeni mirovni tok",
    "tbox_on_backup": "Enota T-Box se napaja iz rezervne baterije", "mcu_quiet": "MCU miruje",
    "reset_pending": "Zahtevana ponastavitev povezanih storitev", "position": "Lokacija",
    "precon": "Predklimatizacija", "precon_minutes": "Trajanje predklimatizacije",
    "precon_seat_level": "Stopnja ogrevanja sedežev med predklimatizacijo",
    "precon_seats": "Ogrevanje sedežev med predklimatizacijo", "flash": "Pomežikni z lučmi", "horn": "Hupa",
}

HE = {
    "precon_result": "תוצאת המיזוג מראש", "body_result": "תוצאת הפעלת אביזרי הרכב",
    "status_result": "תוצאת בקשת המצב", "hv_soc": "רמת טעינה של סוללת המתח הגבוה",
    "hv_soc_real": "רמת טעינה בפועל של סוללת המתח הגבוה", "range": "טווח נסיעה", "odometer": "מד מרחק",
    "speed": "מהירות", "hv_pack_voltage": "מתח סוללת המתח הגבוה", "hv_pack_current": "זרם סוללת המתח הגבוה",
    "hv_cell_min": "מתח תא מזערי", "hv_cell_max": "מתח תא מרבי", "hv_cell_temp_min": "טמפרטורת תא מזערית",
    "hv_cell_temp_max": "טמפרטורת תא מרבית", "hv_soh": "בריאות סוללת המתח הגבוה",
    "hv_data_age": "זמן מאז עדכון נתוני המתח הגבוה", "12v_voltage": "מתח מצבר 12 וולט",
    "12v_voltage_ibs": "מתח מצבר 12 וולט (IBS)", "12v_current": "זרם מצבר 12 וולט",
    "12v_soc": "רמת טעינה של מצבר 12 וולט (IBS)", "12v_soh": "בריאות מצבר 12 וולט",
    "12v_temp": "טמפרטורת מצבר 12 וולט", "12v_quiescent": "זרם מנוחה של מצבר 12 וולט",
    "cabin_temp": "טמפרטורה בתא הנוסעים", "outside_temp": "טמפרטורה בחוץ",
    "climate_setpoint": "טמפרטורת יעד למיזוג", "fan_level": "עוצמת המאוורר", "sunroof": "חלון גג",
    "window_fl": "חלון קדמי שמאלי", "window_fr": "חלון קדמי ימני", "window_rl": "חלון אחורי שמאלי",
    "window_rr": "חלון אחורי ימני", "tpms_fl": "לחץ אוויר בצמיג הקדמי השמאלי",
    "tpms_fr": "לחץ אוויר בצמיג הקדמי הימני", "tpms_rl": "לחץ אוויר בצמיג האחורי השמאלי",
    "tpms_rr": "לחץ אוויר בצמיג האחורי הימני", "tpms_fl_temp": "טמפרטורת הצמיג הקדמי השמאלי",
    "tpms_fr_temp": "טמפרטורת הצמיג הקדמי הימני", "tpms_rl_temp": "טמפרטורת הצמיג האחורי השמאלי",
    "tpms_rr_temp": "טמפרטורת הצמיג האחורי הימני", "vcu_elec_mode": "מצב חשמלי של בקר הרכב",
    "dcdc_lv": "מתח נמוך בממיר DC/DC", "ac_charge_connect": "חיבור לטעינת AC (ערך גולמי)",
    "signal": "עוצמת האות", "last_update": "עדכון אחרון", "tbox_backup_voltage": "מתח סוללת הגיבוי של ה־T-Box",
    "tbox_backup_temp": "טמפרטורת סוללת הגיבוי של ה־T-Box",
    "tbox_backup_ri": "התנגדות פנימית של סוללת הגיבוי של ה־T-Box",
    "tbox_backup_state": "מצב סוללת הגיבוי של ה־T-Box", "tbox_backup_type": "סוג סוללת הגיבוי של ה־T-Box",
    "tbox_mode": "מצב ה־T-Box", "tbox_next_checkin": "מועד הקשר הבא של ה־T-Box",
    "tbox_checkin_failures": "ניסיונות קשר כושלים של ה־T-Box", "tbox_checkins": "מספר דיווחי ה־T-Box",
    "mcu_mode": "מצב נוכחי של ה־MCU (ערך גולמי)", "mcu_setmode": "מצב פעולה מוגדר של ה־MCU (ערך גולמי)",
    "mcu_wake_src": "מקור ההתעוררות של ה־MCU (ערך גולמי)", "vehicle_status": "מצב הרכב",
    "precon_status": "מצב המיזוג מראש", "body_status": "מצב אביזרי הרכב",
    "12v_stand": "מועד מדידת מצבר 12 וולט", "hv_stand": "מועד מדידת סוללת המתח הגבוה", "broker": "מתווך MQTT",
    "online": "חיבור", "lock": "נעילה", "door_fl": "דלת קדמית שמאלית", "door_fr": "דלת קדמית ימנית",
    "door_rl": "דלת אחורית שמאלית", "door_rr": "דלת אחורית ימנית", "hood": "מכסה מנוע", "trunk": "דלת תא המטען",
    "awake": "אפיק התקשורת של הרכב פעיל", "hv_connected": "מערכת המתח הגבוה מחוברת",
    "climate_running": "מיזוג האוויר פועל", "hv_soc_low": "רמת טעינה נמוכה בסוללת המתח הגבוה", "fault": "תקלה",
    "plug": "כבל טעינה", "tpms_warn": "התראת צמיגים", "quiescent_over": "זרם המנוחה חורג מהסף",
    "tbox_on_backup": "ה־T-Box פועל על סוללת גיבוי", "mcu_quiet": "ה־MCU במצב שקט",
    "reset_pending": "התקבלה בקשה לאיפוס השירותים המקוונים", "position": "מיקום", "precon": "מיזוג מראש",
    "precon_minutes": "משך המיזוג מראש", "precon_seat_level": "עוצמת חימום המושבים במיזוג מראש",
    "precon_seats": "חימום מושבים במיזוג מראש", "flash": "הבהוב אורות", "horn": "צפירה",
}

NAMES = {"de": DE, "da": DA, "fr": FR, "nl": NL, "sl": SL, "he": HE}

# raw state → shown text, for the sensors whose states are keys (vehicle_status says "Schläft" etc. itself — its raw
# values are what dashboards compare, and are no valid translation keys)
_RESULT = {"he": {"sent": "נשלח", "accepted": "התקבל", "done": "בוצע", "refused": "נדחה", "failed": "נכשל"},
           "sl": {"sent": "Poslano", "accepted": "Sprejeto", "done": "Končano", "refused": "Zavrnjeno", "failed": "Neuspešno"},
           "nl": {"sent": "Verzonden", "accepted": "Geaccepteerd", "done": "Uitgevoerd", "refused": "Geweigerd", "failed": "Mislukt"},
           "fr": {"sent": "Envoyé", "accepted": "Accepté", "done": "Terminé", "refused": "Refusé", "failed": "Échec"},
           "en": {"sent": "Sent", "accepted": "Accepted", "done": "Done", "refused": "Refused", "failed": "Failed"},
           "de": {"sent": "Gesendet", "accepted": "Angenommen", "done": "Erledigt", "refused": "Abgelehnt",
                  "failed": "Fehlgeschlagen"},
           "da": {"sent": "Sendt", "accepted": "Accepteret", "done": "Udført", "refused": "Afvist", "failed": "Mislykkedes"}}
_GATE = {"he": {"bereit": "מוכן", "fahrzeug_an": "הרכב פועל", "faehrt": "בנסיעה", "nicht_in_p": "לא במצב חניה", "unbekannt": "לא ידוע"},
         "sl": {"bereit": "Pripravljeno", "fahrzeug_an": "Vozilo je vklopljeno", "faehrt": "Vožnja", "nicht_in_p": "Prestavna ročica ni v položaju P", "unbekannt": "Neznano"},
         "nl": {"bereit": "Gereed", "fahrzeug_an": "Auto aan", "faehrt": "Rijdt", "nicht_in_p": "Niet in P", "unbekannt": "Onbekend"},
         "fr": {"bereit": "Prêt", "fahrzeug_an": "Contact mis", "faehrt": "En route", "nicht_in_p": "Hors position P", "unbekannt": "Inconnu"},
         "en": {"bereit": "Ready", "fahrzeug_an": "Car on", "faehrt": "Driving", "nicht_in_p": "Not in P",
                "unbekannt": "Unknown"},
         "de": {"bereit": "Bereit", "fahrzeug_an": "Fahrzeug an", "faehrt": "Fährt", "nicht_in_p": "Nicht in P",
                "unbekannt": "Unbekannt"},
         "da": {"bereit": "Klar", "fahrzeug_an": "Bilen er tændt", "faehrt": "Kører", "nicht_in_p": "Ikke i P",
                "unbekannt": "Ukendt"}}
STATES = {
    "precon_result": _RESULT, "body_result": _RESULT, "status_result": _RESULT,
    "precon_status": {"he": {**_GATE["he"], "laeuft": "פעיל", "motorhaube_offen": "מכסה המנוע פתוח", "soc_niedrig": "רמת הטעינה נמוכה מדי", "bms_fehler": "תקלה בסוללה", "nicht_verriegelt": "לא נעול"},
                      "sl": {**_GATE["sl"], "laeuft": "Deluje", "motorhaube_offen": "Pokrov motorja je odprt", "soc_niedrig": "Prenizka napolnjenost baterije", "bms_fehler": "Okvara baterije", "nicht_verriegelt": "Vozilo ni zaklenjeno"},
                      "nl": {**_GATE["nl"], "laeuft": "Actief", "motorhaube_offen": "Motorkap open", "soc_niedrig": "Laadniveau te laag", "bms_fehler": "Accustoring", "nicht_verriegelt": "Niet vergrendeld"},
                      "fr": {**_GATE["fr"], "laeuft": "En cours", "motorhaube_offen": "Capot ouvert", "soc_niedrig": "Charge trop faible", "bms_fehler": "Défaut de batterie", "nicht_verriegelt": "Non verrouillé"},
                      "en": {**_GATE["en"], "laeuft": "Running", "motorhaube_offen": "Bonnet open",
                             "soc_niedrig": "Charge too low", "bms_fehler": "Battery fault",
                             "nicht_verriegelt": "Not locked"},
                      "de": {**_GATE["de"], "laeuft": "Läuft", "motorhaube_offen": "Motorhaube offen",
                             "soc_niedrig": "Ladestand zu niedrig", "bms_fehler": "Batteriefehler",
                             "nicht_verriegelt": "Nicht verriegelt"},
                      "da": {**_GATE["da"], "laeuft": "Klimaanlægget kører", "motorhaube_offen": "Motorhjelmen er åben",
                             "soc_niedrig": "Lavt batteriniveau", "bms_fehler": "Batterifejl",
                             "nicht_verriegelt": "Bilen er ikke låst"}},
    "body_status": {"he": {**_GATE["he"], "session": "פעולה מתבצעת"},
                    "sl": {**_GATE["sl"], "session": "Seja poteka"},
                    "nl": {**_GATE["nl"], "session": "Sessie actief"},
                    "fr": {**_GATE["fr"], "session": "Session en cours"},
                    "en": {**_GATE["en"], "session": "Session running"},
                    "de": {**_GATE["de"], "session": "Sitzung läuft"},
                    "da": {**_GATE["da"], "session": "Aktiv session"}},
    "position": {"he": {"driving": "בנסיעה"},
                 "sl": {"driving": "Vožnja"},
                 "nl": {"driving": "Rijdt"},
                 "fr": {"driving": "En route"},
                 "en": {"driving": "Driving"}, "de": {"driving": "Unterwegs"}, "da": {"driving": "Undervejs"}},   # device_tracker DRIVING
    # "… angefordert: Ja" reads better than "An" (no device class fits a reset that waits)
    "reset_pending": {"he": {"on": "כן", "off": "לא"},
                      "sl": {"on": "Da", "off": "Ne"},
                      "nl": {"on": "Ja", "off": "Nee"},
                      "fr": {"on": "Oui", "off": "Non"},
                      "en": {"on": "Yes", "off": "No"}, "de": {"on": "Ja", "off": "Nein"}, "da": {"on": "Ja", "off": "Nej"}},
    "precon_seats": {"he": {"off": "כבוי", "driver": "נהג", "passenger": "נוסע", "both": "שניהם"},
                     "sl": {"off": "Izklopljeno", "driver": "Voznik", "passenger": "Sovoznik", "both": "Oba"},
                     "nl": {"off": "Uit", "driver": "Bestuurder", "passenger": "Passagier", "both": "Beide"},
                     "fr": {"off": "Désactivé", "driver": "Conducteur", "passenger": "Passager", "both": "Les deux"},
                     "en": {"off": "Off", "driver": "Driver", "passenger": "Passenger", "both": "Both"},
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

# ADC for Home Assistant

Connects Home Assistant to an **Aiways U5** that runs our T-Box software: start preconditioning, see the car's state and,
if you allow it, where it is. Made by the AiwaysDriversCommunity. *Deutsch: [weiter unten](#adc-für-home-assistant-deutsch).*

A community project, not connected to Aiways.

## What you need

* An Aiways U5 with **ADC 0.15** on the head unit and the T-Box, registered with our association. How to get it:
  [wiki.aiwaysdrivers.org](https://wiki.aiwaysdrivers.org). With the original T-Box software this integration does nothing.
* Home Assistant 2026.7 or newer.

ADC 0.15 is an alpha version. Read its page before you install anything in the car.

<!-- ha-marketplace:exclude-start -->
## Install

[![Open ADC in the Marketplace of your Home Assistant.](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=aiwaysdrivers&repository=ha-adc&category=integration)

The button opens ADC in the Marketplace of your Home Assistant (in HACS before Home Assistant 2026.11). Choose
**Download** there.

As long as ADC is not in the Marketplace's catalogue, adding it needs a connection to GitHub once. A free account is enough.
<!-- ha-marketplace:exclude-end -->

## Add the car

[![Set up ADC in your Home Assistant.](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=adc)

1. In the car: **Settings › Connect › T-Box › Add a device › Home Assistant**. The car shows a code with 12 characters. It
   is valid for 10 minutes and works once.
2. In Home Assistant: type in the code. Dashes and upper or lower case don't matter.
3. Compare the T-Box ID with the one under the code in the car, then submit.

The owner can remove Home Assistant from the car at any time in the ADC app.

## What it can do

* **Preconditioning:** start, stop, temperature, duration (10 minutes at most), seat heating.
* **Lights and horn:** flash the lights to find the car, sound the horn.
* **State:** charge, range, 12 V battery, tyre pressure, doors, windows, lock, charging cable and more. While the car
  sleeps, Home Assistant keeps the last value and shows how old it is.
* **Position:** only if you switch it on in the car: **Settings › Connect › T-Box › Position sharing**. **Parked position
  only** shows where the car was left, **Track** also shows it while driving.
* **Warning:** if someone at the car asks for its connected services to be reset, a notice appears under **Settings ›
  Repairs**. Only the owner can cancel that, in the ADC app.

**It cannot** lock, unlock or open the car, and it cannot start it for driving.

**What has run so far:** preconditioning, the car's state and its position, on our own cars. Seat heating, flashing and the
horn have not been tried on a car yet.

## If preconditioning doesn't start

The car only takes a start when it is off, in P and **locked**, with doors, tailgate, windows, sunroof and bonnet closed, and
with enough charge. If a start fails, the card and the sensor **Precon Result** say why.

## On the dashboard

* **The card** comes with the integration: edit the dashboard › Add card › **ADC Auto**, then choose the car, the view and
  the paint. The car pictures are by [dvbhannes](https://github.com/dvbhannes). **From above** shows tyre pressure, what is open and the lock. **Front** shows charge, range, the 12 V battery
  and preconditioning.
* **A larger card** with a weekly schedule and a warning for the 12 V battery:
  [Aiways U5 Klima & Dashboard](https://github.com/dvbhannes/Aiways-U5-Klima-Dashboard) by dvbhannes, on top of this integration.
* **Entities** for your own cards and automations: `climate.<car>_precon` (on = start, off = stop),
  `number.<car>_precon_minutes`, `button.<car>_flash`, `sensor.<car>_precon_result` and about 80 more.
* **Created switched off,** because not every car has or allows them: horn and seat heating. Switch them on under
  **Settings › Devices & services › ADC › the car**.

## Problems and questions

Open an [issue](https://github.com/aiwaysdrivers/ha-adc/issues), in English or German. Please don't post codes, the T-Box ID,
the vehicle number or the car's position.

## Privacy

* Home Assistant is a paired device of the car with its own key. It signs every command and checks every answer.
* The position is end-to-end encrypted. Our server cannot read it.
* The other values of the car's state are not end-to-end encrypted. They go over our server, protected on the way (TLS), and
  the server keeps the latest state.
* The code from the car is exchanged once at aiwaysdrivers.org for the pairing data and deleted there.

---

# ADC für Home Assistant (Deutsch)

Verbindet Home Assistant mit einem **Aiways U5**, auf dem unsere T-Box-Software läuft: Vorklimatisierung starten, den Zustand
des Autos sehen und, wenn du es erlaubst, wo es steht. Von der AiwaysDriversCommunity.

Ein Projekt der Community, ohne Verbindung zu Aiways.

## Was du brauchst

* Einen Aiways U5 mit **ADC 0.15** auf Head-Unit und T-Box, registriert bei unserem Verein. So bekommst du es:
  [wiki.aiwaysdrivers.org](https://wiki.aiwaysdrivers.org). Mit der originalen T-Box-Software bewirkt diese Erweiterung nichts.
* Home Assistant 2026.7 oder neuer.

ADC 0.15 ist eine Alpha-Version. Lies zuerst die Seite dazu, bevor du etwas im Auto installierst.

<!-- ha-marketplace:exclude-start -->
## Installieren

[![ADC im Marketplace deines Home Assistant öffnen.](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=aiwaysdrivers&repository=ha-adc&category=integration)

Der Knopf öffnet ADC im Marketplace deines Home Assistant (vor Home Assistant 2026.11 in HACS). Dort **Herunterladen** wählen.

Solange ADC nicht im Katalog des Marketplace steht, braucht das Hinzufügen einmal eine Verbindung zu GitHub. Ein kostenloses
Konto genügt.
<!-- ha-marketplace:exclude-end -->

## Das Auto hinzufügen

[![ADC in deinem Home Assistant einrichten.](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=adc)

1. Im Auto: **Einstellungen › Verbindungsassistent › T-Box › Gerät hinzufügen › Home Assistant**. Das Auto zeigt einen Code
   mit 12 Zeichen. Er gilt 10 Minuten und nur einmal.
2. In Home Assistant: den Code eingeben. Bindestriche sowie Groß- und Kleinschreibung sind egal.
3. Die T-Box-ID mit der unter dem Code im Auto vergleichen, dann absenden.

Der Besitzer kann Home Assistant in der ADC-App jederzeit wieder vom Auto entfernen.

## Was es kann

* **Vorklimatisierung:** starten, stoppen, Temperatur, Dauer (höchstens 10 Minuten), Sitzheizung.
* **Licht und Hupe:** das Licht blinken lassen, um das Auto zu finden, und hupen.
* **Zustand:** Ladestand, Reichweite, 12-V-Batterie, Reifendruck, Türen, Fenster, Schloss, Ladekabel und mehr. Schläft das
  Auto, behält Home Assistant den letzten Wert und zeigt, wie alt er ist.
* **Position:** nur, wenn du sie im Auto einschaltest: **Einstellungen › Verbindungsassistent › T-Box › Positionsfreigabe**.
  **Nur Parkposition** zeigt, wo das Auto abgestellt wurde, **Fahrtverlauf** zeigt es auch unterwegs.
* **Warnung:** Verlangt jemand am Auto, die vernetzten Dienste zurückzusetzen, erscheint ein Hinweis unter **Einstellungen ›
  Reparaturen**. Abbrechen kann das nur der Besitzer in der ADC-App.

**Es kann nicht** das Auto verriegeln, entriegeln oder öffnen und auch nicht zum Fahren starten.

**Was schon gelaufen ist:** Vorklimatisierung, Zustand und Position, an unseren eigenen Autos. Sitzheizung, Blinken und Hupe
haben wir noch an keinem Auto ausprobiert.

## Wenn die Vorklimatisierung nicht startet

Das Auto nimmt einen Start nur an, wenn es aus ist, in P steht und **verriegelt** ist, wenn Türen, Heckklappe, Fenster,
Schiebedach und Motorhaube zu sind und der Ladestand reicht. Schlägt ein Start fehl, sagen die Karte und der Sensor
**Vorklimatisierung – Ergebnis**, warum.

## Auf dem Dashboard

* **Die Karte** kommt mit der Erweiterung: Dashboard bearbeiten › Karte hinzufügen › **ADC Auto**, dann Auto, Ansicht und
  Lackfarbe wählen. Die Autobilder sind von [dvbhannes](https://github.com/dvbhannes). **Von oben** zeigt Reifendruck, was offen ist und das Schloss. **Front** zeigt Ladestand, Reichweite,
  12-V-Batterie und Vorklimatisierung.
* **Eine größere Karte** mit Wochenplan und Warnung für die 12-V-Batterie:
  [Aiways U5 Klima & Dashboard](https://github.com/dvbhannes/Aiways-U5-Klima-Dashboard) von dvbhannes, zusätzlich zu dieser Erweiterung.
* **Entitäten** für eigene Karten und Automationen: `climate.<auto>_precon` (an = starten, aus = stoppen),
  `number.<auto>_precon_minutes`, `button.<auto>_flash`, `sensor.<auto>_precon_result` und rund 80 weitere.
* **Ausgeschaltet angelegt,** weil nicht jedes Auto sie hat oder erlaubt: Hupe und Sitzheizung. Einschalten unter
  **Einstellungen › Geräte & Dienste › ADC › das Auto**.

## Probleme und Fragen

Öffne ein [Issue](https://github.com/aiwaysdrivers/ha-adc/issues), auf Deutsch oder Englisch. Bitte keine Codes, keine T-Box-ID,
keine Fahrgestellnummer und keine Position posten.

## Datenschutz

* Home Assistant ist ein gekoppeltes Gerät des Autos mit eigenem Schlüssel. Es signiert jeden Befehl und prüft jede Antwort.
* Die Position ist Ende-zu-Ende verschlüsselt. Unser Server kann sie nicht lesen.
* Die übrigen Werte des Autos sind nicht Ende-zu-Ende verschlüsselt. Sie laufen über unseren Server, auf dem Weg geschützt
  (TLS), und der Server behält den letzten Stand.
* Der Code aus dem Auto wird einmal bei aiwaysdrivers.org gegen die Kopplungsdaten getauscht und dort gelöscht.

---

## For developers

* One config entry per car. `config_flow.py` takes the short code, the text of the car's QR code (`OAE1:`) or a setup string
  from the ADC app (`ADCS1:`). `gate.py` exchanges the short code once.
* `e2e.py` is the device side of the T-Box's protocol: Ed25519-signed commands and answers, a data key wrapped with X25519,
  AES-256-GCM for the position. It has no Home Assistant imports.
* `client.py` keeps its own MQTT connection over TLS (paho), independent of Home Assistant's MQTT integration.
* `vehicle.py` turns the car's state into sensors, `reasons.py` turns a refusal into words. The raw states are fixed German
  words (`bereit`, `laeuft` …), so automations don't depend on the language; Home Assistant shows them translated.
* Actions: `adc.precon_start`, `precon_stop`, `climate_set`, `seat_set`, `seat_off`, `hv_topup`, `body_command`, `status`.
  With more than one car, `config_entry_id` picks it.
* Texts: `custom_components/adc/translations/`. Entity names are generated: `python3 tools/gen_translations.py`.

```
python3.14 -m venv .venv && .venv/bin/pip install pytest-homeassistant-custom-component==0.13.346 paho-mqtt==2.1.0
.venv/bin/python -m pytest
.venv/bin/python -m pytest tests/test_oae1.py
python3 tests/test_channel.py; python3 tests/test_vehicle.py
```

`tests/test_ha_live.py` needs `mosquitto` on the PATH. The T-Box in the tests is simulated.

## License / Lizenz

GNU Affero General Public License v3.0 or later (AGPL-3.0-or-later), see [LICENSE](LICENSE). The car pictures in
`custom_components/adc/www/car` are dvbhannes's work and not covered by it.

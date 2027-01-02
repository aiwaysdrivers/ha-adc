# ADC for Home Assistant

Connects Home Assistant to an **Aiways U5** that runs our T-Box software: a page for the car with its state, preconditioning, a
weekly schedule and, if you allow it, where the car is. Made by the AiwaysDriversCommunity.
*Deutsch: [weiter unten](#adc-für-home-assistant-deutsch).*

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

1. Switch the car on, with the key inside. On the head unit:
   **Settings › Connect › T-Box › Add a device › Home Assistant**. The car shows a code with 12 characters. It
   is valid for 10 minutes and works once.
2. In Home Assistant: type in the code. Dashes and upper or lower case don't matter.
3. Compare the T-Box ID with the one under the code in the car, then submit.

After that the page **Aiways U5** is in the menu on the left.

The owner can remove Home Assistant from the car at any time in the ADC app.

## The page Aiways U5

There is nothing to set up for it, and it is there for every user of your Home Assistant.

* **Vehicle:** charge, range, odometer, location, cabin temperature, 12 V battery. **Lights** flashes the lights to find the car.
* **Climate:** start and stop preconditioning, with temperature, duration (10 minutes at most) and, if you want it, seat heating.
* **Timer** (on the page Climate): one start time for each day of the week. The car keeps the times and starts by itself, even when
  Home Assistant or the internet is off. It has room for four different times; the timer in the phone app takes one of them. The
  times are in Central European Time, the car's clock. Afterwards the page says whether it worked.
* **Details:** tyre pressure and temperature, the lock, and what is open.
* **More:** the car's colour, battery data, and a message on your phone when the 12 V battery gets low. The message is off until an
  administrator chooses a phone with the Home Assistant app.

On a wide screen everything is side by side. With more than one car you choose at the top. The page speaks the language of your
profile: English, German, Danish, Dutch, French, Hebrew or Slovenian. So do the setup, the names of the entities and all messages.

The car reports at once when it is locked, opened, switched on or plugged in, and when its climate starts or stops. Everything else, like
the charge, comes every 10 minutes, less often while it sleeps. The page shows how old the values are; tap on that to ask the car.

## What else it can do

* **Horn,** as an entity.
* **State:** charge, range, 12 V battery, tyre pressure, doors, windows, lock, charging cable and more. While the car
  sleeps, Home Assistant keeps the last value and shows how old it is.
* **Position:** only if you switch it on in the car: **Settings › Connect › T-Box › Position sharing**. **Parked position
  only** shows where the car was left, **Track** also shows it while driving.
* **Warning:** if someone at the car asks for its connected services to be reset, a notice appears under **Settings ›
  Repairs**. Only the owner can cancel that, in the ADC app.

**It cannot** lock, unlock or open the car, and it cannot start it for driving.

**What has run so far:** preconditioning, the car's state and its position, on our own cars. The weekly schedule was saved, read back
and started on time on our T-Box at the bench, not in a car yet. The 12 V message has only run with a simulated car. Seat heating,
flashing and the horn have not been tried on a car yet.

## If preconditioning doesn't start

The car only takes a start when it is off, in P and **locked**, with doors, tailgate, windows, sunroof and bonnet closed, and
with enough charge. That goes for the timer, too. If a start by the button or an automation fails, the page and the sensor
**Precon Result** say why.

After a start by the timer, the page says whether it worked. If it did not, the car does not report the reason. The page names one only
if it can be seen from outside, for example that the car was not locked. If Home Assistant was off or could not reach the car at that
time, the page says nothing about it.

## On the dashboard

* **The same interface as a card:** edit the dashboard › Add card › By card › **Aiways U5**, then choose the car and the paint. If the
  card is not in the list, or a dashboard says "Configuration error", load the browser page once again: it was open before ADC was
  installed.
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

Verbindet Home Assistant mit einem **Aiways U5**, auf dem unsere T-Box-Software läuft: eine Seite für das Auto mit Zustand,
Vorklimatisierung, Wochenplan und, wenn du es erlaubst, wo es steht. Von der AiwaysDriversCommunity.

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

1. Das Auto einschalten, mit dem Schlüssel im Auto. Auf der Head-Unit:
   **Einstellungen › Verbindungsassistent › T-Box › Gerät hinzufügen › Home Assistant**. Das Auto zeigt einen Code
   mit 12 Zeichen. Er gilt 10 Minuten und nur einmal.
2. In Home Assistant: den Code eingeben. Bindestriche sowie Groß- und Kleinschreibung sind egal.
3. Die T-Box-ID mit der unter dem Code im Auto vergleichen, dann absenden.

Danach ist die Seite **Aiways U5** im Menü links.

Der Besitzer kann Home Assistant in der ADC-App jederzeit wieder vom Auto entfernen.

## Die Seite Aiways U5

Dafür ist nichts einzurichten, und jeder Benutzer deines Home Assistant hat sie.

* **Fahrzeug:** Ladestand, Reichweite, Kilometerstand, Standort, Innentemperatur, 12-V-Batterie. **Licht** lässt das Licht blinken,
  um das Auto zu finden.
* **Klima:** Vorklimatisierung starten und stoppen, mit Temperatur, Laufzeit (höchstens 10 Minuten) und, wenn du willst, Sitzheizung.
* **Timer** (auf der Seite Klima): eine Startzeit für jeden Wochentag. Das Auto merkt sich die Zeiten und startet von selbst, auch
  wenn Home Assistant oder das Internet aus ist. Es hat Platz für vier verschiedene Uhrzeiten; der Timer der Handy-App belegt eine
  davon. Die Zeiten gelten in mitteleuropäischer Zeit, das ist die Uhr des Autos. Danach sagt die Seite, ob es geklappt hat.
* **Details:** Reifendruck und -temperatur, das Schloss und was offen ist.
* **Mehr:** die Farbe des Autos, Batteriedaten und eine Nachricht aufs Handy, wenn die 12-V-Batterie schwach wird. Die Nachricht ist
  aus, bis ein Administrator ein Handy mit der Home-Assistant-App auswählt.

Auf einem breiten Bildschirm steht alles nebeneinander. Bei mehreren Autos wählst du oben. Die Seite spricht die Sprache deines
Profils: Deutsch, Englisch, Dänisch, Niederländisch, Französisch, Hebräisch oder Slowenisch. Die Einrichtung, die Namen der Entitäten
und alle Meldungen auch.

Das Auto meldet sich sofort, wenn es verriegelt, geöffnet, eingeschaltet oder angesteckt wird und wenn seine Klimaanlage an- oder
ausgeht. Alles andere, zum Beispiel der Ladestand, kommt alle 10 Minuten, im Schlaf seltener. Die Seite zeigt, wie alt die Werte sind;
tippe darauf, um das Auto zu fragen.

## Was es sonst noch kann

* **Hupe,** als Entität.
* **Zustand:** Ladestand, Reichweite, 12-V-Batterie, Reifendruck, Türen, Fenster, Schloss, Ladekabel und mehr. Schläft das
  Auto, behält Home Assistant den letzten Wert und zeigt, wie alt er ist.
* **Position:** nur, wenn du sie im Auto einschaltest: **Einstellungen › Verbindungsassistent › T-Box › Positionsfreigabe**.
  **Nur Parkposition** zeigt, wo das Auto abgestellt wurde, **Fahrtverlauf** zeigt es auch unterwegs.
* **Warnung:** Verlangt jemand am Auto, die vernetzten Dienste zurückzusetzen, erscheint ein Hinweis unter **Einstellungen ›
  Reparaturen**. Abbrechen kann das nur der Besitzer in der ADC-App.

**Es kann nicht** das Auto verriegeln, entriegeln oder öffnen und auch nicht zum Fahren starten.

**Was schon gelaufen ist:** Vorklimatisierung, Zustand und Position, an unseren eigenen Autos. Den Wochenplan haben wir an unserer
T-Box auf dem Prüfstand gespeichert, wieder ausgelesen und pünktlich starten lassen, noch nicht in einem Auto. Die Nachricht zur
12-V-Batterie lief bisher nur mit einem simulierten Auto. Sitzheizung, Blinken und Hupe haben wir noch an keinem Auto ausprobiert.

## Wenn die Vorklimatisierung nicht startet

Das Auto nimmt einen Start nur an, wenn es aus ist, in P steht und **verriegelt** ist, wenn Türen, Heckklappe, Fenster,
Schiebedach und Motorhaube zu sind und der Ladestand reicht. Das gilt auch für den Timer. Schlägt ein Start über den Knopf oder eine
Automation fehl, sagen die Seite und der Sensor **Vorklimatisierung – Ergebnis**, warum.

Nach einem Start durch den Timer sagt die Seite, ob es geklappt hat. Wenn nicht, meldet das Auto keinen Grund. Die Seite nennt ihn nur,
wenn er von außen zu sehen ist, zum Beispiel dass das Auto nicht verriegelt war. War Home Assistant in dem Moment aus oder das Auto
nicht erreichbar, sagt die Seite nichts dazu.

## Auf dem Dashboard

* **Dieselbe Oberfläche als Karte:** Dashboard bearbeiten › Karte hinzufügen › Nach Karte › **Aiways U5**, dann Auto und Farbe wählen.
  Fehlt die Karte in der Liste oder meldet ein Dashboard „Konfigurationsfehler“, lade die Browserseite einmal neu: Sie war schon offen,
  bevor ADC installiert wurde.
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
* `ui.py` registers the page in the menu and the card, `websocket.py` has the commands they use. Both are `www/adc-u5.js`, with the texts in
  `www/adc-u5-texts.js`. Entities are found through the device and their translation key, never by their name.
* `schedule.py` turns the T-Box's four schedules into one time per weekday and back. `timer.py` watches what becomes of their starts.
  `battery.py` is the 12 V message.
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

`tests/test_ha_live.py` needs `mosquitto` on the PATH, `tests/test_ha_texts.py` and `tests/test_ha_interface.py` (the JavaScript) need
Node. The T-Box in the tests is simulated.

## Credits / Dank

The interface and the car pictures are the work of [dvbhannes](https://github.com/dvbhannes), from his add-on
[Aiways U5 Klima & Dashboard](https://github.com/dvbhannes/Aiways-U5-Klima-Dashboard): the four pages, the temperature dial, the weekly
timer and the 12 V warning. If you have that add-on, you don't need it any more; **Settings › Repairs** says how to remove it.

Thank you, [djnuller](https://github.com/djnuller), for the whole add-on in Danish, Dutch, French, Slovenian and Hebrew, for the layout
from right to left and the first day of the week, and for finding and repairing two faults: a tap meant for one car could start another,
and with Fahrenheit, psi or miles the values and the target temperature were wrong.

Die Oberfläche und die Autobilder sind die Arbeit von [dvbhannes](https://github.com/dvbhannes), aus seinem Add-on
[Aiways U5 Klima & Dashboard](https://github.com/dvbhannes/Aiways-U5-Klima-Dashboard): die vier Seiten, der Temperaturring, der Wochenplan
und die 12-V-Warnung. Wer jenes Add-on hat, braucht es nicht mehr; **Einstellungen › Reparaturen** sagt, wie man es entfernt.

Danke, [djnuller](https://github.com/djnuller), für das ganze Add-on auf Dänisch, Niederländisch, Französisch, Slowenisch und Hebräisch,
für die Darstellung von rechts nach links und den ersten Wochentag und dafür, dass du zwei Fehler gefunden und behoben hast: Ein Tipp,
der für ein Auto gemeint war, konnte ein anderes starten, und mit Fahrenheit, psi oder Meilen stimmten die Werte und die
Zieltemperatur nicht.

## License / Lizenz

GNU Affero General Public License v3.0 or later (AGPL-3.0-or-later), see [LICENSE](LICENSE). The car pictures in
`custom_components/adc/www/car` are dvbhannes's work and not covered by it.

The interface (`custom_components/adc/www/adc-u5.js` and `adc-u5-texts.js`) is based on work by dvbhannes and djnuller. Both have agreed to
this licence for their part.

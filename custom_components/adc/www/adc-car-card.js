/*
 * custom:adc-car-card — the ADC car on a dashboard, values placed on the car picture.
 * Shipped with the ADC integration (served at /adc_static, loaded on every dashboard — no resource to add).
 *
 *   type: custom:adc-car-card
 *   device: <the car's device>        # required (card editor: pick the car)
 *   view: top | hero                  # top = from above (tyres, doors, lock) · hero = front view, charge ring, precon
 *   model: u5                         # pictures exist for the U5
 *   paint: teal | black | white | aubergine
 *   tyre_target: 2.5                  # bar — tyres are coloured by their deviation from it (0.2 amber, 0.4 red)
 *
 * Rules it follows: every value once; no prose; semantic colours only; a stale value is shown as stale
 * (grey, with its time), never as live; precondition Start only while the car can accept it, Stop only while it runs,
 * both with a second tap to confirm. Nothing here acts on its own.
 */
const VERSION = "0.6.0";
const BASE = "/adc_static/car";
const STALE_MIN = 35;
const START_WAIT_S = 60;       // accepted, but the car does not report the climate as running: say so after this
const FAIL_SHOW_MIN = 120;       // how long the last unsuccessful start stays on the card

// ADC tyre targets are always configured in bar, regardless of the HA sensor display unit.
const TO_BAR = { bar: 1, kPa: 0.01, psi: 0.06894757, Pa: 0.00001, hPa: 0.001, mbar: 0.001, cbar: 0.01 };

const MODELS = {
  u5: {
    label: "Aiways U5",
    paints: ["teal", "black", "white", "aubergine"],
    // the pictures are dvbhannes's (Aiways U5 Klima & Dashboard), cut to the car
    top: { aspect: 250 / 518, axleY: [0.2, 0.78], wheelX: [0.1, 0.89] },
    // openings on the top view (fractions of the picture), measured on u5_top_*.webp (250 × 518)
    spots: {
      hood: [0.5, 0.14], trunk: [0.5, 0.94],
      door_fl: [0.09, 0.44], door_fr: [0.9, 0.44], door_rl: [0.09, 0.63], door_rr: [0.9, 0.63],
      window_fl: [0.2, 0.44], window_fr: [0.8, 0.44], window_rl: [0.2, 0.63], window_rr: [0.8, 0.63],
      sunroof: [0.5, 0.6],
    },
  },
};

const T = {
  da: {
    name: "ADC Bil", description: "Se dæktryk, døre, lås og batteriniveau, og styr kabineklimaet.",
    invalid: "Ugyldig kortopsætning", decrease: "Sænk temperaturen", increase: "Hæv temperaturen",
    fl: "VF", fr: "HF", rl: "VB", rr: "HB", locked: "Låst", unlocked: "Ulåst", lock_unknown: "Ukendt låsestatus",
    stand: "Opdateret", offline: "Offline", open: "åben", hood: "Motorhjelm", trunk: "Bagklap", sunroof: "Soltag",
    door: "Dør", window: "Rude", start: "Start", stop: "Stop", sure_start: "Start nu?", sure_stop: "Stop nu?",
    precon: "Kabineklima", range: "km", v12: "12 V",
    retry: "Prøv igen", sending: "Sender …", starting: "Starter …",
    starting_note: "Bilen er ved at vågne. Klimaanlægget kører endnu ikke.",
    not_started: "Ikke startet", f_start: "Start mislykkedes", f_run: "Klimastyring afbrudt",
    f_stop: "Stop mislykkedes", f_set: "Temperaturen blev ikke ændret",
    no_result: "Intet svar fra bilen. Tjek bilens status.",
    not_seen: "Start accepteret, men bilen har ikke bekræftet, at klimaanlægget kører.", ran: "Senest afsluttet kl.",
    pick: "Vælg en ADC-bil i korteditoren.", missing: "Der blev ikke fundet ADC-entiteter for denne enhed.",
    status: { bereit: "Klar", laeuft: "Klimaanlægget kører", fahrzeug_an: "Bilen er tændt", faehrt: "Kører",
      nicht_in_p: "Ikke i P", motorhaube_offen: "Motorhjelmen er åben", soc_niedrig: "Lavt batteriniveau",
      bms_fehler: "Batterifejl", nicht_verriegelt: "Bilen er ikke låst", unbekannt: "Ukendt", offline: "Offline" },
    vehicle: { Klimatisiert: "Klima aktivt", "Lädt": "Oplader", "Fährt": "Kører", "Schläft": "I dvale", An: "Tændt",
      Angesteckt: "Tilsluttet", Geparkt: "Parkeret", unbekannt: "Ukendt" },
    ed: { device: "Bil", view: "Visning", model: "Model", paint: "Farve", tyre_target: "Ønsket dæktryk (bar)",
      top: "Set ovenfra (dæk, døre og lås)", hero: "Set forfra (batteri og klima)",
      teal: "Turkis", black: "Sort", white: "Hvid", aubergine: "Aubergine" },
  },
  fr: {
    name: "Voiture ADC",
    description: "Consultez la pression des pneus, les portes, le verrouillage et la charge de la batterie, et gérez le préconditionnement.",
    invalid: "Configuration de la carte incorrecte", decrease: "Baisser la température",
    increase: "Augmenter la température", fl: "AVG", fr: "AVD", rl: "ARG", rr: "ARD", locked: "Verrouillé",
    unlocked: "Déverrouillé", lock_unknown: "Verrouillage inconnu", stand: "Relevé à", offline: "Hors ligne",
    open: "ouvert", door_open: "ouverte", hood: "Capot", trunk: "Hayon", sunroof: "Toit ouvrant", door: "Porte", window: "Vitre",
    start: "Démarrer", stop: "Arrêter", sure_start: "Démarrer maintenant ?", sure_stop: "Arrêter maintenant ?",
    precon: "Préconditionnement", range: "km", v12: "12 V", retry: "Réessayer", sending: "Envoi…",
    starting: "Démarrage…",
    starting_note: "Réveil du véhicule en cours. La climatisation n’est pas encore en marche.",
    not_started: "Non démarré", f_start: "Échec du démarrage", f_run: "Préconditionnement interrompu",
    f_stop: "Échec de l’arrêt", f_set: "Température refusée",
    no_result: "Aucune réponse du véhicule. Vérifiez son état.",
    not_seen: "Démarrage accepté, mais le véhicule ne confirme pas que la climatisation fonctionne.",
    ran: "Dernière session terminée à", pick: "Choisissez une voiture ADC dans l’éditeur de carte.",
    missing: "Aucune entité ADC trouvée pour cet appareil.",
    status: {
      bereit: "Prêt", laeuft: "En cours", fahrzeug_an: "Contact mis", faehrt: "En route",
      nicht_in_p: "Hors position P", motorhaube_offen: "Capot ouvert", soc_niedrig: "Charge trop faible",
      bms_fehler: "Défaut de batterie", unbekannt: "Inconnu", nicht_verriegelt: "Non verrouillé",
      offline: "Hors ligne",
    },
    vehicle: {
      Klimatisiert: "Préconditionnement", Lädt: "En charge", Fährt: "En route", Schläft: "En veille",
      An: "Contact mis", Angesteckt: "Branché", Geparkt: "Stationné", unbekannt: "Inconnu",
    },
    ed: {
      device: "Voiture", view: "Vue", model: "Modèle", paint: "Couleur",
      tyre_target: "Pression cible des pneus (bar)", top: "Vue de dessus (pneus, portes, verrouillage)",
      hero: "Vue de face (charge, préconditionnement)", teal: "Turquoise", black: "Noir", white: "Blanc",
      aubergine: "Aubergine",
    },
  },
  nl: {
    name: "ADC-auto",
    description: "Bekijk de bandenspanning, portieren, vergrendeling en het laadniveau en bedien de klimaatregeling.",
    invalid: "Ongeldige kaartconfiguratie", decrease: "Temperatuur verlagen", increase: "Temperatuur verhogen",
    fl: "LV", fr: "RV", rl: "LA", rr: "RA", locked: "Vergrendeld", unlocked: "Ontgrendeld",
    lock_unknown: "Slot onbekend", stand: "Bijgewerkt om", offline: "Offline", open: "open", hood: "Motorkap",
    trunk: "Achterklep", sunroof: "Schuifdak", door: "Portier", window: "Raam", start: "Starten",
    stop: "Stoppen", sure_start: "Nu starten?", sure_stop: "Nu stoppen?", precon: "Klimaatregeling",
    range: "km", v12: "12 V", retry: "Opnieuw starten", sending: "Verzenden …", starting: "Bezig met starten …",
    starting_note: "De auto wordt gewekt. De klimaatregeling is nog niet actief.", not_started: "Niet gestart",
    f_start: "Starten mislukt", f_run: "Klimaatregeling afgebroken", f_stop: "Stoppen mislukt",
    f_set: "Temperatuur niet geaccepteerd",
    no_result: "Geen antwoord van de auto. Controleer de status van de auto.",
    not_seen: "Gestart, maar de auto meldt niet dat de klimaatregeling actief is.",
    ran: "Laatste sessie beëindigd om", pick: "Kies een ADC-auto in de kaarteditor.",
    missing: "Geen ADC-entiteiten gevonden voor dit apparaat.",
    status: {
      bereit: "Gereed", laeuft: "Actief", fahrzeug_an: "Auto aan", faehrt: "Rijdt", nicht_in_p: "Niet in P",
      motorhaube_offen: "Motorkap open", soc_niedrig: "Laadniveau te laag", bms_fehler: "Accustoring",
      unbekannt: "Onbekend", nicht_verriegelt: "Niet vergrendeld", offline: "Offline",
    },
    vehicle: {
      Klimatisiert: "Klimaatregeling", Lädt: "Laden", Fährt: "Rijdt", Schläft: "In slaapstand", An: "Aan",
      Angesteckt: "Aangesloten", Geparkt: "Geparkeerd", unbekannt: "Onbekend",
    },
    ed: {
      device: "Auto", view: "Weergave", model: "Model", paint: "Lakkleur",
      tyre_target: "Gewenste bandenspanning (bar)", top: "Bovenaanzicht (banden, portieren, slot)",
      hero: "Vooraanzicht (laadniveau, klimaatregeling)", teal: "Turkoois", black: "Zwart", white: "Wit",
      aubergine: "Aubergine",
    },
  },
  sl: {
    name: "Vozilo ADC",
    description: "Spremljajte tlak v pnevmatikah, vrata, ključavnico in napolnjenost baterije ter upravljajte predklimatizacijo.",
    invalid: "Neveljavne nastavitve kartice", decrease: "Znižaj temperaturo", increase: "Zvišaj temperaturo",
    fl: "SL", fr: "SD", rl: "ZL", rr: "ZD", locked: "Zaklenjeno", unlocked: "Odklenjeno",
    lock_unknown: "Stanje ključavnice ni znano", stand: "Posodobljeno", offline: "Brez povezave",
    open: "odprta", hood_open: "odprt", hood: "Pokrov motorja", trunk: "Prtljažna vrata", sunroof: "Strešno okno", door: "Vrata",
    window: "Okno", start: "Zaženi", stop: "Ustavi", sure_start: "Zaženem zdaj?", sure_stop: "Ustavim zdaj?",
    precon: "Predklimatizacija", range: "km", v12: "12 V", retry: "Zaženi znova", sending: "Pošiljanje …",
    starting: "Zagon …", starting_note: "Vozilo se prebuja. Klimatska naprava še ne deluje.",
    not_started: "Ni zagnano", f_start: "Zagon ni uspel", f_run: "Predklimatizacija je bila prekinjena",
    f_stop: "Zaustavitev ni uspela", f_set: "Temperatura ni bila sprejeta",
    no_result: "Vozilo ni vrnilo rezultata. Preverite njegovo stanje.",
    not_seen: "Zagon je potrjen, vendar vozilo ne sporoča, da klimatska naprava deluje.",
    ran: "Zadnje delovanje se je končalo ob", pick: "V urejevalniku kartice izberite vozilo ADC.",
    missing: "Za to napravo ni bilo mogoče najti entitet ADC.",
    status: {
      bereit: "Pripravljeno", laeuft: "Deluje", fahrzeug_an: "Vozilo je vklopljeno", faehrt: "Vožnja",
      nicht_in_p: "Prestavna ročica ni v položaju P", motorhaube_offen: "Pokrov motorja je odprt",
      soc_niedrig: "Prenizka napolnjenost baterije", bms_fehler: "Okvara baterije", unbekannt: "Neznano",
      nicht_verriegelt: "Vozilo ni zaklenjeno", offline: "Brez povezave",
    },
    vehicle: {
      Klimatisiert: "Predklimatizacija", Lädt: "Polnjenje", Fährt: "Vožnja", Schläft: "V mirovanju",
      An: "Vklopljeno", Angesteckt: "Priključeno", Geparkt: "Parkirano", unbekannt: "Neznano",
    },
    ed: {
      device: "Vozilo", view: "Pogled", model: "Model", paint: "Barva",
      tyre_target: "Ciljni tlak v pnevmatikah (bar)", top: "Od zgoraj (pnevmatike, vrata, ključavnica)",
      hero: "Od spredaj (napolnjenost baterije, predklimatizacija)", teal: "Turkizna", black: "Črna",
      white: "Bela", aubergine: "Barva jajčevca",
    },
  },
  he: {
    name: "רכב ADC", description: "הצגת לחץ האוויר בצמיגים, מצב הדלתות, הנעילה ורמת הטעינה ושליטה במיזוג מראש.",
    invalid: "הגדרת הכרטיס אינה תקינה", decrease: "הורדת הטמפרטורה", increase: "העלאת הטמפרטורה", fl: "ק״ש",
    fr: "ק״י", rl: "א״ש", rr: "א״י", locked: "נעול", unlocked: "לא נעול", lock_unknown: "מצב נעילה לא ידוע",
    stand: "עדכון", offline: "לא מחובר", open: "פתוח", door_open: "פתוחה", trunk_open: "פתוחה", hood: "מכסה מנוע", trunk: "דלת תא המטען",
    sunroof: "חלון גג", door: "דלת", window: "חלון", start: "הפעלה", stop: "עצירה", sure_start: "להפעיל עכשיו?",
    sure_stop: "לעצור עכשיו?", precon: "מיזוג מראש", range: "ק״מ", v12: "12 V", retry: "ניסיון נוסף",
    sending: "שולח…", starting: "מפעיל…", starting_note: "הרכב מתעורר. המיזוג עדיין אינו פועל.",
    not_started: "לא הופעל", f_start: "ההפעלה נכשלה", f_run: "המיזוג מראש הופסק", f_stop: "העצירה נכשלה",
    f_set: "הטמפרטורה לא התקבלה", no_result: "לא התקבלה תוצאה מהרכב. בדקו את מצבו.",
    not_seen: "ההפעלה אושרה אך הרכב אינו מדווח שהמיזוג פועל.", ran: "הפעולה האחרונה הסתיימה בשעה",
    pick: "בחרו רכב ADC בעורך הכרטיס.", missing: "לא נמצאו ישויות ADC עבור מכשיר זה.",
    status: {
      bereit: "מוכן", laeuft: "פעיל", fahrzeug_an: "הרכב פועל", faehrt: "בנסיעה", nicht_in_p: "לא במצב חניה",
      motorhaube_offen: "מכסה המנוע פתוח", soc_niedrig: "רמת הטעינה נמוכה מדי", bms_fehler: "תקלה בסוללה",
      unbekannt: "לא ידוע", nicht_verriegelt: "לא נעול", offline: "לא מחובר",
    },
    vehicle: {
      Klimatisiert: "מיזוג מראש", Lädt: "בטעינה", Fährt: "בנסיעה", Schläft: "במצב שינה", An: "מופעל",
      Angesteckt: "מחובר לטעינה", Geparkt: "חונה", unbekannt: "לא ידוע",
    },
    ed: {
      device: "רכב", view: "תצוגה", model: "דגם", paint: "צבע", tyre_target: "לחץ אוויר רצוי בצמיגים (בר)",
      top: "מבט מלמעלה (צמיגים, דלתות ונעילה)", hero: "מבט מלפנים (טעינה ומיזוג מראש)", teal: "טורקיז",
      black: "שחור", white: "לבן", aubergine: "חציל",
    },
  },
  de: {
    name: "ADC Auto", description: "Das ADC-Auto mit Werten am Fahrzeugbild — Reifen, Türen, Schloss, Ladestand, Vorklimatisierung.",
    invalid: "Ungültige Kartenkonfiguration", decrease: "Temperatur senken", increase: "Temperatur erhöhen",
    fl: "VL", fr: "VR", rl: "HL", rr: "HR", locked: "Verriegelt", unlocked: "Entriegelt", lock_unknown: "Schloss ?",
    stand: "Stand", offline: "Offline", open: "offen", hood: "Motorhaube", trunk: "Heckklappe", sunroof: "Schiebedach",
    door: "Tür", window: "Fenster", start: "Starten", stop: "Stoppen", sure_start: "Wirklich starten?",
    sure_stop: "Wirklich stoppen?", precon: "Vorklimatisierung", range: "km", v12: "12 V",
    retry: "Erneut starten", sending: "Wird gesendet …", starting: "Startet …",
    starting_note: "Das Auto wird geweckt. Noch läuft die Klimaanlage nicht.",
    not_started: "Nicht gestartet", f_start: "Start fehlgeschlagen", f_run: "Vorklimatisierung abgebrochen",
    f_stop: "Stoppen fehlgeschlagen", f_set: "Temperatur nicht übernommen",
    no_result: "Kein Ergebnis vom Auto. Bitte den Zustand prüfen.",
    not_seen: "Gestartet, aber das Auto meldet keine laufende Klimaanlage.", ran: "Zuletzt gelaufen, beendet um",
    pick: "Bitte im Karten-Editor ein ADC-Auto wählen.", missing: "Für dieses Gerät wurden keine ADC-Entitäten gefunden.",
    status: { bereit: "Bereit", laeuft: "Läuft", fahrzeug_an: "Fahrzeug an", faehrt: "Fährt", nicht_in_p: "Nicht in P",
      motorhaube_offen: "Motorhaube offen", soc_niedrig: "Ladestand zu niedrig", bms_fehler: "Batteriefehler",
      nicht_verriegelt: "Nicht verriegelt",
      unbekannt: "Unbekannt", offline: "Offline" },
    vehicle: {},
    ed: { device: "Auto", view: "Ansicht", model: "Modell", paint: "Lackfarbe", tyre_target: "Reifen-Solldruck (bar)",
      top: "Von oben (Reifen, Türen, Schloss)", hero: "Front (Ladestand, Vorklimatisierung)",
      teal: "Türkis", black: "Schwarz", white: "Weiß", aubergine: "Aubergine" },
  },
  en: {
    name: "ADC Car", description: "View tyre pressure, doors, lock and battery level, and control preconditioning.",
    invalid: "Invalid card configuration", decrease: "Decrease temperature", increase: "Increase temperature",
    fl: "FL", fr: "FR", rl: "RL", rr: "RR", locked: "Locked", unlocked: "Unlocked", lock_unknown: "Lock ?",
    stand: "As of", offline: "Offline", open: "open", hood: "Bonnet", trunk: "Tailgate", sunroof: "Sunroof",
    door: "Door", window: "Window", start: "Start", stop: "Stop", sure_start: "Start now?", sure_stop: "Stop now?",
    precon: "Preconditioning", range: "km", v12: "12 V",
    retry: "Start again", sending: "Sending …", starting: "Starting …",
    starting_note: "Waking the car. The climate is not running yet.",
    not_started: "Not started", f_start: "Start failed", f_run: "Preconditioning aborted",
    f_stop: "Stop failed", f_set: "Temperature not accepted",
    no_result: "No result from the car. Please check its state.",
    not_seen: "Started, but the car does not report a running climate.", ran: "Last run ended at",
    pick: "Pick an ADC car in the card editor.", missing: "No ADC entities found for this device.",
    status: { bereit: "Ready", laeuft: "Running", fahrzeug_an: "Car on", faehrt: "Driving", nicht_in_p: "Not in P",
      motorhaube_offen: "Bonnet open", soc_niedrig: "SoC too low", bms_fehler: "Battery fault", unbekannt: "Unknown",
      nicht_verriegelt: "Not locked",
      offline: "Offline" },
    // the vehicle_status sensor's states are fixed German words (dashboards compare them) — shown in English here
    vehicle: { Klimatisiert: "Preconditioning", "Lädt": "Charging", "Fährt": "Driving", "Schläft": "Asleep", An: "On",
      Angesteckt: "Plugged in", Geparkt: "Parked", unbekannt: "Unknown" },
    ed: { device: "Car", view: "View", model: "Model", paint: "Paint", tyre_target: "Tyre target pressure (bar)",
      top: "From above (tyres, doors, lock)", hero: "Front (charge, preconditioning)",
      teal: "Teal", black: "Black", white: "White", aubergine: "Aubergine" },
  },
};

const C = { ok: "#3ED598", warn: "#F4B740", danger: "#FF5A4E", teal: "#00CFB4", grey: "#5E6874",
  surface: "#16191F", surface2: "#1E232B", line: "#2A2F38", hi: "#F2F4F6", mid: "#9BA6B2" };

const secondary = `var(--secondary-text-color, ${C.mid})`;
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
// The card picker and static editor schema have no hass instance.
function lang(hass) {
  const language = hass?.locale?.language || hass?.language || document.documentElement.lang || "en";
  const base = language.toLowerCase().split(/[-_]/)[0];
  return Object.hasOwn(T, base) ? base : "en";
}

class AdcCarCard extends HTMLElement {
  static getConfigForm() {
    const labels = T[lang()].ed;
    return {
      schema: [
        { name: "device", required: true, selector: { device: { filter: { integration: "adc" } } } },
        { name: "view", selector: { select: { mode: "dropdown", options: [
          { value: "top", label: labels.top }, { value: "hero", label: labels.hero }] } } },
        { type: "grid", name: "", schema: [
          { name: "model", selector: { select: { mode: "dropdown", options: [{ value: "u5", label: "Aiways U5" }] } } },
          { name: "paint", selector: { select: { mode: "dropdown", options: MODELS.u5.paints.map((p) => ({ value: p, label: labels[p] || p })) } } },
        ] },
        { name: "tyre_target", selector: { number: { min: 1.5, max: 3.5, step: 0.05, mode: "box", unit_of_measurement: "bar" } } },
      ],
      computeLabel: (s, _data, hass) => T[lang(hass)]?.ed[s.name] ?? s.name,
    };
  }

  static getStubConfig(hass) {
    const e = Object.values(hass?.entities || {}).find((x) => x.platform === "adc" && x.device_id);
    return { device: e?.device_id || "", view: "top", model: "u5", paint: "teal", tyre_target: 2.5 };
  }

  setConfig(config) {
    if (!config) throw new Error(T[lang(this._hass)].invalid);
    if (this._config?.device !== config.device) {
      this._cancelConfirmation();
      this._sending = false;
      this._error = null;
    }
    this._config = { view: "top", model: "u5", paint: "teal", tyre_target: 2.5, ...config };
    this._key = null;
    if (this._hass) this._render();
  }

  set hass(hass) {
    this._hass = hass;
    this._render();
  }

  connectedCallback() {
    // staleness turns grey/amber with time even when no entity changes (a dormant car is silent for 25–30 min)
    this._timer = setInterval(() => { this._key = null; this._render(); }, 60000);
  }

  disconnectedCallback() {
    clearInterval(this._timer);
    clearTimeout(this._waitTimer);
    this._cancelConfirmation();
  }

  getCardSize() { return this._config?.view === "hero" ? 7 : 6; }

  getGridOptions() { return { columns: 12, min_columns: 6, rows: "auto" }; }

  // ---- entities --------------------------------------------------------------------------------------------------
  _prefix() {
    const dev = this._config?.device;
    if (!dev || !this._hass) return null;
    const online = Object.values(this._hass.entities || {}).find(
      (e) => e.device_id === dev && e.platform === "adc" && /^binary_sensor\..+_online$/.test(e.entity_id));
    return online ? online.entity_id.slice("binary_sensor.".length, -"_online".length) : null;
  }

  _s(domain, key) {
    return this._hass.states[`${domain}.${this._p}_${key}`];
  }

  _num(domain, key) {
    const st = this._s(domain, key);
    const v = st ? parseFloat(st.state) : NaN;
    return Number.isFinite(v) ? v : null;
  }

  _unit(key, fallback) {
    return this._s("sensor", key)?.attributes?.unit_of_measurement || fallback;
  }

  _temperatureUnit() {
    return this._hass.config?.unit_system?.temperature || "°C";
  }

  _fmt(v, digits) {
    return v == null ? "–" : new Intl.NumberFormat(this._hass.locale?.language || "en",
      { minimumFractionDigits: digits, maximumFractionDigits: digits }).format(v);
  }

  _ageMin() {
    const st = this._s("sensor", "last_update");
    const t = st && Date.parse(st.state);
    return Number.isFinite(t) ? (Date.now() - t) / 60000 : null;
  }

  _standText() {
    const st = this._s("sensor", "last_update");
    const t = st && Date.parse(st.state);
    if (!Number.isFinite(t)) return "–";
    const d = new Date(t);
    const sameDay = new Date().toDateString() === d.toDateString();
    return new Intl.DateTimeFormat(this._hass.locale?.language || "en",
      sameDay ? { hour: "2-digit", minute: "2-digit" } : { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" }).format(d);
  }

  _stale() {
    const online = this._s("binary_sensor", "online");
    const age = this._ageMin();
    return online?.state !== "on" || age == null || age > STALE_MIN;
  }

  _img(view) {
    const m = MODELS[this._config.model] || MODELS.u5;
    const paint = m.paints.includes(this._config.paint) ? this._config.paint : m.paints[0];
    return `${BASE}/${this._config.model in MODELS ? this._config.model : "u5"}_${view}_${paint}.webp`;
  }

  // ---- render ----------------------------------------------------------------------------------------------------
  _render() {
    if (!this._hass || !this._config) return;
    if (!this.shadowRoot) this.attachShadow({ mode: "open" });
    const prefix = this._prefix();
    if (prefix !== this._p) this._cancelConfirmation();
    this._p = prefix;
    const t = T[lang(this._hass)];
    const gate = this._p ? this._gate() : null;
    const out = this._p ? this._outcome(t, gate) : null;
    const climate = this._s("climate", "precon");
    if (this._confirm) {
      const expected = this._confirm === "start" ? "bereit" : "laeuft";
      if (gate !== expected || !climate || climate.state === "unavailable" || this._config.view !== "hero" ||
          (this._confirm === "start" && out?.kind === "wait")) this._cancelConfirmation();
    }
    const ids = this._p ? Object.keys(this._hass.states).filter((id) => id.includes(`.${this._p}_`)) : [];
    const key = JSON.stringify([this._config, lang(this._hass), this._confirm, gate, out,
      this._temperatureUnit(), ids.map((id) => {
        const { state, attributes } = this._hass.states[id];
        return [id, state, attributes.temperature, attributes.unit_of_measurement];
      })]);
    if (key === this._key) return;
    this._key = key;
    clearTimeout(this._waitTimer);
    if (out?.kind === "wait") {
      this._waitTimer = setTimeout(() => { this._key = null; this._render(); }, 5000);   // "starting" must not stay for ever
    }
    let body;
    if (!this._config.device) body = `<div class="msg">${esc(t.pick)}</div>`;
    else if (!this._p) body = `<div class="msg">${esc(t.missing)}</div>`;
    else body = this._config.view === "hero" ? this._hero(t, gate, out) : this._top(t);
    this.shadowRoot.innerHTML = `<style>${CSS}</style><ha-card>${body}</ha-card>`;
    this._wire();
  }

  /** Why a start is possible or not. An offline T-Box cannot receive a command: never offer one then. */
  _gate() {
    if (this._s("binary_sensor", "online")?.state !== "on") return "offline";
    return this._s("climate", "precon")?.attributes?.precon_status || this._s("sensor", "precon_status")?.state || "unbekannt";
  }

  _hhmm(ms) {
    return new Intl.DateTimeFormat(this._hass.locale?.language || "en", { hour: "2-digit", minute: "2-digit" }).format(new Date(ms));
  }

  /** What became of the last precondition command, for the button area: null or
   *  {kind: "wait" | "fail" | "warn" | "done", word, title, note}. "Running" is only said once the car reports it. */
  _outcome(t, gate) {
    if (this._error) return { kind: "fail", word: this._errorStart ? t.not_started : null, title: t[this._errorTitle] || t.f_start, note: this._error };
    if (this._sending) return { kind: "wait", word: t.sending, title: t.sending, note: "" };
    const st = this._s("sensor", "precon_result");
    const at = st ? st.attributes.ts_ms || Date.parse(st.last_changed) : NaN;
    if (!Number.isFinite(at)) return null;
    const age = Date.now() - at, a = st.attributes, cmd = a.cmd || "precon.start";
    if (age > FAIL_SHOW_MIN * 60000) return null;
    const start = cmd === "precon.start";
    const running = gate === "laeuft";
    const why = a.reason_text || a.reason;
    if (["failed", "refused"].includes(st.state) || (st.state === "sent" && why)) {
      if (start && running) return null;                       // something runs all the same (started elsewhere)
      const aborted = start && ["lost_sight", "step_failed"].includes(String(a.reason || "").split(":")[0]);
      return { kind: "fail", word: start && !aborted ? t.not_started : null, note: why || t.no_result,
        title: `${start ? (aborted ? t.f_run : t.f_start) : cmd === "precon.stop" ? t.f_stop : t.f_set} · ${this._hhmm(at)}` };
    }
    if (!start) return null;
    if (["sent", "accepted"].includes(st.state)) {
      const climate = this._s("binary_sensor", "climate_running")?.state;
      if (running && (climate === "on" || climate === undefined)) return null;
      if (age < START_WAIT_S * 1000) return { kind: "wait", word: t.starting, title: t.starting, note: t.starting_note };
      if (running) return { kind: "warn", word: null, title: t.not_seen, note: "" };
      return { kind: "fail", word: t.not_started, title: `${t.f_start} · ${this._hhmm(at)}`, note: t.no_result };
    }
    if (st.state === "done" && !running) return { kind: "done", word: null, title: `${t.ran} ${this._hhmm(at)}`, note: "" };
    return null;
  }

  _tyreColor(bar) {
    if (bar == null) return C.grey;
    const d = Math.abs(bar - (parseFloat(this._config.tyre_target) || 2.5));
    return d >= 0.4 ? C.danger : d >= 0.2 ? C.warn : C.ok;
  }

  _header(t, extra = "") {
    const stale = this._stale();
    const online = this._s("binary_sensor", "online")?.state === "on";
    const standCol = !online ? C.grey : stale ? C.warn : secondary;
    return `<div class="hdr">${extra}<span class="stand" style="color:${standCol}" data-more="sensor.${this._p}_last_update">
      ${online ? "" : `<span class="dot" style="background:${C.grey}"></span>${esc(t.offline)} · `}${esc(t.stand)} <bdi dir="ltr">${esc(this._standText())}</bdi></span></div>`;
  }

  _top(t) {
    const m = (MODELS[this._config.model] || MODELS.u5);
    const { aspect, axleY, wheelX } = m.top;
    const stale = this._stale();
    const tyre = (w) => {
      const pressure = this._num("sensor", `tpms_${w}`);
      const unit = this._unit(`tpms_${w}`, "bar");
      const bar = pressure != null && Object.hasOwn(TO_BAR, unit) ? pressure * TO_BAR[unit] : null;
      const digits = unit === "bar" ? 2 : unit === "psi" ? 1 : 0;
      const tempUnit = this._unit(`tpms_${w}_temp`, "°C");
      const temp = this._num("sensor", `tpms_${w}_temp`);
      const col = stale && bar != null ? C.mid : this._tyreColor(bar);
      return { bar, temp, col, html: `<div class="tyre" style="border-color:${col}73" data-more="sensor.${this._p}_tpms_${w}">
        <div class="tl"><span>${esc(t[w])}</span><span>${temp == null ? "" : `${esc(this._fmt(temp, 0))} ${esc(tempUnit)}`}</span></div>
        <div class="tv" style="color:${col}">${esc(this._fmt(pressure, digits))}<span class="u"> ${esc(unit)}</span></div></div>` };
    };
    const ty = { fl: tyre("fl"), fr: tyre("fr"), rl: tyre("rl"), rr: tyre("rr") };
    // openings on the car: doors/bonnet/tailgate (binary, on = open) red; windows/sunroof (%) amber
    const marks = [];
    const chips = [];
    for (const k of ["hood", "trunk", "door_fl", "door_fr", "door_rl", "door_rr"]) {
      if (this._s("binary_sensor", k)?.state === "on") {
        const [x, y] = m.spots[k];
        marks.push(`<span class="mark" style="left:${x * 100}%;top:${y * 100}%;background:${C.danger}"></span>`);
        const name = k.startsWith("door_") ? `${t.door} ${t[k.slice(5)]}` : t[k];
        const open = k.startsWith("door_") ? t.door_open : t[k + "_open"];
        chips.push(`<span class="chip" style="border-color:${C.danger}99;color:${C.danger}" data-more="binary_sensor.${this._p}_${k}">${esc(name)} ${esc(open ?? t.open)}</span>`);
      }
    }
    for (const k of ["window_fl", "window_fr", "window_rl", "window_rr", "sunroof"]) {
      const pct = this._num("sensor", k);
      if (pct != null && pct > 0) {
        const [x, y] = m.spots[k];
        marks.push(`<span class="mark small" style="left:${x * 100}%;top:${y * 100}%;background:${C.warn}"></span>`);
        const name = k === "sunroof" ? t.sunroof : `${t.window} ${t[k.slice(7)]}`;
        chips.push(`<span class="chip" style="border-color:${C.warn}99;color:${C.warn}" data-more="sensor.${this._p}_${k}">${esc(name)} <bdi dir="ltr">${esc(this._fmt(pct, 0))} %</bdi></span>`);
      }
    }
    const wheelDots = [["fl", 0, 0], ["fr", 1, 0], ["rl", 0, 1], ["rr", 1, 1]].map(([w, xi, yi]) =>
      `<span class="wheel" style="left:${wheelX[xi] * 100}%;top:${axleY[yi] * 100}%;background:${ty[w].col}"></span>`).join("");
    const lock = this._s("binary_sensor", "lock")?.state;          // HA lock class: on = UNLOCKED
    const lockHtml = lock === "off" ? `<span class="chip" style="border-color:${C.ok}99;color:${C.ok}" data-more="binary_sensor.${this._p}_lock"><ha-icon icon="mdi:lock"></ha-icon>${esc(t.locked)}</span>`
      : lock === "on" ? `<span class="chip" style="border-color:${C.warn}99;color:${C.warn}" data-more="binary_sensor.${this._p}_lock"><ha-icon icon="mdi:lock-open-variant"></ha-icon>${esc(t.unlocked)}</span>`
        : `<span class="chip" style="border-color:${C.line};color:${C.mid}" data-more="binary_sensor.${this._p}_lock"><ha-icon icon="mdi:lock-question"></ha-icon>${esc(t.lock_unknown)}</span>`;
    const side = (a, b) => `<div class="side">
      <div class="slot" style="top:${axleY[0] * 100}%">${a}</div><div class="slot" style="top:${axleY[1] * 100}%">${b}</div></div>`;
    return `${this._header(t, lockHtml)}
      <div class="top" style="--aspect:${aspect}">
        ${side(ty.fl.html, ty.rl.html)}
        <div class="car ${stale ? "dim" : ""}" data-more="sensor.${this._p}_vehicle_status">
          <img src="${this._img("top")}" alt="">${wheelDots}${marks.join("")}</div>
        ${side(ty.fr.html, ty.rr.html)}
      </div>
      ${chips.length ? `<div class="chips">${chips.join("")}</div>` : ""}`;
  }

  _hero(t, gate, out) {
    const stale = this._stale();
    const soc = this._num("sensor", "hv_soc");
    const range = this._num("sensor", "range");
    const v12 = this._num("sensor", "12v_voltage");
    const status = this._s("sensor", "vehicle_status")?.state;
    const climate = this._hass.states[`climate.${this._p}_precon`];
    const online = this._s("binary_sensor", "online")?.state === "on";
    const charging = status === "Lädt";
    const ringCol = stale || soc == null ? C.grey : charging ? C.ok : soc < 10 ? C.danger : soc < 20 ? C.warn : C.teal;
    const pct = Math.max(0, Math.min(100, soc ?? 0));
    const gateCol = gate === "laeuft" ? C.ok : gate === "bereit" ? C.teal : ["unbekannt", "offline"].includes(gate) ? C.grey : C.warn;
    const waiting = out?.kind === "wait";
    const wide = out && out.kind !== "done" ? " wide" : "";
    let btn = "";
    if (climate && climate.state !== "unavailable" && !(waiting && gate !== "laeuft")) {
      if (gate === "bereit") {
        btn = this._confirm === "start"
          ? `<button class="act warn${wide}" data-act="start-go">${esc(t.sure_start)}</button>`
          : `<button class="act${wide}" data-act="start"><ha-icon icon="mdi:fan"></ha-icon>${esc(out?.kind === "fail" ? t.retry : t.start)}</button>`;
      } else if (gate === "laeuft") {
        btn = this._confirm === "stop"
          ? `<button class="act warn${wide}" data-act="stop-go">${esc(t.sure_stop)}</button>`
          : `<button class="act stop${wide}" data-act="stop"><ha-icon icon="mdi:fan-off"></ha-icon>${esc(t.stop)}</button>`;
      }
    }
    const target = climate?.attributes?.temperature;
    const col = { fail: C.danger, warn: C.warn, wait: C.teal, done: C.mid }[out?.kind];
    const icon = { fail: "mdi:alert-circle", warn: "mdi:alert", wait: "mdi:progress-clock", done: "mdi:check-circle-outline" }[out?.kind];
    const box = out ? `<div class="out ${out.kind}" role="${out.kind === "fail" ? "alert" : "status"}" data-more="sensor.${this._p}_precon_result">
          <ha-icon icon="${icon}"></ha-icon><div><b>${esc(out.title)}</b>${out.note ? `<span>${esc(out.note)}</span>` : ""}</div></div>` : "";
    const temp = climate ? `<div class="temp">
        <button class="pm" data-act="minus" aria-label="${esc(t.decrease)}">−</button>
        <span data-more="climate.${this._p}_precon">${esc(this._fmt(target, 1))} ${esc(this._temperatureUnit())}</span>
        <button class="pm" data-act="plus" aria-label="${esc(t.increase)}">+</button></div>` : "";
    return `${this._header(t, `<span class="word" data-more="sensor.${this._p}_vehicle_status">${esc(t.vehicle[status] ?? status ?? "–")}</span>`)}
      <div class="hero">
        <div class="ring" style="--p:${pct};--c:${ringCol}" data-more="sensor.${this._p}_hv_soc">
          <div class="inner">
            <img class="${stale ? "dim" : ""}" src="${this._img("front")}" alt="">
            <div class="nums"><span class="big" style="color:${stale ? secondary : "inherit"}">${esc(this._fmt(soc, 0))}<small> %</small></span>
              <span class="rng" data-more="sensor.${this._p}_range">${esc(this._fmt(range, 0))} ${esc(this._unit("range", t.range))}</span></div>
          </div>
        </div>
      </div>
      <div class="row">
        <span class="v12" data-more="sensor.${this._p}_12v_voltage">${esc(t.v12)} <b>${esc(this._fmt(v12, 2))}</b> V</span>
      </div>
      <div class="precon">
        <div class="pl"><span class="pt">${esc(t.precon)}</span>
          <span class="pg" style="color:${out?.word ? col : gateCol}" data-more="sensor.${this._p}_precon_status">${esc(out?.word || (t.status[gate] ?? gate))}</span></div>
        ${temp}${box}${btn}
      </div>`;
  }

  // ---- interaction ---------------------------------------------------------------------------------------------
  _wire() {
    this.shadowRoot.querySelectorAll("[data-more]").forEach((el) => el.addEventListener("click", (ev) => {
      ev.stopPropagation();
      this.dispatchEvent(new CustomEvent("hass-more-info", { bubbles: true, composed: true,
        detail: { entityId: el.dataset.more } }));
    }));
    this.shadowRoot.querySelectorAll("[data-act]").forEach((el) => el.addEventListener("click", (ev) => {
      ev.stopPropagation();
      this._act(el.dataset.act);
    }));
  }

  _cancelConfirmation() {
    clearTimeout(this._confirmTimer);
    this._confirm = null;
  }

  async _act(a) {
    if (a.endsWith("-go") && a !== this._confirm + "-go") return;
    const device = this._config.device;
    const entity_id = `climate.${this._p}_precon`;
    const climate = this._hass.states[entity_id];
    const call = async (svc, data = {}) => {
      const start = svc === "turn_on";
      this._error = null;
      this._sending = start;
      this._key = null;
      this._render();
      try {
        await this._hass.callService("climate", svc, { entity_id, ...data });
      } catch (e) {
        if (device !== this._config.device) return;
        this._error = e?.message || String(e);
        this._errorStart = start;
        this._errorTitle = start ? "f_start" : svc === "turn_off" ? "f_stop" : "f_set";
      }
      if (device !== this._config.device) return;
      this._sending = false;
      this._key = null;
      this._render();
    };
    if (a === "start" || a === "stop") {
      this._confirm = a;
      clearTimeout(this._confirmTimer);
      this._confirmTimer = setTimeout(() => { this._confirm = null; this._key = null; this._render(); }, 4000);
      this._key = null;
      this._render();
      return;
    }
    this._cancelConfirmation();
    if (a === "start-go") await call("turn_on");
    else if (a === "stop-go") await call("turn_off");
    else if (a === "plus" || a === "minus") {
      const { temperature, min_temp, max_temp, target_temp_step } = climate?.attributes || {};
      if (!Number.isFinite(temperature) || climate.state === "unavailable") return;
      // HA converts target and limits to °F, but older versions still report the native 0.5 °C step.
      const fahrenheit = this._temperatureUnit() === "°F";
      const step = Math.max(target_temp_step || 0, fahrenheit ? 0.9 : 0.5);
      // Snap rounded Fahrenheit readings back to the car's half-degree Celsius scale.
      const current = fahrenheit ? Math.round((temperature - 32) / 0.9) * 0.9 + 32 : temperature;
      const min = min_temp ?? (fahrenheit ? 61 : 16);
      const max = max_temp ?? (fahrenheit ? 89.5 : 32);
      const value = current + (a === "plus" ? step : -step);
      const next = Math.min(max, Math.max(min, Math.round(value * 10) / 10));
      if (next !== temperature) await call("set_temperature", { temperature: next });
    }
  }
}

const CSS = `
  :host { display:block; }
  ha-card { background: var(--ha-card-background, var(--card-background-color, ${C.surface})); padding: 14px 14px 16px;
    color: var(--primary-text-color, ${C.hi}); overflow: hidden; }
  .msg { color: var(--secondary-text-color, ${C.mid}); padding: 12px 4px; }
  .hdr { display:flex; align-items:center; justify-content:space-between; gap:8px; min-height:30px; margin-bottom:6px; }
  .stand { font-size: 12px; cursor:pointer; white-space:nowrap; margin-inline-start:auto; }
  .dot { display:inline-block; width:7px; height:7px; border-radius:50%; margin-inline-end:5px; vertical-align:middle; }
  .word { font-size: 20px; font-weight: 700; letter-spacing: .2px; cursor:pointer; }
  .chip { display:inline-flex; align-items:center; gap:5px; padding: 4px 10px; border:1px solid; border-radius: 999px;
    font-size: 12.5px; font-weight: 600; background: ${C.surface2}; cursor:pointer; white-space:nowrap; }
  .chip ha-icon { --mdc-icon-size: 16px; }
  .chips { display:flex; flex-wrap:wrap; gap:6px; justify-content:center; margin-top:10px; }
  /* Inherit the dashboard direction except for physical positions and numeric scales. */
  .top, .nums, .temp, .v12 { direction:ltr; unicode-bidi:isolate; }
  .top { display:grid; grid-template-columns: 1fr clamp(112px, 34%, 220px) 1fr; gap: 10px; align-items:stretch; }
  .car { position:relative; aspect-ratio: var(--aspect); cursor:pointer; }
  .car img { width:100%; height:100%; object-fit:contain; display:block; filter: drop-shadow(0 8px 18px rgba(0,0,0,.55)); }
  .dim img, img.dim { opacity:.45; filter: grayscale(.8) drop-shadow(0 8px 18px rgba(0,0,0,.55)); }
  .wheel { position:absolute; width:13%; aspect-ratio:1; border-radius:50%; transform:translate(-50%,-50%);
    border: 1.5px solid rgba(14,16,19,.75); }
  .mark { position:absolute; width:14%; aspect-ratio:1; border-radius:50%; transform:translate(-50%,-50%);
    box-shadow: 0 0 0 4px rgba(255,90,78,.25), 0 0 14px rgba(255,90,78,.8); }
  .mark.small { width:9%; box-shadow: 0 0 0 3px rgba(244,183,64,.25), 0 0 10px rgba(244,183,64,.7); }
  .side { position:relative; }
  .slot { position:absolute; left:0; right:0; transform: translateY(-50%); }
  .tyre { background:${C.surface2}; border:1.5px solid; border-radius:14px; padding: 8px 12px 9px; cursor:pointer;
    container-type: inline-size; }
  .tl { display:flex; justify-content:space-between; gap:6px; color:${C.mid}; font-size: 12px; font-weight:600; }
  .tl span:last-child { font-weight:500; }
  .tv { font-weight: 800; font-size: clamp(15px, 17cqw, 24px); line-height:1.15; margin-top:2px; overflow-wrap:anywhere; }
  .tv .u { font-weight: 600; font-size: .62em; color:${C.mid}; }
  .hero { display:flex; justify-content:center; padding: 4px 0 8px; }
  .ring { --p: 0; --c: ${C.teal}; width: min(100%, 300px); aspect-ratio:1; border-radius:50%; cursor:pointer;
    background: conic-gradient(var(--c) calc(var(--p) * 1%), ${C.line} 0); padding: 7px; box-sizing:border-box; }
  .inner { width:100%; height:100%; border-radius:50%; background: var(--ha-card-background, var(--card-background-color, ${C.surface}));
    position:relative; display:flex; align-items:center; justify-content:center; overflow:hidden; }
  .inner img { width: 80%; margin-top: -14%; filter: drop-shadow(0 10px 16px rgba(0,0,0,.6)); }
  .nums { position:absolute; bottom: 13%; left:0; right:0; display:flex; flex-direction:column; align-items:center; }
  .big { font-size: 36px; font-weight: 800; line-height:1; }
  .big small { font-size: 18px; font-weight: 700; }
  .rng { font-size: 14px; color:${secondary}; margin-top: 3px; cursor:pointer; }
  .row { display:flex; justify-content:center; margin: 2px 0 10px; }
  .v12 { font-size: 13px; color:${secondary}; cursor:pointer; }
  .v12 b { color: var(--primary-text-color, ${C.hi}); font-weight:700; }
  .precon { color:${C.hi}; display:flex; align-items:center; gap:10px; background:${C.surface2}; border:1px solid ${C.line};
    border-radius: 16px; padding: 10px 12px; flex-wrap: wrap; }
  .pl { display:flex; flex-direction:column; flex: 1 1 120px; min-width:0; }
  .pt { font-size: 12px; color:${C.mid}; }
  .pg { font-size: 16px; font-weight:700; cursor:pointer; }
  .temp { display:flex; align-items:center; gap:6px; font-weight:700; font-size:16px; }
  .temp span { min-width: 64px; text-align:center; cursor:pointer; }
  .pm { width:36px; height:36px; border-radius:50%; border:1px solid ${C.line}; background:${C.surface};
    color: inherit; font-size:20px; line-height:1; cursor:pointer; }
  .act { display:inline-flex; align-items:center; gap:6px; height:44px; padding: 0 16px; border-radius: 22px; border:0;
    background:${C.teal}; color:#04201C; font-weight:800; font-size:15px; cursor:pointer; }
  .act ha-icon { --mdc-icon-size: 20px; }
  .act.stop { background:${C.danger}; color:#fff; }
  .act.warn { background:${C.warn}; color:#241a00; }
  .act.wide { flex: 1 1 100%; justify-content:center; height:48px; font-size:16px; }
  .out { flex: 1 1 100%; box-sizing:border-box; display:flex; align-items:flex-start; gap:10px; border-radius:12px; padding:10px 12px;
    font-size:15px; line-height:1.35; cursor:pointer; overflow-wrap:anywhere; }
  .out div { min-width:0; }
  .out b { display:block; font-weight:800; }
  .out span { display:block; margin-top:2px; }
  .out ha-icon { --mdc-icon-size: 24px; flex:none; }
  .out.fail { background:${C.danger}2E; border:1.5px solid ${C.danger}; }
  .out.fail ha-icon { color:${C.danger}; }
  .out.warn { background:${C.warn}26; border:1.5px solid ${C.warn}; }
  .out.warn ha-icon { color:${C.warn}; }
  .out.wait { background:${C.teal}1F; border:1.5px solid ${C.teal}; }
  .out.wait ha-icon { color:${C.teal}; }
  .out.done { padding:0 2px; font-size:13px; color:${C.mid}; }
  .out.done b { font-weight:600; }
  .out.done ha-icon { --mdc-icon-size: 18px; }
`;

if (!customElements.get("adc-car-card")) {
  customElements.define("adc-car-card", AdcCarCard);
  window.customCards = window.customCards || [];
  window.customCards.push({
    type: "adc-car-card", preview: true,
    get name() { return T[lang()].name; },
    get description() { return T[lang()].description; },
    documentationURL: "https://github.com/aiwaysdrivers/ha-adc",
  });
  console.info(`%c ADC-CAR-CARD %c ${VERSION} `, "background:#00CFB4;color:#04201C;font-weight:700", "background:#16191F;color:#F2F4F6");
}

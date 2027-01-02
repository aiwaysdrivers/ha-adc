/*
 * The page "Aiways U5" in Home Assistant's menu (custom element adc-u5-panel) and the same as a card on a dashboard
 * (custom:adc-u5-card). Part of the ADC integration, which serves and loads this file by itself: nothing to add by hand.
 *
 * The interface is the work of dvbhannes: the pages vehicle, details, climate and more, the temperature dial, the weekly timer, the
 * 12 V warning, the look and the car pictures come from his add-on "Aiways U5 Klima & Dashboard" 1.0.0-beta.4
 * (https://github.com/dvbhannes/Aiways-U5-Klima-Dashboard). Danish, the right-to-left layout and the first day of the week are the
 * work of djnuller there.
 *
 * What is different here:
 * - The car is found through its device; its entities may have any name.
 * - A start needs no seat heating, and a refused or failed one says why.
 * - The weekly schedule is kept and run by the T-Box in the car, not by Home Assistant.
 * - On a wide screen all pages are side by side; it says how old the values are and when the car cannot be reached.
 * - What is open is marked on the car seen from above, and the tyres show their temperature (from adc-car-card, our card before this one).
 *
 * Every page is built once (build) and then only its values are filled in (fill), so nothing flickers and a form is never drawn
 * again while somebody types into it.
 */
import { dayNames, format, isRtl, textsFor } from "./adc-u5-texts.js";

const VERSION = "0.7.0";
const PICTURES = "/adc_static/car";            // shared with adc-car-card
const PAINTS = ["aubergine", "teal", "black", "white"];
const SWATCH = { aubergine: "#744e66", teal: "#58cece", black: "#141519", white: "#eeeeee" };
const WHEELS = ["fl", "fr", "rl", "rr"];
// where things open on the picture from above, as parts of its width and height (measured on u5_top_*.webp); red: must be shut to lock
// the car, amber: glass
const OPENINGS = { hood: [0.5, 0.14], trunk: [0.5, 0.94], door_fl: [0.09, 0.44], door_fr: [0.9, 0.44], door_rl: [0.09, 0.63], door_rr: [0.9, 0.63],
  window_fl: [0.2, 0.44], window_fr: [0.8, 0.44], window_rl: [0.2, 0.63], window_rr: [0.8, 0.63], sunroof: [0.5, 0.6] };
const GLASS = /^(window_|sunroof$)/;
const TABS = ["vehicle", "details", "climate", "more"];
const WEEKDAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"];
const SEATS = ["off", "driver", "passenger", "both"];
const COLD = 16, HOT = 32, STEP = 0.5;         // °C, whatever unit is shown: the car takes half degrees Celsius
// one of the pressure units Home Assistant offers for a sensor, in bar
const BAR = { bar: 1, cbar: 0.01, mbar: 0.001, hPa: 0.001, kPa: 0.01, Pa: 0.00001, psi: 0.0689476, inHg: 0.0338639, mmHg: 0.00133322,
  "inH₂O": 0.00249089 };
const PLACES = 4;                              // so many schedules the T-Box keeps
const STALE_MIN = 35;                          // awake the car reports every 10 minutes, asleep about every 30
const ANSWER_S = 30;                           // the integration stops waiting for an answer after this
const START_S = 90;                            // from "accepted" to a running climate
const TELL_MIN = 120;                          // how long the page says what became of a start
const TIMER_TELL_MIN = 720;                    // … and of one by the timer: nobody stands beside the car then
const PHONES = "mobile_app_";

// our sensors' states are fixed German words, because automations compare them; these are the names of their texts
const VEHICLE = { Klimatisiert: "conditioning", "Lädt": "charging", "Fährt": "driving", "Schläft": "asleep", An: "switchedOn",
  Angesteckt: "plugged", Geparkt: "parked" };
const GATE = { bereit: "ready", laeuft: "runs", fahrzeug_an: "carOn", faehrt: "driving", nicht_in_p: "notInPark",
  motorhaube_offen: "bonnetOpen", soc_niedrig: "chargeLow", bms_fehler: "batteryFault", nicht_verriegelt: "notLocked" };

const ICON = {
  menu: "M3,6H21V8H3V6M3,11H21V13H3V11M3,16H21V18H3V16Z",
  refresh: "M17.65,6.35C16.2,4.9 14.21,4 12,4A8,8 0 0,0 4,12A8,8 0 0,0 12,20C15.73,20 18.84,17.45 19.73,14H17.65C16.83,16.33 14.61,18 12,18A6,6 0 0,1 6,12A6,6 0 0,1 12,6C13.66,6 15.14,6.69 16.22,7.78L13,11H20V4L17.65,6.35Z",
  fan: "M12,11A1,1 0 0,0 11,12A1,1 0 0,0 12,13A1,1 0 0,0 13,12A1,1 0 0,0 12,11M12.5,2C17,2 17.11,5.57 14.75,6.75C13.76,7.24 13.32,8.29 13.13,9.22C13.61,9.42 14.03,9.73 14.35,10.13C18.05,8.13 22.03,8.92 22.03,12.5C22.03,17 18.46,17.1 17.28,14.73C16.78,13.74 15.72,13.3 14.79,13.11C14.59,13.59 14.28,14 13.88,14.34C15.87,18.03 15.08,22 11.5,22C7,22 6.91,18.42 9.27,17.24C10.25,16.75 10.69,15.71 10.89,14.79C10.4,14.59 9.97,14.27 9.65,13.87C5.96,15.85 2,15.07 2,11.5C2,7 5.56,6.89 6.74,9.26C7.24,10.25 8.29,10.68 9.22,10.87C9.41,10.39 9.73,9.97 10.14,9.65C8.15,5.96 8.94,2 12.5,2Z",
};
const icon = (name) => `<svg class="icon" viewBox="0 0 24 24" aria-hidden="true"><path d="${ICON[name]}"/></svg>`;
const SEAT_ICON = `<svg viewBox="0 0 30 32" aria-hidden="true"><path d="M4 3 Q7 1 8 6 L11 18 Q12 21 15 21 H25 Q30 22 26 26 H13 Q7 26 6 21 L2 7 Q1 4 4 3 M9 30 H25"/><path class="heat" d="M15 17 C19 12 12 11 16 6 M21 17 C25 12 18 11 22 6 M27 17 C31 12 24 11 28 6"/></svg>`;

// ---- small helpers -----------------------------------------------------------------------------------------------------------
const esc = (x) => String(x ?? "").replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);
const pad = (n) => String(n).padStart(2, "0");
const hhmm = (min) => `${pad(Math.floor(min / 60))}:${pad(min % 60)}`;
const mmss = (s) => `${Math.floor(s / 60)}:${pad(Math.floor(s % 60))}`;
const put = (el, text) => { if (el && el.textContent !== text) el.textContent = text; };
const clamp = (x, lo, hi) => Math.min(hi, Math.max(lo, x));
const button = (action, label, cls = "") => `<button type="button" data-a="${action}" class="${cls}">${label}</button>`;
const row = (key, label, cls = "") =>
  `<button type="button" class="row" data-info="${key}"><span>${label}</span><strong data-v="${key}" class="${cls}"></strong></button>`;
const fields = (form) => form.querySelectorAll("input,select,button");            // form.elements is not usable in Home Assistant's page
const option = (value, label, chosen) => `<option value="${esc(value)}"${value === chosen ? " selected" : ""}>${esc(label)}</option>`;

const nameOf = (hass, device) => {
  const d = hass.devices?.[device];
  return d?.name_by_user || (d?.name || "Aiways U5").replace(/ \(ADC\)$/, "");
};

/** The ADC cars in this Home Assistant: [{device, name}]. Looked up again only when the registries changed. */
const carsOf = (hass) => {
  const memo = carsOf.memo;
  if (memo && memo.entities === hass?.entities && memo.devices === hass?.devices) return memo.cars;
  const ids = new Set(Object.values(hass?.entities ?? {}).filter((e) => e.platform === "adc" && e.device_id).map((e) => e.device_id));
  const cars = [...ids].map((device) => ({ device, name: nameOf(hass, device) })).sort((a, b) => a.name.localeCompare(b.name));
  carsOf.memo = { entities: hass?.entities, devices: hass?.devices, cars };
  return cars;
};

/** One car's entities, found by what they are — whatever the user has called them. */
class Car {
  constructor(hass, device) {
    this.hass = hass;
    this.ids = {};
    for (const e of Object.values(hass.entities ?? {})) {
      if (e.device_id === device && e.platform === "adc" && e.translation_key) this.ids[e.translation_key] = e.entity_id;
    }
  }

  state(key) { return this.hass.states[this.ids[key]]; }

  /** The bare state; null when it is not known. */
  raw(key) {
    const s = this.state(key)?.state;
    return s === undefined || s === "unknown" || s === "unavailable" ? null : s;
  }

  number(key) {
    const v = parseFloat(this.raw(key));
    return Number.isFinite(v) ? v : null;
  }

  /** As Home Assistant writes it: number, unit and language. */
  text(key) {
    if (this.raw(key) === null) return null;
    const s = this.state(key);
    return this.hass.formatEntityState ? this.hass.formatEntityState(s) : `${s.state} ${s.attributes.unit_of_measurement ?? ""}`.trim();
  }
}

// ---- the temperature dial (dvbhannes), in half degrees ---------------------------------------------------------------------------
const TONES = ["#57a8ff", "#41bef4", "#24d8cf", "#98df83", "#ffda40", "#ffb538", "#ff9136", "#ff7042", "#ff5257", "#ff4e54", "#ff4a51",
  "#ff464e", "#ff424b", "#ff3e48", "#ff3a45", "#ff3642", "#ff323f"];
const toneAt = (temp) => {
  const i = Math.floor(temp - COLD), f = temp - COLD - i, a = TONES[i], b = TONES[Math.min(i + 1, TONES.length - 1)];
  const mix = [1, 3, 5].map((p) => Math.round(parseInt(a.slice(p, p + 2), 16) * (1 - f) + parseInt(b.slice(p, p + 2), 16) * f));
  return `rgb(${mix})`;
};
const onRing = (temp, r) => {
  const a = ((135 + ((temp - COLD) * 270) / (HOT - COLD)) * Math.PI) / 180;
  return [150 + r * Math.cos(a), 150 + r * Math.sin(a)].map((x) => x.toFixed(2));
};
const TICKS = Array.from({ length: HOT - COLD + 1 }, (_, i) => {
  const [x, y] = onRing(COLD + i, 119), [u, v] = onRing(COLD + i, i % 4 ? 124 : 130);
  return `<line x1="${x}" y1="${y}" x2="${u}" y2="${v}"/>`;
}).join("");
const arcTo = (temp) => {
  let out = "";
  for (let c = COLD; c < temp; c += STEP) {
    const [x, y] = onRing(c, 105), [u, v] = onRing(c + STEP, 105);
    out += `<path d="M${x} ${y} A105 105 0 0 1 ${u} ${v}" stroke="${toneAt(c + STEP / 2)}"/>`;
  }
  return out;
};

// ================================================================================================================================
/** The interface for one car. The page and the card differ in the frame around it and in who chooses the car. */
class U5Element extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this.tab = "vehicle";                      // which page a narrow screen shows
    this.asked = {};                           // what this page asked of the car: climate · light · report → {action, time, id, error}
    this.next = null;                          // the settings of the next start
    this.again = () => {                       // a new connection (Home Assistant restarted, the phone woke up) knows nothing of this page
      this.sub = null;
      this.update();
    };
    const root = this.shadowRoot;
    root.addEventListener("click", (e) => this.clicked(e));
    root.addEventListener("input", (e) => this.typed(e));
    root.addEventListener("change", (e) => this.typed(e));
    root.addEventListener("submit", (e) => { if (e.target.method !== "dialog") e.preventDefault(); });
  }

  set hass(hass) {
    this._hass = hass;
    this.update();
  }

  get hass() { return this._hass; }

  // Home Assistant takes a page out of the document when its tab was in the background for 5 minutes, and puts it back later
  connectedCallback() {
    this.clock = setInterval(() => this.update(), 1000);
    this.update();
  }

  disconnectedCallback() {
    clearInterval(this.clock);
    this.unlisten();
    this.line?.removeEventListener("ready", this.again);
    this.line = null;
  }

  update() {
    if (!this._hass || !this.isConnected || !this.configured) return;
    const t = textsFor(this._hass), device = this.chosen();
    const key = JSON.stringify([device, t.locale, this.fahrenheit, this.frameKey()]);
    if (key !== this.built) {
      if (device !== this.device) this.forget();
      const language = this._hass.locale?.language ?? t.locale;
      Object.assign(this, { built: key, device, t, locale: language.startsWith(t.locale) ? language : t.locale });
      this.build();
    }
    if (!device) return;
    if (this.car?.device !== device || this.car.registry !== this._hass.entities) {
      this.car = Object.assign(new Car(this._hass, device), { device, registry: this._hass.entities });
    }
    this.car.hass = this._hass;
    this.listen();
    this.fill();
  }

  /** Another car: nothing of the last one may stay. */
  forget() {
    this.unlisten();
    Object.assign(this, { data: null, asked: {}, next: null, week: null, weekChanged: false, weekNote: null, unsure: false, saving: false,
      others: [], bat: null, batChanged: false, batNote: null, batSaving: false });
  }

  // ---- what the integration tells about this car (schedules, warning, paint) -----------------------------------------------------
  async listen() {
    const line = this._hass.connection;
    if (this.line !== line) {
      this.line?.removeEventListener("ready", this.again);
      this.line = line;
      line.addEventListener("ready", this.again);
    }
    if (this.sub) return;
    const sub = (this.sub = {});
    try {
      // `ask`: the page was opened, so the car is asked once for its state if its last report is old — never for a preview.
      // Renewed by ourselves: after a restart Home Assistant takes connections long before it has loaded our integration, and its own
      // way of renewing a subscription tries once and then says nothing
      const off = await line.subscribeMessage((data) => this.sub === sub && this.told(data),
        { type: "adc/car", device_id: this.device, ask: !this.preview }, { resubscribe: false });
      if (this.sub === sub) sub.off = off;
      else off();                              // another car was chosen meanwhile
    } catch (err) {
      console.info("ADC: the integration does not answer yet:", err?.message ?? err);
      setTimeout(() => { if (this.sub === sub) this.sub = null; }, 5000);        // the next second asks again
    }
  }

  unlisten() {
    this.sub?.off?.();
    this.sub = null;
  }

  told(data) {
    const first = !this.data, lines = JSON.stringify(data.schedule?.lines ?? null), news = lines !== this.lines;
    this.data = data;
    this.lines = lines;
    if (data.settings && !this.next) {
      const s = data.settings, heated = s.seats !== "off";
      this.next = { climate: s.climate, minutes: s.minutes, level: heated ? s.level : 0,
        seats: [s.seats === "driver" || s.seats === "both", s.seats === "passenger" || s.seats === "both"] };
      this.drawDial();
    }
    if (news && this.unsure) this.weekNote = null;                               // here is what became of it
    if (first || (news && (!this.weekChanged || this.unsure))) this.loadWeek();  // who is changing something keeps it
    if (!this.batChanged) this.loadBattery();
    this.fill();
  }

  call(type, data = {}) { return this._hass.callWS({ type, device_id: this.device, ...data }); }

  /** "" = the car can be reached, else the sentence that says why not (" " = not known yet: no sentence, but no command either). */
  get away() {
    const d = this.data, t = this.t;
    if (!d) return " ";
    return !d.ready || !d.connected ? t.noServer : d.online !== true ? t.offlineHint : "";
  }

  // ---- building the pages ------------------------------------------------------------------------------------------------------
  build() {
    const t = this.t, root = this.shadowRoot, dir = isRtl(t.locale) ? "rtl" : "ltr";
    const tabs = TABS.map((name, i) => button(`tab:${name}`, t.tabs[i])).join("");
    const pages = this.device ? `<div class="pages">${this.vehiclePage(t)}${this.climatePage(t)}${this.detailsPage(t)}${this.schedulePage(t)}${
      this.morePage(t)}${this.batteryPage(t)}</div><nav>${tabs}</nav>` : `<p class="empty">${esc(this.emptyText(t))}</p>`;
    root.innerHTML = `<style>${CSS}</style>${this.frame(`<div class="u5" dir="${dir}" lang="${t.locale}"><div class="body">${pages}</div></div>`, dir)}
      <dialog dir="${dir}" lang="${t.locale}"><form method="dialog"><h3></h3><p></p>
        <div class="grid"><button value="">${t.cancel}</button><button value="ok"></button></div></form></dialog>`;
    const all = (sel) => [...root.querySelectorAll(sel)];
    this.nodes = { values: all("[data-v]"), infos: all("[data-info]"), pictures: all("img[data-view]"), answers: all("[data-answer]"),
      ages: all("[data-age]"), names: all("[data-name]"), status: all("[data-status]"), paints: all("[data-a^='paint:']"),
      marks: all("[data-mark]"), settings: all(".seat,.level,#minutes,.adjust button"), refresh: all("[data-a='ask:refresh']") };
    this.batDrawn = null;
    if (!this.device) return;
    this.wireDial();
    this.show(this.tab, false);
    this.drawDial();
    if (this.data) {
      this.loadWeek(this.weekChanged);
      this.loadBattery(this.batChanged);
    }
  }

  page(name, title, body, status = "") {
    const age = name === "vehicle" ? this.ageInPage : "";
    return `<section data-page="${name}"><header class="${age && "aged"}"><small data-name></small>${age}<h2>${title}</h2>${
      status && `<span class="status ${status === "gate" ? "pill" : ""}" data-status="${status}"></span>`}</header>${body}</section>`;
  }

  vehiclePage(t) {
    return this.page("vehicle", t.tabs[0], `<p class="note" data-away></p><p class="answer narrow" data-answer="climate" role="status" hidden></p>
      <div class="hero"><img data-view="front" alt="Aiways U5">
        <div class="stats"><div><b data-v="hv_soc" class="ltr"></b><small>${t.charge}</small></div>
          <div><b data-v="range" class="ltr"></b><small>${t.range}</small></div></div>
        <div class="odo"><b data-v="odometer" class="ltr"></b><small>${t.odometer}</small></div></div>
      <div class="grid">${button("ask:flash", t.light)}${button("tab:details", t.doors, "narrow")}${button("tab:climate", t.tabs[2], "narrow")}</div>
      <p class="answer" data-answer="light" role="status" hidden></p>
      <div class="list">${row("position", t.location)}${row("cabin_temp", t.inside, "ltr")}${row("12v_voltage", t.voltage, "ltr")}${
        row("last_update", t.lastUpdate)}</div>
      ${button("ask:refresh", t.refresh)}<p class="answer" data-answer="report" role="status" hidden></p>`, "vehicle");
  }

  detailsPage(t) {
    const wheel = (w, i) => `<button type="button" class="tyre" data-info="tpms_${w}"><span class="sr">${t.positions[i]} </span><span
      data-v="tpms_${w}" class="ltr"></span><small data-v="tpms_${w}_temp" class="ltr"></small></button>`;
    const marks = Object.entries(OPENINGS).map(([key, [x, y]]) => `<i class="mark${GLASS.test(key) ? " glass" : ""}" data-mark="${key}"
      style="left:${x * 100}%;top:${y * 100}%" hidden></i>`).join("");
    const each = (kind, label, cls) => WHEELS.map((w, i) => row(`${kind}_${w}`, `${label} · ${t.positions[i]}`, cls)).join("");
    return this.page("details", t.tabs[1], `<div class="tyres" dir="ltr"><div class="above"><img data-view="top" alt="Aiways U5">${marks}</div>${
      WHEELS.map(wheel).join("")}</div>
      <div class="list tight">${row("lock", t.lock)}${each("door", t.door, "")}${row("hood", t.hood)}${row("trunk", t.trunk)}${
        each("window", t.window, "ltr")}${row("sunroof", t.sunroof, "ltr")}</div>`);
  }

  climatePage(t) {
    return this.page("climate", t.tabs[2], `<p class="answer" data-answer="climate" role="status" hidden></p>
      <div class="temps"><div><small>${t.inside}</small><b data-v="cabin_temp" class="ltr"></b></div>
        <div><small>${t.outside}</small><b data-v="outside_temp" class="ltr"></b></div></div>
      <div class="dial" dir="ltr"><svg viewBox="0 0 300 257" id="ring" role="slider" tabindex="0" aria-label="${t.target}" aria-valuemin="${COLD}"
          aria-valuemax="${HOT}"><g class="ticks">${TICKS}</g><path class="track" d="M75.75 224.25 A105 105 0 1 1 224.25 224.25"/>
          <g id="arc"></g><circle id="knob" r="10"/>${[[42, COLD], [258, HOT]].map(([x, c]) =>
        `<text x="${x}" y="247">${Math.round(this.inUnit(c))}°</text>`).join("")}</svg>
        <div class="center"><small>${t.target}</small><output id="temp"></output></div>
        <div class="adjust"><button type="button" data-a="warmer:-1" aria-label="${t.cooler}">−</button><button type="button" data-a="warmer:1"
          aria-label="${t.warmer}">+</button></div></div>
      <div class="part"><div class="split"><label for="minutes">${t.duration}</label><output id="minutesText"></output></div>
        <input type="range" id="minutes" min="1" max="10" dir="ltr"><div class="split limits" dir="ltr"><span dir="auto">1 ${t.minute}</span><span dir="auto">10 ${t.minute}</span></div></div>
      <div class="part"><div class="grid" dir="ltr">${[0, 1].map((i) => `<button type="button" class="seat" data-a="seat:${i}">${SEAT_ICON}<span>${
        t.seats[i + 1]}</span></button>`).join("")}</div>
        <small>${t.sharedLevel}</small><div class="grid" dir="ltr">${[t.off, 1, 2, 3].map((l, i) => button(`level:${i}`, l, "level")).join("")}</div></div>
      <div class="grid actions">${button("ask:start", t.startClimate, "primary")}${button("tab:schedule", t.timer, "narrow timer")}${
        button("ask:stop", t.stop, "stop")}</div>
      <p class="note" id="why"></p><p class="note" id="nextStart"></p>`, "gate");
  }

  schedulePage(t) {
    return this.page("schedule", t.timerTitle, `<form class="week" id="week" novalidate></form><p class="note said" id="weekNote" role="status"></p>
      <div class="grid">${button("tab:climate", t.back, "narrow")}${button("saveWeek", t.save, "primary")}</div>`);
  }

  morePage(t) {
    const paints = PAINTS.map((p, i) => button(`paint:${p}`, `<i style="background:${SWATCH[p]}"></i>${t.colors[i]}`)).join("");
    return this.page("more", t.tabs[3], `<div class="grid narrow">${button("tab:battery", `${t.batteryAlert} · <span id="batState"></span> ›`)}</div>
      <img class="big" data-view="front" alt="Aiways U5">${this.paintFixed ? "" : `<small>${t.paint}</small><div class="grid paints">${paints}</div>`}
      <div class="list">${row("odometer", t.odometer, "ltr")}${row("12v_voltage", t.electrical, "ltr")}${row("hv_soh", t.health, "ltr")}${
        row("hv_pack_voltage", t.packVoltage, "ltr")}${row("hv_pack_current", t.packCurrent, "ltr")}${row("last_update", t.lastUpdate)}</div>
      <p class="note">${t.unknown}</p><p class="note">ADC ${VERSION} · ${t.credit}</p>`);
  }

  batteryPage(t) {
    return this.page("battery", t.batteryAlert, `<form class="week" id="bat" novalidate></form><p class="note said" id="batNote" role="status"></p>
      <div class="grid">${button("tab:more", t.back, "narrow")}${button("saveBattery", t.save, "primary")}</div>`);
  }

  $(id) { return this.shadowRoot.getElementById(id); }
  q(selector) { return this.shadowRoot.querySelector(selector); }

  /** On a narrow screen one page at a time; on a wide one they are all there. */
  show(name, scroll = true) {
    this.tab = name;
    for (const s of this.shadowRoot.querySelectorAll("section")) s.classList.toggle("on", s.dataset.page === name);
    const main = { schedule: "climate", battery: "more" }[name] ?? name;
    for (const b of this.shadowRoot.querySelectorAll("nav button")) {
      const on = b.dataset.a === `tab:${main}`;
      b.classList.toggle("active", on);
      if (on) b.setAttribute("aria-current", "page");
      else b.removeAttribute("aria-current");
    }
    if (scroll) this.toTop();
  }

  // ---- filling in the values -----------------------------------------------------------------------------------------------------
  fill() {
    const { t, car, nodes } = this;
    if (!car || !nodes || !this.device) return;
    for (const el of nodes.values) {
      const key = el.dataset.v, text = this.value(key), tone = text === null ? "none" : this.toneOf(key);
      put(el, text ?? "—");
      if (el.dataset.tone !== tone) el.dataset.tone = tone;
    }
    for (const el of nodes.infos) el.disabled = !car.state(el.dataset.info);
    for (const el of nodes.names) put(el, nameOf(this._hass, this.device));
    const paint = this.paint();
    for (const el of nodes.pictures) {
      const url = `${PICTURES}/u5_${el.dataset.view}_${paint}.webp`;
      if (!el.src.endsWith(url)) el.src = url;
    }
    for (const el of nodes.paints) el.classList.toggle("active", el.dataset.a === `paint:${paint}`);
    for (const el of nodes.marks) el.hidden = !this.open(el.dataset.mark);
    const soc = car.number("hv_soc"), hero = this.q(".hero");
    hero.style.setProperty("--pct", `${clamp(soc ?? 0, 0, 100)}%`);
    hero.dataset.charge = soc === null || soc >= 20 ? "" : soc < 10 ? "bad" : "warn";

    const away = this.away, offline = away.trim() !== "";
    for (const el of nodes.status) {
      const gate = el.dataset.status === "gate", raw = car.raw(gate ? "precon_status" : "vehicle_status");
      put(el, offline ? t.offline : t[(gate ? GATE : VEHICLE)[raw]] ?? t.unknownState);
      el.dataset.tone = offline || !(gate ? GATE : VEHICLE)[raw] ? "none" : gate && raw !== "bereit" && raw !== "laeuft" ? "warn" : "";
    }
    put(this.q("[data-away]"), away.trim());
    this.fillAge(offline);
    for (const el of nodes.answers) this.fillAnswer(el);
    this.fillClimate(away);
    this.fillSchedule(away);
    this.fillBattery();
  }

  value(key) {
    const { car } = this;
    if (key !== "last_update") return car.text(key);
    const at = Date.parse(car.raw(key));
    return Number.isFinite(at) ? this.when(at) : null;
  }

  /** Is this door, lid or window open? (A window counts in percent; the lock is no opening.) */
  open(key) { return GLASS.test(key) ? this.car.number(key) > 0 : this.car.raw(key) === "on"; }

  toneOf(key) {
    const { car } = this;
    if (/^tpms_..$/.test(key)) {
      const off = Math.abs(car.number(key) * (BAR[car.state(key).attributes.unit_of_measurement ?? "bar"] ?? NaN) - 2.5);
      return !Number.isFinite(off) ? "" : off < 0.195 ? "good" : off < 0.395 ? "warn" : "bad";
    }
    if (key in OPENINGS) return !this.open(key) ? "good" : GLASS.test(key) ? "warn" : "bad";
    if (key === "lock") return car.raw(key) === "off" ? "good" : "bad";                                  // on = unlocked
    if (key === "12v_voltage") {                                                                          // both in volts
      const { volts, warning } = this.data?.battery ?? {};
      return typeof volts === "number" && volts < warning ? "bad" : "";
    }
    return "";
  }

  /** The picture's paint: fixed in the card, else chosen on the page, else the car's own from the ADC app. */
  paint() { return this.paintFixed ?? this.data?.paint ?? PAINTS[0]; }

  /** A moment: the time of day, with the date unless it is today. In the user's own way, as set in the profile. */
  when(ms, date = { day: "numeric", month: "short" }) {
    const l = this._hass.locale ?? {}, zone = l.time_zone === "server" ? { timeZone: this._hass.config.time_zone } : {};
    const day = (x) => new Intl.DateTimeFormat("en", zone).format(x);
    const clock = { 12: { hour12: true }, 24: { hour12: false } }[l.time_format] ?? {};
    return new Intl.DateTimeFormat(this.locale, { ...(day(ms) === day(Date.now()) ? {} : date), hour: "2-digit", minute: "2-digit", ...clock, ...zone }).format(ms);
  }

  /** How long ago the car reported. */
  fillAge(offline) {
    const { car, t, nodes } = this, at = Date.parse(car.raw("last_update")), min = (Date.now() - at) / 60000;
    const ago = new Intl.RelativeTimeFormat(this.locale, { numeric: "always", style: "short" });
    const text = !Number.isFinite(at) ? t.noReport : min < 1 ? t.justNow : min < 60 ? ago.format(-Math.floor(min), "minute")
      : min < 1440 ? ago.format(-Math.floor(min / 60), "hour") : ago.format(-Math.floor(min / 1440), "day");
    const r = car.state("status_result"), asking = r?.state === "sent" && !r.attributes.reason && Date.now() - r.attributes.ts_ms < ANSWER_S * 1000;
    const label = `${t.lastUpdate}: ${text}. ${t.refresh}`;
    for (const el of nodes.ages) {
      put(el.querySelector("span"), text);
      el.classList.toggle("old", offline || !(min <= STALE_MIN));
      el.classList.toggle("asking", asking);
      if (el.title !== label) {
        el.title = label;
        el.setAttribute("aria-label", label);
      }
    }
  }

  // ---- what became of a command ------------------------------------------------------------------------------------------------
  fillAnswer(el) {
    const a = this[`${el.dataset.answer}Answer`]();
    el.hidden = !a;
    if (!a) return;
    if (!el.firstChild) el.innerHTML = `${icon("fan")}<span></span>`;
    if (el.dataset.tone !== a.tone) el.dataset.tone = a.tone;
    el.classList.toggle("spins", !!a.spins);
    put(el.lastChild, a.text);
  }

  reason(attributes) {
    const key = attributes.reason_key, text = (key && this.t.reasons[key]) || attributes.reason_text || attributes.reason || "";
    return key === "bcm_refused" && attributes.bcm_fail_text ? `${text}: ${attributes.bcm_fail_text}` : text;
  }

  /** Our own request: `answer` = what to say while it is under way or went wrong, `mine` = its result so far. */
  follow(kind, sensor, action) {
    const { t, car } = this, asked = this.asked[kind], age = asked ? (Date.now() - asked.time) / 1000 : Infinity;
    if (age > TELL_MIN * 60) return {};
    if (asked.error) return { answer: { text: `${format(t.failed, { action })} · ${asked.error}`, tone: "bad" } };
    if (!asked.id) return { answer: { text: t.sending, tone: "warn" } };
    const r = car.state(sensor), a = r?.attributes ?? {}, mine = a.id === asked.id ? r.state : null;
    if (mine === "failed" || mine === "refused") return { mine, answer: { text: `${format(t[mine], { action })} · ${this.reason(a)}`, tone: "bad" } };
    if (mine === "sent" && a.reason) return { mine, answer: { text: format(t.noAnswer, { action }), tone: "bad" } };
    if (mine === "sent" || (!mine && age < 3)) return { mine, answer: { text: format(t.waiting, { action }), tone: "warn" } };
    return { mine, age, a };
  }

  /** What became of the timer's last start (the integration watches it: timer.py), if nothing newer came from a button. */
  timerAnswer(asked, button) {
    const { t } = this, timer = this.data?.timer;
    if (!timer || Date.now() - timer.at > TIMER_TELL_MIN * 60000 || timer.at <= Math.max(asked?.time ?? 0, button)) return null;
    const why = t[GATE[timer.why]] ?? t.noReason;
    return { text: format(timer.ran ? t.timerRan : t.timerNot, { time: this.when(timer.at), why }), tone: timer.ran ? "info" : "bad" };
  }

  climateAnswer() {
    const { t, car } = this, asked = this.asked.climate, stopping = asked?.action === "stop", runs = car.raw("precon_status") === "laeuft";
    const r = car.state("precon_result"), a = r?.attributes ?? {}, at = a.ts_ms ?? Date.parse(r?.last_changed);
    const button = ["precon.start", "precon.stop"].includes(a.cmd), timer = this.timerAnswer(asked, (button && at) || 0);
    if (timer && !runs) return timer;
    const { mine, answer, age } = this.follow("climate", "precon_result", stopping ? t.stop : t.start);
    if (answer && !(runs && !stopping)) return answer;
    if (runs) {
      if (mine && stopping) return { text: t.stopping, tone: "warn", spins: true };
      const ran = (Date.now() - Date.parse(car.state("precon_status").attributes.since)) / 1000;
      if (car.raw("climate_running") === "off") {
        return ran < START_S ? { text: t.starting, tone: "warn", spins: true } : { text: t.notSeen, tone: "warn" };
      }
      const left = mine ? asked.minutes * 60 - ran : 0;
      return { text: left > 0 ? format(t.remaining, { time: mmss(left) }) : t.running, tone: "good", spins: true };
    }
    if (mine === "accepted") {
      return age < START_S ? { text: stopping ? t.stopping : t.starting, tone: "warn", spins: true }
        : { text: format(t.noAnswer, { action: stopping ? t.stop : t.start }), tone: "bad" };
    }
    // the last run, whoever started it: the small card, an automation …
    if (!button || !(Date.now() - at < TELL_MIN * 60000)) return null;
    if (a.cmd === "precon.start" && (r.state === "failed" || r.state === "refused")) {
      return { text: `${format(t[r.state], { action: t.start })} · ${this.when(at)} · ${this.reason(a)}`, tone: "bad" };
    }
    if (r.state !== "done") return null;
    const took = Number(a.ran_s) > 0 ? ` · ${mmss(a.ran_s)} ${t.minute}` : "";
    return { text: `${a.reason === "time_up" ? t.timeUp : t.lastRun} · ${this.when(at)}${took}`, tone: "info" };
  }

  lightAnswer() {
    const { t } = this, { mine, answer, age, a } = this.follow("light", "body_result", t.light);
    if (answer) return answer;
    if (!mine || age > 60) return null;
    if (mine === "accepted") return { text: format(t.waiting, { action: t.light }), tone: "warn" };
    return { text: a.reason === "confirmed" ? t.lightDone : t.lightSent, tone: "info" };
  }

  reportAnswer() {
    const { mine, answer, age } = this.follow("report", "status_result", this.t.refresh);
    return answer ?? (mine === "done" && age < 15 ? { text: this.t.updated, tone: "info" } : null);
  }

  // ---- climate --------------------------------------------------------------------------------------------------------------------
  fillClimate(away) {
    const { t, car, next, nodes } = this, asked = this.asked.climate, status = car.raw("precon_status"), runs = status === "laeuft";
    const waiting = !!asked && !asked.id && !asked.error, { mine, age } = this.follow("climate", "precon_result", "");
    const accepted = mine === "accepted", starting = accepted && age < START_S;     // its end may never be heard of
    this.locked = !next || runs || waiting || starting;                            // the settings are for the next start
    for (const b of nodes.settings) b.disabled = this.locked;
    this.$("ring").setAttribute("aria-disabled", String(this.locked));
    this.q("[data-a='ask:start']").disabled = !!away || this.locked || status !== "bereit";
    this.q("[data-a='ask:stop']").disabled = !!away || waiting || !(runs || accepted);
    this.q("[data-a='ask:flash']").disabled = !!away;
    for (const b of nodes.refresh) b.disabled = !!away;
    put(this.$("why"), away.trim() || (runs || status === "bereit" ? "" : format(t.blocked, { status: t[GATE[status]] ?? t.reasons.no_values })));
    const due = this.data?.schedule?.next, on = due > Date.now();
    put(this.$("nextStart"), on ? format(t.nextStart, { time: this.when(due, { weekday: "short", day: "numeric", month: "short" }) }) : "");
    put(this.q(".timer"), on ? t.timerOn : t.timer);
  }

  drawDial() {
    const { t, next } = this;
    if (!next || !this.device || !this.$("ring")) return;
    const text = this.degrees(next.climate), [x, y] = onRing(next.climate, 105), ring = this.$("ring");
    put(this.$("temp"), text);
    ring.setAttribute("aria-valuenow", next.climate);
    ring.setAttribute("aria-valuetext", text);
    for (const [k, v] of [["cx", x], ["cy", y], ["stroke", toneAt(next.climate)]]) this.$("knob").setAttribute(k, v);
    this.$("arc").innerHTML = arcTo(next.climate);
    const slider = this.$("minutes");
    slider.value = next.minutes;
    slider.style.setProperty("--fill", `${((next.minutes - 1) * 100) / 9}%`);
    put(this.$("minutesText"), `${next.minutes} ${t.minute}`);
    const press = (selector, on) => this.shadowRoot.querySelectorAll(selector).forEach((b, i) => {
      b.classList.toggle("active", on(i));
      b.setAttribute("aria-pressed", String(on(i)));
    });
    press(".seat", (i) => next.seats[i]);
    press(".level", (i) => next.level === i);
  }

  /** A number with its unit; in a language written from right to left it has to keep its own direction. */
  amount(x, unit, digits) {
    const text = `${new Intl.NumberFormat(this.locale, digits).format(x)} ${unit}`;
    return isRtl(this.t.locale) ? `\u2066${text}\u2069` : text;
  }

  get fahrenheit() { return this._hass.config?.unit_system?.temperature === "°F"; }
  inUnit(c) { return this.fahrenheit ? c * 1.8 + 32 : c; }

  /** A temperature for the car (°C) as this Home Assistant shows temperatures. */
  degrees(c) { return this.amount(this.inUnit(c), this.fahrenheit ? "°F" : "°C", { maximumFractionDigits: 1 }); }

  wireDial() {
    const ring = this.$("ring");
    const set = (temp) => {
      if (this.locked) return;
      this.next.climate = clamp(Math.round(temp / STEP) * STEP, COLD, HOT);
      this.drawDial();
    };
    this.turn = (steps) => set(this.next.climate + steps * STEP);
    const drag = (e, first) => {
      const r = ring.getBoundingClientRect(), x = e.clientX - r.left - r.width / 2, y = e.clientY - r.top - r.width / 2;
      const off = Math.hypot(x, y) / r.width;
      if (first && (off < 0.24 || off > 0.47)) return false;                      // beside the ring: not meant
      const angle = ((Math.atan2(y, x) * 180) / Math.PI + 225) % 360;
      if (angle <= 270) set(COLD + ((HOT - COLD) * angle) / 270);
      return true;
    };
    ring.addEventListener("pointerdown", (e) => { if (drag(e, true)) ring.setPointerCapture(e.pointerId); });
    ring.addEventListener("pointermove", (e) => { if (ring.hasPointerCapture(e.pointerId)) drag(e); });
    ring.addEventListener("keydown", (e) => {
      const steps = { ArrowUp: 1, ArrowRight: 1, ArrowDown: -1, ArrowLeft: -1, PageUp: 4, PageDown: -4 }[e.key];
      if (!steps) return;
      e.preventDefault();
      this.turn(steps);
    });
  }

  /** A question before the car does something: Cancel / Yes. A yes for one car is never one for another that is shown by then. */
  async sure(title, text, yes, danger = false) {
    const { device } = this, d = this.q("dialog"), ok = d.querySelector("[value=ok]");
    put(d.querySelector("h3"), title);
    put(d.querySelector("p"), text);
    put(ok, yes);
    ok.className = danger ? "danger" : "primary";
    d.returnValue = "";
    d.showModal();
    await new Promise((done) => d.addEventListener("close", done, { once: true }));
    return d.returnValue === "ok" && device === this.device;
  }

  async ask(action) {
    const t = this.t, kind = { start: "climate", stop: "climate", flash: "light", refresh: "report" }[action];
    const n = this.next, seat = n?.level ? Number(n.seats[0]) + 2 * Number(n.seats[1]) : 0;
    if (action === "start") {
      const what = [this.degrees(n.climate), `${n.minutes} ${t.minute}`, seat && format(t.heatSetting, { seat: t.seats[seat], level: n.level })];
      if (!(await this.sure(t.startClimate, what.filter(Boolean).join(" · "), t.start))) return;
    } else if (action !== "refresh") {
      const [title, yes] = { stop: [t.stopClimate, t.stop], flash: [t.flashCommand, t.light] }[action];
      if (!(await this.sure(title, nameOf(this._hass, this.device), yes, action === "stop"))) return;
    }
    const asked = (this.asked[kind] = { action, time: Date.now(), minutes: n?.minutes });
    this.fill();
    try {
      const start = action === "start" ? { climate: n.climate, minutes: n.minutes, seats: SEATS[seat], level: seat ? n.level : 0 } : {};
      asked.id = (await this.call("adc/do", { action, ...start })).id;
    } catch (err) {
      asked.error = this.why(err);
    }
    this.fill();
  }

  /** An error of the integration in words. */
  why(err) {
    const t = this.t, info = err?.translation_placeholders ?? {}, said = t.reasons[err?.message] ?? err?.message ?? String(err);
    switch (err?.code) {
      case "not_possible": return format(t.blocked, { status: t[GATE[info.status]] ?? t.reasons.no_values });
      case "too_many": return format(t.tooMany, info);
      case "pair_again": return t.pairAgain;
      case "changed": return t.changedInCar;
      case "halfway": return `${t.halfway} ${said}`;
      case "not_saved": return t.notSaved;
      case "no_answer": return t.saveNoAnswer;
      case "no_server": case "not_ready": case "no_car": return t.noServer;
      case "limits": return t.thresholdError;
      case "no_phone": return t.phoneGone;
      case "unauthorized": return t.notAllowed;
      default: return said;
    }
  }

  // ---- the weekly schedule (kept and run by the T-Box) -------------------------------------------------------------------------------
  loadWeek(keep = false) {
    const s = this.data?.schedule, w = s?.week, next = this.data?.settings ?? {};
    if (!keep || !this.week) {
      const usual = w?.days.find(Boolean) ?? "07:00";
      // `shown`: the car's schedules this form was made from. Saving sends them along, and the integration writes nothing if the car has
      // others by now — even if this page knows them already, they were not on the screen
      this.week = { shown: s?.lines ?? [], on: w?.on ?? false, climate: w?.climate ?? next.climate ?? 21, minutes: w?.minutes ?? next.minutes ?? 10,
        seats: w?.seats ?? "off", level: w?.level ?? 0, days: WEEKDAYS.map((_, i) => ({ on: !!w?.days[i], at: w?.days[i] ?? usual })) };
      this.weekChanged = this.unsure = false;
    }
    // dvbhannes's own add-on may run beside this one, with a timer in Home Assistant
    this.twoTimers = Object.values(this._hass.states).some((x) => x.attributes.u5_prefix && x.attributes.plan?.[0] === 1);
    if (this.$("week")) this.$("week").innerHTML = this.weekForm();
    this.fill();
  }

  weekForm() {
    const { t, week: w } = this, s = this.data?.schedule;
    const box = (name, on, label) => `<input type="checkbox" role="switch" data-week="${name}"${on ? " checked" : ""} aria-label="${label}">`;
    const choose = (name, label, options) => `<label>${label}<select data-week="${name}">${options.map(([v, l]) => option(v, l, w[name])).join("")}</select></label>`;
    // only the rows turn: days[0] is always Monday, as in the car
    const first = Math.max(0, WEEKDAYS.indexOf(this._hass.locale?.first_weekday)), names = dayNames(t.locale);
    const days = WEEKDAYS.map((_, n) => (first + n) % 7).map((i) => `<div class="day"><span>${names[i]}</span><input type="time" required
      step="60" data-week="at:${i}" value="${w.days[i].at}" aria-label="${names[i]} · ${t.startTime}">${box(`day:${i}`, w.days[i].on, names[i])}</div>`).join("");
    const temps = Array.from({ length: (HOT - COLD) / STEP + 1 }, (_, i) => COLD + i * STEP);
    return `<div class="master"><span>${t.enable}</span>${box("on", w.on, t.enable)}</div>
      <small>${esc(this.clockText(s))}</small>${days}
      <div class="settings">${choose("climate", t.temperature, temps.map((c) => [c, this.degrees(c)]))}${
        choose("minutes", t.duration, Array.from({ length: 10 }, (_, i) => [i + 1, `${i + 1} ${t.minute}`]))}${
        choose("seats", t.seatHeat, SEATS.map((v, i) => [v, t.seats[i]]))}${choose("level", t.level, [[0, t.off], [1, "1"], [2, "2"], [3, "3"]])}</div>
      <p class="note">${t.planNote}</p>${this.othersHtml(s)}`;
  }

  /** What the car has besides the week: the phone app's timer, a second time on a day, other settings. */
  othersHtml(s) {
    const { t } = this;
    this.others = s?.others ?? [];                 // what stands on the screen: the car may have others by the time of a click
    if (!this.others.length) return "";
    const line = (o, i) => {
      const heat = o.level ? format(t.heatSetting, { seat: t.seats[SEATS.indexOf(o.seats)], level: o.level }) : "";
      const climate = typeof o.climate === "number" ? this.degrees(o.climate) : "";
      const text = o.known ? [this.daysText(o.days), o.at, climate, `${o.minutes} ${t.minute}`, heat, o.once && t.once, o.over ? t.over : !o.on && t.off]
        .filter(Boolean).join(" · ") : o.line;
      return `<div class="other${o.known && !o.on ? " off" : ""}"><span>${esc(text)}</span>${o.known ? button(`drop:${i}`, t.remove) : ""}</div>`;
    };
    return `<h3>${t.alsoInCar}</h3>${this.others.map(line).join("")}`;
  }

  /** "1111100" → Mon–Fri. */
  daysText(mask) {
    const names = dayNames(this.t.locale, "short"), runs = [];
    [...mask].forEach((d, i) => {
      if (d !== "1") return;
      if (mask[i - 1] === "1") runs.at(-1).push(i);
      else runs.push([i]);
    });
    return runs.map((r) => (r.length > 2 ? `${names[r[0]]}–${names[r.at(-1)]}` : r.map((i) => names[i]).join(", "))).join(", ");
  }

  /** Which clock the times mean, and what they are here if that is another one. */
  clockText(s) {
    const { t } = this, zone = s?.zone ?? "europe-central";
    const name = zone === "europe-central" ? t.clock : format(t.clockOther, { zone: zone === "utc" ? "UTC" : `UTC${zone}` });
    if (!s || s.zone_min === null || s.zone_min === s.here_min) return name;
    const here = (((7 * 60 + s.here_min - s.zone_min) % 1440) + 1440) % 1440;
    return `${name} ${format(t.clockDiffers, { there: "07:00", here: hhmm(here) })}`;
  }

  /** How many different times are chosen, and how many the car has room for. */
  room() {
    const taken = (this.data?.schedule?.others ?? []).filter((o) => !o.over).length;
    return { n: new Set(this.week.days.filter((d) => d.on).map((d) => d.at)).size, max: PLACES - taken };
  }

  fillSchedule(away) {
    const { t, week, data } = this, form = this.$("week");
    if (!week || !form.firstChild) return;
    const s = data?.schedule, room = this.room(), full = room.n > room.max, noRight = data?.may_schedule === false, el = this.$("weekNote");
    const hint = !s ? t.noReport : this.weekChanged ? t.unsaved : this.twoTimers && week.on ? t.hisTimer : room.n === PLACES ? t.timerPlace : "";
    put(el, noRight ? t.pairAgain : full ? format(t.tooMany, room) : this.saving ? t.saving : this.weekNote?.text ?? hint);
    el.dataset.tone = noRight || full || this.weekNote?.bad ? "bad" : this.weekNote && !this.saving ? "good" : "warn";
    for (const x of fields(form)) x.disabled = noRight || !!this.saving || !s || (!!away && x.type === "button");
    this.q("[data-a=saveWeek]").disabled = !!away || noRight || !!this.saving || !s || !this.weekChanged || full;
  }

  async saveWeek() {
    const w = this.week, t = this.t, heated = w.seats !== "off" && w.level > 0;
    await this.store("adc/schedule/save", { shown: w.shown, on: w.on, climate: w.climate, minutes: w.minutes,
      seats: heated ? w.seats : "off", level: heated ? w.level : 0, days: w.days.map((d) => (d.on ? d.at : null)) },
    w.on && w.days.some((d) => d.on) ? t.savedActive : t.savedOff);
  }

  async dropOther(i) {
    const line = this.others[i]?.line, t = this.t;
    if (!line || !(await this.sure(t.removeAsk, this.shadowRoot.querySelectorAll(".other span")[i].textContent, t.remove, true))) return;
    const keep = this.weekChanged, rest = this.week.shown.filter((l) => l !== line);
    if (await this.store("adc/schedule/delete", { line }, t.removed, keep) && keep) this.week.shown = rest;
  }

  /** What became of a command of the car shown now: {err}, or null when another car is shown by the time of the answer. */
  async result(type, data) {
    const { device } = this, err = await this.call(type, data).then(() => null, (e) => e ?? "?");
    return device === this.device ? { err } : null;
  }

  /** Write to the car and show what it has afterwards: the page believes only what was read back. → did it work? */
  async store(type, data, done, keep = false) {
    Object.assign(this, { saving: true, weekNote: null });
    this.fill();
    const got = await this.result(type, data);
    if (!got) return false;
    const { err } = got;
    this.saving = false;
    if (!err || ["changed", "halfway", "not_saved"].includes(err.code)) this.loadWeek(!err && keep);
    this.weekNote = err ? { text: this.why(err), bad: true } : { text: done };
    this.unsure = err?.code === "no_answer";       // perhaps the car did it: its next list is shown, whatever stands in the form
    this.fill();
    return !err;
  }

  // ---- the 12 V warning (Home Assistant's) -----------------------------------------------------------------------------------------
  phones() {
    const slug = (x) => x.toLowerCase().normalize("NFKD").replace(/[\u0300-\u036f]/g, "").replace(/[^a-z0-9]+/g, "_").replace(/^_|_$/g, "");
    const names = Object.fromEntries(Object.values(this._hass.devices ?? {}).map((d) => [PHONES + slug(d.name ?? ""), d.name_by_user || d.name]));
    const all = Object.keys(this._hass.services?.notify ?? {}).filter((x) => x.startsWith(PHONES));
    if (this.bat.notify !== "off" && !all.includes(this.bat.notify)) all.push(this.bat.notify);
    return all.sort().map((id) => [id, names[id] ?? id.slice(PHONES.length).replaceAll("_", " ")]);
  }

  loadBattery(keep = false) {
    const b = this.data?.battery, t = this.t, form = this.$("bat");
    if (!keep || !this.bat) {
      this.bat = { notify: b?.notify ?? "off" };
      for (const k of ["warning", "critical", "recovery"]) this.bat[k] = b?.[k]?.toLocaleString(this.locale, { maximumFractionDigits: 2 }) ?? "";
      this.batChanged = false;
    }
    if (!form) return;
    const phones = this.phones(), key = JSON.stringify([this.bat, phones]);
    if (key === this.batDrawn) return;
    this.batDrawn = key;
    form.innerHTML = `<div class="settings one"><label>${t.recipient}<select data-bat="notify">${[["off", t.off], ...phones]
      .map(([v, l]) => option(v, l, this.bat.notify)).join("")}</select></label>${["warning", "critical", "recovery"].map((k) =>
      `<label>${t[k]} (V)<input inputmode="decimal" data-bat="${k}" value="${esc(this.bat[k])}"></label>`).join("")}</div>
      <p class="note" id="batLast"></p><p class="note">${phones.length ? t.batteryHint : t.noPhone}</p>`;
  }

  fillBattery() {
    const { t, data } = this, b = data?.battery, form = this.$("bat"), admin = this._hass.user?.is_admin !== false, note = this.$("batNote");
    put(this.$("batState"), b && b.notify !== "off" ? t.on : t.off);
    if (!b || !form.firstChild) return;
    for (const x of fields(form)) x.disabled = !admin || !!this.batSaving;
    const at = Date.parse(b.measured), known = typeof b.volts === "number";
    put(this.$("batLast"), !known ? t.noReport : format(t.lastValue, { volts: this.amount(b.volts, "V", { minimumFractionDigits: 2 }),
      time: Number.isFinite(at) ? this.when(at) : "?" }));
    put(note, admin ? this.batNote?.text ?? (this.batChanged ? t.unsaved : "") : t.adminOnly);
    note.dataset.tone = this.batNote ? (this.batNote.bad ? "bad" : "good") : "warn";
    this.q("[data-a=saveBattery]").disabled = !admin || !!this.batSaving || !this.batChanged;
  }

  async saveBattery() {
    const limits = Object.fromEntries(["critical", "warning", "recovery"].map((k) => [k, Number(String(this.bat[k]).replace(",", ".").trim() || NaN)]));
    const { critical, warning, recovery } = limits;
    if (!(critical > 0 && critical < warning && warning < recovery && recovery <= 20)) {
      this.batNote = { text: this.t.thresholdError, bad: true };
      return this.fill();
    }
    Object.assign(this, { batSaving: true, batNote: null });
    this.fill();
    const got = await this.result("adc/battery/save", { notify: this.bat.notify, ...limits });
    if (!got) return undefined;
    this.batSaving = false;
    this.batNote = got.err ? { text: this.why(got.err), bad: true } : { text: this.t.batterySaved };
    if (!got.err) this.loadBattery();
    return this.fill();
  }

  // ---- what people do --------------------------------------------------------------------------------------------------------------
  clicked(e) {
    const b = e.target.closest?.("button[data-a],button[data-info]");
    if (!b || b.disabled) return;
    e.stopPropagation();
    const [action, arg] = (b.dataset.a ?? `info:${b.dataset.info}`).split(":");
    Promise.resolve(this.act(action, arg)).catch((err) => console.error("ADC:", err));
  }

  act(action, arg) {
    const { next } = this;
    switch (action) {
      case "tab": return this.show(arg);
      case "info": return this.dispatchEvent(new CustomEvent("hass-more-info",
        { detail: { entityId: this.car.ids[arg] }, bubbles: true, composed: true }));
      case "ask": return this.ask(arg);
      case "warmer": return this.turn(Number(arg));
      case "seat":
        next.seats[arg] = !next.seats[arg];
        next.level = next.seats.some(Boolean) ? next.level || 1 : 0;
        return this.drawDial();
      case "level":
        next.level = Number(arg);
        if (!next.level) next.seats = [false, false];
        else if (!next.seats.some(Boolean)) next.seats[0] = true;
        return this.drawDial();
      case "paint": return this.call("adc/paint", { paint: arg });
      case "saveWeek": return this.saveWeek();
      case "drop": return this.dropOther(Number(arg));
      case "saveBattery": return this.saveBattery();
      default: return undefined;
    }
  }

  typed(e) {
    const el = e.target, { week, bat } = this;
    if (el.id === "minutes") {
      this.next.minutes = Number(el.value);
      this.drawDial();
    } else if (el.dataset.bat) {
      bat[el.dataset.bat] = el.value;
      Object.assign(this, { batChanged: true, batNote: null });
      this.fill();
    } else if (el.dataset.week && e.type === "change") {
      const [name, i] = el.dataset.week.split(":"), field = (k) => this.$("week").querySelector(`[data-week=${k}]`);
      if (name === "at") {
        if (!el.value) el.value = week.days[i].at;                         // the time cannot be empty
        week.days[i].at = el.value.slice(0, 5);
      } else if (name === "day") {
        // the first day chosen switches the timer on: who picks a day wants it to run
        if (el.checked && !week.days.some((d) => d.on)) field("on").checked = week.on = true;
        week.days[i].on = el.checked;
      } else if (name === "on") {
        week.on = el.checked;
      } else if (name === "seats" || name === "level") {
        const heated = name === "level" ? el.value !== "0" : el.value !== "off";
        week[name] = name === "level" ? Number(el.value) : el.value;
        Object.assign(week, heated ? { seats: week.seats === "off" ? "driver" : week.seats, level: week.level || 1 } : { seats: "off", level: 0 });
        for (const k of ["seats", "level"]) field(k).value = week[k];
      } else {
        week[name] = Number(el.value);
      }
      Object.assign(this, { weekChanged: true, weekNote: null, unsure: false });
      this.fill();
    }
  }

  // ---- the frame: what the page and the card do differently ------------------------------------------------------------------------------
  get ageInPage() { return ""; }
  get paintFixed() { return undefined; }
  frameKey() { return ""; }
  emptyText(t) { return t.noCar; }
  toTop() { this.q(".pages")?.scrollTo?.(0, 0); }
}

const AGE = `<button type="button" class="age" data-a="ask:refresh" data-age>${icon("refresh")}<span></span></button>`;

// ================================================================================================================================
/** The page in the menu. Home Assistant gives it hass, narrow, route and panel. */
class AdcU5Panel extends U5Element {
  constructor() {
    super();
    this.configured = true;
  }

  set narrow(narrow) {
    this._narrow = narrow;
    this.update();
  }

  set route(route) {
    if (route === this._route) return;                                    // the same again is no link
    if (route?.path !== this._path) this._picked = null;                  // a link to another car
    this._route = route;
    this._path = route?.path;
    this.update();
  }

  chosen() {
    const cars = carsOf(this._hass).map((c) => c.device);
    let last = null;
    try { last = localStorage.getItem("adc-u5-car"); } catch { /* no storage: the first car */ }
    return [this._picked, this._path?.split("/")[1], last, cars[0]].find((d) => d && cars.includes(d));
  }

  frameKey() {
    const h = this._hass;
    return [!h.kioskMode && (!!this._narrow || h.dockedSidebar === "always_hidden"), carsOf(h)];
  }

  frame(content, dir) {
    const t = this.t, [menu, cars] = this.frameKey();
    const choose = cars.length < 2 ? "" : `<div class="cars" dir="${dir}" role="group" aria-label="${t.chooseCar}">${cars.map((c) =>
      `<button type="button" data-a="car:${c.device}" class="${c.device === this.device ? "active" : ""}" aria-pressed="${c.device === this.device}">${esc(c.name)}</button>`).join("")}</div>`;
    return `<div class="page"><div class="bar" dir="${dir}">${menu ? `<button type="button" class="menu" data-a="menu" aria-label="${t.menu}">${icon("menu")}</button>` : ""}
      <h1>${cars.length === 1 ? esc(cars[0].name) : "Aiways U5"}</h1>${this.device ? AGE : ""}</div>${choose}${content}</div>`;
  }

  act(action, arg) {
    if (action === "menu") return this.dispatchEvent(new Event("hass-toggle-menu", { bubbles: true, composed: true }));
    if (action !== "car") return super.act(action, arg);
    this._picked = arg;
    this._path = `/${arg}`;                                                // so a link to the car before counts as another
    try { localStorage.setItem("adc-u5-car", arg); } catch { /* only for this visit, then */ }
    history.replaceState(history.state, "", `/adc/${arg}`);
    return this.update();
  }

  toTop() { window.scrollTo(0, 0); }
}

// ================================================================================================================================
/** The card: type: custom:adc-u5-card · device: <the car> · paint: auto | aubergine | teal | black | white */
class AdcU5Card extends U5Element {
  static getConfigForm() {
    // Home Assistant does not say here which language it speaks, but its page does
    const t = textsFor({ language: document.documentElement.lang });
    return {
      schema: [
        { name: "device", required: true, selector: { device: { filter: { integration: "adc" } } } },
        { name: "paint", selector: { select: { mode: "dropdown", options: [{ value: "auto", label: t.paintAuto },
          ...PAINTS.map((p, i) => ({ value: p, label: t.colors[i] }))] } } },
      ],
      computeLabel: (s) => ({ device: t.car, paint: t.paint })[s.name],
    };
  }

  static getStubConfig(hass) { return { device: carsOf(hass)[0]?.device ?? "", paint: "auto" }; }

  setConfig(config) {
    if (!config || typeof config !== "object") throw new Error("invalid configuration");
    Object.assign(this, { config, configured: true });
    this.update();
  }

  chosen() {
    const cars = carsOf(this._hass).map((c) => c.device), { device } = this.config;
    return device ? cars.find((c) => c === device) : cars[0];
  }

  emptyText(t) { return carsOf(this._hass).length ? t.chooseCar : t.noCar; }
  frameKey() { return [this.paintFixed ?? "", carsOf(this._hass).length > 0]; }
  get paintFixed() { return PAINTS.includes(this.config?.paint) ? this.config.paint : undefined; }
  get ageInPage() { return AGE; }
  frame(content) { return `<ha-card class="card">${content}</ha-card>`; }
  getCardSize() { return 16; }
  getGridOptions() { return { columns: 12, min_columns: 6, rows: "auto" }; }
}

// ---- the look (dvbhannes) ------------------------------------------------------------------------------------------------------------
const FONT = `system-ui,-apple-system,"Segoe UI",Roboto,sans-serif`;
const ARROW = `url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' fill='%23c3ccd8'%3E%3Cpath d='M7 10l5 5 5-5z'/%3E%3C/svg%3E")`;
const CSS = `
:host { --a:#40e1ca; --soft:#aab5c2; --line:#2e3540; --bg:#0f1116; --good:#4ee59c; --warn:#ffce86; --bad:#ff8589; display:block; color-scheme:dark; }
* { box-sizing:border-box; }
[hidden] { display:none !important; }
.sr { position:absolute; width:1px; height:1px; overflow:hidden; clip-path:inset(50%); white-space:nowrap; }
.u5, .bar, .cars, dialog { color:#edf1f5; font:15px/1.35 ${FONT}; }
.u5 { container:u5 / inline-size; }
small { display:block; font-size:12px; line-height:1.4; color:var(--soft); }
b, strong { font-weight:650; }
.ltr { unicode-bidi:isolate; direction:ltr; }
.empty { padding:28px 20px; margin:0; color:var(--soft); }
.icon { width:20px; height:20px; fill:currentColor; flex:none; }

/* ---- the page's frame */
.page { min-height:calc(100dvh - var(--safe-area-inset-top,0px) - var(--safe-area-inset-bottom,0px)); display:flex; flex-direction:column; background:#090b0f; }
.page .u5, .page .body { flex:1; display:flex; flex-direction:column; }
.bar { position:sticky; top:0; z-index:3; display:flex; align-items:center; gap:8px; min-height:56px; padding:6px 12px; background:#090b0f; }
.bar h1 { flex:1; min-width:0; margin:0 4px; font-size:20px; font-weight:650; line-height:1.2; display:-webkit-box; -webkit-line-clamp:2; -webkit-box-orient:vertical; overflow:hidden; overflow-wrap:anywhere; }
.menu { width:44px; min-height:44px; padding:0; background:none; border:0; box-shadow:none; display:grid; place-items:center; }
.cars { display:flex; flex-wrap:wrap; gap:8px; padding:0 14px 12px; }
.cars button { flex:1 1 130px; max-width:320px; min-height:40px; padding:6px 12px; overflow-wrap:anywhere; }
.page .pages { flex:1; padding:4px 14px 12px; }
.page [data-name] { display:none; }                     /* it stands at the top */
.page header { min-height:42px; }
.page nav { position:sticky; bottom:0; background:#090b0f; padding-bottom:12px; }

/* ---- the card's frame */
.card { display:block; overflow:hidden; background:var(--bg); border-radius:22px; }
.card .body { height:var(--u5-height,800px); display:flex; flex-direction:column; }
.card .pages { flex:1; min-height:0; overflow:auto; scrollbar-width:none; padding:12px 14px 6px; }
.card .pages::-webkit-scrollbar { display:none; }

/* ---- buttons */
button { font:600 14px/1.25 ${FONT}; color:inherit; cursor:pointer; touch-action:manipulation; width:100%; min-height:43px; padding:7px 8px;
  border:1px solid #404957; border-radius:15px; background:linear-gradient(170deg,#353e4b,#242c37 44%,#191e28);
  box-shadow:inset 0 1px 0 #ffffff35,inset 0 -2px 3px #0004,0 3px 0 #090e15,0 6px 9px #0006; transition:transform .12s,box-shadow .12s; }
button:hover:enabled { border-color:var(--a); }
button:active:enabled { transform:translateY(3px); box-shadow:inset 0 3px 7px #0009; }
button:disabled { opacity:.5; cursor:default; box-shadow:inset 0 1px 2px #0006; }
button:focus-visible, input:focus-visible, select:focus-visible, #ring:focus-visible { outline:2px solid #fff; outline-offset:2px; }
button.active, button.active:hover:enabled { color:#65ffe7; background:linear-gradient(#0b2928,#154b45); border-color:#00bfa8; box-shadow:inset 0 3px 7px #0009,0 1px 0 #ffffff26; transform:translateY(2px); }
button.primary:enabled { color:#062421; background:linear-gradient(170deg,#8fffea,#37dec5 50%,#10af9b); border-color:#6bffe9; box-shadow:inset 0 2px 1px #ffffff61,0 3px 0 #08655d,0 6px 12px #0006; }
button.stop:enabled { color:#ff9da2; border-color:#b54a54; }
button.danger:enabled { color:#fff; background:linear-gradient(170deg,#e2606b,#b33a46); border-color:#ff9da2; }
.timer:enabled { color:#62ebd3; }
.grid { display:flex; align-items:stretch; gap:7px; margin:9px 0; }
.grid > * { flex:1; min-width:0; overflow-wrap:anywhere; }
.actions { margin-top:12px; }
.actions .primary { flex:1.45; }
.age { display:flex; align-items:center; gap:6px; width:auto; min-height:34px; padding:4px 11px 4px 9px; border-radius:17px; font-size:12.5px; color:var(--soft); background:#1a2029; box-shadow:none; white-space:nowrap; }
.age .icon { width:16px; height:16px; }
.age.old { color:var(--warn); }
.age:disabled { opacity:1; }
.age.asking .icon, .spins .icon { animation:turn 1.8s linear infinite; }
@keyframes turn { to { transform:rotate(360deg); } }

/* ---- what every page has */
header { display:grid; grid-template-columns:minmax(0,1fr) auto; align-items:center; column-gap:8px; min-height:52px; }
header small { grid-column:1/-1; letter-spacing:1.5px; text-transform:uppercase; font-size:11px; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
header.aged small { grid-column:1; }
h2 { margin:2px 0; font-size:22px; font-weight:700; color:#fff; }
h3 { margin:16px 0 6px; font-size:15px; }
.status { color:#2cdac4; font-size:14px; text-align:end; }
.status[data-tone=none] { color:var(--soft); }
.pill { background:#11312f; color:var(--a); border-radius:25px; padding:6px 12px; font-size:13px; }
.pill[data-tone=none] { background:#1d222b; }
.pill[data-tone=warn] { background:#3a2e17; color:var(--warn); }
.note { margin:9px 0 0; font-size:12.5px; line-height:1.4; color:var(--soft); overflow-wrap:anywhere; }
.note:empty { display:none; }
[data-away] { margin:2px 0 6px; color:var(--warn); }
.said[data-tone=warn] { color:var(--warn); }
.said[data-tone=bad] { color:var(--bad); }
.said[data-tone=good] { color:var(--good); }
.answer { display:flex; align-items:flex-start; justify-content:center; gap:7px; margin:6px 0 8px; font-size:13px; font-weight:600; line-height:1.35; text-align:center; overflow-wrap:anywhere; color:#89c6ff; }
.answer .icon { display:none; width:17px; height:17px; }
.answer.spins .icon { display:block; }
.answer[data-tone=good] { color:#50e2ad; }
.answer[data-tone=warn] { color:var(--warn); }
.answer[data-tone=bad] { color:var(--bad); }
.list { display:grid; gap:5px; margin:10px 0; }
.row { display:flex; align-items:center; justify-content:space-between; gap:9px; min-height:42px; padding:6px 12px; font-size:13.5px; font-weight:400; text-align:start;
  border-color:#363f4b; border-radius:12px; background:linear-gradient(174deg,#282f3a,#1a2029); box-shadow:inset 0 1px 0 #ffffff20,inset 0 -2px 2px #0003,0 2px 0 #080b10; }
.row:disabled { opacity:1; box-shadow:none; }
.row strong { text-align:end; color:#5adccb; overflow-wrap:anywhere; }
.tight { gap:3px; margin-bottom:0; }
.tight .row { min-height:34px; padding:4px 12px; font-size:13px; }
.row [data-tone=good], .tyre [data-tone=good] { color:var(--good); }
.row [data-tone=bad], .tyre [data-tone=bad] { color:var(--bad); }
.row [data-tone=warn], .tyre [data-tone=warn] { color:#ffc154; }
[data-v][data-tone=none] { color:#77828f; font-weight:500; }
img { display:block; object-fit:contain; }

/* ---- vehicle */
.hero { container-type:inline-size; width:min(100%,300px); aspect-ratio:1; margin:8px auto 12px; border-radius:50%; display:flex; flex-direction:column; align-items:center; justify-content:center;
  --ring:#15cbb5; background:radial-gradient(closest-side,#202632,#101217 96%,transparent 97%),conic-gradient(var(--ring) var(--pct,0%),#303641 0); }
.hero[data-charge=warn] { --ring:#f4b740; }
.hero[data-charge=bad] { --ring:#ff5a4e; }
.hero img { width:78%; height:auto; aspect-ratio:527/288; margin-bottom:2cqw; filter:drop-shadow(0 5px 5px #0009); }
.hero small { font-size:max(11px,3.9cqw); line-height:1.25; }
.stats { display:flex; width:82%; text-align:center; font-size:6.4cqw; }
.stats > div { flex:1; min-width:0; }
.hero b { display:block; white-space:nowrap; }
.odo { margin-top:1.6cqw; text-align:center; font-size:5.3cqw; line-height:1.3; font-variant-numeric:tabular-nums; }

/* ---- details */
.tyres { display:grid; grid-template-columns:1fr auto 1fr; grid-template-rows:1fr 1fr; gap:6px 12px; align-items:center; margin:4px 0 12px; }
.above { grid-area:1/2/3/3; position:relative; height:200px; aspect-ratio:250/518; }
.above img { width:100%; height:100%; }
.mark { position:absolute; width:13px; height:13px; margin:-6.5px; border-radius:50%; background:#ff5a4e; box-shadow:0 0 0 4px #ff5a4e44,0 0 14px #ff5a4ecc; }
.mark.glass { width:10px; height:10px; margin:-5px; background:#f4b740; box-shadow:0 0 0 3px #f4b74044,0 0 10px #f4b740b3; }
.tyre { justify-self:center; width:100%; max-width:122px; min-height:46px; padding:5px 4px; border-radius:26px; font-size:14px; line-height:1.2; font-variant-numeric:tabular-nums; white-space:nowrap; }
.tyre small { font-size:11.5px; font-weight:500; line-height:1.25; }
.tyre:disabled { opacity:1; }
.tyre small[data-tone=none] { display:none; }

/* ---- climate */
.temps { display:flex; margin-top:6px; padding:7px 0; border-radius:16px; background:linear-gradient(165deg,#262d38,#171c24); box-shadow:inset 0 1px 0 #ffffff20,0 3px 7px #0005; text-align:center; }
.temps > div { flex:1; }
.temps > div + div { border-inline-start:1px solid #353d49; }
.temps b { display:block; font-size:18px; }
.dial { position:relative; max-width:245px; margin:4px auto 0; background:radial-gradient(ellipse,#16333455,transparent 65%); }
#ring { display:block; width:100%; cursor:grab; touch-action:none; border-radius:12px; }
#ring[aria-disabled=true] { cursor:default; opacity:.65; }
#ring text { fill:var(--soft); font-size:12px; text-anchor:middle; }
.ticks line { stroke:#23c8b3; stroke-width:2; }
.track { fill:none; stroke:#29303b; stroke-width:10; stroke-linecap:round; }
#arc { fill:none; stroke-width:10; stroke-linecap:round; }
#knob { fill:#fff; stroke-width:4; filter:drop-shadow(0 3px 3px #000b); }
.center { position:absolute; inset:50.5% 0 auto; transform:translateY(-50%); text-align:center; pointer-events:none; }
.center small { max-width:48%; margin:0 auto; line-height:1.25; text-wrap:balance; }              /* a long label in two lines, clear of the ring */
.center output { display:block; font-size:34px; font-weight:600; letter-spacing:-1px; }
.adjust { position:absolute; bottom:0; width:100%; display:flex; justify-content:center; gap:12px; pointer-events:none; }
.adjust button { pointer-events:auto; width:42px; min-height:42px; padding:0; border-radius:50%; font-size:20px; background:radial-gradient(ellipse at 38% 0%,#495563,#252d39 57%,#151b23); }
.part { margin-top:9px; padding-top:8px; border-top:1px solid #282d36; }
.split { display:flex; align-items:center; justify-content:space-between; gap:10px; font-size:13px; color:var(--soft); }
.split output { color:var(--a); font-weight:700; }
.limits { font-size:11px; }
#minutes { appearance:none; display:block; width:100%; height:26px; margin:2px 0 0; background:transparent; cursor:pointer; }
#minutes:disabled { opacity:.5; cursor:default; }
#minutes::-webkit-slider-runnable-track { height:9px; border-radius:8px; background:linear-gradient(to right,#23c8b3 var(--fill,100%),#242d39 0); box-shadow:inset 0 2px 4px #000c,0 1px 0 #ffffff33; }
#minutes::-webkit-slider-thumb { appearance:none; width:23px; height:23px; margin-top:-7px; border-radius:50%; background:radial-gradient(circle at 36% 24%,white,#6af5df 30%,#128d82 85%); box-shadow:0 2px 5px #000c; }
#minutes::-moz-range-track { height:8px; border-radius:8px; background:#303846; }
#minutes::-moz-range-progress { height:8px; border-radius:8px; background:#23c8b3; }
#minutes::-moz-range-thumb { width:20px; height:20px; border:0; border-radius:50%; background:#45dfc9; }
.part .grid { margin:5px 0; }
.seat { display:flex; align-items:center; justify-content:center; gap:8px; min-height:44px; }
.seat svg { width:24px; height:26px; fill:none; stroke:currentColor; stroke-width:1.9; stroke-linecap:round; flex:none; }
.seat .heat { opacity:.25; }
.seat.active .heat { opacity:1; stroke:#ffb36b; }
.level { min-height:40px; }

/* ---- schedule and warning */
.master, .day, .other { display:flex; align-items:center; justify-content:space-between; gap:12px; }
.master { margin-top:6px; padding:9px 12px; border-radius:12px; background:#123733; color:#67efda; font-weight:700; }
.week > small { margin:8px 0 4px; }
.day { min-height:42px; padding:3px 8px; border-bottom:1px solid var(--line); font-size:14px; }
.day span { flex:1; }
.day:has(:checked) span { color:#60ebd2; }
.day:not(:has(:checked)) input[type=time] { opacity:.5; }
.other { padding:8px 0 8px 2px; border-bottom:1px solid var(--line); font-size:13.5px; }
.other.off span { color:var(--soft); }
.other button { width:auto; min-height:36px; padding:5px 12px; }
.settings { display:grid; grid-template-columns:1fr 1fr; gap:9px; margin-top:12px; }
.settings.one { grid-template-columns:1fr; }
.settings label { font-size:12px; color:var(--soft); }
.week select, .week input[type=time], .week input[inputmode] { color:#fff; border:1px solid #444d5b; border-radius:10px; background:linear-gradient(#303846,#1b2029); font:600 15px ${FONT}; min-height:38px; }
.week select, .week input[inputmode] { display:block; width:100%; margin-top:3px; padding:7px 10px; }
.week select { appearance:none; padding-inline-end:28px; text-overflow:ellipsis; background:${ARROW} no-repeat right 5px center / 20px,linear-gradient(#303846,#1b2029); }
[dir=rtl] .week select { background-position:left 5px center,0 0; }
.week option { background:#1b2029; }
.week input[type=time] { width:112px; padding:5px; text-align:center; direction:ltr; }
.week :disabled { opacity:.5; }
.week input[type=checkbox] { appearance:none; flex:none; display:grid; width:45px; height:26px; margin:0; padding:3px; border-radius:18px; background:#3a424e; box-shadow:inset 0 2px 5px #0008; cursor:pointer; }
.week input[type=checkbox]:checked { background:#009e8e; }
.week input[type=checkbox]::before { content:""; width:20px; height:20px; border-radius:50%; background:linear-gradient(white,#c3d0db); box-shadow:0 2px 3px #0007; }
.week input[type=checkbox]:checked::before { justify-self:end; }

/* ---- more */
.big { width:min(88%,340px); margin:8px auto 12px; aspect-ratio:527/288; }
.paints button { padding:7px 0; font-size:clamp(10.5px,3.2cqw,14px); overflow-wrap:normal; }
.paints i { display:block; width:22px; height:22px; margin:0 auto 5px; border:1px solid #59616e; border-radius:50%; box-shadow:inset 0 3px 4px #ffffff42,inset 0 -4px 5px #0005,0 1px 4px #0009; }

/* ---- the question before a command */
dialog { width:min(92vw,360px); padding:20px; border:1px solid #2f3744; border-radius:22px; background:#151922; }
dialog::backdrop { background:#000a; }
dialog h3 { margin:0 0 6px; font-size:19px; }
dialog p { margin:0 0 16px; color:var(--soft); }
dialog .grid { margin:0; }

/* ---- narrow: one page at a time; wide: all of them side by side */
section { display:none; }
section.on { display:block; }
nav { display:flex; gap:7px; padding:8px 14px 12px; }
nav button { flex:1; min-width:0; padding:7px 2px; font-size:clamp(11px,3.3cqw,14px); overflow-wrap:anywhere; }
@container u5 (min-width:620px) {
  .page .pages, .card .pages { display:grid; grid-template-columns:repeat(2,minmax(0,1fr)); gap:16px; width:100%; max-width:1380px; margin:0 auto; padding:8px 16px 20px; overflow:visible; flex:none; }
  section { display:block; background:var(--bg); border:1px solid #1e242e; border-radius:22px; padding:14px 16px 16px; }
  .card section { background:#12151c; }
  .card .body { height:auto; }
  .paints button { font-size:12px; letter-spacing:-.1px; }
  nav, .narrow { display:none !important; }
}
@container u5 (min-width:940px) {
  .page .pages, .card .pages { grid-template-columns:repeat(3,minmax(0,1fr)); }
  [data-page=more] { order:1; }
  [data-page=schedule] { order:2; }
  [data-page=battery] { order:3; }
}
@media (prefers-reduced-motion:reduce) { button { transition:none; } .age.asking .icon, .spins .icon { animation:none; } }
`;

// after an update a tab may still have the old version until it is loaded again: never define a name twice
if (!customElements.get("adc-u5-panel")) customElements.define("adc-u5-panel", AdcU5Panel);
if (!customElements.get("adc-u5-card")) {
  customElements.define("adc-u5-card", AdcU5Card);
  window.customCards = window.customCards || [];
  window.customCards.push({ type: "adc-u5-card", name: "Aiways U5", preview: true, documentationURL: "https://github.com/aiwaysdrivers/ha-adc",
    description: textsFor({ language: document.documentElement.lang || navigator.language }).cardText,
    // "Add card" starts with a list of entities: whoever picks one of the car's gets this card suggested, for that car
    getEntitySuggestion: (hass, id) => {
      const e = hass.entities?.[id];
      return e?.platform === "adc" && e.device_id ? { config: { type: "custom:adc-u5-card", device: e.device_id, paint: "auto" } } : null;
    } });
}

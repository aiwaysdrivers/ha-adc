// The page "Aiways U5" and its card (www/adc-u5.js) without a browser: what a yes and an answer are worth when another car is shown by
// then, what changes on the screen with the car's state, and Home Assistant's units. Every command ends in a list, nothing is sent.
// Run: node --test tests/interface.test.mjs (pytest runs it, too: tests/test_ha_interface.py)
import assert from "node:assert/strict";
import { test } from "node:test";

const types = {};
globalThis.window = {};
globalThis.document = { documentElement: { lang: "en" } };
globalThis.history = { state: null, replaceState() {} };
globalThis.localStorage = { getItem: () => null, setItem() {} };
globalThis.customElements = { get: (name) => types[name], define: (name, type) => { types[name] = type; } };
globalThis.HTMLElement = class {
  isConnected = true;
  attachShadow() { this.shadowRoot = { addEventListener() {}, querySelectorAll: () => [] }; }
};
await import("../custom_components/adc/www/adc-u5.js");
const { "adc-u5-panel": Panel, "adc-u5-card": Card } = types;

/** Home Assistant with two cars; each entity is called <car>_<key>. */
function home(states = {}, more = {}) {
  const hass = { language: "en", locale: { language: "en" }, config: { unit_system: { temperature: "°C" } }, entities: {}, devices: {},
    states: {}, ...more };
  for (const car of ["a", "b"]) {
    hass.devices[car] = { name: `Car ${car}` };
    for (const [key, state] of Object.entries({ precon_status: "bereit", climate_running: "off", precon_result: "unknown", ...states })) {
      const id = `sensor.${car}_${key}`, [value, unit] = Array.isArray(state) ? state : [state];
      hass.entities[id] = { entity_id: id, platform: "adc", device_id: car, translation_key: key };
      hass.states[id] = { state: value, attributes: { unit_of_measurement: unit } };
    }
  }
  return hass;
}

/** The dialog of the page: `answer` is the click on one of its buttons. */
function dialog() {
  const d = { querySelector: () => ({}), showModal() { this.open = true; }, addEventListener: (_, closed) => { d.closed = closed; },
    answer(value) { d.returnValue = value; d.closed(); } };
  return d;
}

/** The page in the menu or the card, showing car a; what it draws and what it is told are left out. */
function shown(type, hass = home()) {
  const el = new type(), calls = [];
  Object.assign(el, { build() {}, fill() {}, listen() {}, drawDial() {}, loadWeek() {}, loadBattery() {}, calls });
  el.q = () => (el.dialog ??= dialog());
  el.call = (command, data = {}) => {
    calls.push([el.device, command, data.action ?? null]);
    return new Promise((ok, fail) => Object.assign(calls, { ok, fail }));
  };
  if (type === Card) el.setConfig({ device: "a" });
  else el.route = { path: "/a" };
  el.hass = hass;
  el.next = settings();
  return el;
}
const settings = () => ({ climate: 21, minutes: 10, level: 0, seats: [false, false] });
const other = (el) => { if (el instanceof Card) el.setConfig({ device: "b" }); else el.route = { path: "/b" }; };
const settled = () => new Promise((done) => setTimeout(done));

for (const [name, type] of [["the page in the menu", Panel], ["the card", Card]]) {
  for (const action of ["start", "stop", "flash"]) {
    test(`${name}: a yes to ${action} for one car is nothing for the other`, async () => {
      const el = shown(type);
      const asked = el.ask(action);
      assert.equal(el.device, "a");
      assert(el.dialog.open);
      other(el);                                          // another car, in the moment of the click
      el.dialog.answer("ok");
      await asked;
      assert.equal(el.device, "b");
      assert.deepEqual(el.calls, []);
      Object.assign(el, { dialog: null, next: settings() });
      const again = el.ask(action);                       // the first tap on the other car asks, and sends nothing
      assert(el.dialog.open);
      assert.deepEqual(el.calls, []);
      el.dialog.answer("ok");
      await settled();
      assert.deepEqual(el.calls.slice(), [["b", "adc/do", action]]);
      el.calls.ok({ id: "1" });
      await again;
      assert.equal(el.asked[{ start: "climate", stop: "climate", flash: "light" }[action]].id, "1");
    });
  }

  test(`${name}: no is no, and so is closing the question`, async () => {
    for (const answer of ["", undefined]) {
      const el = shown(type), asked = el.ask("start");
      el.dialog.answer(answer);
      await asked;
      assert.deepEqual(el.calls, []);
    }
  });

  test(`${name}: a late answer stays with its car`, async () => {
    const late = { code: "not_possible", translation_placeholders: { status: "fahrzeug_an" } };
    const el = shown(type), refresh = el.ask("refresh");  // no question before this one
    assert.deepEqual(el.calls.slice(), [["a", "adc/do", "refresh"]]);
    other(el);
    el.calls.fail(late);
    await refresh;
    assert.deepEqual(el.asked, {});

    const saving = shown(type), week = saving.store("adc/schedule/save", {}, "saved");
    assert(saving.saving);
    other(saving);
    assert.equal(saving.saving, false);                   // the other car's form can be used at once
    saving.calls.fail(late);
    assert.equal(await week, false);
    assert.equal(saving.weekNote, null);

    const phone = Object.assign(shown(type), { bat: { notify: "off", critical: "12.2", warning: "12.5", recovery: "12.6" } });
    const battery = phone.saveBattery();
    other(phone);
    phone.calls.ok();
    await battery;
    assert.equal(phone.batNote, null);
    assert.equal(phone.batSaving, false);
  });

  test(`${name}: deleting a schedule is for the car that was asked about`, async () => {
    const el = shown(type);
    el.othersHtml({ others: [{ line: "id=4 …" }] });
    el.shadowRoot.querySelectorAll = () => [{ textContent: "Wed · 07:30" }];
    const asked = el.dropOther(0);
    other(el);
    el.dialog.answer("ok");
    await asked;
    assert.deepEqual(el.calls, []);
  });

  test(`${name}: the schedule that is deleted is the one on the screen, whatever the car has by now`, async () => {
    const el = shown(type), list = (...lines) => ({ schedule: { lines, others: lines.map((line) => ({ line })) } });
    el.data = list("id=2 …", "id=3 …");
    el.othersHtml(el.data.schedule);
    Object.assign(el, { weekChanged: true, week: { shown: ["id=2 …", "id=3 …"] } });      // so the list is not drawn again
    el.told(list("id=3 …"));                              // the first one was deleted on the phone
    el.shadowRoot.querySelectorAll = () => [{ textContent: "the first" }, { textContent: "the second" }];
    const sends = [];
    el.call = async (command, data) => { sends.push([command, data.line]); };
    const asked = el.dropOther(0);
    el.dialog.answer("ok");
    await asked;
    assert.deepEqual(sends, [["adc/schedule/delete", "id=2 …"]]);                         // the integration says "changed" to that
  });

  test(`${name}: a start whose end is never heard of does not lock the page for hours`, () => {
    const hass = home(), el = shown(type, hass), parts = {};
    delete el.fill;
    el.q = el.$ = (what) => (parts[what] ??= { setAttribute() {} });
    el.nodes = { settings: [], refresh: [] };
    hass.states["sensor.a_precon_result"] = { state: "accepted", attributes: { id: "7", cmd: "precon.start" } };
    for (const [s, locked] of [[20, true], [89, true], [91, false], [1800, false]]) {
      el.asked.climate = { action: "start", time: Date.now() - s * 1000, id: "7", minutes: 10 };
      el.fillClimate("");
      assert.equal(el.locked, locked, `${s} s`);
      assert.equal(el.q("[data-a='ask:start']").disabled, locked, `${s} s`);
      assert.equal(el.q("[data-a='ask:stop']").disabled, false);                         // perhaps it runs: a stop does no harm
    }
  });

  test(`${name}: only the car's status changes, and the start goes with it`, () => {
    const hass = home(), el = shown(type, hass), parts = {};
    delete el.fill;
    el.q = el.$ = (what) => (parts[what] ??= { setAttribute() {} });
    el.nodes = { values: [], infos: [], names: [], pictures: [], paints: [], marks: [], status: [], ages: [], answers: [], settings: [], refresh: [] };
    Object.assign(el, { fillSchedule() {}, fillBattery() {}, data: { ready: true, connected: true, online: true, battery: {} } });
    parts[".hero"] = { style: { setProperty() {} }, dataset: {} };
    const start = () => !el.q("[data-a='ask:start']").disabled;
    const change = (state) => {
      const id = "sensor.a_precon_status";
      el.hass = { ...hass, states: { ...hass.states, [id]: { ...hass.states[id], state } } };
    };
    change("bereit");
    assert(start());
    change("nicht_verriegelt");
    assert(!start());
    assert.equal(el.$("why").textContent, "Start not possible: Not locked");
    change("bereit");
    assert(start());
    assert.equal(el.$("why").textContent, "");
  });
}

test("the page in the menu: a link to the car before shows that car again", () => {
  const el = shown(Panel), route = { path: "/a" };
  el.route = route;
  el.act("car", "b");
  assert.equal(el.device, "b");
  el.route = route;                                       // Home Assistant hands the same one over again: no link
  assert.equal(el.device, "b");
  el.route = { path: "/a" };
  assert.equal(el.device, "a");
});

test("the timer's last start is said in the place of the last run, if nothing newer came from a button", () => {
  const MIN = 60_000, now = Date.now(), at = now - 20 * MIN;
  const german = { language: "de", locale: { language: "de" } };
  const says = ({ timer = { at, ran: false, why: "nicht_verriegelt" }, result, status = "bereit", asked, more = german }) => {
    const hass = home({ precon_status: status, climate_running: status === "laeuft" ? "on" : "off" }, more), el = shown(Card, hass);
    if (result) hass.states["sensor.a_precon_result"] = { state: result.state, attributes: { cmd: "precon.start", reason_key: "window_not_closed", ...result } };
    hass.states["sensor.a_precon_status"].attributes.since = new Date(now - 200_000).toISOString();
    Object.assign(el, { data: { timer } });
    if (asked) el.asked.climate = { action: "start", minutes: 10, ...asked };
    return { ...el.climateAnswer(), time: el.when(at) };
  };
  let got = says({});
  assert.equal(got.text, `Timer ${got.time}: nicht gestartet · Nicht verriegelt`);
  assert.equal(got.tone, "bad");
  assert.equal(says({ timer: { at, ran: false, why: null } }).text, `Timer ${got.time}: nicht gestartet · das Auto sagt nicht, warum`);
  got = says({ timer: { at, ran: true, why: null }, more: {} });
  assert.deepEqual([got.text, got.tone], [`Timer ${got.time}: ran`, "info"]);

  const failed = { state: "failed", ts_ms: at - MIN }, mine = (time) => ({ time, id: "7" });
  assert.match(says({ result: failed }).text, /^Timer /);                                   // the button's fault is older (seen at the bench)
  assert.match(says({ result: { ...failed, id: "7" }, asked: mine(at - MIN) }).text, /^Timer /);      // also in the tab where the button was pressed
  assert.match(says({ result: { ...failed, ts_ms: at + MIN } }).text, /^Start fehlgeschlagen · .* · Fenster nicht geschlossen$/);
  assert.match(says({ result: { ...failed, ts_ms: at + MIN, id: "7" }, asked: mine(at + MIN) }).text, /^Start fehlgeschlagen · Fenster/);
  assert.match(says({ result: { state: "done", cmd: "precon.stop", ts_ms: at + MIN } }).text, /^Letzter Lauf beendet/);
  assert.match(says({ result: { state: "done", cmd: "flash", ts_ms: at + MIN } }).text, /^Timer /);   // no start and no stop
  assert.equal(says({ asked: { time: now } }).text, "Anfrage läuft …");                      // a start that is on its way now
  assert.equal(says({ status: "laeuft" }).text, "Klimatisierung läuft");                     // it runs: that comes first
  assert.equal(says({ timer: { at: now - 13 * 60 * MIN, ran: true, why: null } }).text, undefined);   // long ago
  assert.equal(says({ timer: null }).text, undefined);
});

test("the target is shown in Home Assistant's unit and moves in the car's half degrees Celsius", () => {
  for (const [unit, before, after, hottest] of [["°C", "21 °C", "21.5 °C", "32 °C"], ["°F", "69.8 °F", "70.7 °F", "89.6 °F"]]) {
    const el = shown(Card, home({}, { config: { unit_system: { temperature: unit } } }));
    el.$ = () => ({ addEventListener() {} });
    el.wireDial();
    assert.equal(el.degrees(el.next.climate), before);
    el.turn(1);
    assert.equal(el.next.climate, 21.5);
    assert.equal(el.degrees(el.next.climate), after);
    el.turn(100);
    assert.equal(el.next.climate, 32);
    assert.equal(el.degrees(el.next.climate), hottest);
  }
});

test("tyres: the sensor's own unit is shown, the colour is that of the pressure in bar", () => {
  const same = { good: [["2.5", "bar"], ["250", "kPa"], ["36.3", "psi"], ["2500", "hPa"], ["73.8", "inHg"], ["250000", "Pa"]],
    warn: [["2.21", "bar"], ["221", "kPa"], ["32.1", "psi"]], bad: [["1.9", "bar"], ["190", "kPa"], ["27.6", "psi"], ["3", "bar"]],
    "": [["5", "something"]] };
  for (const [tone, values] of Object.entries(same)) {
    for (const value of values) {
      const el = shown(Card, home({ tpms_fl: value }));
      assert.equal(el.toneOf("tpms_fl"), tone, value.join(" "));
      assert.equal(el.value("tpms_fl"), value.join(" "));
    }
  }
});

test("12 V: the limit is compared in volts, whatever unit the sensor shows", () => {
  const el = shown(Card, home({ "12v_voltage": ["12410", "mV"] }));
  for (const [volts, tone] of [[12.41, "bad"], [12.83, ""], [null, ""]]) {
    el.data = { battery: { volts, warning: 12.5 } };
    assert.equal(el.toneOf("12v_voltage"), tone);
  }
});

test("Add card: an entity of the car suggests this card, for that car", () => {
  const { getEntitySuggestion } = window.customCards.find((c) => c.type === "adc-u5-card"), hass = home();
  assert.deepEqual(getEntitySuggestion(hass, "sensor.b_precon_status").config, { type: "custom:adc-u5-card", device: "b", paint: "auto" });
  hass.entities["light.kitchen"] = { entity_id: "light.kitchen", platform: "hue", device_id: "x" };
  assert.equal(getEntitySuggestion(hass, "light.kitchen"), null);
  assert.equal(getEntitySuggestion(hass, "gone.gone"), null);
  assert.equal(window.customCards.length, 1);
});

// Run with node --test tests/card-units.cjs. No browser or connection to a car needed.
const assert = require("node:assert/strict");
const test = require("node:test");
global.HTMLElement = class {};
global.window = {};
global.customElements = { get: () => false, define: (_, ctor) => { global.Card = ctor; } };
require("../custom_components/adc/www/adc-car-card.js");

function fixture() {
  const calls = [];
  const card = new Card();
  card._render = () => {};
  card._p = "demo";
  card._config = { model: "u5", tyre_target: 2.5 };
  card._hass = {
    locale: { language: "en" }, config: { unit_system: { temperature: "°F" } },
    callService: async (...args) => calls.push(args),
    states: {
      "binary_sensor.demo_online": { state: "on" },
      "sensor.demo_last_update": { state: new Date().toISOString() },
      "sensor.demo_tpms_fl": { state: "252", attributes: { unit_of_measurement: "kPa" } },
      "sensor.demo_tpms_fl_temp": { state: "39", attributes: { unit_of_measurement: "°F" } },
      "sensor.demo_range": { state: "197", attributes: { unit_of_measurement: "mi" } },
      "climate.demo_precon": { state: "off", attributes: { temperature: 71.5, min_temp: 61, max_temp: 89.5, target_temp_step: 0.5 } },
    },
  };
  return { card, calls };
}

test("pressure is displayed in the sensor unit but compared with the bar target", () => {
  const { card } = fixture();
  const top = card._top({});
  assert.match(top, /252<span class="u"> kPa/);
  assert.match(top, /39 °F/);
  assert(top.includes('color:' + card._tyreColor(2.52) + '">252'));
  assert.match(card._hero({ vehicle: {}, status: {} }), /197 mi/);
  const pressure = card._s("sensor", "tpms_fl");
  pressure.state = "26";
  pressure.attributes.unit_of_measurement = "psi";
  assert(card._top({}).includes('color:' + card._tyreColor(1.79) + '">26.0'));
});

test("climate increments change the native half-degree setting, even with Fahrenheit display", async () => {
  const { card, calls } = fixture();
  assert.match(card._hero({ vehicle: {}, status: {} }), /71.5 °F/);
  await card._act("plus");
  const next = calls.at(-1)[2].temperature;
  assert.equal(next, 72.5);
  const target = card._s("climate", "precon").attributes;
  target.temperature = 89;
  await card._act("plus");
  assert.equal(calls.at(-1)[2].temperature, 89.5);
  card._hass.config.unit_system.temperature = "°C";
  Object.assign(target, { temperature: 22, min_temp: 16, max_temp: 32 });
  await card._act("minus");
  assert.equal(calls.at(-1)[2].temperature, 21.5);
  target.temperature = null;
  await card._act("minus");
  assert.equal(calls.length, 3);
});

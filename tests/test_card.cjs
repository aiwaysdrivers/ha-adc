// Run with node --test tests/test_card.cjs. All calls go to a local recorder.
const assert = require("node:assert/strict");
const test = require("node:test");

global.window = {};
global.HTMLElement = class {
  attachShadow() { this.shadowRoot = { querySelectorAll: () => [] }; }
};
let Card;
global.customElements = { get: () => undefined, define: (_, type) => { Card = type; } };
require("../custom_components/adc/www/adc-car-card.js");

function fixture(status) {
  const calls = [];
  const hass = { language: "en", states: {}, entities: {}, callService: (...args) => calls.push(args) };
  for (const id of ["a", "b"]) {
    const online = `binary_sensor.${id}_online`;
    hass.entities[online] = { entity_id: online, platform: "adc", device_id: id };
    hass.states[online] = { state: "on", attributes: {} };
    hass.states[`climate.${id}_precon`] = { state: "off", attributes: { precon_status: status, temperature: 22 } };
  }
  const card = new Card();
  card.setConfig({ device: "a", view: "hero" });
  card.hass = hass;
  return { card, hass, calls };
}

for (const [action, status, service] of [["start", "bereit", "turn_on"], ["stop", "laeuft", "turn_off"]]) {
  test(`${action} needs a new confirmation after switching cars`, async () => {
    const { card, calls } = fixture(status);
    await card._act(action);
    assert.match(card.shadowRoot.innerHTML, new RegExp(`data-act="${action}-go"`));
    card.setConfig({ device: "b", view: "hero" });
    assert.match(card.shadowRoot.innerHTML, new RegExp(`data-act="${action}"`));
    await card._act(action + "-go"); // A late click from the old button must not act on B.
    await card._act(action);
    assert.deepEqual(calls, []);
    await card._act(action + "-go");
    assert.deepEqual(calls, [["climate", service, { entity_id: "climate.b_precon" }]]);
  });
}

test("a climate attribute change alone removes Start and cancels its confirmation", async () => {
  const { card, hass, calls } = fixture("bereit");
  const attrs = hass.states["climate.a_precon"].attributes;
  await card._act("start");
  attrs.precon_status = "nicht_verriegelt";
  card.hass = hass;
  assert.doesNotMatch(card.shadowRoot.innerHTML, /data-act="start/);
  attrs.precon_status = "bereit";
  card.hass = hass;
  assert.match(card.shadowRoot.innerHTML, /data-act="start"/);
  assert.deepEqual(calls, []);
});

test("a late start failure stays with the original car", async () => {
  const { card, hass } = fixture("bereit");
  let reject;
  hass.callService = () => new Promise((_, fail) => { reject = fail; });
  await card._act("start");
  const pending = card._act("start-go");
  card.setConfig({ device: "b", view: "hero" });
  const beforeReply = card.shadowRoot.innerHTML;
  reject(new Error("car A error"));
  await pending;
  assert.match(beforeReply, /data-act="start"/);
  assert.doesNotMatch(card.shadowRoot.innerHTML, /car A error/);
});

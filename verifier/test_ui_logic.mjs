// Offline UI behavior tests for the pure booking logic the React slip
// map uses. Run with: node verifier/test_ui_logic.mjs [path-to-bookingLogic.js]
import assert from "node:assert/strict";
import { pathToFileURL } from "node:url";
import path from "node:path";

const target = process.argv[2] ||
  path.join(process.cwd(), "workspace/frontend/src/bookingLogic.js");
const logic = await import(pathToFileURL(path.resolve(target)).href);

let passed = 0;
function check(name, fn) {
  fn();
  passed += 1;
  console.log("ok - " + name);
}

check("peak estimate matches server pricing", () => {
  const est = logic.estimateFee({
    lengthM: 10, powerAmps: 50,
    arriveAt: "2026-07-10T12:00:00Z", departAt: "2026-07-12T12:00:00Z",
  });
  assert.equal(est.nights, 2);
  assert.equal(est.dockageCents, 8400);
  assert.equal(est.powerCents, 2900);
  assert.equal(est.totalCents, 11300);
});

check("cross season estimate matches server pricing", () => {
  const est = logic.estimateFee({
    lengthM: 10, powerAmps: 30,
    arriveAt: "2026-05-31T12:00:00Z", departAt: "2026-06-02T12:00:00Z",
  });
  assert.equal(est.totalCents, 8900);
});

check("off season no power estimate", () => {
  const est = logic.estimateFee({
    lengthM: 10, powerAmps: 0,
    arriveAt: "2026-01-10T12:00:00Z", departAt: "2026-01-13T12:00:00Z",
  });
  assert.equal(est.totalCents, 6600);
});

check("vessel fit gate mirrors slip limits", () => {
  const slip = { max_length_m: 12, max_beam_m: 4, max_draft_m: 2, power_amps: 50 };
  assert.equal(logic.vesselFits(slip, { lengthM: 12, beamM: 4, draftM: 2, powerAmps: 50 }), true);
  assert.equal(logic.vesselFits(slip, { lengthM: 12.5, beamM: 4, draftM: 2, powerAmps: 50 }), false);
  assert.equal(logic.vesselFits(slip, { lengthM: 10, beamM: 3, draftM: 1.5, powerAmps: 50 }), true);
  const small = { max_length_m: 8, max_beam_m: 3, max_draft_m: 1.5, power_amps: 30 };
  assert.equal(logic.vesselFits(small, { lengthM: 7, beamM: 2.8, draftM: 1.2, powerAmps: 50 }), false);
});

check("late cancel fee boundary at 24 hours", () => {
  assert.equal(logic.lateCancelFeeCents(11300, "2026-07-10T12:00:00Z", "2026-07-09T11:59:00Z"), 0);
  assert.equal(logic.lateCancelFeeCents(11300, "2026-07-10T12:00:00Z", "2026-07-09T12:00:00Z"), 2825);
});

check("money formatting and statement totals", () => {
  assert.equal(logic.formatMoney(11300), "113.00");
  assert.equal(logic.formatMoney(-2825), "-28.25");
  assert.equal(logic.statementTotalCents([
    { amount_cents: -11300 }, { amount_cents: 11300 }, { amount_cents: -2825 },
  ]), -2825);
});

console.log("UI logic tests passed: " + passed);

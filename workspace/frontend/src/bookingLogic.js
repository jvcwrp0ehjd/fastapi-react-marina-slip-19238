// Pure helpers shared by the React UI and the offline Node UI tests.
// Baseline: only money formatting exists. Seasonal dockage estimation,
// vessel fit checks and late cancel fee math are part of the task.

export function formatMoney(cents) {
  const sign = cents < 0 ? "-" : "";
  const abs = Math.abs(Math.round(cents));
  return sign + Math.floor(abs / 100) + "." + String(abs % 100).padStart(2, "0");
}

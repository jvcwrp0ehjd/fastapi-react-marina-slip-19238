// Pure helpers shared by the React UI and the offline Node UI tests.
// Money formatting is available in the baseline catalog. The booking
// workflow adds its own estimate and fit helpers to this module.

export function formatMoney(cents) {
  const sign = cents < 0 ? "-" : "";
  const abs = Math.abs(Math.round(cents));
  return sign + Math.floor(abs / 100) + "." + String(abs % 100).padStart(2, "0");
}

export function formatSignedMoney(cents) {
  if (cents > 0) {
    return "+" + formatMoney(cents);
  }
  return formatMoney(cents);
}

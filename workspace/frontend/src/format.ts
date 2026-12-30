export function formatMetres(value: number): string {
  return value.toFixed(1).replace(/\.0$/, "") + " m";
}

export function formatDimensions(
  lengthM: number,
  beamM: number,
  draftM: number,
): string {
  return (
    "Up to " +
    formatMetres(lengthM) +
    " long, " +
    formatMetres(beamM) +
    " beam, " +
    formatMetres(draftM) +
    " draft"
  );
}

export function formatPower(powerAmps: number): string {
  if (powerAmps <= 0) {
    return "No shore power";
  }
  return powerAmps + "A shore power";
}

export function formatDateTime(value: string): string {
  const parsed = new Date(value);
  if (Number.isNaN(parsed.getTime())) {
    return value;
  }
  return parsed.toLocaleString(undefined, {
    year: "numeric",
    month: "short",
    day: "numeric",
    hour: "numeric",
    minute: "2-digit",
  });
}

export function toLocalInputValue(date: Date): string {
  const pad = (part: number) => String(part).padStart(2, "0");
  return (
    date.getFullYear() +
    "-" +
    pad(date.getMonth() + 1) +
    "-" +
    pad(date.getDate()) +
    "T" +
    pad(date.getHours()) +
    ":" +
    pad(date.getMinutes())
  );
}

export function currentMonthValue(date: Date): string {
  return date.getFullYear() + "-" + String(date.getMonth() + 1).padStart(2, "0");
}

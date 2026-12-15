// retention.ts: when the service deletes a run (ADR 0039, 0046). A run's id
// is its cloud and a UUID version 7, whose first 48 bits are the time it was
// made in milliseconds (RFC 9562). The service deletes the run that many
// days later, so the app can say the date without asking.

const UUID7 = /^[a-z]+-([0-9a-f]{8})-([0-9a-f]{4})-7[0-9a-f]{3}-[0-9a-f]{4}-[0-9a-f]{12}$/;

export function madeAt(run: string): Date | undefined {
  const match = UUID7.exec(run);
  if (match === null) return undefined;
  return new Date(parseInt(`${match[1]}${match[2]}`, 16));
}

export function deletedAt(run: string, days: number): Date | undefined {
  const made = madeAt(run);
  return made === undefined ? undefined : new Date(made.getTime() + days * 86_400_000);
}

// A day as a person reads it, in the device's time zone.
export function day(date: Date, locale?: string, zone?: string): string {
  return new Intl.DateTimeFormat(locale, { weekday: "long", year: "numeric", month: "long", day: "numeric", timeZone: zone }).format(date);
}

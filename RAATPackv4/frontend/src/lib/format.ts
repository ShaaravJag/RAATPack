/** "23 Dec 2026", in the reader's own time zone. */
export function day(when: string): string {
  return new Date(when).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" });
}

/** "23 Dec 2026, 14:05", in the reader's own time zone. */
export function time(when: string): string {
  return `${day(when)}, ${new Date(when).toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit" })}`;
}

/** A typed number. Blank gives null; anything that is not a number gives undefined. */
export function typedNumber(text: string): number | null | undefined {
  const t = text.trim();
  if (!t) return null;
  return /^[+-]?(\d+\.?\d*|\.\d+)$/.test(t) ? Number(t) : undefined;
}

/** A number with at least this many decimals. Digits beyond that are shown too, never rounded away. */
export function shown(value: number | null | undefined, decimals: number): string {
  if (value === null || value === undefined) return "";
  return value.toFixed(Math.max(decimals, String(value).split(".")[1]?.length ?? 0));
}

/** An average rounded as Excel shows it: half goes away from zero, going by the digits Excel keeps. toFixed alone turns 6.475 into 6.47. */
export function average(value: number, decimals = 2): string {
  const near = Math.round(Number(`${Number(Math.abs(value).toPrecision(15))}e${decimals}`)) / 10 ** decimals;
  return (value < 0 ? -near : near).toFixed(decimals);
}

export const count = (n: number, thing: string) => `${n} ${thing}${n === 1 ? "" : "s"}`;

/** A result rounded for the screen, as version 3 shows it. The saved value keeps every digit. Words, such as "Max rut", stay as they are. */
export function result(value: number | string | null | undefined, field: { decimals: number; scientific: boolean }): string {
  if (value === null || value === undefined) return "–";
  if (typeof value === "string") return value;
  return field.scientific ? value.toExponential(2) : value.toFixed(field.decimals);
}

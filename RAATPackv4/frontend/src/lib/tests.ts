import { average, shown } from "./format";
import type { Chart, Kind, Recorded, Run, Sample, Series, Test, Wheel } from "./types";

export const TABS: Record<string, string> = { "62": "62 mm", "115": "115 mm", "170": "170 mm", beams: "Beams" };

/** The samples to choose from, in groups for each tab. The kind this test usually uses comes first. */
export function sampleGroups(samples: Sample[], usually: Kind): { name: string; samples: Sample[] }[] {
  const kinds: Kind[] = usually === "cut" ? ["cut", "compacted"] : ["compacted", "cut"];
  return kinds.flatMap(kind => Object.entries(TABS).map(([tab, name]) => ({ name: `${name}, ${kind}`, samples: samples.filter(s => s.tab === tab && s.kind === kind) })))
    .filter(g => g.samples.length);
}

/** Files with the same warning, together. Two files can have different ones, and each is shown. */
export function byWarning(files: { name: string; warning?: string }[]): { names: string[]; warning: string }[] {
  const found = new Map<string, string[]>();
  for (const { name, warning } of files) if (warning) found.set(warning, [...found.get(warning) ?? [], name]);
  return [...found].map(([warning, names]) => ({ names, warning }));
}

/** "Displacement (mm)" gives "mm". */
const unit = (label: string) => /\(([^)]+)\)$/.exec(label)?.[1] ?? "";
/** The largest readings, to see at once when the wrong template or unit was used. */
export function largest(test: { x_label: string; y_label: string }, x: number[], y: number[]): string {
  const top = (values: number[]) => Number(values.reduce((a, b) => Math.max(a, b), -Infinity).toPrecision(4)).toLocaleString("en-US");
  return `up to ${top(x)} ${unit(test.x_label)} and ${top(y)} ${unit(test.y_label)}`;
}

/** Air voids and where they came from. The source is always shown beside the number, and an average with every value in it. */
export function airVoids({ samples, air_voids: { pct, from } }: Pick<Run["inputs"], "samples" | "air_voids">): [string, string] {
  if (pct === null) return ["–", from ? `${from}, blank` : "not entered"];
  return samples.length > 1 ? [average(pct), `${from}: ${samples.map(s => shown(s.air_voids_pct, 1) || "blank").join(", ")}`] : [shown(pct, 1), from];
}

/** A condition and its unit: "44 °C". */
export const measure = (value: number, unit: string) => `${value.toLocaleString("en-US", { maximumFractionDigits: 10 })} ${unit}`;

/** What the machine file says about a condition or a size, when that is not what was entered. A wheel test ends a few passes early or late, so passes are compared to the nearest hundred. */
export function fileSays(key: string, entered: number | null | undefined, recorded: Recorded | undefined): number | null {
  const said = recorded?.[key];
  if (said === undefined) return null;
  const near = (v: number) => key === "passes" || key === "cycles" ? Math.round(v / 100) : v;
  return typeof entered === "number" && near(entered) === near(said) ? null : said;
}

/** The conditions of a run in words, each with what its file says when that is something else. */
export function conditionsText(test: Pick<Test, "conditions">, conditions: Run["inputs"]["conditions"], recorded: Recorded | undefined): string {
  const words = test.conditions.flatMap(({ key, unit }) => {
    const entered = conditions[key], said = fileSays(key, entered, recorded), file = said === null ? "" : `the file says ${measure(said, unit)}`;
    return entered === undefined ? file || [] : measure(entered, unit) + (file && ` (${file})`);
  });
  return Object.keys(conditions).length ? words.join(", ") : ["Conditions not entered", ...words].join(", ");
}

/** A place on the curve of a test: a pass of a wheel, or a displacement. */
export const place = (test: Pick<Test, "wheels">, x: number) => test.wheels.length ? `pass ${x.toLocaleString("en-US", { maximumFractionDigits: 10 })}` : `${x.toFixed(3)} mm`;

/** What one wheel gave, or "average" for the two together. */
export const wheel = (values: Run["values"], side: string) => (values[side] ?? {}) as unknown as Partial<Wheel>;
/** Where the rut of a wheel comes from, when it is not from readings up to 20,000 passes. It is always shown beside the number. */
export const rutFrom = (w: Partial<Wheel>) => w.estimated ? "estimated beyond the test" : w.manual ? "deepest measured, slope chosen by hand" : "";

/** What was really measured, to show beside a rut that is an estimate or reads "Max rut" (decisions D-1 and D-2). */
export const measuredRut = (w: Partial<Wheel>) => (w.estimated || typeof w.max_rut_mm === "string") && typeof w.measured_rut_mm === "number"
  ? `${w.measured_rut_mm.toFixed(2)} measured by pass ${(w.last_pass ?? 0).toLocaleString("en-US")}` : "";

/** What was chosen by hand on the curve of a run, in words. */
export function chosenPoints(test: Pick<Test, "picks" | "wheels">, inputs: Pick<Run["inputs"], "picks" | "trim_x">): string[] {
  return [...(inputs.trim_x === null ? [] : [`Start trimmed at ${place(test, inputs.trim_x)}`]),
    ...Object.entries(test.picks).filter(([key]) => key in inputs.picks).map(([key, label]) => `${label} chosen at ${place(test, inputs.picks[key])}`)];
}

/** Whether the fitted tail is in the fracture energy of a run, in words. Empty for tests without one. */
export function tailText(test: Pick<Test, "tail">, run: Pick<Run, "inputs" | "values" | "error">): string {
  if (!test.tail || run.error) return "";
  return !run.values.tail_success ? "No tail could be fitted" : run.inputs.tail ? "Fitted tail counted" : "Fitted tail left out";
}

const upTo = (values: number[]): [number, number] => [0, 1 + values.reduce((a, b) => Math.max(a, b), 0)];
/** The load axis of the SCB tests, from 0 to 1 kN above the highest curve as in version 2, and the rut axis of Hamburg to 1 mm above. The fitted lines run far beyond the curve and would squash it. */
export function loadRange(test: Pick<Test, "picks" | "tail">, curves: Series[]): [number, number] | null {
  return (Object.keys(test.picks).length || test.tail) && curves.length ? upTo(curves.flatMap(c => c.y)) : null;
}
/** A fitted tail can run for 10 mm. As in version 2, the chart stops 1 mm after the longest curve, and a Hamburg chart always shows 20,000 passes. */
export function tailRange(test: Pick<Test, "tail" | "wheels">, curves: Series[]): [number, number] | null {
  if (test.wheels.length && curves.length) return [0, Math.max(20000, upTo(curves.flatMap(c => c.x))[1] - 1)];
  return test.tail && curves.length ? upTo(curves.flatMap(c => c.x)) : null;
}

/** Every curve on the chart of a test, each in its own colour. Hamburg has one for each wheel. An APA file has the average of its wheels, and the wheels too once it is chosen. */
export function curvesOf(test: Test, runs: Run[], drawing: (run: string) => Chart | undefined, chosen: string, color: (i: number) => string): Series[] {
  return runs.flatMap((r, i) => (drawing(r.id)?.series ?? []).flatMap((s, k) => {
    if (test.several && !test.wheels.length && k && chosen !== r.id) return [];
    const at = test.wheels.length ? 2 * i + k : k ? runs.length + k - 1 : i;
    const name = !test.several ? r.label : `${r.label}, ${test.wheels.length || k ? s.name.toLowerCase() : "average"}`;
    return [{ ...s, name, color: chosen && chosen !== r.id ? color(at) + "40" : color(at) }];
  }));
}

/** Where in a list the value closest to `at` is. */
export const nearest = (values: number[], at: number) => values.reduce((best, v, i) => Math.abs(v - at) < Math.abs(values[best] - at) ? i : best, 0);

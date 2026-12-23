import { shown } from "./format";
import type { Kind, Run, Sample, Series, Test } from "./types";

export const TABS: Record<string, string> = { "62": "62 mm", "115": "115 mm", "170": "170 mm", beams: "Beams" };

/** The samples to choose from, in groups for each tab. The kind this test usually uses comes first. */
export function sampleGroups(samples: Sample[], usually: Kind): { name: string; samples: Sample[] }[] {
  const kinds: Kind[] = usually === "cut" ? ["cut", "compacted"] : ["compacted", "cut"];
  return kinds.flatMap(kind => Object.entries(TABS).map(([tab, name]) => ({ name: `${name}, ${kind}`, samples: samples.filter(s => s.tab === tab && s.kind === kind) })))
    .filter(g => g.samples.length);
}

/** "Displacement (mm)" gives "mm". */
const unit = (label: string) => /\(([^)]+)\)$/.exec(label)?.[1] ?? "";
/** The largest readings, to see at once when the wrong template or unit was used. */
export function largest(test: { x_label: string; y_label: string }, x: number[], y: number[]): string {
  const top = (values: number[]) => Number(values.reduce((a, b) => Math.max(a, b), -Infinity).toPrecision(4)).toLocaleString("en-US");
  return `up to ${top(x)} ${unit(test.x_label)} and ${top(y)} ${unit(test.y_label)}`;
}

/** Air voids and where they came from. The source is always shown beside the number. */
export function airVoids(pct: number | null, from: string): [string, string] {
  return pct === null ? ["–", from ? `${from}, blank` : "not entered"] : [shown(pct, 1), from];
}

/** What was chosen by hand on the curve of a run, in words. */
export function chosenPoints(test: Pick<Test, "picks">, inputs: Pick<Run["inputs"], "picks" | "trim_x">): string[] {
  return [...(inputs.trim_x === null ? [] : [`Start trimmed at ${inputs.trim_x.toFixed(3)} mm`]),
    ...Object.entries(test.picks).filter(([key]) => key in inputs.picks).map(([key, label]) => `${label} chosen at ${inputs.picks[key].toFixed(3)} mm`)];
}

/** The load axis of a test with a tangent, from 0 to 1 kN above the highest curve as in version 2. The tangent runs far beyond the curve and would squash it. */
export function loadRange(test: Pick<Test, "picks">, curves: Series[]): [number, number] | null {
  return "inflection" in test.picks && curves.length ? [0, 1 + curves.flatMap(c => c.y).reduce((a, b) => Math.max(a, b), 0)] : null;
}

import { average } from "./format";
import type { Chart, Compared, Group, Run, Series, SideBySide, Test } from "./types";

export const WHEELS: Record<string, string> = { left: "Left", center: "Middle", right: "Right" };

/** Names one result: a file, or one of its wheels. */
export const keyOf = (r: Pick<Compared, "run" | "wheel">) => `${r.run} ${r.wheel}`;
export const nameOf = (r: Pick<Compared, "wheel">, run: Run) => r.wheel ? `${run.label}, ${WHEELS[r.wheel].toLowerCase()} wheel` : run.label;

/** An average or a standard deviation, rounded for the screen as Excel shows it. */
export function averaged(value: number | string | null, field: { decimals: number; scientific: boolean }): string {
  if (value === null || typeof value === "string") return value ?? "–";
  return field.scientific ? value.toExponential(2) : average(value, field.decimals);
}

/** Every result of a test in the order its file was loaded, so each keeps its colour when its group changes. */
export function places(runs: Run[], groups: Group[]): Map<string, number> {
  const rows = groups.flatMap(g => g.rows);
  return new Map(runs.flatMap(r => rows.filter(row => row.run === r.id)).map((row, i) => [keyOf(row), i]));
}

/** The curve of one result. A file with several wheels names each curve after its wheel. */
export const curveOf = (row: Compared, drawing: Chart | undefined): Series | undefined =>
  row.wheel ? drawing?.series.find(s => s.name === `${WHEELS[row.wheel]} wheel`) : drawing?.series[0];

/** Whether the table is narrow enough to have the chart beside it. */
export const fitsBeside = (test: SideBySide["tests"][number]) => test.columns.length <= 5;

/** What an average is over: "3 samples" or "6 wheels". */
export const over = (test: Pick<Test, "several">, n: number) => `${n} ${test.several ? "wheel" : "sample"}${n === 1 ? "" : "s"}`;

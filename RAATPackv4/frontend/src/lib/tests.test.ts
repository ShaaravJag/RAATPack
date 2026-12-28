import { expect, test } from "vitest";
import { airVoids, byWarning, conditionsText, curvesOf, fileSays, place, tailRange } from "./tests";
import type { Chart, Run, Test } from "./types";

const hamburg = { wheels: ["left", "right"], several: true, picks: {}, tail: false } as unknown as Test, apa = { ...hamburg, wheels: [] } as Test, scb = { ...apa, several: false } as Test;
const runs = [{ id: "a", label: "A" }, { id: "b", label: "B" }] as Run[];
const drawing = (...names: string[]) => () => ({ series: names.map(name => ({ name, x: [1], y: [1], style: "line" })) }) as unknown as Chart;
const drawn = (t: Test, chosen: string, ...names: string[]) => curvesOf(t, runs, drawing(...names), chosen, i => `c${i}`).map(c => [c.name, c.color]);

test("every curve has its own colour, and the ones that were not chosen are faded", () => {
  expect(drawn(scb, "", "x")).toEqual([["A", "c0"], ["B", "c1"]]);
  expect(drawn(scb, "b", "x")).toEqual([["A", "c040"], ["B", "c1"]]);
  expect(drawn(hamburg, "", "Left wheel", "Right wheel")).toEqual([["A, left wheel", "c0"], ["A, right wheel", "c1"], ["B, left wheel", "c2"], ["B, right wheel", "c3"]]);
  expect(drawn(apa, "", "A", "Left wheel", "Middle wheel")).toEqual([["A, average", "c0"], ["B, average", "c1"]]);
  expect(drawn(apa, "a", "A", "Left wheel", "Middle wheel")).toEqual([["A, average", "c0"], ["A, left wheel", "c2"], ["A, middle wheel", "c3"], ["B, average", "c140"]]);
});

test("files with the same warning are named together, and every different warning is shown", () => {
  expect(byWarning([{ name: "a", warning: "Units." }, { name: "b", warning: "" }, { name: "c", warning: "Columns." }, { name: "d", warning: "Units." }, { name: "e" }]))
    .toEqual([{ names: ["a", "d"], warning: "Units." }, { names: ["c"], warning: "Columns." }]);
  expect(byWarning([{ name: "a", warning: "" }])).toEqual([]);
});

test("a place on a curve is a pass or a displacement", () => {
  expect([place(hamburg, 16000), place(hamburg, 12000.5), place(scb, 2.27)]).toEqual(["pass 16,000", "pass 12,000.5", "2.270 mm"]);
});

test("a Hamburg chart shows 20,000 passes, or more when the test was longer", () => {
  const curve = (last: number) => [{ name: "", style: "line", x: [0, last], y: [0, 1] }];
  expect([tailRange(hamburg, curve(14000)), tailRange(hamburg, curve(25000)), tailRange(scb, curve(3))]).toEqual([[0, 20000], [0, 25000], null]);
});

test("the air voids of several samples are an average with every value beside it", () => {
  const of = (each: (number | null)[], pct: number | null, from: string) => airVoids({ samples: each.map(air_voids_pct => ({ id: "", label: "", tab: "62", kind: "cut", air_voids_pct })), air_voids: { pct, from } });
  expect(of([6.8, null, 7.15], 6.975, "average of 2 of 3 cut samples")).toEqual(["6.98", "average of 2 of 3 cut samples: 6.8, blank, 7.15"]);
  expect(of([7], 7, "cut")).toEqual(["7.0", "cut"]);
  expect(of([], null, "")).toEqual(["–", "not entered"]);
});

test("what the file says is shown only when it is something else", () => {
  expect([fileSays("temperature_c", 44, { temperature_c: 25 }), fileSays("temperature_c", 25, { temperature_c: 25 }), fileSays("temperature_c", null, { temperature_c: 25 }), fileSays("temperature_c", 44, {}), fileSays("temperature_c", 44, undefined)])
    .toEqual([25, null, 25, null, null]);
  expect([fileSays("thickness_mm", 62, { thickness_mm: 62.2 }), fileSays("temperature_c", 25, { temperature_c: 0 })]).toEqual([62.2, 0]);
});

test("a wheel test that ends a few passes early or late is not a difference", () => {
  expect([fileSays("passes", 20000, { passes: 19998 }), fileSays("cycles", 8000, { cycles: 8001 }), fileSays("passes", 20000, { passes: 14200 }), fileSays("cycles", 8000, { cycles: 20000 })]).toEqual([null, null, 14200, 20000]);
});

test("the conditions of a run in words", () => {
  const test = { conditions: [{ key: "temperature_c", label: "", unit: "°C" }, { key: "passes", label: "", unit: "passes" }] };
  expect(conditionsText(test, { temperature_c: -12, passes: 20000 }, undefined)).toBe("-12 °C, 20,000 passes");
  expect(conditionsText(test, { temperature_c: 44 }, { temperature_c: 25, passes: 19998 })).toBe("44 °C (the file says 25 °C), the file says 19,998 passes");
  expect(conditionsText(test, {}, { temperature_c: 25 })).toBe("Conditions not entered, the file says 25 °C");
  expect(conditionsText(test, {}, {})).toBe("Conditions not entered");
});

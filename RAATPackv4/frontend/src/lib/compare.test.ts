import { describe, expect, it } from "vitest";
import { averaged, curveOf, keepPlaces, keyOf, nameOf, over, places, pointsOf } from "./compare";
import type { Chart, Compared, Group, Run } from "./types";

const row = (run: string, wheel = ""): Compared => ({ run, wheel, values: {}, air_voids: null, left_out: null, failed: false, estimated: false, needs_pick: false, air_voids_apart: null });
const run = (id: string, label: string) => ({ id, label }) as Run;
const group = (...rows: Compared[]) => ({ rows }) as Group;

describe("side by side", () => {
  it("rounds an average as Excel shows it, and keeps words", () => {
    expect(averaged(6.475, { decimals: 2, scientific: false })).toBe("6.48");        // toFixed gives 6.47
    expect(averaged(0.0000738, { decimals: 6, scientific: true })).toBe("7.38e-5");
    expect(averaged("Max rut", { decimals: 2, scientific: false })).toBe("Max rut");
    expect(averaged(null, { decimals: 2, scientific: false })).toBe("–");
    expect(averaged(0, { decimals: 1, scientific: false })).toBe("0.0");
  });
  it("names a wheel by its file and side", () => {
    expect(nameOf(row("a", "center"), run("a", "APA · 1, 2"))).toBe("APA · 1, 2, middle wheel");
    expect(nameOf(row("a"), run("a", "SCB · 1"))).toBe("SCB · 1");
  });
  it("gives each result a place that its group does not change", () => {
    const runs = [run("a", "1"), run("b", "2"), run("c", "3")];
    const before = places(runs, [group(row("a"), row("b"), row("c"))]);
    const after = places(runs, [group(row("c")), group(row("a"), row("b"))]);
    expect([...before]).toEqual([...after]);
    expect(before.get(keyOf(row("c")))).toBe(2);
  });
  it("finds the curve of a wheel by its name, whatever comes before it", () => {
    const drawing = { series: ["APA.xlsx", "Left wheel", "Middle wheel"].map(name => ({ name })) } as Chart;
    expect(curveOf(row("a", "center"), drawing)?.name).toBe("Middle wheel");
    expect(curveOf(row("a", "right"), drawing)).toBeUndefined();
    expect(curveOf(row("a"), drawing)?.name).toBe("APA.xlsx");
    expect(curveOf(row("a"), undefined)).toBeUndefined();
  });
  it("counts samples and wheels", () => {
    expect([over({ several: false }, 1), over({ several: false }, 3), over({ several: true }, 6)]).toEqual(["1 sample", "3 samples", "6 wheels"]);
  });
});

describe("comparing mixes", () => {
  it("keeps the colour of a mix when another one is taken away or added", () => {
    const three = keepPlaces(new Map(), ["a", "b", "c"]);
    expect([...three]).toEqual([["a", 0], ["b", 1], ["c", 2]]);
    const two = keepPlaces(three, ["b", "c"]);
    expect([...two]).toEqual([["b", 1], ["c", 2]]);
    expect([...keepPlaces(two, ["b", "c", "d", "e"])]).toEqual([["b", 1], ["c", 2], ["d", 0], ["e", 3]]);
    expect(keepPlaces(two, []).size).toBe(0);
  });
  it("puts only counted numbers with air voids on the chart, and counts the others", () => {
    const at = (values: Compared["values"], more: Partial<Compared> = {}) => ({ ...row("r"), values, air_voids: 7, name: "SCB · 1", ...more });
    const rows = [at({ fi: 5 }), at({ fi: 0 }, { air_voids: 0 }), at({ fi: 6 }, { air_voids: null }), at({ fi: "Max rut" }), at({ fi: "Max rut" }, { air_voids: null }), at({ fi: null }), at({}),
      at({ fi: 7 }, { left_out: { reason: "Cracked", person: "A", at: "" } }), at({ fi: 8 }, { failed: true })];
    const found = pointsOf({ rows }, "fi");
    expect(found.points.map(p => [p.air_voids, p.value])).toEqual([[7, 5], [0, 0]]);
    expect([found.without, found.words]).toEqual([1, 2]);
  });
});

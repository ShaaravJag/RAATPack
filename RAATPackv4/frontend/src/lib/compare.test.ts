import { describe, expect, it } from "vitest";
import { averaged, curveOf, keyOf, nameOf, over, places } from "./compare";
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

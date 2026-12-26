import { expect, test } from "vitest";
import { family, testedWith, usesDm, usesRun } from "./samples";
import type { Sample } from "./types";

const s = (id: string, kind: "compacted" | "cut", cut_from: string | null = null) => ({ id, kind, cut_from }) as Sample;
const all = [s("a", "compacted"), s("b", "compacted"), s("a1", "cut", "a"), s("a2", "cut", "a"), s("b1", "cut", "b"), s("loose", "cut")];
const of = (id: string) => { const f = family(all, all.find(x => x.id === id)!); return [f.compacted?.id, f.cut.map(x => x.id), f.related.map(x => x.id)]; };

test("a sample comes with the one it was cut from, and with everything cut from it", () => {
  expect(of("a")).toEqual(["a", ["a1", "a2"], ["a", "a1", "a2"]]);
  expect(of("a2")).toEqual(["a", ["a1", "a2"], ["a", "a1", "a2"]]);
  expect(of("loose")).toEqual([undefined, ["loose"], ["loose"]]);
  expect(family([all[1]], all[1]).cut).toEqual([]);
});

test("a compacted sample shows the tests on what was cut from it, and a cut one only its own", () => {
  expect([...testedWith(all, all[0])]).toEqual(["a", "a1", "a2"]);
  expect([...testedWith(all, all[2])]).toEqual(["a1"]);
  const run = (...ids: string[]) => ({ inputs: { samples: ids.map(id => ({ id })) } }) as any;
  expect([run("b1", "a1"), run("b1"), run()].map(r => usesRun(r, new Set(["a1"])))).toEqual([true, false, false]);
  expect([[null, { id: "a1" }], [null, null]].map(specimens => usesDm({ inputs: { specimens } } as any, new Set(["a1"])))).toEqual([true, false]);
});

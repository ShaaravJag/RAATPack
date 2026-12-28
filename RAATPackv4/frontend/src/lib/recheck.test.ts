import { expect, test } from "vitest";
import { answer, size, why } from "./recheck";
import type { Recheck, Rechecked } from "./types";

const result = (more: Partial<Rechecked>) => ({ state: "same", largest: null, same_calculations: true, same_computer: true, calculations: "F-1 0a", made_with: "Windows AMD64", ...more }) as Rechecked;
const recheck = (...results: Partial<Rechecked>[]): Recheck => {
  const all = results.map(result), states = { same: 0, close: 0, different: 0, not_run: 0 };
  all.forEach(r => states[r.state]++);
  return { results: all.length, states, tests: [{ id: "a", test: "SCB", label: "1", removed: false, results: all }], calculations: "F-4 1b" } as unknown as Recheck;
};
const said = (...results: Partial<Rechecked>[]) => { const a = answer(recheck(...results)); return `${a.kind}: ${a.text}`; };

test("a difference is a percentage, however small it is", () => {
  expect([0, 1, 0.005, 1e-5, 1.1e-6, 9e-7, 4e-9, 3e-12, 2e-16].map(size)).toEqual(["0%", "100%", "0.5%", "0.001%", "0.00011%", "9 × 10⁻⁵ %", "4 × 10⁻⁷ %", "3 × 10⁻¹⁰ %", "2 × 10⁻¹⁴ %"]);
});

test("the answer is one sentence", () => {
  const close = { state: "close", largest: 4e-9, same_computer: false } as const, different = { state: "different", largest: 0.1 } as const, not_run = { state: "not_run" } as const;
  expect(said()).toBe("info: This mix has no test results to check yet.");
  expect(said({})).toBe("ok: The saved result is the same, to the last digit.");
  expect(said({}, {})).toBe("ok: All 2 saved results are the same, to the last digit.");
  expect(said({}, { ...close, largest: 1e-12 }, close)).toBe("ok: Of 3 saved results, 1 is the same to the last digit. The other 2 differ only in the last digits, by at most 4 × 10⁻⁷ %.");
  expect(said({}, {}, close)).toBe("ok: Of 3 saved results, 2 are the same to the last digit. The other one differs only in the last digits, by at most 4 × 10⁻⁷ %.");
  expect(said(close)).toBe("ok: The saved result matches. It differs only in the last digits, by at most 4 × 10⁻⁷ %.");
  expect(said(close, close)).toBe("ok: All 2 saved results match. They differ only in the last digits, by at most 4 × 10⁻⁷ %.");
  expect(said({}, close, { ...close, same_computer: true })).toMatch(/^warn: Of 3 saved results, 1 is the same to the last digit\./);
  expect(said({}, different)).toBe("err: Of 2 saved results, 1 no longer gives the saved numbers.");
  expect(said({}, close, different, different, not_run)).toBe("err: Of 5 saved results, 2 no longer give the saved numbers and 1 could not be checked.");
});

test("what could explain a difference", () => {
  const found = recheck({});
  const about = (more: Partial<Rechecked>) => why(result(more), found);
  expect(about({ state: "different", same_calculations: false })).toBe("It was saved with other calculation files (F-1 0a). This program has F-4 1b.");
  expect(about({ state: "different" })).toMatch(/^It was saved with the same calculation files, on the same kind of computer\. A saved number.*was probably changed outside RAAT-Pack\.$/);
  expect(about({ state: "different", same_computer: false })).toMatch(/another kind of computer \(Windows AMD64\), but that only explains differences in the last digits\. A saved number/);
  expect(about({ state: "close", same_computer: false })).toMatch(/where the last digits can differ\.$/);
  expect(about({ state: "close" })).toMatch(/Another processor can explain it\.$/);
});

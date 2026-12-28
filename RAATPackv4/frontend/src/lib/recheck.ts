import { count } from "./format";
import type { Recheck, Rechecked } from "./types";

/** The size of a difference, as a percentage of the number: "0.5%", "0.00012%" or "3 × 10⁻¹⁰ %". */
export function size(part: number): string {
  const pct = part * 100;
  if (pct >= 0.0001 || pct === 0) return `${Number(pct.toPrecision(2))}%`;
  const [digits, power] = pct.toExponential(0).split("e");
  return `${digits} × 10${[...power].map(c => "⁻⁰¹²³⁴⁵⁶⁷⁸⁹"["-0123456789".indexOf(c)]).join("")} %`;
}

export const every = (found: Recheck): Rechecked[] => found.tests.flatMap(t => t.results);

/** The answer in one sentence, and how serious it is. A difference in the last digits is normal between kinds of computers, and a warning on the same kind. */
export function answer(found: Recheck): { kind: "ok" | "warn" | "err" | "info"; text: string } {
  const { same, close, different, not_run } = found.states, all = count(found.results, "saved result");
  if (!found.results) return { kind: "info", text: "This mix has no test results to check yet." };
  const wrong = [different && `${different} no longer ${different === 1 ? "gives" : "give"} the saved numbers`, not_run && `${not_run} could not be checked`].filter(Boolean);
  if (wrong.length) return { kind: "err", text: `Of ${all}, ${wrong.join(" and ")}.` };
  if (close) return { kind: every(found).some(r => r.state === "close" && r.same_computer) ? "warn" : "ok", text: `${same ? `Of ${all}, ${same} ${same === 1 ? "is" : "are"} the same to the last digit. The other ${close === 1 ? "one differs" : `${close} differ`}` : `${found.results === 1 ? "The saved result matches. It differs" : `All ${all} match. They differ`}`} only in the last digits, by at most ${size(largest(found))}.` };
  return { kind: "ok", text: found.results === 1 ? "The saved result is the same, to the last digit." : `All ${all} are the same, to the last digit.` };
}

/** The largest of the small differences. */
export const largest = (found: Recheck) => Math.max(0, ...every(found).filter(r => r.state === "close").map(r => r.largest ?? 0));

/** What could explain a difference, as far as the record says. */
export function why(r: Rechecked, found: Recheck): string {
  if (!r.same_calculations) return `It was saved with other calculation files (${r.calculations}). This program has ${found.calculations}.`;
  if (r.state === "different") return `${r.same_computer ? "It was saved with the same calculation files, on the same kind of computer. A" : `It was saved on another kind of computer (${r.made_with}), but that only explains differences in the last digits. A`} saved number, or something it was calculated from, was probably changed outside RAAT-Pack.`;
  return r.same_computer ? "It was saved on the same kind of computer, where even the last digits are normally the same. Another processor can explain it." : `It was saved on another kind of computer (${r.made_with}), where the last digits can differ.`;
}

import { Fragment } from "react";
import { result } from "../lib/format";
import { rutFrom, wheel } from "../lib/tests";
import type { Run, Wheel } from "../lib/types";
import Notes from "./Notes";
import { RunCells, type Table } from "./Results";

const NAMES: Record<string, string> = { left: "Left", right: "Right" };
const cycles = (n: number | null | undefined) => n === null || n === undefined ? "–" : n.toLocaleString("en-US");

/** Hamburg: a row for each wheel, then their average, as in version 3. What was measured is always beside the rut, because that one can be an estimate. */
export default function WheelResults(table: Table) {
  const { test, runs, picked } = table;
  const width = 7 + test.results.length;
  const rut = (w: Partial<Wheel>, note: string) => <>{result(w.max_rut_mm, test.results[0])}{note && <span className={"from" + (w.estimated ? " needs" : "")}>{note}</span>}</>;
  const others = (w: Partial<Wheel>) => test.results.slice(1).map(f => <td key={f.key} className="n">{result(w[f.key as keyof Wheel] as number | null, f)}
    {f.key === "sip_cycles" && w.sip_cycles === null && typeof w.sip_ratio === "number" && w.sip_ratio < 2 && <span className="from">ratio below 2</span>}</td>);
  return (
    <div className="tw"><table className="t samples wheels" aria-label={`${test.name} results`}>
      <thead><tr><th>Samples</th><th><span className="sronly">Edit and data</span></th><th className="n">Air voids (%)</th><th>Wheel</th>{test.results.map(f => <th key={f.key} className="n">{f.label}</th>)}
        <th className="n">Stripping slope ÷ creep slope</th><th className="n">Deepest measured rut (mm)</th><th className="n">Last pass used</th></tr></thead>
      <tbody>{runs.map((r: Run) => {
        const sel = picked === r.id ? "sel" : "", all = test.wheels.map(side => [side, wheel(r.values, side)] as const);
        const notes = [...r.notes, ...all.flatMap(([side, w]) => (w.notes ?? []).map(n => `${NAMES[side]} wheel: ${n}`))];
        const estimated = all.some(([, w]) => w.estimated), average = { ...wheel(r.values, "average"), estimated };
        return (
          <Fragment key={r.id}>
            {r.error ? <tr className={sel}><RunCells {...table} run={r} /><td colSpan={width - 3}>–</td></tr> : <>
              {all.map(([side, w], i) => (
                <tr key={side} className={sel}>{!i && <RunCells {...table} run={r} rows={all.length + 1} />}
                  <th scope="row">{NAMES[side]}</th><td className="n">{rut(w, rutFrom(w))}</td>{others(w)}
                  <td className="n">{result(w.sip_ratio, { decimals: 2, scientific: false })}</td><td className="n">{result(w.measured_rut_mm, { decimals: 2, scientific: false })}</td><td className="n">{cycles(w.last_pass)}</td></tr>))}
              <tr className={"stat " + sel}><th scope="row">Average</th><td className="n main">{rut(average, rutFrom(average))}</td>{others(average)}<td colSpan={3} /></tr></>}
            {!!(r.error || notes.length) && <tr className={(r.error ? "bad" : "note") + " why"}><td colSpan={width}>
              {r.error && <div><b>Not calculated: </b>{r.error}</div>}<Notes notes={notes} /></td></tr>}
          </Fragment>);
      })}</tbody>
    </table></div>
  );
}

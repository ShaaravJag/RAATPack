import { Fragment } from "react";
import { result, shown } from "../lib/format";
import { airVoids, chosenPoints, conditionsText, fileSays, tailText } from "../lib/tests";
import type { Recorded, Run, Test } from "../lib/types";
import Notes from "./Notes";
import OpenSamples from "./OpenSamples";

/** `recorded`: what the machine file of a run says about its conditions and size, once it has been read. */
export interface Table { mixId: string; test: Test; runs: Run[]; recorded: (id: string) => Recorded | undefined; picked: string; pick: (id: string) => void; edit: (r: Run) => void; look: (r: Run) => void }

/** The first cells of a machine file: its samples, its conditions, what was chosen on its curve, and its air voids. */
export function RunCells({ mixId, test, runs, recorded, run: r, picked, pick, edit, look, rows }: Table & { run: Run; rows?: number }) {
  const [voids, from] = airVoids(r.inputs);
  const needed = test.wheels.length ? "Slopes" : Object.values(test.picks).join(", ");
  return <>
    <th scope="row" rowSpan={rows}>{runs.length > 1 ? <button className="link" aria-pressed={picked === r.id} onClick={() => pick(r.id)}>{r.label}</button> : r.label}
      {!r.label.includes(r.file_name) && <span className="from">{r.file_name}</span>}
      <span className="from under">{conditionsText(test, r.inputs.conditions, recorded(r.id))}</span>
      {r.needs_pick && <span className="from needs">{needed} needed</span>}{[...chosenPoints(test, r.inputs), tailText(test, r)].filter(Boolean).map(p => <span key={p} className="from">{p}</span>)}{(runs.length === 1 || picked === r.id) && <OpenSamples mixId={mixId} samples={r.inputs.samples} />}</th>
    <td className="act" rowSpan={rows}><button className="btn sm" onClick={() => edit(r)} aria-label={`Edit ${r.label}`}>Edit</button> <button className="btn sm" onClick={() => look(r)} aria-label={`Data of ${r.label}`}>Data</button>
      {r.results.length > 1 && <span className="tag">Edited</span>}</td>
    <td className="n" rowSpan={rows}>{voids}<span className="from">{from}</span></td></>;
}

/** One row for each machine file, with the main result first. */
export default function Results(table: Table) {
  const { test, runs, recorded, picked } = table;
  return (
    <div className="tw"><table className={"t samples" + (test.several ? " wheels" : "")} aria-label={`${test.name} results`}>
      <thead><tr><th>{test.several ? "Samples" : "Sample"}</th><th><span className="sronly">Edit and data</span></th><th className="n">Air voids (%)</th>
        {test.results.map(f => <th key={f.key} className="n">{f.label}</th>)}{test.dimensions.map(d => <th key={d.key} className="n">{d.label}</th>)}</tr></thead>
      <tbody>{runs.map(r => (
          <Fragment key={r.id}>
            <tr className={picked === r.id ? "sel" : ""}>
              <RunCells {...table} run={r} />
              {test.results.map((f, i) => <td key={f.key} className={i ? "n" : "n main"}>{result(r.values[f.key], f)}</td>)}
              {test.dimensions.map(d => { const said = fileSays(d.key, r.inputs.dimensions[d.key], recorded(r.id)); return <td key={d.key} className="n">{shown(r.inputs.dimensions[d.key], 1) || "–"}{said !== null && <span className="from needs">file says {said}</span>}</td>; })}
            </tr>
            {!!(r.error || r.notes.length) && <tr className={(r.error ? "bad" : "note") + " why"}><td colSpan={3 + test.results.length + test.dimensions.length}>
              {r.error && <div><b>Not calculated: </b>{r.error}</div>}<Notes notes={r.notes} /></td></tr>}
          </Fragment>))}</tbody>
    </table></div>
  );
}

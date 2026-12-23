import { Fragment } from "react";
import { result, shown } from "../lib/format";
import { airVoids, chosenPoints } from "../lib/tests";
import type { Run, Test } from "../lib/types";

/** One row for each machine file, with the main result first. */
export default function Results({ test, runs, picked, pick, edit, look }: {
  test: Test; runs: Run[]; picked: string; pick: (id: string) => void; edit: (r: Run) => void; look: (r: Run) => void;
}) {
  return (
    <div className="tw"><table className="t samples" aria-label={`${test.name} results`}>
      <thead><tr><th>Sample</th><th><span className="sronly">Edit and data</span></th><th className="n">Air voids (%)</th>
        {test.results.map(f => <th key={f.key} className="n">{f.label}</th>)}{test.dimensions.map(d => <th key={d.key} className="n">{d.label}</th>)}</tr></thead>
      <tbody>{runs.map(r => {
        const [voids, from] = airVoids(r.inputs.air_voids.pct, r.inputs.air_voids.from);
        return (
          <Fragment key={r.id}>
            <tr className={picked === r.id ? "sel" : ""}>
              <th scope="row">{runs.length > 1 ? <button className="link" aria-pressed={picked === r.id} onClick={() => pick(r.id)}>{r.label}</button> : r.label}
                {!r.label.includes(r.file_name) && <span className="from">{r.file_name}</span>}
                {r.needs_pick && <span className="from needs">{Object.values(test.picks).join(", ")} needed</span>}{chosenPoints(test, r.inputs).map(p => <span key={p} className="from">{p}</span>)}</th>
              <td className="act"><button className="btn sm" onClick={() => edit(r)} aria-label={`Edit ${r.label}`}>Edit</button> <button className="btn sm" onClick={() => look(r)} aria-label={`Data of ${r.label}`}>Data</button>
                {r.results.length > 1 && <span className="tag">Edited</span>}</td>
              <td className="n">{voids}<span className="from">{from}</span></td>
              {test.results.map((f, i) => <td key={f.key} className={i ? "n" : "n main"}>{result(r.values[f.key], f)}</td>)}
              {test.dimensions.map(d => <td key={d.key} className="n">{shown(r.inputs.dimensions[d.key], 1) || "–"}</td>)}
            </tr>
            {!!(r.error || r.notes.length) && <tr className={(r.error ? "bad" : "note") + " why"}><td colSpan={3 + test.results.length + test.dimensions.length}>
              {r.error && <div><b>Not calculated: </b>{r.error}</div>}{r.notes.map(n => <div key={n}><b>Note: </b>{n}</div>)}</td></tr>}
          </Fragment>);
      })}</tbody>
    </table></div>
  );
}

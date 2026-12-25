import { count, shown, typedNumber } from "../lib/format";
import type { FilePreview, Sample, Test } from "../lib/types";
import { fileSays, largest } from "../lib/tests";
import Notes from "./Notes";
import SampleChoice from "./SampleChoice";
import SampleList from "./SampleList";

/** A file waiting to be saved. Numbers are kept as they were typed until then. A sample is suggested once, and never over an answer. */
export interface Waiting { file: File; read: FilePreview | null; answered: boolean; samples: string[]; airVoids: string; dimensions: Record<string, string> }

/** The largest readings of a file. A wheel test has them for each wheel. */
const reach = (test: Test, read: FilePreview) => read.wheels.length
  ? read.wheels.map(w => `${w.name.toLowerCase()} up to ${w.y.reduce((a, b) => Math.max(a, b), 0).toFixed(2)} mm in ${w.x[w.x.length - 1].toLocaleString("en-US")} cycles`).join(", ")
  : `${count(read.points, "reading")}, ${largest(test, read.x, read.y)}`;

/** One row for each file: how it was read, the sample it tested, and that sample's dimensions. */
export default function MatchFiles({ test, rows, samples, change, remove }: {
  test: Test; rows: Waiting[]; samples: Sample[]; change: (at: number, to: Partial<Waiting>) => void; remove: (at: number) => void;
}) {
  const first = rows[0]?.dimensions ?? {};
  const width = 4 + test.dimensions.length;
  return (
    <div className="tw"><table className="t" aria-label="Files to load">
      <thead><tr><th>File</th><th>{test.several ? "Samples tested" : "Sample tested"}</th><th className="n">Air voids (%)</th>
        {test.dimensions.map(d => <th key={d.key} className="n">{d.label}{!d.required && <span className="unit"> optional</span>}</th>)}<th /></tr></thead>
      <tbody>{rows.map((r, at) => {
        const chosen = samples.find(s => s.id === r.samples[0]), name = r.file.name;
        return [
          <tr key={at} className={r.read?.problem ? "bad" : ""}>
            <th scope="row">{name}<span className="from">{!r.read ? "Reading…" : r.read.problem ? "Not read" : reach(test, r.read)}</span></th>
            <td>{test.several ? <SampleList label={`Samples for ${name}`} samples={samples} usually={test.usually} value={r.samples} choose={ids => change(at, { samples: ids })} />
              : <SampleChoice label={`Sample for ${name}`} samples={samples} usually={test.usually} value={r.samples[0] ?? ""} choose={id => change(at, { samples: id ? [id] : [], answered: true })} />}
              {!!r.samples.length && r.samples[0] === r.read?.sample && <span className="from">Suggested from the file name</span>}</td>
            <td className="n">{r.samples.length > 1 ? <span className="from">their average, once saved</span> : chosen
              ? <>{shown(chosen.air_voids_pct, 1) || "blank"}<span className="from">{chosen.kind}</span></>
              : <input className="i num short" inputMode="decimal" aria-label={`Air voids for ${name}`} value={r.airVoids} onChange={e => change(at, { airVoids: e.target.value })} />}</td>
            {test.dimensions.map(d => { const entered = typedNumber(r.dimensions[d.key] ?? ""), said = fileSays(d.key, entered, r.read?.recorded); return <td key={d.key} className="n"><input className="i num short" inputMode="decimal" aria-label={`${d.label} for ${name}`}
              value={r.dimensions[d.key] ?? ""} onChange={e => change(at, { dimensions: { ...r.dimensions, [d.key]: e.target.value } })} />{said !== null && <span className={"from" + (entered === null ? "" : " needs")}>file says {said}</span>}</td>; })}
            <td><button className="btn sm" onClick={() => remove(at)} aria-label={`Take ${name} out of the list`}>Take out</button></td>
          </tr>,
          !!(r.read?.problem || r.read?.notes.length) && <tr key={at + "why"} className={(r.read.problem ? "bad" : "note") + " why"}><td colSpan={width}>
            {r.read.problem && <div><b>Problem: </b>{r.read.problem}</div>}<Notes notes={r.read.notes} /></td></tr>,
        ];
      })}
      {rows.length > 1 && !!test.dimensions.length && <tr className="stat"><td colSpan={3}>Same size for every file?</td><td colSpan={width - 3}>
        <button className="btn sm" disabled={!Object.values(first).some(Boolean)} onClick={() => rows.forEach((_, at) => at && change(at, { dimensions: { ...first } }))}>Copy the first row's dimensions to all</button></td></tr>}
      </tbody>
    </table></div>
  );
}

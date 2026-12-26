import { Fragment } from "react";
import { Link } from "react-router-dom";
import { COLUMNS, extraNames } from "../lib/columns";
import { average, count, shown, time } from "../lib/format";
import type { Kind, Sample, SampleType } from "../lib/types";
import Notes from "./Notes";

const TITLES: Record<Kind, string> = { compacted: "Compacted samples", cut: "Cut samples" };

/** For a value that is no longer the pasted one: what it was, who changed it and when. */
function changed(s: Sample, field: string): string {
  const edits = s.edits.filter(e => e.field === field);
  if (!edits.length || (edits[0].old ?? "") === (edits[edits.length - 1].new ?? "")) return "";
  const last = edits[edits.length - 1];
  return `Was ${edits[0].old || "blank"}. Changed by ${last.person}, ${time(last.at)}`;
}

/** Saved samples, compacted and cut apart, with the air voids of each type averaged on their own. Each name opens the page of its sample, except `here`, whose page this is. */
export default function SampleTable({ mixId, data, here, edit }: { mixId: string; data: { samples: Sample[]; types: SampleType[] }; here?: string; edit: (s: Sample) => void }) {
  const byId = new Map(data.samples.map(s => [s.id, s]));
  return <>{data.samples.some(s => s.notes.length) && <WeightCheck />}{(["compacted", "cut"] as Kind[]).map(kind => {
    const types = data.types.filter(t => t.kind === kind);
    if (!types.length) return null;
    const extras = extraNames(data.samples.filter(s => s.kind === kind));
    return (
      <div key={kind} className="col">
        <h3 id={kind} tabIndex={-1}>{TITLES[kind]}</h3>
        <div className="tw"><table className="t samples" aria-labelledby={kind}>
          <thead><tr><th>Sample</th><th><span className="sronly">Edit</span></th>
            {COLUMNS.map(c => <th className="n" key={c.field}>{c.name}{c.unit && <span className="unit"> ({c.unit})</span>}</th>)}
            {extras.map(x => <th className="n" key={x}>{x}</th>)}</tr></thead>
          <tbody>{types.map(t => (
            <Fragment key={t.type}>
              {t.samples.map(id => byId.get(id)!).map(s => (
                <Fragment key={s.id}><tr className={s.notes.length ? "note" : ""}><th scope="row">{s.id === here ? s.label : <Link to={`/mix/${mixId}/sample/${s.id}`}>{s.label}</Link>}{s.cut_from && <span className="from"> from {byId.get(s.cut_from)?.label}</span>}</th>
                  <td className="act"><button className="btn sm" onClick={() => edit(s)} aria-label={`Edit ${s.label}`}>Edit</button>
                    {!!s.edits.length && <span className="tag">Edited</span>}</td>
                  {COLUMNS.map(c => {
                    const was = changed(s, c.field);
                    return <td className={"n" + (c.field === "air_voids_pct" ? " main" : "")} key={c.field}>
                      {was ? <span className="was" title={was}>{shown(s[c.field], c.decimals) || "blank"}</span> : shown(s[c.field], c.decimals)}</td>;
                  })}
                  {extras.map(x => <td className="n" key={x}>{s.extra[x]}</td>)}</tr>
                  {!!s.notes.length && <tr className="note why"><td colSpan={2 + COLUMNS.length + extras.length}>
                    <Notes notes={s.notes} /></td></tr>}</Fragment>
              ))}
              {t.samples.length > 1 && <tr className="stat"><td colSpan={1 + COLUMNS.length}>{t.type}: average air voids of {count(t.with_air_voids, "sample")}
                  {t.with_air_voids < t.samples.length && ` (${t.samples.length - t.with_air_voids} blank)`}
                  {t.sd !== null && <>, standard deviation {average(t.sd)}</>}</td>
                <td className="n main">{t.average === null ? "" : average(t.average)}</td>
                {extras.map(x => <td key={x} />)}</tr>}
            </Fragment>
          ))}</tbody>
        </table></div>
      </div>
    );
  })}</>;
}

/** Says where the "weights give" numbers come from. Version 2 did not calculate them (SPEC C-7). */
export function WeightCheck() {
  return <p className="small muted lead">Notes compare each row with its own weights: Gmb = k × dry ÷ (SSD − in water), and air voids = 100 × (1 − Gmb ÷ Gmm).
    This check is new in version 4 and never changes a value.</p>;
}

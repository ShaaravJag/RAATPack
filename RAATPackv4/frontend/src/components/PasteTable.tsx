import { ClipboardEvent, Fragment, useRef, useState } from "react";
import { api } from "../lib/api";
import { COLUMNS, extraNames } from "../lib/columns";
import { count, shown } from "../lib/format";
import type { Kind, PastedRow, Preview, Sample, Tab } from "../lib/types";
import { WeightCheck } from "./SampleTable";

const name = (r: PastedRow) => `Row ${r.line}${r.type && r.number ? ` (${r.type} · ${r.number})` : ""}`;

/** Paste one sheet's table into the open tab, see how every row was read, then save. Nothing is saved before that. */
export default function PasteTable({ mixId, tab, saved, cancel }: { mixId: string; tab: Tab; saved: (added: Sample[]) => Promise<void>; cancel: () => void }) {
  const [text, setText] = useState("");
  const [preview, setPreview] = useState<Preview | null>(null);
  const [leaveOut, setLeaveOut] = useState<number[]>([]);
  const [chosen, setChosen] = useState<Record<string, Kind>>({});
  const [problem, setProblem] = useState("");
  const [busy, setBusy] = useState(false);
  const latest = useRef(0);

  async function read(pasted: string, without: number[]) {
    const request = ++latest.current;
    setText(pasted); setLeaveOut(without); setProblem("");
    try {
      const found = await api.previewPaste(mixId, pasted, without, tab.tab);
      if (request === latest.current) setPreview(found);       // an older answer never replaces a newer one
    } catch (err) { if (request === latest.current) setProblem((err as Error).message); }
  }
  function onPaste(e: ClipboardEvent) {
    e.preventDefault();
    setChosen({});
    read(e.clipboardData.getData("text/plain"), []);
  }
  function startAgain() { latest.current++; setPreview(null); setText(""); setProblem(""); }

  if (!preview || preview.problem) return (
    <div className="col">
      <h3>Paste into {tab.name}</h3>
      <label className="f"><span>Paste the table</span>
        <textarea className="i pastebox" autoFocus value="" onPaste={onPaste} onChange={e => e.target.value && read(e.target.value, [])}
          placeholder={"In Excel, open the " + tab.name + " sheet and copy its table, from Sample Type to Air Voids (%).\nThen click here and press Ctrl+V, or ⌘V on a Mac.\nThe heading rows can be included or left out."} /></label>
      {(problem || preview?.problem) && <div className="alert err" role="alert">{problem || preview?.problem}</div>}
      <div className="row"><button className="btn" onClick={cancel}>Cancel</button></div>
    </div>
  );

  const samples = preview.rows.filter(r => !r.left_out);
  const stuck = samples.filter(r => r.problems.length);
  const noted = samples.filter(r => r.notes.length);
  const extras = extraNames(samples);
  const kindOf = (t: Preview["types"][number]) => chosen[t.type] ?? t.kind;

  async function save() {
    setBusy(true); setProblem("");
    try {
      const after = await api.savePaste(mixId, text, leaveOut, tab.tab, Object.fromEntries(preview!.types.map(t => [t.type, kindOf(t)])));
      await saved(after.samples.slice(-samples.length));          // new samples are always the last ones
    } catch (err) { setProblem((err as Error).message); setBusy(false); }
  }

  return (
    <div className="col">
      <h3>Paste into {tab.name}</h3>
      <p className="lead"><b>{count(samples.length, "sample")} read, {count(preview.rows.length - samples.length, "row")} left out.</b> Compare
        this with your Excel sheet. Nothing is saved yet.</p>

      {!!preview.types.length && <fieldset className="kinds"><legend>Compacted or cut? This is suggested from the sample type. Change any that are wrong.</legend>
        {preview.types.map(t => (
          <div className="kind" key={t.type} role="radiogroup" aria-label={t.type}><b>{t.type}</b><span className="muted small">{count(t.samples, "sample")}</span>
            {(["compacted", "cut"] as Kind[]).map(k => (
              <label key={k}><input type="radio" name={`kind ${t.type}`} checked={kindOf(t) === k} onChange={() => setChosen(c => ({ ...c, [t.type]: k }))} />
                {k === "compacted" ? "Compacted" : "Cut"}</label>))}
          </div>))}
      </fieldset>}

      <div className="tw"><table className="t paste" aria-label="How the table was read">
        <thead><tr><th>Keep</th><th className="n">Row</th><th>Type</th><th>ID</th>
          {COLUMNS.map(c => <th className="n" key={c.field}>{c.name}{c.unit && <span className="unit"> ({c.unit})</span>}</th>)}
          {extras.map(x => <th className="n" key={x}>{x}</th>)}</tr></thead>
        <tbody>{preview.rows.map(r => (
          <RowRead key={r.line} row={r} extras={extras} byChoice={leaveOut.includes(r.line)}
            keep={yes => read(text, yes ? leaveOut.filter(n => n !== r.line) : [...leaveOut, r.line])} />))}</tbody>
      </table></div>
      <p className="small muted lead">Rows are counted from the top of what you pasted.{samples.some(r => r.type_from_above)
        && <> A type in <i>italics</i> was blank in Excel and is taken from the row above.</>}</p>
      {!!noted.length && <WeightCheck />}

      {!!stuck.length && <div className="alert err" role="alert">{stuck.length === 1 ? `${name(stuck[0])} has` : `${stuck.map(name).join(", ")} have`} a
        problem. Correct it in Excel and paste again, or untick Keep to leave it out.</div>}
      {!!noted.length && <div className="alert warn">{noted.length === 1 ? "1 row has a note." : `${noted.length} rows have notes.`} You can still
        save: every value stays exactly as it was in Excel.</div>}
      {problem && <div className="alert err" role="alert">{problem}</div>}
      <div className="row">
        <button className="btn primary" onClick={save} disabled={busy || !!stuck.length || !samples.length}>Save {count(samples.length, "sample")} in {tab.name}</button>
        <button className="btn" onClick={startAgain}>Paste again</button>
        <button className="btn" onClick={cancel}>Cancel</button>
      </div>
    </div>
  );
}

function RowRead({ row, extras, byChoice, keep }: { row: PastedRow; extras: string[]; byChoice: boolean; keep: (yes: boolean) => void }) {
  const width = 2 + COLUMNS.length + extras.length;
  const tick = <input type="checkbox" checked={!byChoice} onChange={e => keep(e.target.checked)} aria-label={`Keep row ${row.line}`} />;
  if (row.left_out) return (
    <tr className="out"><td>{byChoice && tick}</td><td className="n">{row.line}</td>
      <td colSpan={width}><b>{row.left_out}</b>{row.cells.some(Boolean) && <span> {row.cells.filter(Boolean).join(" · ")}</span>}</td></tr>
  );
  const messages = [...row.problems.map(text => ({ text, bad: true })), ...row.notes.map(text => ({ text, bad: false }))];
  return (
    <Fragment>
      <tr className={row.problems.length ? "bad" : row.notes.length ? "note" : ""}>
        <td>{tick}</td><td className="n">{row.line}</td>
        <td>{row.type_from_above ? <i>{row.type}</i> : row.type}</td><td>{row.number}</td>
        {COLUMNS.map((c, i) => <td className={"n" + (c.field === "air_voids_pct" ? " main" : "")} key={c.field}>
          {row.values[c.field] === null ? <span className="unread">{row.cells[i + 2]}</span> : shown(row.values[c.field], c.decimals)}</td>)}
        {extras.map(x => <td className="n" key={x}>{row.extra[x]}</td>)}
      </tr>
      {!!messages.length && <tr className={row.problems.length ? "bad why" : "note why"}><td /><td /><td colSpan={width}>
        {messages.map(m => <div key={m.text}><b>{m.bad ? "Problem: " : "Note: "}</b>{m.text}</div>)}</td></tr>}
    </Fragment>
  );
}

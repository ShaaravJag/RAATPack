import { FormEvent, useEffect, useRef, useState } from "react";
import { api } from "../lib/api";
import { COLUMNS, fieldName } from "../lib/columns";
import { count, shown, time, typedNumber } from "../lib/format";
import type { FromWeights, Kind, NumberField, Sample, Samples, Tab, Values } from "../lib/types";

const WEIGHED: NumberField[] = ["dry_g", "in_water_g", "surface_dry_g", "k", "gmm"];

/** Correct any field of a saved sample, or type a new one into the open tab. The program records each old and new value. */
export default function EditSample({ mixId, sample, samples, tab: opened, tabs, saved, close }: {
  mixId: string; sample: Sample | null; samples: Sample[]; tab: Tab; tabs: Tab[]; saved: (after: Samples, removed?: boolean) => void; close: () => void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [openedBy] = useState(() => document.activeElement as HTMLElement | null);        // the button to go back to
  const [tab, setTab] = useState(opened.tab);
  const [kind, setKind] = useState<Kind>(sample?.kind ?? "compacted");
  // The compacted sample this one was cut from: its id, "none", or "" while a suggested match is still waiting for an answer.
  const wasFrom = sample?.cut_from ?? (sample?.cut_from_suggested ? "" : "none");
  const [from, setFrom] = useState(wasFrom);
  const labelOf = (id: string | null) => samples.find(s => s.id === id)?.label;
  const cutFromThis = samples.filter(s => sample && s.cut_from === sample.id);
  const asksFrom = !!sample && kind === "cut" && tab === sample.tab;
  const loses = !sample || asksFrom || (tab === sample.tab && kind === sample.kind) ? "" : sample.cut_from ? `Its link to ${labelOf(sample.cut_from)} will be removed.` : "";
  const cutLose = cutFromThis.length ? `${count(cutFromThis.length, "cut sample")} will no longer be linked to it: ${cutFromThis.map(s => s.label).join(", ")}.` : "";
  const [names, setNames] = useState({ type: sample?.type ?? "", number: sample?.number ?? "" });
  const [numbers, setNumbers] = useState(() => Object.fromEntries(COLUMNS.map(c => [c.field, shown(sample?.[c.field], c.decimals)])) as Record<NumberField, string>);
  const [extra, setExtra] = useState(sample?.extra ?? {});
  const [weights, setWeights] = useState<FromWeights | null>(null);
  const [problem, setProblem] = useState("");
  const [busy, setBusy] = useState(false);
  const [removing, setRemoving] = useState(false);

  useEffect(() => {
    dialog.current?.showModal();
    return () => openedBy?.focus();
  }, [openedBy]);

  // What the weights now in the boxes give. Shown for comparison; the boxes only change if the engineer says so.
  const typed = WEIGHED.map(f => typedNumber(numbers[f]));
  const ask = typed.includes(undefined) ? "" : JSON.stringify(Object.fromEntries(WEIGHED.map((f, i) => [f, typed[i]])));
  useEffect(() => {
    setWeights(null);
    if (!ask) return;
    let current = true;
    const wait = setTimeout(() => api.fromWeights(JSON.parse(ask)).then(w => { if (current) setWeights(w); }).catch(() => {}), 150);
    return () => { current = false; clearTimeout(wait); };
  }, [ask]);
  const give = weights && ([["gmb", "Gmb", weights.gmb, 3], ["air_voids_pct", "air voids", weights.air_voids_pct, 1]] as const).filter(g => g[2] !== null);
  const differs = !!give && give.some(([field, , value]) => typedNumber(numbers[field]) !== value);

  async function submit(e: FormEvent) {
    e.preventDefault();
    const send: Values = {};
    for (const c of COLUMNS) {
      const value = typedNumber(numbers[c.field]);
      if (value === undefined) return setProblem(`${c.name} should be a number or blank.`);
      if (!sample || value !== sample[c.field]) send[c.field] = value;
    }
    if (tab !== sample?.tab) send.tab = tab;
    if (kind !== sample?.kind) send.kind = kind;
    if (names.type !== sample?.type) send.type = names.type;
    if (names.number !== sample?.number) send.number = names.number;
    if (asksFrom && from !== wasFrom) send.cut_from = from === "none" ? null : from;
    const beside = Object.entries(extra).filter(([name, text]) => text !== sample?.extra[name]);
    if (beside.length) send.extra = Object.fromEntries(beside);
    if (!Object.keys(send).length) return close();
    keep(() => sample ? api.changeSample(mixId, sample.id, send) : api.addSample(mixId, send));
  }
  async function keep(ask: () => Promise<Samples>, removed = false) {
    setBusy(true); setProblem("");
    try { saved(await ask(), removed); }
    catch (err) { setProblem((err as Error).message); setBusy(false); setRemoving(false); }
  }

  return (
    <dialog ref={dialog} className="modal edit" aria-labelledby="edit-title" onCancel={e => { e.preventDefault(); close(); }}>
      <form className="col" onSubmit={submit} noValidate>
        <h2 id="edit-title">{sample ? `Edit ${sample.label}` : `Add a sample to ${opened.name}`}</h2>
        <div className="grid4">
          <label className="f"><span>Sample type</span>
            <input className="i" value={names.type} onChange={e => setNames(n => ({ ...n, type: e.target.value }))} autoFocus /></label>
          <label className="f"><span>Sample ID</span>
            <input className="i" value={names.number} onChange={e => setNames(n => ({ ...n, number: e.target.value }))} /></label>
          <label className="f"><span>Compacted or cut</span>
            <select className="i" aria-label="Compacted or cut" value={kind} onChange={e => setKind(e.target.value as Kind)}><option value="compacted">Compacted</option><option value="cut">Cut</option></select></label>
          {sample && <label className="f"><span>Tab</span>
            <select className="i" aria-label="Tab" value={tab} onChange={e => setTab(e.target.value)}>{tabs.map(t => <option key={t.tab} value={t.tab}>{t.name}</option>)}</select></label>}
          {asksFrom && <label className="f"><span>Cut from</span>
            <select className="i" aria-label="Cut from" value={from} onChange={e => setFrom(e.target.value)}>
              {wasFrom === "" && <option value="">Suggested: {labelOf(sample.cut_from_suggested)}</option>}
              <option value="none">Not linked</option>
              {samples.filter(s => s.kind === "compacted" && s.tab === tab && s.id !== sample.id).map(s => <option key={s.id} value={s.id}>{s.label}</option>)}</select></label>}
        </div>
        {(loses || (cutLose && (tab !== sample!.tab || kind !== sample!.kind))) && <p className="small lead" role="status">{loses || cutLose}</p>}
        <div className="grid4">
          {COLUMNS.map(c => (
            <label className="f" key={c.field}><span>{c.name}{c.unit && ` (${c.unit})`}</span>
              <input className="i num" inputMode="decimal" value={numbers[c.field]} onChange={e => setNumbers(n => ({ ...n, [c.field]: e.target.value }))} /></label>))}
          {Object.keys(extra).map(name => (
            <label className="f" key={name}><span>{name}</span>
              <input className="i num" value={extra[name]} onChange={e => setExtra(x => ({ ...x, [name]: e.target.value }))} /></label>))}
        </div>
        <div className="fromweights small" aria-live="polite">
          {weights?.impossible ? <span className="unread">{weights.impossible}</span>
            : give?.length ? <>
              <span>The weights give {give.map(([, name, value, decimals]) => `${name} ${value!.toFixed(decimals)}${name === "Gmb" ? "" : "%"}`).join(" and ")}.
                {differs ? " The boxes above are different." : " This matches the boxes above."}</span>
              {differs && <button className="btn sm" type="button"
                onClick={() => setNumbers(n => ({ ...n, ...Object.fromEntries(give.map(([field, , value, decimals]) => [field, value!.toFixed(decimals)])) }))}>Use these</button>}
            </> : <span className="muted">Enter all three weights and the k factor to compare them with the Gmb and air voids.</span>}
        </div>
        {problem && <div className="alert err" role="alert">{problem}</div>}
        <div className="row">
          <button className="btn primary" disabled={busy}>{sample ? "Save changes" : "Add sample"}</button>
          <button className="btn" type="button" onClick={close}>Cancel</button>
          {sample && !removing && <button className="btn push" type="button" onClick={() => setRemoving(true)}>Remove sample</button>}
          {sample && removing && <span className="row push"><span className="small">Take {sample.label} out of this mix? The record keeps its values.{cutLose && ` ${cutLose}`}</span>
            <button className="btn" type="button" autoFocus disabled={busy} onClick={() => keep(() => api.removeSamples(mixId, [sample.id]), true)}>Yes, remove it</button></span>}
        </div>
        {!!sample?.edits.length && <div><h3>Changes so far</h3>
          <ul className="changes small">{sample.edits.map((e, i) => (
            <li key={i}><b>{fieldName(e.field)}</b>: {e.old || "blank"} → {e.new || "blank"} <span className="muted">{e.person}, {time(e.at)}</span></li>))}</ul></div>}
      </form>
    </dialog>
  );
}

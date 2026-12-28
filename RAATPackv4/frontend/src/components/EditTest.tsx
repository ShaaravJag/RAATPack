import { FormEvent, useState } from "react";
import { api } from "../lib/api";
import { result, shown, time, typedNumber } from "../lib/format";
import { chosenPoints, fileSays, measure, tailText } from "../lib/tests";
import type { Correction, Recorded, Run, Sample, Template, Test } from "../lib/types";
import Dialog from "./Dialog";
import SampleChoice from "./SampleChoice";
import SampleList from "./SampleList";

/** Correct what a result was calculated from. That adds a new result, and the earlier ones stay in the record. */
export default function EditTest({ mixId, test, run, recorded, samples, templates, saved, close }: {
  mixId: string; test: Test; run: Run; recorded?: Recorded; samples: Sample[]; templates: Template[]; saved: (message: string) => Promise<void>; close: () => void;
}) {
  const before = run.inputs, was = before.samples[0];
  const [sample, setSample] = useState(test.several ? "" : was?.id ?? "");
  const [several, setSeveral] = useState(test.several ? before.samples.map(s => s.id) : []);
  const [airVoids, setAirVoids] = useState(before.air_voids.from === "typed" ? shown(before.air_voids.pct, 1) : "");
  const [dimensions, setDimensions] = useState(() => Object.fromEntries(test.dimensions.map(d => [d.key, shown(before.dimensions[d.key], 1)])));
  const [conditions, setConditions] = useState(() => Object.fromEntries(test.conditions.map(c => [c.key, shown(before.conditions[c.key], 0)])));
  const [template, setTemplate] = useState("");             // "" keeps the one it was calculated with
  const [problem, setProblem] = useState("");
  const [busy, setBusy] = useState(false);
  const [removing, setRemoving] = useState(false);
  const chosen = samples.find(s => s.id === sample);
  const others = templates.filter(t => JSON.stringify(t) !== JSON.stringify(before.template));       // also the same one, when it has been changed since

  async function keep(ask: () => Promise<unknown>, message: string) {
    setBusy(true); setProblem("");
    try { await ask(); await saved(message); }
    catch (err) { setProblem((err as Error).message); setBusy(false); setRemoving(false); }
  }
  function submit(e: FormEvent) {
    e.preventDefault();
    const send: Correction = {};
    if (test.several) { if (several.join() !== before.samples.map(s => s.id).join()) send.samples = several; }
    else if (sample !== (was?.id ?? "")) send.sample = sample || null;
    const any = !!sample || !!several.length;
    const typed = any ? null : typedNumber(airVoids);
    if (typed === undefined) return setProblem("The air voids should be a number or blank.");
    if (!any && typed !== before.air_voids.pct) send.air_voids_pct = typed;
    for (const d of test.dimensions) {
      const value = typedNumber(dimensions[d.key]);
      if (value === undefined) return setProblem(`${d.label} should be a number.`);
      if (value === null && d.required) return setProblem(`Enter ${d.label}.`);
      if (value !== (before.dimensions[d.key] ?? null)) send.dimensions = { ...send.dimensions, [d.key]: value };
    }
    for (const c of test.conditions) {
      const value = typedNumber(conditions[c.key]);
      if (value === undefined) return setProblem(`${c.label} should be a number or blank.`);
      if (value !== (before.conditions[c.key] ?? null)) send.conditions = { ...send.conditions, [c.key]: value };
    }
    if (template) send.template = template;
    if (!Object.keys(send).length) return close();
    keep(() => api.changeRun(mixId, run.id, send), `${run.label} calculated again`);
  }

  const main = test.results[0], points = chosenPoints(test, before), onCurve = [...points, tailText(test, run)].filter(Boolean);
  return (
    <Dialog title={`Edit ${run.label}`} close={close}>
      <form className="col" onSubmit={submit} noValidate>
        <div className="grid4">
          {test.several ? <div className="f wide"><span className="small muted">Samples tested</span><SampleList label="Samples tested" samples={samples} usually={test.usually} value={several} choose={setSeveral} before={before.samples} /></div>
            : <label className="f"><span>Sample tested</span><SampleChoice label="Sample tested" samples={samples} usually={test.usually} value={sample} choose={setSample}
            missing={was && sample === was.id && !chosen ? was.label : undefined} /></label>}
          {several.length ? <div className="f"><span className="small muted">Air voids (%)</span><b>their average</b></div> : sample ? <div className="f"><span className="small muted">Air voids (%)</span><b className="num">{chosen ? `${shown(chosen.air_voids_pct, 1) || "blank"}, ${chosen.kind}` : "–"}</b></div>
            : <label className="f"><span>Air voids (%)</span><input className="i num" inputMode="decimal" value={airVoids} onChange={e => setAirVoids(e.target.value)} /></label>}
          {test.dimensions.map(d => <Value key={d.key} label={d.label} value={dimensions[d.key]} change={to => setDimensions(v => ({ ...v, [d.key]: to }))} said={fileSays(d.key, typedNumber(dimensions[d.key]), recorded)} unit="mm" />)}
          {test.conditions.map(c => <Value key={c.key} label={c.label} value={conditions[c.key]} change={to => setConditions(v => ({ ...v, [c.key]: to }))} said={fileSays(c.key, typedNumber(conditions[c.key]), recorded)} unit={c.unit} />)}
        </div>
        {before.template && <label className="f"><span>File template</span>
          <select className="i" aria-label="File template" value={template} onChange={e => setTemplate(e.target.value)}><option value="">{before.template.name}, as it was used</option>
            {others.map(t => <option key={t.id} value={t.id}>{t.name}{t.id === before.template!.id && ", as it is now"}</option>)}</select></label>}
        {template && !!points.length && <div className="alert info">Another template reads the curve differently, so what was chosen on it is cleared: {points.join(", ")}.</div>}
        {problem && <div className="alert err" role="alert">{problem}</div>}
        <div className="row"><button className="btn primary" disabled={busy}>Save and calculate again</button><button className="btn" type="button" onClick={close}>Cancel</button>
          {removing ? <span className="row push"><span className="small">Take this file out of the mix? The record keeps the file and its results.</span>
            <button className="btn" type="button" autoFocus disabled={busy} onClick={() => keep(() => api.removeRun(mixId, run.id), `${run.label} removed`)}>Yes, remove it</button></span>
            : <button className="btn push" type="button" onClick={() => setRemoving(true)}>Remove file</button>}</div>
      </form>
      <div><h3>Every result so far</h3><ul className="changes small">{run.results.map((r, i) => (
        <li key={i}><b>{test.wheels.length ? "Average r" + main.label.slice(1) : main.label} {result(r.main, main)}</b>{r.estimated && ", estimated beyond the test"}{r.changed.map(c => `. ${c.field}: ${c.old ?? "blank"} → ${c.new ?? "blank"}`).join("")} <span className="muted">{r.person}, {time(r.at)}</span></li>))}</ul></div>
      <div><h3>How the newest one was made</h3><dl className="kv">
        <dt>Machine file</dt><dd><a href={api.originalFile(mixId, run.id)} download>{run.file_name}</a></dd><dt>Its fingerprint (SHA-256)</dt><dd className="wrap">{run.file_sha256}</dd>
        {!!onCurve.length && <><dt>On the curve</dt><dd>{onCurve.join(". ")}</dd></>}
        {!!test.wheels.length && <><dt>Left out</dt><dd>The last two readings of each wheel, as in version 2</dd></>}
        <dt>Program</dt><dd>RAAT-Pack {run.program}</dd><dt>Calculations</dt><dd>{run.calculations}</dd><dt>Made with</dt><dd>{run.made_with}</dd></dl></div>
    </Dialog>
  );
}

/** A number that can be corrected, with what the machine file says when that is something else. */
function Value({ label, value, change, said, unit }: { label: string; value: string; change: (to: string) => void; said: number | null; unit: string }) {
  return (
    <div className="f"><label className="f"><span>{label}</span><input className="i num" inputMode="decimal" value={value} onChange={e => change(e.target.value)} /></label>
      {said !== null && <span className={"from" + (value.trim() ? " needs" : "")}>The file says {measure(said, unit)}</span>}</div>
  );
}

import { Fragment, useEffect, useRef, useState } from "react";
import { Link, useLocation } from "react-router-dom";
import { api } from "../lib/api";
import { loadRange } from "../lib/tests";
import type { Chart as Drawn, Correction, Run, Sample, Template, Test } from "../lib/types";
import Chart, { curveColor, explained } from "./Chart";
import EditTest from "./EditTest";
import PickPoint from "./PickPoint";
import RawData from "./RawData";
import Results from "./Results";
import { useToast } from "./Toast";

/** One kind of test: its results, one row for each file, and every curve on one chart. */
export default function TestCard({ mixId, test, runs, samples, templates, changed }: {
  mixId: string; test: Test; runs: Run[]; samples: Sample[]; templates: Template[]; changed: () => Promise<void>;
}) {
  const [picked, setPicked] = useState("");
  const [editing, setEditing] = useState<Run | null>(null);
  const [looking, setLooking] = useState<Run | null>(null);
  const [drawn, setDrawn] = useState<Record<string, { drawing?: Drawn; problem?: string }>>({});
  const [choosing, setChoosing] = useState<{ run: string; what: string } | null>(null);       // a point on one curve
  const [busy, setBusy] = useState(false);
  const card = useRef<HTMLElement>(null);
  const { state } = useLocation();
  const say = useToast();

  // A curve is drawn again when its result is.
  const wanted = JSON.stringify(runs.map(r => [r.id, r.results.length]));
  useEffect(() => {
    let current = true;
    Promise.all(runs.map(r => api.chart(mixId, r.id).then(drawing => [r.id, { drawing }] as const, err => [r.id, { problem: err.message as string }] as const)))
      .then(all => { if (current) setDrawn(Object.fromEntries(all)); });
    return () => { current = false; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [mixId, wanted]);
  useEffect(() => { if (state?.show === test.id) card.current?.scrollIntoView(); }, [state, test.id]);

  const one = runs.length === 1 ? runs[0].id : picked;      // a single curve always shows how its result was found
  const detail = drawn[one]?.drawing;
  const curves = runs.flatMap((r, i) => {
    const color = curveColor(i);
    return (drawn[r.id]?.drawing?.series ?? []).map(s => ({ ...s, name: r.label, color: one && one !== r.id ? color + "40" : color }));
  });
  const overlays = detail && explained(detail.overlays, runs.findIndex(r => r.id === one) + 3);
  const any = runs.map(r => drawn[r.id]?.drawing).find(Boolean);
  const problems = [...new Set(runs.flatMap(r => drawn[r.id]?.problem ?? []))];
  const doubtful = runs.filter(r => drawn[r.id]?.drawing?.warning);
  const different = runs.filter(r => drawn[r.id]?.drawing?.differs);

  const selected = runs.find(r => r.id === one);
  const onCurve = choosing && runs.find(r => r.id === choosing.run), onDrawing = onCurve && drawn[onCurve.id]?.drawing;
  function choose(run: string, what: string) { setPicked(run); setChoosing({ run, what }); }

  async function again(run: Run, values: Correction = {}) {
    setBusy(true);
    try { await api.changeRun(mixId, run.id, values); await changed(); say(`${run.label} calculated again`); }
    catch (err) { say((err as Error).message, "err"); }
    setBusy(false);
  }

  return (
    <section className="col testcard" ref={card} aria-labelledby={`test-${test.id}`}>
      <div className="row spread"><h3 id={`test-${test.id}`}>{test.name} <span className="muted small">{test.standard}</span></h3>
        <Link className="btn sm plain" to={`/mix/${mixId}/add-test?test=${test.id}`}>Load more files</Link></div>
      {runs.filter(r => r.since.length).map(r => (
        <div key={r.id} className="alert warn row spread"><span><b>{r.label}: </b>{r.since.join(" ")}</span>
          {r.inputs.samples.every(s => samples.some(now => now.id === s.id)) && <button className="btn sm" disabled={busy} onClick={() => again(r)}>Calculate again</button>}</div>))}
      {!!different.length && <div className="alert err" role="alert">Calculating again from the stored file gives different numbers for {different.map(r => r.label).join(", ")}. The table
        shows the saved ones. Do not report them until the difference is explained.</div>}
      {!!doubtful.length && <div className="alert warn"><b>Check the file template of {doubtful.map(r => r.label).join(", ")}. </b>{drawn[doubtful[0].id].drawing!.warning} You can choose another one with Edit.</div>}
      {problems.map(p => <div key={p} className="alert err" role="alert">{p}</div>)}
      {runs.filter(r => r.needs_pick).map(r => (
        <div key={r.id} className="alert warn row spread"><span><b>{r.label}: </b>no inflection point could be found after the peak. The slope and Flexibility Index are only estimates until you choose one.</span>
          {choosing?.run !== r.id && <button className="btn sm" onClick={() => choose(r.id, "inflection")}>Choose the point</button>}</div>))}
      <Results test={test} runs={runs} picked={one} pick={id => { setChoosing(null); setPicked(now => now === id ? "" : id); }} edit={setEditing} look={setLooking} />
      {onCurve && onDrawing && <PickPoint key={onCurve.id + choosing.what} mixId={mixId} test={test} run={onCurve} drawing={onDrawing} what={choosing.what} color={curveColor(runs.indexOf(onCurve))}
        close={() => setChoosing(null)} saved={async () => { await changed(); setChoosing(null); say(`${onCurve.label} calculated again`); }} />}
      {any && !onDrawing && <>
        {runs.length > 1 && <p className="small muted lead">{one ? "Choose the same sample again to go back to every curve." : "Choose a sample in the table to see how its result was found on the curve."}</p>}
        {selected && detail && !selected.error && <div className="row">
          {Object.entries(test.picks).map(([key, label]) => <Fragment key={key}><button className="btn sm" disabled={busy} onClick={() => choose(selected.id, key)}>Choose the {label.toLowerCase()}</button>
            {key in selected.inputs.picks && <button className="btn sm" disabled={busy} onClick={() => again(selected, { picks: { [key]: null } })}>Use the automatic {label.toLowerCase()}</button>}</Fragment>)}
          {test.trim && <button className="btn sm" disabled={busy} onClick={() => choose(selected.id, "trim")}>Trim the start</button>}
          {selected.inputs.trim_x !== null && <button className="btn sm" disabled={busy} onClick={() => again(selected, { trim_x: null })}>Undo the trim</button>}</div>}
        <Chart series={curves} overlays={overlays} shades={detail?.shade ? [detail.shade] : []} xLabel={any.x_label} yLabel={any.y_label} logX={any.log_x} logY={any.log_y} yRange={loadRange(test, curves)} height={420} />
        {detail?.secondary && <><p className="lead"><b>{detail.secondary.title}</b></p><Chart series={detail.secondary.series} xLabel={detail.secondary.x_label} yLabel={detail.secondary.y_label} height={340} /></>}
      </>}
      {editing && <EditTest mixId={mixId} test={test} run={editing} samples={samples} templates={templates} close={() => setEditing(null)}
        saved={async message => { await changed(); setEditing(null); say(message); }} />}
      {looking && <RawData mixId={mixId} test={test} run={looking} close={() => setLooking(null)} />}
    </section>
  );
}

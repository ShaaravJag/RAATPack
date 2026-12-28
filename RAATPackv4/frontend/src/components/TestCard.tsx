import { Fragment, useEffect, useRef, useState } from "react";
import { Link, useLocation } from "react-router-dom";
import { api } from "../lib/api";
import { curvesOf, loadRange, tailRange, wheel } from "../lib/tests";
import useDrawings from "../lib/useDrawings";
import type { Correction, Run, Sample, Template, Test } from "../lib/types";
import Chart, { curveColor, Drawing, explained } from "./Chart";
import EditTest from "./EditTest";
import PickPoint from "./PickPoint";
import RawData from "./RawData";
import Results from "./Results";
import TailChoice from "./TailChoice";
import RunWarnings from "./RunWarnings";
import WheelResults from "./WheelResults";
import { useToast } from "./Toast";

/** One kind of test: its results, one row for each file, and every curve on one chart. */
export default function TestCard({ mixId, test, runs, samples, templates, changed }: {
  mixId: string; test: Test; runs: Run[]; samples: Sample[]; templates: Template[]; changed: () => Promise<void>;
}) {
  const [picked, setPicked] = useState("");
  const [editing, setEditing] = useState<Run | null>(null);
  const [looking, setLooking] = useState<Run | null>(null);
  const drawn = useDrawings(mixId, runs);
  const [choosing, setChoosing] = useState<{ run: string; what: string } | null>(null);       // a point on one curve
  const [busy, setBusy] = useState(false);
  const card = useRef<HTMLElement>(null);
  const { state } = useLocation();
  const say = useToast();

  useEffect(() => { if (state?.show === test.id) card.current?.scrollIntoView(); }, [state, test.id]);

  const one = runs.length === 1 ? runs[0].id : picked;      // a single curve always shows how its result was found
  const detail = drawn[one]?.drawing;
  const curves = curvesOf(test, runs, id => drawn[id]?.drawing, one, curveColor);
  const place = runs.findIndex(r => r.id === one);
  const overlays = detail && explained(detail.overlays, test.wheels.length ? 2 * place + 2 : place + 3);
  const beyond = detail?.extrapolated_from ? [{ x0: detail.extrapolated_from, x1: detail.x_max!, label: "beyond the test" }] : undefined;
  const shades = detail ? [detail.shade, detail.shade_tail && { ...detail.shade_tail, color: overlays!.find(o => o.name === "Extrapolated tail")?.color ?? undefined }].filter(s => !!s) : [];
  const any = runs.map(r => drawn[r.id]?.drawing).find(Boolean);

  const Table = test.wheels.length ? WheelResults : Results;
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
      <RunWarnings test={test} runs={runs} drawn={drawn} edit="with Edit" />
      {runs.filter(r => r.needs_pick).map(r => (
        <div key={r.id} className="alert warn row spread"><span><b>{r.label}: </b>{test.wheels.length ? `the creep and stripping slopes of the ${test.wheels.filter(side => wheel(r.values, side).needs_pick).join(" and ")} wheel could not be found for certain. They are only estimates until you choose them on the curve.`
          : "no inflection point could be found after the peak. The slope and Flexibility Index are only estimates until you choose one."}</span>
          {test.wheels.length ? one !== r.id && <button className="btn sm" onClick={() => setPicked(r.id)}>Show its curves</button> : choosing?.run !== r.id && <button className="btn sm" onClick={() => choose(r.id, "inflection")}>Choose the point</button>}</div>))}
      {runs.filter(r => r.too_low).map(r => <div key={r.id} className="alert warn"><b>{r.label}: </b>{r.too_low}</div>)}
      <Table mixId={mixId} test={test} runs={runs} recorded={id => drawn[id]?.drawing?.recorded} picked={one} pick={id => { setChoosing(null); setPicked(now => now === id ? "" : id); }} edit={setEditing} look={setLooking} />
      {test.tail && <TailChoice mixId={mixId} test={test} runs={runs} changed={changed} />}
      {onCurve && onDrawing && <PickPoint key={onCurve.id + choosing.what} mixId={mixId} test={test} run={onCurve} drawing={onDrawing} what={choosing.what} color={curveColor(test.wheels.length ? 2 * runs.indexOf(onCurve) + Number(choosing.what.endsWith("_right")) : runs.indexOf(onCurve))}
        close={() => setChoosing(null)} saved={async () => { await changed(); setChoosing(null); say(`${onCurve.label} calculated again`); }} />}
      {!any && runs.some(r => !drawn[r.id]) && <Drawing height={420} />}
      {any && !onDrawing && <>
        {runs.length > 1 && <p className="small muted lead">{one ? `Choose the same ${test.several ? "file" : "sample"} again to go back to every curve.` : test.several && !test.wheels.length ? "Each curve is the average of the wheels in one file. Choose a file in the table to see its wheels." : `Choose a ${test.several ? "file" : "sample"} in the table to see how its result was found on the curve.`}</p>}
        {selected && detail && !selected.error && <div className="row">
          {Object.entries(test.picks).map(([key, label]) => <Fragment key={key}><button className="btn sm" disabled={busy} onClick={() => choose(selected.id, key)}>Choose the {label.toLowerCase()}</button>
            {key in selected.inputs.picks && <button className="btn sm" disabled={busy} onClick={() => again(selected, { picks: { [key]: null } })}>Use the automatic {label.toLowerCase()}</button>}</Fragment>)}
          {test.trim && <button className="btn sm" disabled={busy} onClick={() => choose(selected.id, "trim")}>Trim the start</button>}
          {selected.inputs.trim_x !== null && <button className="btn sm" disabled={busy} onClick={() => again(selected, { trim_x: null })}>Undo the trim</button>}</div>}
        <Chart series={curves} overlays={overlays} shades={shades} bands={beyond} xLabel={any.x_label} yLabel={any.y_label} logX={any.log_x} logY={any.log_y} xRange={tailRange(test, curves)} yRange={loadRange(test, curves)} height={420} />
        {detail?.secondary && <><p className="lead"><b>{detail.secondary.title}</b></p><Chart series={detail.secondary.series} xLabel={detail.secondary.x_label} yLabel={detail.secondary.y_label} height={340} /></>}
      </>}
      {editing && <EditTest mixId={mixId} test={test} run={editing} recorded={drawn[editing.id]?.drawing?.recorded} samples={samples} templates={templates} close={() => setEditing(null)}
        saved={async message => { await changed(); setEditing(null); say(message); }} />}
      {looking && <RawData mixId={mixId} test={test} run={looking} close={() => setLooking(null)} />}
    </section>
  );
}

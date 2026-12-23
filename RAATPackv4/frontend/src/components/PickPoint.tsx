import { FormEvent, useEffect, useRef, useState } from "react";
import { api } from "../lib/api";
import { result, typedNumber } from "../lib/format";
import { loadRange } from "../lib/tests";
import type { Chart as Drawn, Correction, Run, Test, Tried } from "../lib/types";
import Chart, { explained } from "./Chart";

/** Choose a point on one curve: where it starts ("trim"), or a point the calculation uses. Each try shows its results beside the saved ones, and only Save keeps it. */
export default function PickPoint({ mixId, test, run, drawing, what, color, saved, close }: {
  mixId: string; test: Test; run: Run; drawing: Drawn; what: string; color: string; saved: () => Promise<void>; close: () => void;
}) {
  const trimming = what === "trim";
  // A new start is chosen on the whole curve, also when it was trimmed before.
  const [base, setBase] = useState<Drawn | null>(trimming && run.inputs.trim_x !== null ? null : drawing);
  const [tried, setTried] = useState<(Tried & { x: number }) | null>(null);
  const [typed, setTyped] = useState("");
  const [problem, setProblem] = useState("");
  const [busy, setBusy] = useState(false);
  const latest = useRef(0);
  const box = useRef<HTMLElement>(null);
  const values = (x: number | null): Correction => trimming ? { trim_x: x } : { picks: { [what]: x } };

  useEffect(() => {
    let open = true;
    box.current?.scrollIntoView({ block: "nearest" });
    if (!base) api.tryRun(mixId, run.id, values(null)).then(t => { if (open) setBase(t.chart); }, err => { if (open) setProblem(err.message); });
    return () => { open = false; latest.current++; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  async function tryAt(x: number) {
    const request = ++latest.current;
    setProblem("");
    try { const found = await api.tryRun(mixId, run.id, values(x)); if (request === latest.current) setTried({ ...found, x }); }
    catch (err) { if (request === latest.current) { setTried(null); setProblem((err as Error).message); } }
  }
  function show(e: FormEvent) {
    e.preventDefault();
    const x = typedNumber(typed);
    if (typeof x !== "number") return setProblem("Type the displacement as a number, such as 2.25.");
    tryAt(x);
  }
  async function save() {
    setBusy(true); setProblem("");
    try { await api.changeRun(mixId, run.id, values(tried!.x)); await saved(); }
    catch (err) { setProblem((err as Error).message); setBusy(false); }
  }

  const name = trimming ? "start of the curve" : test.picks[what].toLowerCase();
  const lines = tried?.chart ?? base;
  return (
    <section className="col choosing" ref={box} aria-label={`Choose the ${name}`}>
      <div><h4>Choose the {name} of {run.label}</h4>
        <p className="small lead">{trimming ? "Click where the curve should start. Everything before that is left out." : "Click where the slope after the peak should be measured."} You can click again
          until it is right. Nothing is saved until you choose Save.</p></div>
      {base ? <Chart series={[{ ...base.series[0], name: run.label, color }]} overlays={explained(lines!.overlays, 3)} shades={lines!.shade ? [lines!.shade] : []}
        vlines={trimming && tried ? [{ x: tried.x, label: "New start" }] : undefined} xLabel={base.x_label} yLabel={base.y_label} yRange={loadRange(test, base.series)} height={420} onClick={tryAt} />
        : !problem && <div className="row"><span className="spin" /> Reading {run.file_name}…</div>}
      <form className="row" onSubmit={show} noValidate><label className="row small" htmlFor={`at-${test.id}`}>Or type the {test.x_label.replace(/^./, c => c.toLowerCase())}</label>
        <input className="i num at" id={`at-${test.id}`} inputMode="decimal" value={typed} onChange={e => setTyped(e.target.value)} /><button className="btn">Show</button></form>
      {problem && <div className="alert err" role="alert">{problem}</div>}
      {tried && <div className="tw"><table className="t" aria-label="Before and after"><thead><tr><th>Result</th><th className="n">Saved now</th><th className="n">{trimming ? "Starting" : "Chosen"} at {tried.x.toFixed(3)} mm</th></tr></thead>
        <tbody>{test.results.map(f => <tr key={f.key}><th scope="row">{f.label}</th><td className="n">{result(run.values[f.key], f)}</td><td className="n main">{result(tried.values[f.key], f)}</td></tr>)}</tbody></table></div>}
      {tried?.error && <div className="alert err" role="alert">{tried.error}</div>}
      <div className="row"><button className="btn primary" disabled={busy || !tried || !!tried.error} onClick={save}>Save</button><button className="btn" disabled={busy} onClick={close}>Cancel</button></div>
    </section>
  );
}

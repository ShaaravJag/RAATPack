import { useState } from "react";
import { api } from "../../lib/api";
import type { Step } from "../../lib/dm";
import { typedNumber } from "../../lib/format";
import type { DmAbout, DmFit } from "../../lib/types";
import Chart, { curveColor } from "../Chart";
import StepPanel, { Facts, SaveStep } from "./StepPanel";

/** What each curve is fitted to and how it is shifted, as version 3 says it. */
const HOW: Record<string, string> = {
  ea: "The AMPT data, shifted by the Arrhenius equation", vts: "The AMPT data, shifted by the binder's viscosity", free: "The AMPT data, each temperature shifted freely", witczak: "E* predicted from the gradation and binder",
  hirsch_vts: "E* predicted from the binder's G*, shifted by its viscosity", hirsch_ea: "E* predicted from the binder's G*, shifted by the Arrhenius equation",
};
/** The points of these are predicted by a model. Only the other three have measured ones. */
const MODEL: Record<string, string> = { witczak: "E* from the Witczak equation", hirsch_vts: "E* from the Hirsch model", hirsch_ea: "E* from the Hirsch model" };
const LETTERS: Record<string, string> = { delta: "δ", beta: "β", gamma: "γ", EA: "EA (J/mol)" };
const TOGETHER = "together";

/** Step 6: the master curves, one at a time or together as in version 2. */
export default function Curves({ mixId, about, test, busy, save }: Step & { about: DmAbout }) {
  const inputs = test?.inputs, fits = test?.values.curves ?? {}, errors = test?.values.errors ?? {}, all = Object.keys(about.curves);
  const [chosen, setChosen] = useState<string[]>(inputs?.curves ?? []);
  const [ref, setRef] = useState(String(inputs?.ref_temp_c ?? 20));
  const [source, setSource] = useState(inputs?.temp_source ?? "target");
  const [view, setView] = useState("");
  const [problem, setProblem] = useState("");
  const unsaved = all.filter(k => chosen.includes(k)).join() !== (inputs?.curves ?? []).join() || typedNumber(ref) !== (inputs?.ref_temp_c ?? 20) || source !== (inputs?.temp_source ?? "target");

  async function submit() {
    const at = typedNumber(ref);
    if (typeof at !== "number") return setProblem("The reference temperature should be a number, in °C.");
    if (!chosen.length && !inputs?.curves.length) return setProblem("Choose at least one master curve.");
    setProblem(await save(id => api.changeDm(mixId, id, { curves: chosen, ref_temp_c: at, temp_source: source }), "Master curves saved"));
  }

  const fitted = all.filter(k => fits[k]), open = view === TOGETHER && fitted.length > 1 ? TOGETHER : fitted.includes(view) ? view : fitted[0];
  const drawn = open && open !== TOGETHER ? test!.charts[open] : null;
  return (
    <StepPanel n={6} title="Master curves">
      <div className="grid2"><div className="col" role="group" aria-label="Master curves to fit">{all.map(k => (
        <label className="row tick curvepick" key={k}><input type="checkbox" checked={chosen.includes(k)} onChange={e => setChosen(now => e.target.checked ? [...now, k] : now.filter(x => x !== k))} />
          <span><b>{about.curves[k]}</b><span className="from">{HOW[k]}</span>{errors[k] && <span className="from needs">{errors[k]}</span>}</span></label>))}</div>
        <div className="col"><label className="f"><span>Reference temperature (°C)</span><input className="i num" inputMode="decimal" value={ref} onChange={e => setRef(e.target.value)} /></label>
          <label className="f"><span>Temperature used for shifting</span><select className="i" value={source} onChange={e => setSource(e.target.value)}><option value="target">Target temperature</option><option value="chamber">Measured in the chamber</option></select></label></div></div>
      <SaveStep label="Save and fit the curves" busy={busy} unsaved={unsaved} problem={problem} save={submit} />
      {open && <>
        <div className="tabs" role="tablist" aria-label="Master curve">{[...fitted, ...(fitted.length > 1 ? [TOGETHER] : [])].map(k => <button key={k} role="tab" aria-selected={open === k} className={open === k ? "on" : ""} onClick={() => setView(k)}>{k === TOGETHER ? "All together" : about.curves[k]}</button>)}</div>
        {drawn ? <><div className="grid2 dmview"><div className="col"><p className="lead"><b>{fits[open].title}</b></p><Chart height={420} series={drawn.series.map((s, i) => ({ ...s, name: i ? "Master curve" : MODEL[open] ?? "Measured E*" }))} xLabel={drawn.x_label} yLabel={drawn.y_label} logX logY powers /></div>
          <div className="col"><p className="lead"><b>{drawn.secondary!.title}</b>{fits[open].phase_rsq !== null && <span className="muted"> R² {fits[open].phase_rsq!.toFixed(4)}</span>}</p><Chart height={420} series={drawn.secondary!.series.map(s => ({ ...s, x: s.x.filter((_, i) => s.y[i] !== null), y: s.y.filter(y => y !== null) }))} xLabel={drawn.secondary!.x_label} yLabel={drawn.secondary!.y_label} /></div></div>
          <Fit about={about} at={open} fit={fits[open]} /></>
          : <Chart height={460} series={fitted.flatMap((k, i) => test!.charts[k].series.map((s, j) => ({ ...s, name: `${about.curves[k]}${j ? "" : ", points"}`, color: curveColor(i) })))} xLabel="Reduced frequency (Hz)" yLabel="Dynamic modulus (psi)" logX logY powers />}
      </>}
    </StepPanel>
  );
}

function Fit({ about, at, fit }: { about: DmAbout; at: string; fit: DmFit }) {
  return <>
    <Facts label="Fit" facts={[...Object.entries(fit.params).map(([k, v]): [string, string] => [LETTERS[k] ?? k, k === "EA" ? v.toLocaleString("en-US", { maximumFractionDigits: 0 }) : v.toFixed(4)]), ["Sum of squared errors", fit.sse.toFixed(5)],
      ...Object.entries(fit.shift_factors).map(([t, v]): [string, string] => [`Shift factor at ${Number(Number(t).toFixed(1))} °F (log)`, v.toFixed(4)])]} />
    {"EA" in fit.params && <p className="small muted lead">EA is held at 200,000, as in version 2.</p>}
    <details><summary>Data of this curve, {fit.frequency.length} points</summary>
      <div className="tw readings"><table className="t" aria-label={`Data of ${about.curves[at]}`}><thead><tr><th className="n">Temperature (°F)</th><th className="n">Frequency (Hz)</th><th className="n">Reduced frequency (Hz)</th><th className="n">E* (psi)</th><th className="n">log E*</th><th className="n">Fitted log E*</th><th className="n">Phase angle (°)</th></tr></thead>
        <tbody>{fit.frequency.map((f, i) => <tr key={i}><td className="n">{Number(fit.temperature_f[i].toFixed(1))}</td><td className="n">{Number(f.toPrecision(4))}</td><td className="n">{fit.reduced_frequency[i].toExponential(2)}</td><td className="n">{Math.round(fit.E_measured[i]).toLocaleString("en-US")}</td>
          <td className="n">{fit.logE_measured[i].toFixed(4)}</td><td className="n">{fit.logE_predicted[i].toFixed(4)}</td><td className="n">{fit.phase[i]?.toFixed(1) ?? "–"}</td></tr>)}</tbody></table></div></details></>;
}

import { useEffect, useState } from "react";
import { api } from "../../lib/api";
import { SPECIMENS, type Step } from "../../lib/dm";
import { shown, typedNumber } from "../../lib/format";
import type { DmAbout, DmKnown, Sample } from "../../lib/types";
import SampleChoice from "../SampleChoice";
import StepPanel, { Facts, SaveStep } from "./StepPanel";

const DECIMALS: Record<string, number> = { Gmm: 3, Gsb: 3, air_voids: 1, ac_pct: 1 };
/** own: typed by the engineer, so what the mix knows never replaces it. */
type Box = { text: string; own: boolean };

/** Step 1: the samples that were tested and the volumetrics, which give E*max. */
export default function Volumetrics({ mixId, about, test, samples, busy, save }: Step & { about: DmAbout; samples: Sample[] }) {
  const before = test?.inputs.volumetrics, fields = Object.keys(about.volumetrics);
  const was = SPECIMENS.map(n => test?.inputs.specimens[n - 1]?.id ?? "");
  const [chosen, setChosen] = useState(was);
  const [boxes, setBoxes] = useState<Record<string, Box>>(() => Object.fromEntries(fields.map(k => [k, { text: shown(before?.[k], DECIMALS[k]), own: before?.from[k] === "typed" }])));
  const [known, setKnown] = useState<DmKnown>({});
  const [changed, setChanged] = useState(!before);          // a saved test keeps its values until another sample is chosen
  const [problem, setProblem] = useState("");

  const here = chosen.filter(id => samples.some(s => s.id === id)).join();
  useEffect(() => {
    let current = true;
    api.dmKnown(mixId, here ? here.split(",") : [], test?.id).then(found => {
      if (!current) return;
      setKnown(found);
      if (changed) setBoxes(now => Object.fromEntries(fields.map(k => [k, now[k].own ? now[k] : { text: found[k] ? shown(found[k].value as number, DECIMALS[k]) : k === "air_voids" || !before ? "" : now[k].text, own: false }])));
    }, err => { if (current) setProblem(err.message); });
    return () => { current = false; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [mixId, here]);

  const change = (k: string, text: string) => setBoxes(now => ({ ...now, [k]: { text, own: !!text.trim() } }));
  const unsaved = chosen.join() !== was.join() || (before ? fields.some(k => typedNumber(boxes[k].text) !== before[k]) : fields.some(k => boxes[k].own));
  const unusual = samples.filter(s => chosen.includes(s.id) && s.kind !== about.usually);

  async function submit() {
    const values = Object.fromEntries(fields.map(k => [k, typedNumber(boxes[k].text)]));
    const wrong = fields.find(k => values[k] === undefined);
    if (wrong) return setProblem(`${about.volumetrics[wrong]} should be a number.`);
    // A sample that has been removed from the mix stays in the record as it was, unless the choice changes.
    const send = chosen.join() !== was.join() || chosen.every(id => !id || samples.some(s => s.id === id));
    setProblem(await save(at => api.changeDm(mixId, at, { ...(send && { samples: chosen.map(id => id || null) }), volumetrics: values as Record<string, number | null> }), "Volumetrics saved"));
  }

  const v = test?.values.volumetrics;
  return (
    <StepPanel n={1} title="Samples and volumetrics">
      <div className="grid4">{SPECIMENS.map((n, i) => {
        const s = samples.find(x => x.id === chosen[i]);
        return <label className="f" key={n}><span>Specimen {n}</span>
          <SampleChoice label={`Specimen ${n}`} samples={samples.filter(x => x.id === chosen[i] || !chosen.includes(x.id))} usually={about.usually} value={chosen[i]} missing={chosen[i] && !s ? test?.inputs.specimens[i]?.label : undefined}
            choose={id => { setChanged(true); setChosen(now => now.map((old, at) => at === i ? id : old)); }} />
          <span className="from">{s ? `${s.kind}, air voids ${s.air_voids_pct === null ? "blank" : `${shown(s.air_voids_pct, 1)}%`}` : "The sample it was, if it is in this mix"}</span></label>;
      })}</div>
      {!!unusual.length && <div className="alert warn">{about.name} is usually run on {about.usually} samples. {unusual.map(s => `${s.label} is ${s.kind}`).join(", ")}.</div>}
      <div className="grid4">{fields.map(k => {
        const { text } = boxes[k], own = typedNumber(text), mix = known[k];
        return <div className="f" key={k}><label className="f"><span>{about.volumetrics[k]}</span><input className="i num" inputMode="decimal" value={text} onChange={e => change(k, e.target.value)} /></label>
          <span className="from">{!text.trim() ? mix ? "" : "Not in the mix yet" : mix && mix.value === own ? `From the mix: ${mix.from}` : "Typed"}
            {mix && mix.value !== own && <> The mix has {shown(mix.value as number, DECIMALS[k])} ({mix.from}). <button type="button" className="link" onClick={() => setBoxes(now => ({ ...now, [k]: { text: shown(mix.value as number, DECIMALS[k]), own: false } }))}>Use it</button></>}</span></div>;
      })}</div>
      <SaveStep label="Save and calculate E*max" busy={busy} unsaved={unsaved} problem={problem} save={submit} />
      {v && <Facts label="Volumetrics results" facts={[["Maximum modulus, E*max (psi)", v.EMAX.toLocaleString("en-US", { maximumFractionDigits: 0 })], ["Gmb", v.Gmb.toFixed(4)], ["VMA (%)", v.VMA.toFixed(2)], ["VFA (%)", v.VFA.toFixed(2)]]} />}
    </StepPanel>
  );
}

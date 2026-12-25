import { useState } from "react";
import { api } from "../../lib/api";
import type { Step } from "../../lib/dm";
import { typedNumber } from "../../lib/format";
import type { DmAbout } from "../../lib/types";
import Predicted from "./Predicted";
import StepPanel, { Facts, SaveStep } from "./StepPanel";

/** Step 4: the gradation, for the Witczak prediction equation. */
export default function Witczak({ mixId, about, test, busy, save }: Step & { about: DmAbout }) {
  const before = test?.inputs.gradation, fields = Object.keys(about.gradation);
  const [text, setText] = useState<Record<string, string>>(() => Object.fromEntries(fields.map(k => [k, before ? String(before[k]) : ""])));
  const [problem, setProblem] = useState("");
  const unsaved = before ? fields.some(k => typedNumber(text[k]) !== before[k]) : fields.some(k => text[k].trim());

  async function submit() {
    const values = Object.fromEntries(fields.map(k => [k, typedNumber(text[k])]));
    const wrong = fields.find(k => values[k] === undefined);
    if (wrong) return setProblem(`${about.gradation[wrong]} should be a number.`);
    setProblem(await save(at => api.changeDm(mixId, at, { gradation: values as Record<string, number | null> }), "Gradation saved"));
  }

  const w = test?.values.witczak;
  return (
    <StepPanel n={4} title="Witczak prediction" optional="Only for the Witczak curve">
      <div className="grid4">{fields.map(k => <label className="f" key={k}><span>{about.gradation[k]}</span><input className="i num" inputMode="decimal" value={text[k]} onChange={e => setText(now => ({ ...now, [k]: e.target.value }))} /></label>)}</div>
      <SaveStep label="Save and predict E*" busy={busy} unsaved={unsaved} problem={problem} save={submit} />
      {before && !w && <p className="small muted lead">The prediction also needs the volumetrics, the binder and the AMPT files.</p>}
      {w && <><Facts label="Witczak results" facts={[["δ", w.delta.toFixed(4)], ["α", w.alpha.toFixed(4)], ["VMA (%)", w.volumetrics.VMA.toFixed(2)], ["VFA (%)", w.volumetrics.VFA.toFixed(2)], ["Effective binder by volume (%)", w.volumetrics.ACe.toFixed(2)]]} />
        <Predicted name="Witczak" temps={w.temperature_f} frequency={w.frequency} E={w.E_psi} /></>}
    </StepPanel>
  );
}

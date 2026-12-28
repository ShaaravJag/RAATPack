import { useState } from "react";
import { api } from "../../lib/api";
import type { Step } from "../../lib/dm";
import FileDrop from "../FileDrop";
import Predicted from "./Predicted";
import StepPanel from "./StepPanel";

/** Step 5: the binder's own G* readings, for the Hirsch model. */
export default function Hirsch({ mixId, test, busy, save }: Step) {
  const before = test?.inputs.hirsch;
  const [rad, setRad] = useState(before?.rad_per_s ?? false);
  const [problem, setProblem] = useState("");
  const send = async (...what: Parameters<Step["save"]>) => setProblem(await save(...what));
  const units = (radPerS: boolean) => {
    setRad(radPerS);
    if (before) send(at => api.changeDm(mixId, at, { rad_per_s: radPerS }), "Binder G* file calculated again");
  };

  const h = test?.values.hirsch;
  return (
    <StepPanel n={5} title="Hirsch prediction" optional="Only for the two Hirsch curves">
      <p className="small muted lead">An Excel workbook with the binder's temperature (°F), frequency and G* (psi) in the first three columns of its first sheet.</p>
      <label className="row tick"><input type="checkbox" checked={rad} disabled={busy} onChange={e => units(e.target.checked)} /> The frequency column is in rad/s, not Hz</label>
      <FileDrop accept=".xlsx" multiple={false} disabled={busy} label={before ? "Drop another binder G* workbook to replace this one" : "Drop the binder G* workbook here"} onFiles={([file]) => send(at => api.setHirsch(mixId, at, file, rad), "Binder G* file saved")} />
      {problem && <div className="alert err" role="alert">{problem}</div>}
      {before && <div className="row"><a href={api.dmFile(mixId, test!.id, before.sha256)} download>{before.name}</a><button className="btn sm" disabled={busy} onClick={() => send(at => api.changeDm(mixId, at, { hirsch: null }), "Binder G* file taken out")}>Take out</button></div>}
      {before && !h && <p className="small muted lead">The prediction also needs the volumetrics.</p>}
      {h && <Predicted name="Hirsch" temps={h.temps_f} frequency={h.frequency} gStar={h.g_star_psi} E={h.E_psi} />}
    </StepPanel>
  );
}

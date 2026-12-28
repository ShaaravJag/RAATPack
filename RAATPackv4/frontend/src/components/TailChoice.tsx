import { FormEvent, useState } from "react";
import { api } from "../lib/api";
import { result } from "../lib/format";
import type { Run, Test } from "../lib/types";
import { useToast } from "./Toast";

/** Which Cold SCB samples have their fitted tail counted: all, some or none. The choice is saved with each result, because it changes the fracture energy. */
export default function TailChoice({ mixId, test, runs, changed }: { mixId: string; test: Test; runs: Run[]; changed: () => Promise<void> }) {
  const [draft, setDraft] = useState<Record<string, boolean>>({});
  const [busy, setBusy] = useState(false);
  const say = useToast();
  const fitted = runs.filter(r => r.values.tail_success), without = runs.filter(r => !r.error && !r.values.tail_success);
  const counted = (r: Run) => draft[r.id] ?? !!r.inputs.tail;
  const different = fitted.filter(r => counted(r) !== r.inputs.tail);
  const energy = (r: Run, key: string) => result(r.values[key], test.results.find(f => f.key === key)!);
  const every = (value: boolean) => setDraft(Object.fromEntries(fitted.map(r => [r.id, value])));

  async function save(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    try {
      for (const r of different) await api.changeRun(mixId, r.id, { tail: counted(r) });
      say(`${different.length} ${different.length === 1 ? "sample" : "samples"} calculated again`);
    } catch (err) { say((err as Error).message, "err"); }
    await changed();             // also after a problem, to show the ones that were saved
    setBusy(false);
  }

  return (<>
    {!!without.length && <div className="alert warn"><b>{without.map(r => r.label).join(", ")}: </b>no tail could be fitted, so the fracture energy is without one, as in version 2.</div>}
    {!!fitted.length && <form className="choosing col" onSubmit={save} aria-label="Fitted tails">
      <div className="row spread"><div><h4>Count the fitted tail in the fracture energy</h4><p className="small lead">Beside each sample is its fracture energy (J/m²) without and with the tail.</p></div>
        {fitted.length > 1 && <span className="row"><button type="button" className="btn sm" disabled={busy} onClick={() => every(true)}>All</button><button type="button" className="btn sm" disabled={busy} onClick={() => every(false)}>None</button></span>}</div>
      <div className="row">{fitted.map(r => <label key={r.id} className="row small tick"><input type="checkbox" checked={counted(r)} disabled={busy} onChange={e => setDraft(d => ({ ...d, [r.id]: e.target.checked }))} /> {r.label} <span className="muted num">{energy(r, "Gf_without_tail")} → {energy(r, "Gf_with_tail")}</span></label>)}</div>
      {!!different.length && <div className="row"><button className="btn primary" disabled={busy}>Save and calculate again</button><button type="button" className="btn" disabled={busy} onClick={() => setDraft({})}>Cancel</button></div>}
    </form>}
  </>);
}

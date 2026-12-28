import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { api } from "../lib/api";
import { alreadyHere } from "../lib/mixfile";
import type { MixFileOpened } from "../lib/types";
import { useToast } from "./Toast";

/** The button that opens a mix file, and what happened when the mix could not simply be opened. */
export default function useOpenMixFile() {
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState("");
  const [here, setHere] = useState<{ file: File; already: NonNullable<MixFileOpened["already"]> } | null>(null);
  const go = useNavigate(), say = useToast();

  async function open(file: File, copy = false) {
    setBusy(true); setProblem(""); setHere(null);
    try {
      const { mix, already } = await api.openMixFile(file, copy);
      if (mix) { say(copy ? "Opened as a second copy" : `${file.name} opened`); go(`/mix/${mix}`); return; }
      setHere({ file, already: already! });
    } catch (err) { setProblem((err as Error).message); }
    setBusy(false);
  }
  const button = <label className="btn" aria-disabled={busy}>{busy && <span className="spin" />}Open a mix file<input type="file" accept=".raatmix" className="sronly" disabled={busy} onChange={e => {
    const file = e.target.files?.[0]; e.target.value = "";
    if (file) open(file); }} /></label>;
  const message = <>
    {problem && <div className="alert err row" role="alert"><span className="wrap">{problem}</span><button className="btn sm" onClick={() => setProblem("")}>Close</button></div>}
    {here && <div className="alert info col" role="alert"><span className="wrap"><b>{here.already.name}</b> is already on this computer. {alreadyHere(here.already)} Nothing was changed.</span>
      <div className="row"><button className="btn sm" onClick={() => go(`/mix/${here.already.id}`)}>Go to the mix</button>
        {!here.already.same && <button className="btn sm" disabled={busy} onClick={() => open(here.file, true)}>Open as a second copy</button>}
        <button className="btn sm ghost" onClick={() => setHere(null)}>Cancel</button></div></div>}
  </>;
  return { button, message };
}

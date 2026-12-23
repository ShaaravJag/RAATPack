import { FormEvent, useState } from "react";
import { typedNumber } from "../lib/format";
import type { Mix, MixDetails } from "../lib/types";

const FIELDS: { key: Exclude<keyof MixDetails, "gmm" | "notes">; label: string }[] = [
  { key: "name", label: "Mix name" }, { key: "project", label: "Project" }, { key: "client", label: "Client" },
  { key: "mix_type", label: "Mix type" }, { key: "binder", label: "Binder" },
];

/** The details of a mix, for a new one or to change one. */
export default function MixForm({ mix, save, saveLabel, cancel }: {
  mix?: Mix; save: (details: MixDetails) => Promise<void>; saveLabel: string; cancel: () => void;
}) {
  const [text, setText] = useState<Record<string, string>>(() =>
    Object.fromEntries([...FIELDS.map(f => f.key), "gmm" as const, "notes" as const].map(k => [k, String(mix?.[k] ?? "")])));
  const [problem, setProblem] = useState("");
  const [busy, setBusy] = useState(false);
  const set = (key: string) => (e: { target: { value: string } }) => setText(t => ({ ...t, [key]: e.target.value }));

  async function submit(e: FormEvent) {
    e.preventDefault();
    const gmm = typedNumber(text.gmm);
    if (!text.name.trim()) return setProblem("Give the mix a name.");
    if (gmm === undefined) return setProblem("The maximum specific gravity (Gmm) should be a number such as 2.512.");
    setBusy(true);
    try { await save({ ...(text as unknown as MixDetails), gmm }); }
    catch (err) { setProblem((err as Error).message); setBusy(false); }
  }

  return (
    <form className="col" onSubmit={submit} noValidate>
      <div className="grid3">
        {FIELDS.map(f => (
          <label className="f" key={f.key}><span>{f.label}</span>
            <input className="i" value={text[f.key]} onChange={set(f.key)} autoFocus={f.key === "name"} /></label>
        ))}
        <label className="f"><span>Maximum specific gravity (Gmm)</span>
          <input className="i" inputMode="decimal" value={text.gmm} onChange={set("gmm")} /></label>
      </div>
      <label className="f"><span>Notes</span><textarea className="i" rows={2} value={text.notes} onChange={set("notes")} /></label>
      {problem && <div className="alert err" role="alert">{problem}</div>}
      <div className="row">
        <button className="btn primary" disabled={busy}>{saveLabel}</button>
        <button className="btn" type="button" onClick={cancel}>Cancel</button>
        <span className="small muted">Only the name is needed. The rest can be added later.</span>
      </div>
    </form>
  );
}

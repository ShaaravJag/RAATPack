import { useState } from "react";
import { api } from "../lib/api";
import { count } from "../lib/format";
import type { Sample, Samples } from "../lib/types";

/** Matches between cut samples and the compacted ones they came from. Nothing is linked until the engineer says so. */
export default function SampleLinks({ mixId, samples, saved }: { mixId: string; samples: Sample[]; saved: (after: Samples, linked: number) => void }) {
  const [left, setLeft] = useState<string[]>([]);               // the matches that were unticked
  const [problem, setProblem] = useState("");
  const [busy, setBusy] = useState(false);
  const names = new Map(samples.map(s => [s.id, s.label]));
  const offered = samples.filter(s => s.cut_from_suggested);
  const chosen = offered.filter(s => !left.includes(s.id));
  const without = samples.filter(s => s.kind === "cut" && !s.cut_from && !s.cut_from_suggested);
  if (!offered.length) return null;

  async function link() {
    setBusy(true); setProblem("");
    try { saved(await api.linkSamples(mixId, Object.fromEntries(chosen.map(s => [s.id, s.cut_from_suggested!]))), chosen.length); }
    catch (err) { setProblem((err as Error).message); }
    setBusy(false);
  }

  return (
    <section className="matches col" aria-labelledby="matches">
      <h3 id="matches">Which compacted sample was each one cut from?</h3>
      <p className="small lead">These have the same number, and both or neither are LTOA. Untick any that are wrong.</p>
      <ul>{offered.map(s => (
        <li key={s.id}><label><input type="checkbox" checked={!left.includes(s.id)}
          onChange={e => setLeft(l => e.target.checked ? l.filter(id => id !== s.id) : [...l, s.id])} />
          <span><b>{s.label}</b> from {names.get(s.cut_from_suggested!)}</span></label></li>))}</ul>
      {!!without.length && <p className="small muted lead">Not linked: {without.map(s => s.label).join(", ")}. To choose a sample yourself, use Edit.</p>}
      {problem && <div className="alert err" role="alert">{problem}</div>}
      <div><button className="btn primary" disabled={busy || !chosen.length} onClick={link}>Link {count(chosen.length, "sample")}</button></div>
    </section>
  );
}

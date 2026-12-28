import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../lib/api";
import { count, shown } from "../lib/format";
import type { Found } from "../lib/types";
import { ExampleTag } from "./ExampleBanner";

/** One box for a mix, a project, a client or a sample number. The samples it finds are listed under it, and `found` gives the answer to the list of mixes. */
export default function Search({ text, change, found, set }: { text: string; change: (text: string) => void; found: Found | null; set: (found: Found | null) => void }) {
  const [problem, setProblem] = useState("");
  const asked = text.trim();
  useEffect(() => {
    setProblem("");
    if (!asked) return set(null);
    let current = true;
    const wait = setTimeout(() => api.search(asked).then(f => { if (current) set(f); }, err => { if (current) { set(null); setProblem((err as Error).message); } }), 150);
    return () => { current = false; clearTimeout(wait); };
  }, [asked, set]);
  return (
    <div className="col" role="search">
      <label className="f half"><span>Find a mix or a sample</span>
        <input className="i" type="search" placeholder="Mix, project, client or sample number" value={text} onChange={e => change(e.target.value)} /></label>
      {problem && <div className="alert err" role="alert">{problem}</div>}
      {!!found?.samples.length && <div className="tw"><table className="t" aria-label="Samples found">
        <thead><tr><th>Sample</th><th>Mix</th><th>Tab</th><th>Compacted or cut</th><th className="n">Air voids (%)</th></tr></thead>
        <tbody>{found.samples.map(s => <tr key={s.id}><td><Link to={`/mix/${s.mix_id}/sample/${s.id}`}>{s.label}</Link></td><td><Link to={`/mix/${s.mix_id}`}>{s.mix}</Link><ExampleTag said={s.example} /></td>
          <td>{s.tab}</td><td>{s.kind === "cut" ? "Cut" : "Compacted"}</td><td className="n">{shown(s.air_voids_pct, 1) || "–"}</td></tr>)}</tbody></table></div>}
      {!!found?.more && <p className="small muted lead">And {count(found.more, "more sample")}. Add the sample type or more of the number to see fewer.</p>}
    </div>
  );
}

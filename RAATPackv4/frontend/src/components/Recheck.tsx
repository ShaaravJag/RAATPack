import { useEffect, useState } from "react";
import { api } from "../lib/api";
import { count, time } from "../lib/format";
import { answer, size, why } from "../lib/recheck";
import type { Recheck as Found, Rechecked } from "../lib/types";

const STATES = { same: "Same", close: "Same, except for the last digits", different: "Different", not_run: "Not checked" };

/** Every saved result of a mix, calculated again and compared. It starts as soon as it is opened. */
export default function Recheck({ mixId, close }: { mixId: string; close: () => void }) {
  const [found, setFound] = useState<Found | null>(null);
  const [problem, setProblem] = useState("");
  const [busy, setBusy] = useState(false);

  async function run() {
    setBusy(true); setProblem("");
    try { setFound(await api.recheck(mixId)); } catch (err) { setFound(null); setProblem((err as Error).message); }
    setBusy(false);
  }
  useEffect(() => { run(); }, [mixId]);                       // eslint-disable-line react-hooks/exhaustive-deps

  const said = found && answer(found);
  const apart = found?.tests.flatMap(t => t.results.map((r, n) => ({ t, r, n }))).filter(({ r }) => r.state !== "same") ?? [];
  return (
    <section className="panel" aria-labelledby="recheck">
      <div className="ph"><h2 id="recheck">Recheck</h2><div className="row"><button className="btn sm" disabled={busy} onClick={run}>Check again</button><button className="btn sm" onClick={close}>Close</button></div></div>
      <div className="pb col">
        <p className="lead">Every saved result is calculated again from its stored machine file and compared with the numbers on record. Nothing is saved or changed.</p>
        {busy && <div className="row" role="status"><span className="spin" /> Calculating every saved result again…</div>}
        {problem && <div className="alert err" role="alert">The mix could not be checked. {problem}</div>}
        {found && said && !busy && <>
          {!!found.changed_calculations.length && <div className="alert err" role="alert"><b>The calculation files of this program are not the approved ones,</b> so the answer below proves nothing. Install RAAT-Pack 4 again. Changed or missing: {found.changed_calculations.join(", ")}.</div>}
          <div className={`alert ${found.changed_calculations.length ? "warn" : said.kind}`} role={said.kind === "err" ? "alert" : "status"}><b>{said.text}</b>
            {!!found.results && <span className="from">{count(found.files, "machine file")} and {found.values.toLocaleString("en-US")} numbers looked at, {time(found.at)}. Results from before a correction and from removed files are included.</span>}</div>
          {apart.map(({ t, r, n }) => <Apart key={t.id + n} name={`${t.test}: ${t.label}`} which={which(n, t.results.length, t.removed)} r={r} found={found} />)}
          {!!found.results && <details><summary>Every result that was checked</summary>
            <div className="tw"><table className="t"><thead><tr><th>Test</th><th>Sample or file</th><th>Saved</th><th>By</th><th className="n">Numbers</th><th>Answer</th></tr></thead>
              <tbody>{found.tests.flatMap(t => t.results.map((r, n) => (
                <tr key={t.id + n}><td>{t.test}</td><td>{t.label}<span className="from">{which(n, t.results.length, t.removed)}</span></td><td>{time(r.at)}</td><td>{r.person}</td><td className="n">{r.values.toLocaleString("en-US")}</td>
                  <td className={r.state === "same" || r.state === "close" ? "" : "warntext"}>{STATES[r.state]}{r.error && r.state === "same" && <span className="from">Could not be calculated, then or now</span>}</td></tr>)))}</tbody></table></div></details>}
          <p className="lead small muted">This cannot check what was typed or pasted, such as weights, sizes and air voids, because no machine file has it. Calculated by {found.made_with}, with calculation files {found.calculations}.</p>
        </>}
      </div>
    </section>
  );
}

/** Which result of a file it is, when that is not simply its newest one. */
function which(n: number, of: number, removed: boolean): string {
  return [n < of - 1 && `Earlier result, ${n + 1} of ${of}`, removed && "Removed from the mix"].filter(Boolean).join(". ");
}

/** One result that is not the same, with what is different about it. */
function Apart({ name, which, r, found }: { name: string; which: string; r: Rechecked; found: Found }) {
  const more = r.apart - r.differences.length;
  return (
    <section className="col" aria-label={name + (which && `. ${which}`)}>
      <h3>{name}<span className="from">{[which, `Saved ${time(r.at)} by ${r.person}`].filter(Boolean).join(". ")}</span></h3>
      {r.problems.map(p => <div key={p} className="alert err">{p}</div>)}
      {!!r.differences.length && <>
        <div className="tw"><table className="t"><thead><tr><th>Number</th><th className="n">On record</th><th className="n">Calculated now</th><th className="n">Difference</th></tr></thead>
          <tbody>{r.differences.map(d => <tr key={d.name}><td>{d.name}</td><td className="n">{d.saved}</td><td className="n">{d.now}</td><td className="n">{d.size === null ? "–" : size(d.size)}</td></tr>)}</tbody></table></div>
        <p className="lead small">{more > 0 && `These are the ${r.differences.length} largest differences. There are ${more.toLocaleString("en-US")} more. `}{why(r, found)}</p></>}
    </section>
  );
}

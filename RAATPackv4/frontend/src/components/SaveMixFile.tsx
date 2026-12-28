import { useState } from "react";
import { api } from "../lib/api";

/** Everything about a mix as one file, to open on another computer or to keep. */
export default function SaveMixFile({ mixId, close }: { mixId: string; close: () => void }) {
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState("");
  const [saved, setSaved] = useState<{ name: string; folder: string } | null>(null);

  async function attempt(action: () => Promise<unknown>) {
    setBusy(true); setProblem("");
    try { await action(); } catch (err) { setProblem((err as Error).message); }
    setBusy(false);
  }
  return (
    <section className="panel" aria-labelledby="mixfile">
      <div className="ph"><h2 id="mixfile">Save as one file</h2><button className="btn sm" onClick={close}>Close</button></div>
      <div className="pb col">
        <p className="lead">One file with everything about this mix: its samples, weights, air voids, results, history and the machine files. On another computer with RAAT-Pack 4, choose <b>Open a mix file</b> on the Mixes page.</p>
        <p className="lead small muted">Whoever gets the file can also see the client, the notes, who entered what, and anything that was corrected or removed.</p>
        <div className="row"><button className="btn primary" disabled={busy} onClick={() => { setSaved(null); attempt(async () => setSaved(await api.saveMixFile(mixId))); }}>Save the file</button>{busy && <span className="spin" />}</div>
        {problem && <div className="alert err" role="alert">{problem}</div>}
        <div role="status">{saved && <div className="alert ok row"><span className="wrap">Saved: <b>{saved.name}</b><span className="from">It holds the mix as it is now. Later changes are not in it.</span></span>
          <a className="btn sm plain" href={api.report(saved.name)} download={saved.name}>Download</a>
          <button className="btn sm" disabled={busy} title={saved.folder} onClick={() => attempt(api.openReports)}>Show the folder</button></div>}</div>
      </div>
    </section>
  );
}

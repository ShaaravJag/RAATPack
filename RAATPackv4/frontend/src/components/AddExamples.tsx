import { useState } from "react";
import { api } from "../lib/api";
import useLoad from "../lib/useLoad";
import { useToast } from "./Toast";

/** Offers the example mixes that are not on this computer yet. */
export default function AddExamples({ added }: { added: () => void }) {
  const { data, again } = useLoad(api.examples, "examples");
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState("");
  const say = useToast();
  const missing = data?.filter(m => !m.here) ?? [];
  if (!missing.length) return null;
  async function add() {
    setBusy(true); setProblem("");
    try { await api.addExamples(); say("Example mixes added"); added(); again(); }
    catch (err) { setProblem((err as Error).message); }
    setBusy(false);
  }
  return (
    <section className="col" aria-label="Example mixes">
      <div className="row"><button className="btn" disabled={busy} onClick={add}>{busy && <span className="spin" />}Add the example mixes</button>
        <span className="small muted wrap" role="status">{busy ? "RAAT-Pack is calculating every result. This takes about ten seconds."
          : `To look around first: ${missing.map(m => m.name).join(" and ")}. They are made up, are marked “Example data” everywhere, and stay in this list.`}</span></div>
      {problem && <div className="alert err" role="alert">{problem}</div>}
    </section>
  );
}

import { Link } from "react-router-dom";
import { api } from "../lib/api";
import type { Sample } from "../lib/types";
import useLoad from "../lib/useLoad";
import TestCard from "./TestCard";

/** Every test of a mix, one card for each kind. */
export default function Tests({ mixId, samples }: { mixId: string; samples: Sample[] }) {
  const about = useLoad(api.tests, "tests");
  // Asked again when a sample changes, because a result says so when its sample is no longer the same.
  const key = mixId + JSON.stringify(samples.map(s => [s.id, s.label, s.tab, s.kind, s.air_voids_pct]));
  const runs = useLoad(() => api.runs(mixId), key);
  const problem = about.problem ?? runs.problem;
  const known = about.data?.tests ?? [];
  const shown = known.filter(t => runs.data?.some(r => r.test === t.id));
  return (
    <section className="panel" aria-labelledby="tests">
      <div className="ph"><h2 id="tests">Tests</h2>{!!shown.length && <Link className="btn sm plain" to={`/mix/${mixId}/add-test`}>Add a test</Link>}</div>
      <div className="pb col tests">
        {problem && <div className="alert err" role="alert">The tests could not be opened. {problem}</div>}
        {runs.data && about.data && !shown.length && <div className="empty col center"><span>No tests yet. Load the files from the test machine and say which samples they tested.</span>
          <Link className="btn primary plain" to={`/mix/${mixId}/add-test`}>Add a test</Link></div>}
        {shown.map(t => <TestCard key={t.id} mixId={mixId} test={t} runs={runs.data!.filter(r => r.test === t.id)} samples={samples}
          templates={about.data!.templates.filter(f => f.kind === t.template_kind)} changed={runs.again} />)}
      </div>
    </section>
  );
}

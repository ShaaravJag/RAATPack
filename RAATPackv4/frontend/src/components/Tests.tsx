import { Link } from "react-router-dom";
import { api } from "../lib/api";
import { testedWith, usesDm, usesRun } from "../lib/samples";
import type { Sample } from "../lib/types";
import useLoad from "../lib/useLoad";
import DmCard from "./dm/DmCard";
import TestCard from "./TestCard";

/** Every test of a mix, one card for each kind. With `of`, only the tests on that sample and on what was cut from it. */
export default function Tests({ mixId, samples, of }: { mixId: string; samples: Sample[]; of?: Sample }) {
  const about = useLoad(api.tests, "tests");
  // Asked again when a sample changes, because a result says so when its sample is no longer the same.
  const key = mixId + JSON.stringify(samples.map(s => [s.id, s.label, s.tab, s.kind, s.air_voids_pct, s.gmm]));
  const runs = useLoad(() => api.runs(mixId), key);
  const dms = useLoad(() => api.dms(mixId), key);
  const problem = about.problem ?? runs.problem ?? dms.problem;
  const known = about.data?.tests ?? [], ids = of && testedWith(samples, of);
  const files = runs.data?.filter(r => !ids || usesRun(r, ids)) ?? [], dynamic = dms.data?.filter(d => !ids || usesDm(d, ids)) ?? [];
  const shown = known.filter(t => files.some(r => r.test === t.id));
  const any = !!shown.length || !!dynamic.length;
  return (
    <section className="panel" aria-labelledby="tests">
      <div className="ph"><h2 id="tests">Tests</h2>{any && <div className="row"><Link className="btn sm plain primary" to={`/mix/${mixId}/side-by-side`}>Side by side</Link>
        <Link className="btn sm plain" to={`/mix/${mixId}/add-test`}>Add a test</Link></div>}</div>
      <div className="pb col tests">
        {problem && <div className="alert err" role="alert">The tests could not be opened. {problem}</div>}
        {runs.data && about.data && dms.data && !any && <div className="empty col center"><span>{of ? `No tests on ${of.label} yet.` : "No tests yet."} Load the files from the test machine and say which samples they tested.</span>
          <Link className="btn primary plain" to={`/mix/${mixId}/add-test`}>Add a test</Link></div>}
        {of && files.some(r => r.inputs.samples.length > 1) && <p className="lead">Some of these files tested other samples too, under another wheel. Which sample was under which wheel is not recorded, so the results of every wheel are shown.</p>}
        {shown.map(t => <TestCard key={t.id} mixId={mixId} test={t} runs={files.filter(r => r.test === t.id)} samples={samples}
          templates={about.data!.templates.filter(f => f.kind === t.template_kind)} changed={runs.again} />)}
        {about.data && !!dynamic.length && <DmCard mixId={mixId} about={about.data.dynamic_modulus} tests={dynamic} />}
      </div>
    </section>
  );
}

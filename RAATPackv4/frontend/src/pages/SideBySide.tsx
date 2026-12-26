import { useMemo, useState } from "react";
import { Link, useParams } from "react-router-dom";
import CompareChart from "../components/CompareChart";
import CompareTable from "../components/CompareTable";
import LeaveOut from "../components/LeaveOut";
import RunWarnings from "../components/RunWarnings";
import TrendChart from "../components/TrendChart";
import { useToast } from "../components/Toast";
import { api } from "../lib/api";
import { fitsBeside, nameOf, places } from "../lib/compare";
import type { Compared, Run, SideBySide as Everything, Test } from "../lib/types";
import useDrawings from "../lib/useDrawings";
import useLoad from "../lib/useLoad";

/** Every sample of a mix next to each other, with averages for the ones that were tested in the same way. */
export default function SideBySide() {
  const id = useParams().id!;
  const mix = useLoad(() => api.mix(id), id), about = useLoad(api.tests, "tests"), all = useLoad(() => api.sideBySide(id), id), dms = useLoad(() => api.dms(id), id);
  const problem = mix.problem ?? about.problem ?? all.problem ?? dms.problem;
  const back = <Link className="small" to={`/mix/${id}`}>Back to {mix.data?.name ?? "the mix"}</Link>;
  if (problem) return <div className="page"><div className="alert err col" role="alert"><span>{problem}</span>{back}</div></div>;
  if (!mix.data || !about.data || !all.data || !dms.data) return <div className="page"><div className="row"><span className="spin" /> Opening the samples…</div></div>;
  const tests = all.data.tests.map(t => ({ ...t, about: about.data!.tests.find(a => a.id === t.test)! }));
  return (
    <div className="page">
      <div className="pagehead"><div>{back}<h1>Side by side</h1>
        <p className="small">Samples share an average only when they were tested in the same way. Choose a row to find its curve.</p></div>
        <div className="row">{!!tests.length && <Link className="btn sm plain" to={`/compare?mix=${id}`}>Compare with other mixes</Link>}{(!!tests.length || !!dms.data.length) && <Link className="btn sm plain" to={`/mix/${id}/report`}>Reports</Link>}
        {tests.length > 2 && <nav className="row" aria-label="Tests">{tests.map(t => <button key={t.test} className="btn sm" onClick={() => document.getElementById(`compare-${t.test}`)?.scrollIntoView()}>{t.about.name}</button>)}</nav>}</div></div>
      {!tests.length && !dms.data.length && <div className="empty col center"><span>There is nothing to compare yet. Load the files from the test machine first.</span><Link className="btn primary plain" to={`/mix/${id}/add-test`}>Add a test</Link></div>}
      {tests.map(t => <OneTest key={t.test} mixId={id} test={t.about} compared={t} runs={all.data!.runs.filter(r => r.test === t.test)} set={all.set} />)}
      {!!dms.data.length && <section className="panel" aria-labelledby="compare-dm"><div className="ph"><h2 id="compare-dm">Dynamic Modulus</h2></div>
        <div className="pb col"><p className="lead">Each of these tests already compares its specimens at every temperature and frequency, on its own page.</p>
          <div className="row">{dms.data.map(d => <Link key={d.id} className="btn sm plain" to={`/mix/${id}/dynamic-modulus?test=${d.id}`}>{d.label}</Link>)}</div></div></section>}
    </div>
  );
}

function OneTest({ mixId, test, compared, runs, set }: { mixId: string; test: Test; compared: Everything["tests"][number]; runs: Run[]; set: (all: Everything) => void }) {
  const drawn = useDrawings(mixId, runs);
  const [chosen, setChosen] = useState("");
  const [hidden, setHidden] = useState<Set<string>>(new Set());
  const [asking, setAsking] = useState<Compared | null>(null);
  const [busy, setBusy] = useState(false);
  const say = useToast();
  const at = useMemo(() => places(runs, compared.groups), [runs, compared]);
  const named = (r: Compared) => nameOf(r, runs.find(x => x.id === r.run)!);

  function choose(key: string) {
    setChosen(now => now === key ? "" : key);
    if (hidden.has(key)) setHidden(new Set([...hidden].filter(k => k !== key)));        // a chosen curve can always be seen
  }
  async function leaveOut(reason: string) {
    set(await api.leaveOut(mixId, asking!.run, asking!.wheel, reason));
    say(asking!.left_out ? "Reason saved" : `${named(asking!)} left out of the average`);
    setAsking(null);
  }
  async function putBack(r: Compared) {
    setBusy(true);
    try { set(await api.putBack(mixId, r.run, r.wheel)); say(`${named(r)} is in the average again`); }
    catch (err) { say((err as Error).message, "err"); }
    setBusy(false);
  }
  return (
    <section className="panel" id={`compare-${test.id}`} aria-labelledby={`compare-${test.id}-name`}>
      <div className="ph"><h2 id={`compare-${test.id}-name`}>{test.name} <span className="muted small">{test.standard}</span></h2><Link className="btn sm plain" to={`/mix/${mixId}`} state={{ show: test.id }}>Open the test</Link></div>
      <div className="pb col">
        {runs.filter(r => r.since.length).map(r => <div key={r.id} className="alert warn"><b>{r.label}: </b>{r.since.join(" ")} Open the test to calculate it again.</div>)}
        <RunWarnings test={test} runs={runs} drawn={drawn} edit="on the page of the mix" />
        <div className={"compareview" + (fitsBeside(compared) ? " beside" : "")}>
          <CompareTable mixId={mixId} test={test} columns={compared.columns} groups={compared.groups} runs={runs} drawn={drawn} places={at} chosen={chosen} choose={choose} leaveOut={setAsking} putBack={putBack} busy={busy} />
          <CompareChart test={test} groups={compared.groups} runs={runs} drawn={drawn} places={at} chosen={chosen} hidden={hidden} hide={setHidden} />
        </div>
        <TrendChart test={test} columns={compared.columns} groups={compared.groups} runs={runs} places={at} />
      </div>
      {asking && <LeaveOut name={named(asking)} was={asking.left_out?.reason ?? ""} save={leaveOut} close={() => setAsking(null)} />}
    </section>
  );
}

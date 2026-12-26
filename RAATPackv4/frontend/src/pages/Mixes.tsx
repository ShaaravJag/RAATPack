import { useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import AddExamples from "../components/AddExamples";
import { ExampleTag } from "../components/ExampleBanner";
import MixForm from "../components/MixForm";
import Search from "../components/Search";
import useOpenMixFile from "../components/useOpenMixFile";
import { api } from "../lib/api";
import { day } from "../lib/format";
import type { Found } from "../lib/types";
import useLoad from "../lib/useLoad";

export default function Mixes() {
  const { data: mixes, problem, again } = useLoad(api.mixes, "mixes");
  const [adding, setAdding] = useState(false);
  const [found, setFound] = useState<Found | null>(null);
  const [asked, setAsked] = useSearchParams();                  // the search is in the address, so going back from a sample shows it again
  const text = asked.get("find") ?? "";
  const listed = found && text.trim() ? mixes?.filter(m => found.mixes.includes(m.id)) : mixes;
  const go = useNavigate(), file = useOpenMixFile();

  return (
    <div className="page">
      <div className="pagehead">
        <div><h1>Mixes</h1><p>Everything about a mix is kept in one place: its samples, weights, air voids and test results.</p></div>
        <div className="row">{(mixes?.length ?? 0) > 1 && <Link className="btn plain" to="/compare">Compare mixes</Link>}{file.button}{!adding && <button className="btn primary" onClick={() => setAdding(true)}>New mix</button>}</div>
      </div>
      {file.message}
      {adding && (
        <div className="panel"><div className="ph"><h2>New mix</h2></div><div className="pb">
          <MixForm saveLabel="Create mix" cancel={() => setAdding(false)}
            save={async details => { const mix = await api.createMix(details); go(`/mix/${mix.id}`); }} />
        </div></div>
      )}
      {problem && <div className="alert err col" role="alert"><span>The list could not be opened. {problem}</span>
        <div><button className="btn sm" onClick={again}>Try again</button></div></div>}
      {mixes?.length === 0 && !adding && <div className="empty first col center"><h2>No mixes yet</h2><span>Choose <b>New mix</b> to enter your own, or look around in two example mixes first. The <Link to="/guide">quick guide</Link> shows every step.</span><AddExamples added={again} /></div>}
      {!!mixes?.length && <Search text={text} change={t => setAsked(t ? { find: t } : {}, { replace: true })} found={text.trim() ? found : null} set={setFound} />}
      {listed?.length === 0 && !!mixes?.length && <p className="lead muted" role="status">{found?.samples.length ? "No mix has this in its name, project, client, mix type or binder." : "No mix or sample was found."}</p>}
      {!!listed?.length && (
        <div className="tw"><table className="t">
          <thead><tr><th>Mix</th><th>Project</th><th>Client</th><th className="n">Samples</th><th>Tests run</th><th>Last changed</th></tr></thead>
          <tbody>{listed.map(m => (
            <tr key={m.id}><td><Link to={`/mix/${m.id}`}>{m.name}</Link><ExampleTag said={m.example} /></td><td>{m.project}</td><td>{m.client}</td><td className="n">{m.samples}</td><td className="listed">{m.tests.join(", ") || <span className="muted">None yet</span>}</td><td>{day(m.changed_at)}</td></tr>
          ))}</tbody>
        </table></div>
      )}
      {!!mixes?.length && !adding && <AddExamples added={again} />}
    </div>
  );
}

import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import MixForm from "../components/MixForm";
import { api } from "../lib/api";
import { day } from "../lib/format";
import useLoad from "../lib/useLoad";

export default function Mixes() {
  const { data: mixes, problem, again } = useLoad(api.mixes, "mixes");
  const [adding, setAdding] = useState(false);
  const go = useNavigate();

  return (
    <div className="page">
      <div className="pagehead">
        <div><h1>Mixes</h1><p>Everything about a mix is kept in one place: its samples, weights, air voids and test results.</p></div>
        {!adding && <button className="btn primary" onClick={() => setAdding(true)}>New mix</button>}
      </div>
      {adding && (
        <div className="panel"><div className="ph"><h2>New mix</h2></div><div className="pb">
          <MixForm saveLabel="Create mix" cancel={() => setAdding(false)}
            save={async details => { const mix = await api.createMix(details); go(`/mix/${mix.id}`); }} />
        </div></div>
      )}
      {problem && <div className="alert err col" role="alert"><span>The list could not be opened. {problem}</span>
        <div><button className="btn sm" onClick={again}>Try again</button></div></div>}
      {mixes?.length === 0 && !adding && <div className="empty">No mixes yet. Choose <b>New mix</b> to start.</div>}
      {!!mixes?.length && (
        <div className="tw"><table className="t">
          <thead><tr><th>Mix</th><th>Project</th><th>Client</th><th className="n">Samples</th><th>Last changed</th></tr></thead>
          <tbody>{mixes.map(m => (
            <tr key={m.id}><td><Link to={`/mix/${m.id}`}>{m.name}</Link></td><td>{m.project}</td><td>{m.client}</td><td className="n">{m.samples}</td><td>{day(m.changed_at)}</td></tr>
          ))}</tbody>
        </table></div>
      )}
    </div>
  );
}

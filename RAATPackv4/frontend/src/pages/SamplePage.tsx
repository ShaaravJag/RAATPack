import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import Changes from "../components/Changes";
import EditSample from "../components/EditSample";
import SampleTable from "../components/SampleTable";
import Tests from "../components/Tests";
import { useToast } from "../components/Toast";
import { api } from "../lib/api";
import { shown } from "../lib/format";
import { family } from "../lib/samples";
import type { Sample } from "../lib/types";
import useLoad from "../lib/useLoad";

/** Everything about one sample: its weights, its air voids as compacted and after cutting, every test and every result (SPEC S-7). */
export default function SamplePage() {
  const { id, sampleId } = useParams() as { id: string; sampleId: string };
  const mix = useLoad(() => api.mix(id), id), all = useLoad(() => api.samples(id), id);
  const [editing, setEditing] = useState<Sample | null>(null);
  const say = useToast(), go = useNavigate();
  const problem = mix.problem ?? all.problem;
  const back = <Link className="small" to={`/mix/${id}`}>Back to {mix.data?.name ?? "the mix"}</Link>;
  if (problem) return <div className="page"><div className="alert err col" role="alert"><span>{problem}</span>{back}</div></div>;
  if (!mix.data || !all.data) return <div className="page"><div className="row"><span className="spin" /> Opening the sample…</div></div>;
  const { samples, tabs } = all.data, sample = samples.find(s => s.id === sampleId), tab = tabs.find(t => t.tab === sample?.tab);
  if (!sample || !tab) return <div className="page"><div className="alert info col" role="status"><span>This sample is no longer in the mix. Results that were saved with it are still on the page of the mix.</span>{back}</div></div>;

  const { compacted, cut, related } = family(samples, sample);
  const suggested = samples.find(s => s.id === sample.cut_from_suggested);
  const voids = (of: Sample[]) => of.map(s => <div key={s.id}><b>{s.air_voids_pct === null ? "Blank" : `${shown(s.air_voids_pct, 1)}%`}</b> <span className="muted small">{s.label}</span></div>);
  return (
    <div className="page">
      <div className="pagehead"><div><Link className="small" to={`/mix/${id}?tab=${tab.tab}`}>Back to {mix.data.name}</Link><h1>{sample.label}</h1>
        <p className="small">{sample.kind === "cut" ? "Cut" : "Compacted"} sample, {tab.name}</p></div>
        <button className="btn sm" onClick={() => setEditing(sample)}>Edit {sample.label}</button></div>
      <section className="panel" aria-labelledby="voids">
        <div className="ph"><h2 id="voids">Weights and air voids</h2></div>
        <div className="pb col">
          <dl className="facts">
            <div><dt>Air voids as compacted</dt><dd>{compacted ? voids([compacted]) : <span className="muted">{suggested ? `Not linked yet. It may be cut from ${suggested.label}: choose that with Edit.` : "Not linked to a compacted sample. Choose one with Edit."}</span>}</dd></div>
            <div><dt>Air voids after cutting</dt><dd>{cut.length ? voids(cut) : <span className="muted">No cut sample is linked to it</span>}</dd></div>
          </dl>
          <SampleTable mixId={id} data={{ samples: related, types: related.map(s => ({ tab: s.tab, kind: s.kind, type: s.id, samples: [s.id], with_air_voids: 0, average: null, sd: null })) }} here={sample.id} edit={setEditing} />
          {!!sample.edits.length && <div><h3>Corrected values</h3><Changes edits={sample.edits} /></div>}
        </div>
      </section>
      <Tests mixId={id} samples={samples} of={sample} />
      {editing && <EditSample mixId={id} sample={editing} samples={samples} tab={tab} tabs={tabs} close={() => setEditing(null)}
        saved={(after, removed) => {
          const now = after.samples.find(s => s.id === editing.id) ?? editing;
          setEditing(null); say(`${now.label} ${removed ? "removed" : "saved"}`);
          if (removed && editing.id === sample.id) go(`/mix/${id}?tab=${sample.tab}`); else all.again();
        }} />}
    </div>
  );
}

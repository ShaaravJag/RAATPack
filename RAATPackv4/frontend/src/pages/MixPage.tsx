import { useState } from "react";
import { Link, useParams, useSearchParams } from "react-router-dom";
import EditSample from "../components/EditSample";
import MixForm from "../components/MixForm";
import PasteTable from "../components/PasteTable";
import Recheck from "../components/Recheck";
import SaveMixFile from "../components/SaveMixFile";
import SampleLinks from "../components/SampleLinks";
import SampleTable from "../components/SampleTable";
import SheetTabs from "../components/SheetTabs";
import Tests from "../components/Tests";
import { useToast } from "../components/Toast";
import { api } from "../lib/api";
import { count, day } from "../lib/format";
import type { Sample } from "../lib/types";
import useLoad from "../lib/useLoad";

export default function MixPage() {
  const id = useParams().id!;
  const { data: mix, problem, again } = useLoad(() => api.mix(id), id);
  const samples = useLoad(() => api.samples(id), id);
  const [editing, setEditing] = useState(false);
  const [pasting, setPasting] = useState(false);
  const [filing, setFiling] = useState(false);
  const [checking, setChecking] = useState(false);
  const [correcting, setCorrecting] = useState<Sample | "new" | null>(null);
  const [pasted, setPasted] = useState<{ tab: string; samples: string[] } | null>(null);      // the latest paste, which can be undone
  const [asked, setAsked] = useSearchParams();                  // the open tab is in the address, so it survives a refresh
  const say = useToast();
  const tabs = samples.data?.tabs ?? [];
  const tab = tabs.find(t => t.tab === asked.get("tab")) ?? tabs.find(t => t.samples) ?? tabs[0];
  const here = samples.data && tab && {
    samples: samples.data.samples.filter(s => s.tab === tab.tab), types: samples.data.types.filter(t => t.tab === tab.tab) };

  async function undoPaste() {
    try { await api.removeSamples(id, pasted!.samples); say(`${count(pasted!.samples.length, "sample")} taken out again`); }
    catch (err) { say((err as Error).message, "err"); }
    setPasted(null);
    await samples.again();
  }

  if (problem) return (
    <div className="page"><div className="alert err col" role="alert"><span>{problem}</span><Link to="/">Back to mixes</Link></div></div>
  );
  if (!mix) return <div className="page"><div className="row"><span className="spin" /> Opening the mix…</div></div>;

  const details: [string, string | number | null][] = [
    ["Project", mix.project], ["Client", mix.client], ["Mix type", mix.mix_type], ["Binder", mix.binder],
    ["Maximum specific gravity (Gmm)", mix.gmm], ["Notes", mix.notes],
  ];
  return (
    <div className="page">
      <div className="pagehead">
        <div><Link className="small" to="/">All mixes</Link><h1>{mix.name}</h1>
          <p className="small">Created {day(mix.created_at)} by {mix.created_by}</p></div>
        <div className="row"><button className="btn" aria-expanded={checking} onClick={() => setChecking(!checking)}>Recheck</button>
          <button className="btn" aria-expanded={filing} onClick={() => setFiling(!filing)}>Save as one file</button>
          <Link className="btn plain" to={`/mix/${id}/report`}>Reports</Link></div>
      </div>
      {checking && <Recheck key={id} mixId={id} close={() => setChecking(false)} />}
      {filing && <SaveMixFile mixId={id} close={() => setFiling(false)} />}
      <section className="panel" aria-labelledby="details">
        <div className="ph"><h2 id="details">Mix details</h2>
          {!editing && <button className="btn sm" onClick={() => setEditing(true)}>Edit details</button>}</div>
        <div className="pb">
          {editing
            ? <MixForm mix={mix} saveLabel="Save details" cancel={() => setEditing(false)}
                save={async d => { await api.changeMix(id, d); await again(); setEditing(false); }} />
            : <dl className="facts notes">{details.map(([label, value]) => (
                <div key={label}><dt>{label}</dt><dd>{value === null || value === "" ? <span className="muted">Not entered</span> : value}</dd></div>))}</dl>}
        </div>
      </section>
      <section className="panel" aria-labelledby="samples">
        <div className="ph"><h2 id="samples">Samples</h2>
          {!pasting && !!here?.samples.length && <div className="row"><button className="btn sm" onClick={() => setCorrecting("new")}>Add a sample</button>
            <button className="btn sm" onClick={() => setPasting(true)}>Paste more samples</button></div>}</div>
        <div className="pb col">
          {samples.problem && <div className="alert err" role="alert">The samples could not be opened. {samples.problem}</div>}
          {tab && pasting && <PasteTable mixId={id} tab={tab} cancel={() => setPasting(false)}
            saved={async added => { await samples.again(); setPasted({ tab: tab.tab, samples: added.map(s => s.id) }); setPasting(false); }} />}
          {tab && !pasting && <SheetTabs tabs={tabs} open={tab.tab} choose={t => { setAsked({ tab: t }, { replace: true }); setPasted(null); }} />}
          {tab && here && !pasting && <div id="sheet" role="tabpanel" aria-labelledby={`tab-${tab.tab}`} className="col">
            {pasted?.tab === tab.tab && <div className="alert ok row" role="status"><span>{count(pasted.samples.length, "sample")} saved in {tab.name}.</span>
              <button className="btn sm" onClick={undoPaste}>Undo this paste</button></div>}
            <SampleLinks key={tab.tab} mixId={id} samples={here.samples} saved={async (_, linked) => {
              await samples.again(); say(`${count(linked, "sample")} linked`); document.getElementById("cut")?.focus(); }} />
            {here.samples.length ? <SampleTable mixId={id} data={here} edit={setCorrecting} /> : (
              <div className="empty col center"><span>Nothing in {tab.name} yet. Copy the table from that sheet in Excel and paste it here.</span>
                <div className="row"><button className="btn primary" onClick={() => setPasting(true)}>Paste samples</button>
                  <button className="btn" onClick={() => setCorrecting("new")}>Add a sample</button></div></div>)}
          </div>}
          {tab && correcting && <EditSample mixId={id} sample={correcting === "new" ? null : correcting} samples={samples.data!.samples} tab={tab} tabs={tabs} close={() => setCorrecting(null)}
            saved={(after, removed) => {
              const now = correcting === "new" ? after.samples[after.samples.length - 1] : after.samples.find(s => s.id === correcting.id) ?? correcting;
              samples.again(); setCorrecting(null); setPasted(null);
              say(removed ? `${now.label} removed` : now.tab === tab.tab ? `${now.label} saved` : `${now.label} moved to ${tabs.find(t => t.tab === now.tab)!.name}`);
            }} />}
        </div>
      </section>
      <Tests mixId={id} samples={samples.data?.samples ?? []} />
    </div>
  );
}

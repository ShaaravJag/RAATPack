import { useEffect, useRef, useState } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router-dom";
import Binder from "../components/dm/Binder";
import Curves from "../components/dm/Curves";
import Files from "../components/dm/Files";
import Hirsch from "../components/dm/Hirsch";
import Volumetrics from "../components/dm/Volumetrics";
import Witczak from "../components/dm/Witczak";
import { useToast } from "../components/Toast";
import { api } from "../lib/api";
import type { Step } from "../lib/dm";
import { time } from "../lib/format";
import type { DmShown } from "../lib/types";
import useLoad from "../lib/useLoad";

/** One Dynamic Modulus test, following version 3's steps. Every save calculates all of it again, so nothing on the screen is left over from earlier inputs. */
export default function DynamicModulus() {
  const id = useParams().id!;
  const { data, problem } = useLoad(() => Promise.all([api.mix(id), api.samples(id), api.tests()]), id);
  const [asked, setAsked] = useSearchParams();              // the test is in the address, so it survives a refresh
  const open = asked.get("test") ?? "";
  // The boxes on the screen belong to the test that was opened, also while a new one gets its place in the mix.
  const [now, setNow] = useState<{ opened: string; test: DmShown | null } | null>(null);
  const [gone, setGone] = useState("");
  const [saving, setSaving] = useState(0);
  // The test on the screen, and its last save. An answer that arrives after another test was opened, or the page was left, changes nothing here.
  const current = useRef<{ mix: string; test: DmShown | null; last: Promise<unknown> } | null>(null);
  const say = useToast();
  useEffect(() => {
    const before = current.current;
    if (before?.mix === id && (before.test?.id ?? "") === open) return;            // the first save gave this test its address
    const mine = current.current = { mix: id, test: null as DmShown | null, last: Promise.resolve() };
    setGone("");
    if (!open) return setNow({ opened: "", test: null });
    setNow(null);
    api.dm(id, open).then(test => { if (current.current === mine) { mine.test = test; setNow({ opened: open, test }); } }, err => { if (current.current === mine) setGone(err.message); });
  }, [id, open]);
  useEffect(() => () => { current.current = null; }, []);

  if (problem || gone) return <div className="page"><div className="alert err col" role="alert"><span>{problem || gone}</span><Link to={`/mix/${id}`}>Back to the mix</Link></div></div>;
  if (!data || !now) return <div className="page"><div className="row"><span className="spin" /> Opening…</div></div>;
  const [mix, { samples }, { dynamic_modulus: about }] = data, { test } = now;

  // One save after the other, so a step saved while another is being saved is added to it.
  const save: Step["save"] = (ask, message) => {
    const mine = current.current!;
    const turn = mine.last.then(async () => {
      try {
        const first = !mine.test, saved = mine.test = await ask(mine.test?.id ?? "new");
        if (current.current === mine) { setNow({ opened: now.opened, test: saved }); if (first) setAsked({ test: saved.id }, { replace: true }); }
        say(message);
        return "";
      } catch (err) { return (err as Error).message; } finally { setSaving(n => n - 1); }
    });
    mine.last = turn;
    setSaving(n => n + 1);
    return turn;
  };
  const busy = saving > 0, step = { mixId: id, about, test, busy, save };
  return (
    <div className="page" key={id + now.opened}>
      <div className="pagehead"><div><Link className="small" to={`/mix/${id}`} state={{ show: about.id }}>{mix.name}</Link><h1>{about.name}{test && <span className="muted"> {test.label}</span>}</h1>
        <p>{test ? "Every step you save stays in the mix." : "Nothing is saved yet. The steps can be done in any order, and every step you save stays in the mix."}</p></div></div>
      {!!test?.since.length && <div className="alert warn">{test.since.join(" ")} To use the corrected values, take them over in step 1 and save it again.</div>}
      {test?.differs && <div className="alert err" role="alert">Calculating again from the stored files gives different numbers from the saved ones. Do not report them until the difference is explained.</div>}
      <Volumetrics {...step} samples={samples} />
      <Binder {...step} />
      <Files {...step} />
      <Witczak {...step} />
      <Hirsch {...step} />
      <Curves {...step} />
      {test && <Record mixId={id} test={test} busy={busy} showId={about.id} />}
    </div>
  );
}

/** Every save so far, how the newest result was made, and taking the test out of the mix. */
function Record({ mixId, test, busy, showId }: { mixId: string; test: DmShown; busy: boolean; showId: string }) {
  const [removing, setRemoving] = useState(false);
  const go = useNavigate(), say = useToast();
  async function remove() {
    try { await api.removeDm(mixId, test.id); say(`${test.label} removed`); go(`/mix/${mixId}`, { state: { show: showId } }); }
    catch (err) { say((err as Error).message, "err"); }
  }
  return (
    <section className="panel" aria-labelledby="record"><div className="ph"><h2 id="record">Record</h2></div><div className="pb col">
      <details><summary>Every save so far ({test.results.length})</summary><ul className="changes small">{test.results.map((r, i) => (
        <li key={i}>{r.changed.map(c => `${c.field}: ${c.old ?? "blank"} → ${c.new ?? "blank"}`).join(". ") || "Started"} <span className="muted">{r.person}, {time(r.at)}</span></li>))}</ul></details>
      <details><summary>How the newest result was made</summary><dl className="kv">
        <dt>Program</dt><dd>RAAT-Pack {test.program}</dd><dt>Calculations</dt><dd>{test.calculations}</dd><dt>Made with</dt><dd>{test.made_with}</dd>
        {[...test.inputs.files, ...(test.inputs.hirsch ? [test.inputs.hirsch] : [])].map(f => [<dt key={f.sha256}>{f.name}</dt>, <dd key={f.sha256 + "is"} className="wrap">SHA-256 {f.sha256}</dd>])}</dl></details>
      <div className="row">{removing ? <><span className="small">Take this test out of the mix? The record keeps its files and results.</span><button className="btn" autoFocus disabled={busy} onClick={remove}>Yes, remove it</button><button className="btn" onClick={() => setRemoving(false)}>Keep it</button></>
        : <button className="btn" onClick={() => setRemoving(true)}>Remove this test</button>}</div>
    </div></section>
  );
}

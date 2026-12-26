import { type ReactNode, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { api } from "../lib/api";
import { averaged, keyOf, WHEELS } from "../lib/compare";
import { shown, typedNumber } from "../lib/format";
import type { Dm, DmAbout, ReportFormat, ReportTyped, Run, SavedReport, SideBySide, Test } from "../lib/types";
import useLoad from "../lib/useLoad";

const FORMATS: Record<ReportFormat, string> = { xlsx: "Excel", pdf: "PDF", csv: "CSV", png: "Picture of the charts" };
type MakeProps = { first: string; formats?: ReportFormat[]; make: (format: ReportFormat) => Promise<SavedReport> };
type Shared = { mixId: string; first: string; typed: ReportTyped };

/** Every report of a mix: one for the whole mix, one for each test and one for each master curve. */
export default function Report() {
  const id = useParams().id!;
  const { data, problem } = useLoad(() => Promise.all([api.mix(id), api.tests(), api.sideBySide(id), api.dms(id), api.settings(), api.person()]), id);
  if (problem) return <div className="page"><div className="alert err col" role="alert"><span>{problem}</span><Link to={`/mix/${id}`}>Back to the mix</Link></div></div>;
  if (!data) return <div className="page"><div className="row"><span className="spin" /> Opening the results…</div></div>;
  const [mix, about, side, dms, settings, person] = data;
  return <Cards key={id} mixId={id} name={mix.name} tests={about.tests} side={side} dms={dms} dynamic={about.dynamic_modulus} first={settings.export_format} technician={person.name} />;
}

function Cards({ mixId, name, tests, side, dms, dynamic, first, technician }: {
  mixId: string; name: string; tests: Test[]; side: SideBySide; dms: Dm[]; dynamic: DmAbout; first: string; technician: string;
}) {
  const [typed, setTyped] = useState<ReportTyped>({ date: "", technician });
  const shared = { mixId, first, typed };
  return (
    <div className="page">
      <div className="pagehead"><div><Link className="small" to={`/mix/${mixId}`}>Back to {name}</Link><h1>Reports</h1>
        <p className="small">Every number is the saved result, rounded only for display. A report is saved as a new file each time, with an ID of its own. Excel and PDF reports end with audit pages that trace every number to its machine file.</p></div></div>
      <section className="panel" aria-labelledby="typed"><div className="ph"><h2 id="typed">At the top of each report</h2></div><div className="pb grid3">
        <label className="f"><span>Date tested</span><input className="i" maxLength={100} value={typed.date} onChange={e => setTyped({ ...typed, date: e.target.value })} /></label>
        <label className="f"><span>Technician</span><input className="i" maxLength={100} value={typed.technician} onChange={e => setTyped({ ...typed, technician: e.target.value })} /></label></div></section>
      <Card id="whole" title="The whole mix" about="Samples, air voids, every test and the averages together. This report is new in v4.">
        <Make first={first} formats={["xlsx", "pdf"]} make={format => api.mixReport(mixId, { ...typed, format })} /></Card>
      {side.tests.map(t => <TestReport key={t.test} {...shared} test={tests.find(a => a.id === t.test)!} compared={t} runs={side.runs} />)}
      {!!dms.length && <CurveReport {...shared} dms={dms} about={dynamic} />}
    </div>
  );
}

function Card({ id, title, standard, about, children }: { id: string; title: string; standard?: string; about: string; children: ReactNode }) {
  return <section className="panel" aria-labelledby={`report-${id}`}><div className="ph"><h2 id={`report-${id}`}>{title} {standard && <span className="muted small">{standard}</span>}</h2></div>
    <div className="pb col"><p className="lead small muted">{about}</p>{children}</div></section>;
}

/** One button for each kind of file, and the file that was made last. */
function Make({ first, formats = ["xlsx", "pdf", "csv", "png"], make }: MakeProps) {
  const [busy, setBusy] = useState(false);
  const [saved, setSaved] = useState<SavedReport | null>(null);
  const [problem, setProblem] = useState("");
  async function attempt(work: () => Promise<unknown>) {
    setBusy(true); setProblem("");
    try { await work(); } catch (err) { setProblem((err as Error).message); }
    setBusy(false);
  }
  const main = formats.find(f => f === first) ?? formats[0];
  return (
    <div className="col">
      <div className="row"><span className="small">Make a report:</span>{formats.map(f => (
        <button key={f} className={"btn" + (f === main ? " primary" : "")} disabled={busy} onClick={() => { setSaved(null); attempt(async () => setSaved(await make(f))); }}>{FORMATS[f]}</button>))}
        {busy && <span className="spin" />}</div>
      {problem && <div className="alert err" role="alert">{problem}</div>}
      <div role="status">{saved && <div className="alert ok row"><span className="wrap">Saved: <b>{saved.name}</b><span className="from">Report ID {saved.id}. {/\.(xlsx|pdf)$/.test(saved.name) ? "The audit pages are at the end."
          : `This kind of file has no audit pages. They are in the Excel or PDF report of the same samples, whose ID also ends with ${saved.id.slice(-6)}.`}</span></span>
        <button className="btn sm" disabled={busy} onClick={() => attempt(() => api.openReport(saved.name))}>Open</button>
        <a className="btn sm plain" href={api.report(saved.name)} download={saved.name}>Download</a>
        <button className="btn sm" disabled={busy} title={saved.folder} onClick={() => attempt(api.openReports)}>Show all reports</button></div>}</div>
    </div>
  );
}

/** The samples of one test, in the groups that share an average. A test whose report is about one file has a single choice. */
function TestReport({ mixId, first, typed, test, compared, runs }: Shared & { test: Test; compared: SideBySide["tests"][number]; runs: Run[] }) {
  const groups = compared.groups.map(g => ({ ...g, runs: [...new Set(g.rows.map(r => r.run))].map(id => runs.find(r => r.id === id)!) }));
  const all = groups.flatMap(g => g.runs);
  const [chosen, setChosen] = useState(() => (test.one_file ? [all.find(r => !r.error) ?? all[0]] : all).map(r => r.id));
  const [limit, setLimit] = useState("");
  const main = compared.columns[0];
  const pick = (id: string) => setChosen(now => test.one_file ? [id] : now.includes(id) ? now.filter(x => x !== id) : [...now, id]);
  async function make(format: ReportFormat) {
    const criteria = typedNumber(limit);
    if (criteria === undefined) throw new Error(`${test.criteria} should be a number or blank.`);
    return api.testReport(mixId, { ...typed, test: test.id, runs: chosen, format, criteria });
  }
  return (
    <Card id={test.id} title={test.name} standard={test.standard} about={test.one_file ? "This report is about one file, as in version 3." : "Choose the samples for the report. One that was left out of the average is listed apart from it, with the reason."}>
      {groups.map((g, at) => <fieldset className="kinds" key={at}><legend>{g.name}</legend>
        {!test.one_file && groups.length > 1 && <div><button className="btn sm" onClick={() => setChosen(g.runs.map(r => r.id))} aria-label={`Only these: ${g.name}`}>Only these</button></div>}
        <div className="reportpick">{g.runs.map(r => {
          const rows = g.rows.filter(row => row.run === r.id), out = rows.filter(row => row.left_out);
          return <label key={r.id}><input type={test.one_file ? "radio" : "checkbox"} name={`report-${test.id}`} checked={chosen.includes(r.id)} onChange={() => pick(r.id)} />
            <span><b>{r.label}</b>
              {r.error ? <span className="from needs">could not be calculated</span> : rows.map(row => <span className="from" key={keyOf(row)}>{row.wheel ? `${WHEELS[row.wheel]} wheel` : main.label}: {averaged(row.values[main.key], main)}
                {row.wheel && typeof row.values[main.key] === "number" && ` mm${row.estimated ? ", estimated beyond the test" : ""}`}</span>)}
              <span className="from">Air voids: {r.inputs.air_voids.pct === null ? "not entered" : `${shown(r.inputs.air_voids.pct, 1)}%`}</span>
              {!!out.length && <span className="from needs">{out.some(row => row.wheel) ? `${out.map(row => WHEELS[row.wheel]).join(" and ")} wheel left out of the average` : "left out of the average"}</span>}
              {r.too_low && <span className="from needs">an estimated rut is lower than what was already measured</span>}
              {!!r.since.length && <span className="from needs">its sample has changed since this result</span>}</span></label>;
        })}</div></fieldset>)}
      {groups.filter(g => g.rows.some(r => !r.left_out && chosen.includes(r.run))).length > 1 && <p className="lead small">Samples from more than one of these groups are chosen. They were not tested in the same way, so this report will have no average.</p>}
      {test.criteria && <label className="f half"><span>{test.criteria} (optional)</span><input className="i num" inputMode="decimal" value={limit} onChange={e => setLimit(e.target.value)} /></label>}
      <Make first={first} make={make} />
    </Card>
  );
}

function CurveReport({ mixId, first, typed, dms, about }: Shared & { dms: Dm[]; about: DmAbout }) {
  const [test, setTest] = useState(dms[0].id);
  const one = dms.find(d => d.id === test)!, curves = Object.keys(one.values.curves);
  const [asked, setCurve] = useState("");
  const curve = curves.includes(asked) ? asked : curves[0];
  return (
    <Card id="dm" title={about.name} standard={about.standard} about="This report is about one master curve, as in version 3. The report of the whole mix has them all.">
      <div className="grid3">
        <label className="f"><span>Test</span><select className="i" value={test} onChange={e => setTest(e.target.value)}>{dms.map(d => <option key={d.id} value={d.id}>{d.label}</option>)}</select></label>
        {!!curves.length && <label className="f"><span>Master curve</span><select className="i" value={curve} onChange={e => setCurve(e.target.value)}>{curves.map(c => <option key={c} value={c}>{about.curves[c]}</option>)}</select></label>}</div>
      {curves.length ? <Make key={test + curve} first={first} make={format => api.curveReport(mixId, { ...typed, test, curve, format })} />
        : <p className="lead">This test has no master curve yet. <Link to={`/mix/${mixId}/dynamic-modulus?test=${test}`}>Open the test</Link></p>}
    </Card>
  );
}

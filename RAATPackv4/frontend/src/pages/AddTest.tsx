import { useEffect, useRef, useState } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router-dom";
import Chart from "../components/Chart";
import FileDrop from "../components/FileDrop";
import MatchFiles, { type Waiting } from "../components/MatchFiles";
import { useToast } from "../components/Toast";
import { api } from "../lib/api";
import { count, typedNumber } from "../lib/format";
import type { Entered, Run, Sample, Test } from "../lib/types";
import useLoad from "../lib/useLoad";

/** Load machine files for one test, see how each was read, say which sample it tested, then save. Nothing is saved before that. */
export default function AddTest() {
  const id = useParams().id!;
  const { data, problem } = useLoad(() => Promise.all([api.mix(id), api.samples(id), api.tests(), api.runs(id)]), id);
  const [asked, setAsked] = useSearchParams();
  if (problem) return <div className="page"><div className="alert err col" role="alert"><span>{problem}</span><Link to={`/mix/${id}`}>Back to the mix</Link></div></div>;
  if (!data) return <div className="page"><div className="row"><span className="spin" /> Opening…</div></div>;
  const [mix, { samples }, { tests, templates }, runs] = data;
  const test = tests.find(t => t.id === asked.get("test"));
  return (
    <div className="page">
      <div className="pagehead"><div><Link className="small" to={`/mix/${id}`}>{mix.name}</Link><h1>Add a test</h1></div></div>
      <section className="panel" aria-labelledby="which"><div className="ph"><h2 id="which">Which test?</h2></div>
        <div className="pb"><div className="row" role="radiogroup" aria-labelledby="which">{tests.map(t => (
          <label className="pick" key={t.id}><input type="radio" name="test" checked={t === test} onChange={() => setAsked({ test: t.id }, { replace: true })} />
            <span><b>{t.name}</b><span className="from">{t.standard}</span></span></label>))}</div></div></section>
      {test && <Files key={test.id} mixId={id} test={test} templates={templates.filter(t => t.kind === test.template_kind)} samples={samples} runs={runs.filter(r => r.test === test.id)} />}
    </div>
  );
}

function Files({ mixId, test, templates, samples, runs }: { mixId: string; test: Test; templates: { id: string; name: string }[]; samples: Sample[]; runs: Run[] }) {
  // The template this mix last used for the test. Otherwise the engineer chooses: the wrong one can read a file without any error.
  const last = runs[runs.length - 1]?.inputs.template?.id;
  const [template, setTemplate] = useState(templates.some(t => t.id === last) ? last! : "");
  const [rows, setRows] = useState<Waiting[]>([]);
  const [skipped, setSkipped] = useState<string[]>([]);
  const [problem, setProblem] = useState("");
  const [busy, setBusy] = useState(false);
  const latest = useRef(0);
  const go = useNavigate();
  const say = useToast();

  async function read(waiting: Waiting[], using: string) {
    const request = ++latest.current;
    setProblem(""); setTemplate(using); setRows(waiting.map(r => ({ ...r, read: null })));
    if (!waiting.length || !using) return;
    try {
      const found = await api.previewFiles(mixId, test.id, using, waiting.map(r => r.file));
      if (request !== latest.current) return;               // an older answer never replaces a newer one
      // What was typed or chosen while the files were being read is kept.
      setRows(now => now.map((r, i) => ({ ...r, read: found[i], sample: r.answered ? r.sample : found[i].sample ?? "", answered: true })));
    } catch (err) { if (request === latest.current) setProblem((err as Error).message); }
  }
  useEffect(() => () => { latest.current++; }, []);

  const change = (at: number, to: Partial<Waiting>) => setRows(now => now.map((r, i) => i === at ? { ...r, ...to } : r));
  const labelOf = (sample: string) => samples.find(s => s.id === sample)?.label;
  const unread = rows.filter(r => r.read?.problem);
  const doubtful = rows.filter(r => r.read?.warning && !r.read.problem);
  const used = [...rows.map(r => r.sample), ...runs.flatMap(r => r.inputs.samples.map(s => s.id))].filter(Boolean);
  const twice = [...new Set(rows.map(r => r.sample).filter(s => s && used.filter(u => u === s).length > 1))];
  const unusual = rows.map(r => samples.find(s => s.id === r.sample)).filter(s => s && s.kind !== test.usually);

  async function save() {
    const entered: Entered[] = [];
    for (const r of rows) {
      const airVoids = r.sample ? null : typedNumber(r.airVoids);
      if (airVoids === undefined) return setProblem(`The air voids for ${r.file.name} should be a number or blank.`);
      const dimensions: Entered["dimensions"] = {};
      for (const d of test.dimensions) {
        const value = typedNumber(r.dimensions[d.key] ?? "");
        if (value === undefined) return setProblem(`${d.label} for ${r.file.name} should be a number.`);
        if (value === null && d.required) return setProblem(`Enter ${d.label} for ${r.file.name}.`);
        dimensions[d.key] = value;
      }
      entered.push({ sample: r.sample || null, air_voids_pct: airVoids, dimensions });
    }
    setBusy(true); setProblem("");
    try {
      await api.loadFiles(mixId, test.id, template, rows.map(r => r.file), entered);
      say(`${count(rows.length, "file")} saved`);
      go(`/mix/${mixId}`, { state: { show: test.id } });
    } catch (err) { setProblem((err as Error).message); setBusy(false); }
  }

  const drawn = rows.filter(r => r.read && !r.read.problem).map(r => ({ name: labelOf(r.sample) ?? r.file.name, x: r.read!.x, y: r.read!.y, style: "line" }));
  return (
    <section className="panel" aria-labelledby="files"><div className="ph"><h2 id="files">{test.name} files</h2></div>
      <div className="pb col">
        <label className="f templatechoice"><span>File template: where the readings are in the file, and their units</span>
          <select className="i" aria-label="File template" value={template} onChange={e => read(rows, e.target.value)}>
            {!template && <option value="">Choose a template</option>}
            {([[`Named for ${test.name}`, true], ["Others", false]] as const).map(([name, is]) => <optgroup key={name} label={name}>
              {templates.filter(t => test.templates.includes(t.id) === is).map(t => <option key={t.id} value={t.id}>{t.name}</option>)}</optgroup>)}</select></label>
        <p className="small muted lead">If none of them fits your files, copy the closest one and correct it in <Link to="/templates">File templates</Link>. {test.about}</p>
        <FileDrop accept=".xlsx,.csv,.dat" disabled={busy || !template} label={template ? "Drop machine files here" : "Choose a template first, then drop machine files here"} onIgnored={setSkipped}
          onFiles={files => read([...rows, ...files.map(file => ({ file, read: null, answered: false, sample: "", airVoids: "", dimensions: {} }))], template)} />
        {!!skipped.length && <div className="alert info" role="status">Left out, because Excel or the computer made {skipped.length === 1 ? "it" : "them"} and there is no data inside: {skipped.join(", ")}.</div>}
        {!!rows.length && <>
          <MatchFiles test={test} rows={rows} samples={samples} change={change} remove={at => read(rows.filter((_, i) => i !== at), template)} />
          {!!unread.length && <div className="alert err" role="alert">{unread.length === 1 ? `${unread[0].file.name} cannot be loaded` : `${count(unread.length, "file")} cannot be loaded`} as
            {unread.length === 1 ? " it is" : " they are"}. Choose another file template, or take {unread.length === 1 ? "it" : "them"} out of the list.</div>}
          {!!doubtful.length && <div className="alert warn" role="alert"><b>Check the file template for {doubtful.map(r => r.file.name).join(", ")}. </b>{doubtful[0].read!.warning}</div>}
          {!!twice.length && <div className="alert warn">{twice.map(labelOf).join(", ")} {twice.length === 1 ? "is" : "are"} used for more than one {test.name} file. Check that this is right.</div>}
          {!!unusual.length && <div className="alert warn">{test.name} is usually run on {test.usually} samples. {unusual.map(s => `${s!.label} is ${s!.kind}`).join(", ")}.</div>}
          {!!drawn.length && <><p className="small lead">Check the largest readings above and each curve below. The wrong template can read a file without any error. Nothing is saved yet.</p>
            <Chart series={unique(drawn)} xLabel={test.x_label} yLabel={test.y_label} logX={test.id === "beam"} logY={test.id === "beam"} height={340} /></>}
        </>}
        {problem && <div className="alert err" role="alert">{problem}</div>}
        <div className="row"><button className="btn primary" disabled={busy || !rows.length || rows.some(r => !r.read || r.read.problem)} onClick={save}>Save {count(rows.length, "file")}</button>
          <Link className="btn plain" to={`/mix/${mixId}`}>Cancel</Link></div>
      </div></section>
  );
}

/** Two curves never share a name in the legend. */
function unique<T extends { name: string }>(lines: T[]): T[] {
  return lines.map((l, i) => { const before = lines.slice(0, i).filter(o => o.name === l.name).length; return before ? { ...l, name: `${l.name} (${before + 1})` } : l; });
}

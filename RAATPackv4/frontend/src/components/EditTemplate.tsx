import { useEffect, useRef, useState } from "react";
import { api } from "../lib/api";
import { typedNumber } from "../lib/format";
import type { Correct, Template, TemplateKind, TemplateTry } from "../lib/types";
import Chart from "./Chart";
import FileDrop from "./FileDrop";

/** What version 2 really does for each combination of its three settings. Two combinations do nothing at all, and two pairs do the same. */
const EFFECTS: [string, Correct][] = [
  ["No correction", { offset_start: 0, negative: 0, offset_end: 0 }],
  ["Change sign", { offset_start: 0, negative: 1, offset_end: 0 }],
  ["Start at zero", { offset_start: 1, negative: 0, offset_end: 0 }],
  ["Start at zero, change sign", { offset_start: 1, negative: 1, offset_end: 0 }],
  ["End at zero and change the sign", { offset_start: 0, negative: 1, offset_end: 1 }],
];
const effectOf = (c?: Correct) => !c ? 0 : c.offset_start ? (c.offset_end ? 0 : c.negative ? 3 : 2) : c.offset_end ? 4 : c.negative ? 1 : 0;
const BETWEEN: [string, string][] = [[",", "Comma"], ["\t", "Tab"], [";", "Semicolon"], [" ", "Space"]];
type Numbers = "data_start" | "data_end" | "sheet";

/** Correct a template while looking at a real file and at what is read from it. */
export default function EditTemplate({ start, kinds, saved, close }: { start: Template; kinds: Record<string, TemplateKind>; saved: (name: string) => Promise<void>; close: () => void }) {
  const about = kinds[start.kind];
  const [t, setT] = useState(start);
  const [typed, setTyped] = useState<Record<string, string>>(() => ({
    ...Object.fromEntries(Object.keys(about.columns).map(k => [`columns.${k}`, String(start.columns[k] ?? "")])),
    data_start: String(start.data_start ?? ""), data_end: String(start.data_end ?? ""), sheet: String(start.sheet ?? "") }));
  const [file, setFile] = useState<File | null>(null);
  const [found, setFound] = useState<TemplateTry | null>(null);
  const [wrong, setWrong] = useState("");                 // why this template cannot be tried yet
  const [problem, setProblem] = useState("");
  const [busy, setBusy] = useState(false);
  const latest = useRef(0);

  const type = (key: string, text: string, put: (value: number | null) => Partial<Template>) => {
    setTyped(now => ({ ...now, [key]: text }));
    const value = typedNumber(text);
    setT(now => ({ ...now, ...put(value === undefined ? NaN : value) }));
  };
  const number = (key: Numbers, label: string) => (
    <label className="f"><span>{label}</span><input className="i num" inputMode="numeric" value={typed[key]} onChange={e => type(key, e.target.value, value => ({ [key]: value }))} /></label>);

  useEffect(() => {
    if (!file) return;
    const request = ++latest.current;
    const wait = setTimeout(() => api.tryTemplate(t, file).then(
      answer => { if (request === latest.current) { setFound(answer); setWrong(""); } },
      err => { if (request === latest.current) { setFound(null); setWrong(err.message); } }), 200);
    return () => clearTimeout(wait);
  }, [t, file]);

  async function save() {
    setBusy(true); setProblem("");
    try { await api.saveTemplate(t); await saved(t.name.trim()); }
    catch (err) { setProblem((err as Error).message); setBusy(false); }
  }
  const from = t.data_start ?? 1;
  const reads = new Set(Object.values(t.columns));
  const wide = Math.max(0, ...(found?.rows ?? []).map(r => r.length));
  return (
    <div className="page">
      <div className="pagehead"><div><button className="link small" onClick={close}>File templates</button><h1>{start.id ? `Edit ${start.name}` : "Copy a template"}</h1><p>{about.name}, for {about.tests}.</p></div></div>
      <div className="grid2 templategrid">
        <section className="panel" aria-label="Template"><div className="pb col">
          <label className="f"><span>Name</span><input className="i" autoFocus value={t.name} onChange={e => setT(now => ({ ...now, name: e.target.value }))} /></label>
          <div className="grid4">{number("data_start", "First row of readings")}{number("data_end", "Last row (blank: to the end)")}{number("sheet", "Sheet in the workbook")}
            <label className="f"><span>Between columns in a .csv</span><select className="i" aria-label="Between columns in a .csv" value={t.delimiter} onChange={e => setT(now => ({ ...now, delimiter: e.target.value }))}>
              {!BETWEEN.some(([sign]) => sign === t.delimiter) && <option value={t.delimiter}>{t.delimiter}</option>}{BETWEEN.map(([sign, label]) => <option key={sign} value={sign}>{label}</option>)}</select></label></div>
          <div className="tw"><table className="t"><thead><tr><th>Reading</th><th>Column</th><th>Units</th>{!!Object.keys(about.corrections).length && <th>Correction</th>}</tr></thead>
            <tbody>{Object.entries(about.columns).map(([key, label]) => {
              const fix = Object.entries(about.corrections).find(([, changes]) => changes === label)?.[0];
              return <tr key={key}><th scope="row">{label}</th>
                <td><input className="i num short" inputMode="numeric" aria-label={`${label} column`} value={typed[`columns.${key}`]} onChange={e => type(`columns.${key}`, e.target.value, value => ({ columns: { ...t.columns, [key]: value } }))} /></td>
                <td>{about.units[key] ? <select className="i" aria-label={`${label} units`} value={t.units[key]} onChange={e => setT(now => ({ ...now, units: { ...now.units, [key]: e.target.value } }))}>
                  {!about.units[key].includes(t.units[key]) && <option value={t.units[key]}>{t.units[key]}</option>}{about.units[key].map(u => <option key={u}>{u}</option>)}</select> : "–"}</td>
                {fix && <td><select className="i" aria-label={`${label} correction`} value={effectOf(t.transforms[fix])} onChange={e => setT(now => ({ ...now, transforms: { ...now.transforms, [fix]: EFFECTS[Number(e.target.value)][1] } }))}>
                  {EFFECTS.map(([name], i) => <option key={name} value={i}>{name}</option>)}</select></td>}</tr>;
            })}</tbody></table></div>
          {problem && <div className="alert err" role="alert">{problem}</div>}
          <div className="row"><button className="btn primary" disabled={busy} onClick={save}>Save template</button><button className="btn" onClick={close}>Cancel</button></div>
        </div></section>
        <section className="panel" aria-label="Try it on a file"><div className="pb col">
          <h2>Try it on a file</h2>
          <FileDrop multiple={false} accept=".xlsx,.csv" label={file ? `Trying ${file.name}. Drop another file to change it` : "Drop one machine file here"} onFiles={files => setFile(files[0])} />
          {wrong && <div className="alert err" role="alert">{wrong}</div>}
          {found && <>
            {found.problem ? <div className="alert err" role="alert">{found.problem}</div> : <>
              <div className="alert ok" role="status">{found.readings.toLocaleString("en-US")} readings. Check the curve and the largest values.</div>
              <div className="tw"><table className="t" aria-label="What is read"><thead><tr><th>Reading</th><th className="n">First</th><th className="n">Smallest</th><th className="n">Largest</th></tr></thead>
                <tbody>{found.columns.map(c => <tr key={c.name}><th scope="row">{c.name}</th>{[c.first, c.smallest, c.largest].map((v, i) => <td key={i} className="n">{Number(v.toPrecision(6))}</td>)}</tr>)}</tbody></table></div>
              <Chart series={[{ name: file!.name, x: found.x, y: found.y, style: "line" }]} xLabel={found.x_label} yLabel={found.y_label} logX={start.kind === "beam"} logY={start.kind === "beam"} height={320} example={found.example} /></>}
            {!!found.rows.length && <><p className="small lead">The first rows of the file{found.sheets.length > 1 && `, which has the sheets ${found.sheets.join(", ")}`}. Rows and columns that are not read are faded.</p>
              <div className="tw readings"><table className="t" aria-label="First rows of the file"><thead><tr><th className="n">Row</th>{Array.from({ length: wide }, (_, i) => <th key={i} className="n">Column {i + 1}</th>)}</tr></thead>
                <tbody>{found.rows.map((r, i) => <tr key={i}><td className="n">{i + 1}</td>{Array.from({ length: wide }, (_, j) => <td key={j} className={"n cell" + (i + 1 >= from && reads.has(j + 1) ? "" : " unusedcell")}>{r[j]}</td>)}</tr>)}</tbody></table></div></>}
          </>}
        </div></section>
      </div>
    </div>
  );
}

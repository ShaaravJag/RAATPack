import { useEffect, useState } from "react";
import { api } from "../../lib/api";
import type { Step } from "../../lib/dm";
import { typedNumber } from "../../lib/format";
import type { DmAbout, DmBinder } from "../../lib/types";
import Chart from "../Chart";
import StepPanel, { Facts, SaveStep } from "./StepPanel";

const text = (values: (number | null)[]) => values.map(v => v === null ? "" : String(v));
const blank = (rows: string[][]) => rows.filter(r => r.some(v => v.trim()));

/** Step 2: the binder, entered in any of version 3's five ways. All of them give its A and VTS. */
export default function Binder({ mixId, about, test, busy, save }: Step & { about: DmAbout }) {
  const before = test?.inputs.binder, tests = about.binder_tests;
  const empty = (method: string) => [1, 2, 3].map(() => tests[method].columns.map(() => ""));
  const [method, setMethod] = useState(before?.method ?? "pg");
  const [grade, setGrade] = useState(before?.grade ?? "");
  const [hint, setHint] = useState("");                     // the grade in the mix details
  const [rows, setRows] = useState<Record<string, string[][]>>(() => Object.fromEntries(Object.keys(tests).map(m => [m, before?.method === m ? before.rows!.map(text) : empty(m)])));
  const [byHand, setByHand] = useState(() => before?.method === "manual" ? text([before.A!, before.VTS!]) : ["", ""]);
  const [problem, setProblem] = useState("");
  useEffect(() => {
    if (before) return;
    let current = true;
    api.dmKnown(mixId, []).then(k => { if (current && k.grade) { setHint(String(k.grade.value)); setGrade(now => now || String(k.grade.value)); } }, () => {});
    return () => { current = false; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [mixId]);

  const entered: DmBinder = method === "pg" ? { method, grade } : method === "manual" ? { method, A: typedNumber(byHand[0]), VTS: typedNumber(byHand[1]) }
    : { method, rows: blank(rows[method]).map(r => r.map(typedNumber) as (number | null)[]) };
  const started = method === "pg" ? !!grade && grade !== hint : method === "manual" ? byHand.some(Boolean) : !!blank(rows[method]).length;
  const unsaved = before ? JSON.stringify(entered) !== JSON.stringify(before) : started;

  async function submit() {
    if ((method === "manual" ? [entered.A, entered.VTS] : entered.rows?.flat() ?? []).includes(undefined)) return setProblem("The binder values should be numbers.");
    setProblem(await save(at => api.changeDm(mixId, at, { binder: entered }), "Binder saved"));
  }

  const b = test?.values.binder;
  return (
    <StepPanel n={2} title="Binder" optional="Needed for VTS shifting, Witczak and Hirsch VT shifting">
      <div className="row" role="radiogroup" aria-label="How the binder is entered">{[["pg", "Grade"], ...Object.entries(tests).map(([m, t]) => [m, t.name]), ["manual", "A and VTS by hand"]].map(([m, name]) => (
        <label className="pick" key={m}><input type="radio" name="binder" checked={method === m} onChange={() => { setMethod(m); setProblem(""); }} /><b>{name}</b></label>))}</div>
      {method === "pg" && <label className="f templatechoice"><span>Binder grade: A and VTS from the table in NCHRP 1-37A</span>
        <select className="i" aria-label="Binder grade" value={grade} onChange={e => setGrade(e.target.value)}><option value="">Choose a grade</option>{about.grades.map(g => <option key={g}>{g}</option>)}</select>
        {!!hint && grade === hint && <span className="from">From the mix details</span>}</label>}
      {tests[method] && <><div className="tw binderrows"><table className="t" aria-label={`${tests[method].name} readings`}><thead><tr>{tests[method].columns.map(c => <th key={c}>{c}</th>)}</tr></thead>
        <tbody>{rows[method].map((r, i) => <tr key={i}>{r.map((v, j) => <td key={j}><input className="i num" inputMode="decimal" aria-label={`${tests[method].columns[j]}, row ${i + 1}`} value={v}
          onChange={e => setRows(now => ({ ...now, [method]: now[method].map((row, at) => at === i ? row.map((x, k) => k === j ? e.target.value : x) : row) }))} /></td>)}</tr>)}</tbody></table></div>
        <div><button className="btn sm" onClick={() => setRows(now => ({ ...now, [method]: [...now[method], tests[method].columns.map(() => "")] }))}>Add a row</button></div></>}
      {method === "manual" && <div className="grid4">{["A", "VTS"].map((k, i) => <label className="f" key={k}><span>{k}</span><input className="i num" inputMode="decimal" value={byHand[i]} onChange={e => setByHand(now => now.map((v, at) => at === i ? e.target.value : v))} /></label>)}</div>}
      <SaveStep label="Save the binder" busy={busy} unsaved={unsaved} problem={problem} save={submit} />
      {b && <Facts label="Binder results" facts={[["A", b.A.toFixed(4)], ["VTS", b.VTS.toFixed(4)], ...(b.rsq === null ? [] : [["R²", b.rsq.toFixed(4)] as [string, string]]), ["Source", before!.method === "pg" ? `${before!.grade}, ${b.source}` : b.source]]} />}
      {b && !!b.log_temp.length && <Chart height={260} series={[{ name: "Readings", x: b.log_temp, y: b.loglog_visc, style: "marker" }, { name: "Fit", x: b.log_temp, y: b.log_temp.map(x => b.A + b.VTS * x), style: "dashed" }]} xLabel="log temperature (°R)" yLabel="log log viscosity (cP)" />}
    </StepPanel>
  );
}

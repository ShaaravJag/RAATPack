import { useState } from "react";
import { api } from "../../lib/api";
import { places, rowsOf, SPECIMENS, specimenName, type Step } from "../../lib/dm";
import { shown, typedNumber } from "../../lib/format";
import type { DmAbout } from "../../lib/types";
import Chart from "../Chart";
import FileDrop from "../FileDrop";
import StepPanel, { SaveStep } from "./StepPanel";

/** Step 3: the AMPT summary files, the specimen and temperature each one is for, and the averages they give. */
export default function Files({ mixId, about, test, busy, save }: Step & { about: DmAbout }) {
  const [edits, setEdits] = useState<Record<string, { specimen?: string; temp?: string }>>({});     // what was changed on the screen and is not saved yet
  const [skipped, setSkipped] = useState<string[]>([]);
  const [refused, setRefused] = useState<string[]>([]);
  const [problem, setProblem] = useState("");
  const [view, setView] = useState<number | null>(null);    // null is the average
  const inputs = test?.inputs, facts = test?.values.files ?? {}, name = (n: number) => specimenName(inputs, n);

  const rows = (inputs?.files ?? []).map(f => {
    const suggested = test!.suggested[f.sha256], edit = edits[f.sha256];
    const specimen = edit?.specimen ?? String(f.specimen ?? suggested?.specimen ?? ""), temp = edit?.temp ?? shown(f.temp_c ?? suggested?.temp_c, 0);
    return { ...f, specimen, temp, guessed: !!suggested && !edit && !!suggested.specimen, unsaved: (specimen === "" ? null : Number(specimen)) !== f.specimen || (!!Number(specimen) && typedNumber(temp) !== f.temp_c) };
  });
  const grid = places(rows.map(r => ({ name: r.name, specimen: Number(r.specimen), temp: typedNumber(r.temp) })));
  const change = (sha256: string, to: { specimen?: string; temp?: string }) => setEdits(now => ({ ...now, [sha256]: { ...now[sha256], ...to } }));

  async function add(files: File[]) {
    setRefused([]);
    setProblem(await save(async at => { const now = await api.addDmFiles(mixId, at, files); setRefused(now.problems ?? []); return now; }, "Files added"));
  }
  async function submit() {
    const wrong = rows.find(r => Number(r.specimen) && typeof typedNumber(r.temp) !== "number");
    if (wrong) return setProblem(`Enter the target temperature for ${wrong.name}, in °C.`);
    const why = await save(at => api.changeDm(mixId, at, { files: rows.map(r => ({ sha256: r.sha256, specimen: r.specimen === "" ? null : Number(r.specimen), temp_c: Number(r.specimen) ? typedNumber(r.temp)! : null })) }), "Files saved");
    setProblem(why);
    if (!why) setEdits({});
  }

  const table = test?.values.table;
  const at = table && view !== null && !table.specimens.some(s => s.specimen === view) ? null : view;
  const which = test?.values.black_space.findIndex(b => b.specimen === at) ?? -1, chart = test?.black_space[which], fit = test?.values.black_space[which];
  return (
    <StepPanel n={3} title="AMPT files" optional="The summary files, whose names end in Sum.csv">
      <FileDrop accept=".csv" disabled={busy} label="Drop AMPT summary files here" onFiles={add} onIgnored={setSkipped} />
      {!!skipped.length && <div className="alert info" role="status">Left out, because Excel or the computer made {skipped.length === 1 ? "it" : "them"} and there is no data inside: {skipped.join(", ")}.</div>}
      {!!refused.length && <div className="alert err" role="alert">{refused.map(r => <div key={r}>{r}</div>)}</div>}
      {!!rows.length && <>
        <div className="tw"><table className="t" aria-label="AMPT files"><thead><tr><th>File</th><th>Specimen</th><th className="n">Target (°C)</th><th>In the file</th><th /></tr></thead>
          <tbody>{rows.map(r => {
            const f = facts[r.sha256], other = f.file_temp_c !== null && !!Number(r.specimen) && f.file_temp_c !== typedNumber(r.temp);
            return <tr key={r.sha256}><th scope="row"><a href={api.dmFile(mixId, test!.id, r.sha256)} download>{r.name}</a><span className="from">{f.identification && `${f.identification}, `}{f.frequencies.length === 1 ? "1 frequency" : `${f.frequencies.length} frequencies`}</span></th>
              <td><select className="i" aria-label={`Specimen for ${r.name}`} value={r.specimen} onChange={e => change(r.sha256, { specimen: e.target.value })}>
                <option value="">Choose a specimen</option>{SPECIMENS.map(n => <option key={n} value={n}>{inputs!.specimens[n - 1] ? `${n}: ${name(n)}` : name(n)}</option>)}<option value="0">Leave this file out</option></select>
                {r.guessed && <span className="from">Suggested from the file name</span>}</td>
              <td className="n"><input className="i num short" inputMode="decimal" aria-label={`Target temperature for ${r.name}`} disabled={r.specimen === "0"} value={r.specimen === "0" ? "" : r.temp} onChange={e => change(r.sha256, { temp: e.target.value })} /></td>
              <td>{f.file_temp_c !== null && <span className={other ? "warntext" : ""}>Target {shown(f.file_temp_c, 0)} °C{other && ", not what is entered"}</span>}<span className="from">Measured {f.measured_c[0].toFixed(1)} to {f.measured_c[1].toFixed(1)} °C</span></td>
              <td><button className="btn sm" disabled={busy} aria-label={`Take ${r.name} out`} onClick={async () => setProblem(await save(id => api.changeDm(mixId, id, { remove_files: [r.sha256] }), `${r.name} taken out`))}>Take out</button></td></tr>;
          })}</tbody></table></div>
        {!!grid.temps.length && <><p className="small lead">Files are put together by temperature. Check that each one is in its own place.</p>
          <div className="tw"><table className="t places" aria-label="Files by specimen and temperature"><thead><tr><th>Specimen</th>{grid.temps.map(t => <th key={t}>{shown(t, 0)} °C</th>)}</tr></thead>
            <tbody>{grid.specimens.map(n => <tr key={n}><th scope="row">{name(n)}</th>{grid.temps.map(t => { const here = grid.at(n, t); return <td key={t} className={here.length === 1 ? "" : "warntext"}>{here.length ? here.join(" and ") : "Missing"}</td>; })}</tr>)}</tbody></table></div></>}
        <SaveStep label="Save where each file belongs" busy={busy} unsaved={rows.some(r => r.unsaved)} problem={problem} save={submit} /></>}
      {!rows.length && problem && <div className="alert err" role="alert">{problem}</div>}
      {table && <>
        {test!.warnings.map(w => <div key={w} className="alert warn"><b>Check: </b>{w}</div>)}
        {table.different_frequencies && <div className="alert info">Some files have more frequencies than others. Each point is the average of the specimens that have it.</div>}
        <div className="tabs" role="tablist" aria-label="Readings of">{[null, ...table.specimens.map(s => s.specimen)].map(n => <button key={n ?? 0} role="tab" aria-selected={at === n} className={at === n ? "on" : ""} onClick={() => setView(n)}>{n === null ? "Average" : name(n)}</button>)}</div>
        <div className="dmview wide"><div className="tw readings"><table className="t" aria-label="E* and phase angle"><thead><tr><th className="n">Target (°F)</th><th className="n">Chamber (°F)</th><th className="n">Frequency (Hz)</th><th className="n">E* (psi)</th><th className="n">log E*</th><th className="n">Phase angle (°)</th>
          {at === null && <><th className="n">E* COV (%)</th><th className="n">Phase COV (%)</th></>}</tr></thead>
          <tbody>{rowsOf(table, at).map((r, i) => <tr key={i}><td className="n">{r.target_temp_f}</td><td className="n">{r.chamber_temp_f.toFixed(1)}</td><td className="n">{Number(r.frequency.toPrecision(6))}</td><td className="n">{Math.round(r.E_psi).toLocaleString("en-US")}</td><td className="n">{r.logE.toFixed(3)}</td><td className="n">{r.phase.toFixed(1)}</td>
            {at === null && <><td className={"n" + ((r.cov_E ?? 0) > about.limits.cov ? " warntext" : "")}>{r.cov_E?.toFixed(1) ?? "–"}</td><td className="n">{r.cov_phase?.toFixed(1) ?? "–"}</td></>}</tr>)}</tbody></table></div>
          {chart && <div className="col"><p className="lead"><b>Black space, {at === null ? "average" : name(at)}</b>{fit?.rsq !== null && fit?.rsq !== undefined && <span className={fit.rsq < about.limits.rsq ? "warntext" : "muted"}> R² {fit.rsq.toFixed(4)}</span>}</p>
            <Chart height={360} series={[{ ...chart.points, name: "Readings" }, ...(chart.fit ? [{ ...chart.fit, style: "dashed" }] : [])]} xLabel="log E* (psi)" yLabel="Phase angle (°)" /></div>}</div></>}
    </StepPanel>
  );
}

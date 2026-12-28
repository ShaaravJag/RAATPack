import { Fragment, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import Chart, { mixPoint } from "../components/Chart";
import { ExampleTag } from "../components/ExampleBanner";
import Notes from "../components/Notes";
import { Mark } from "../components/TrendChart";
import { api } from "../lib/api";
import { averaged, keepPlaces, keyOf, nameOf, over, pointsOf } from "../lib/compare";
import { average, count, result, shown } from "../lib/format";
import type { ComparedMix, Doubt, MixesCompared, MixListed, Test } from "../lib/types";
import useLoad from "../lib/useLoad";

type Compared = MixesCompared["tests"][number];
/** The name of a mix, what to say if it has example data, and its place, which is its colour and shape. */
type Known = Map<string, { name: string; example: string; place: number }>;

/** The averages of several mixes next to each other, for results that are known to have been tested in the same way. It never says which mix is better. */
export default function CompareMixes() {
  const [asked, setAsked] = useSearchParams();                  // the chosen mixes are in the address, so going back from a mix shows them again
  const mixes = useLoad(api.mixes, "mixes"), about = useLoad(api.tests, "tests");
  const places = useRef(new Map<string, number>());
  const problem = mixes.problem ?? about.problem;
  if (problem) return <div className="page"><div className="alert err" role="alert">{problem}</div></div>;
  if (!mixes.data || !about.data) return <div className="page"><div className="row"><span className="spin" /> Opening the mixes…</div></div>;
  const wanted = [...new Set(asked.getAll("mix"))], chosen = wanted.filter(id => mixes.data!.some(m => m.id === id));
  places.current = keepPlaces(places.current, chosen);
  const choose = (id: string) => setAsked({ mix: chosen.includes(id) ? chosen.filter(c => c !== id) : [...chosen, id] }, { replace: true });
  return (
    <div className="page">
      <div className="pagehead"><div><Link className="small" to="/">Back to the mixes</Link><h1>Compare mixes</h1>
        <p className="small">Averages stand next to each other only when it is known that the samples were tested in the same way. Each one is the average that its mix has side by side.</p></div></div>
      {mixes.data.length < 2 ? <div className="empty">There have to be at least two mixes to compare.</div> : <Choose mixes={mixes.data} chosen={chosen} places={places.current} choose={choose} />}
      {wanted.length > chosen.length && <div className="alert warn">{wanted.length - chosen.length === 1 ? "A mix" : "Some mixes"} in this address {wanted.length - chosen.length === 1 ? "is" : "are"} not on this computer.</div>}
      {mixes.data.length > 1 && chosen.length < 2 && <div className="empty">{chosen.length ? "Choose at least one more mix." : "Choose the mixes to compare."}</div>}
      {chosen.length > 1 && <Comparison chosen={chosen} tests={about.data.tests} places={places.current} />}
    </div>
  );
}

function Choose({ mixes, chosen, places, choose }: { mixes: MixListed[]; chosen: string[]; places: Map<string, number>; choose: (id: string) => void }) {
  return (
    <fieldset className="kinds choosemixes"><legend>Mixes to compare</legend>
      <div>{mixes.map(m => <label key={m.id} className="row tick"><input type="checkbox" checked={chosen.includes(m.id)} onChange={() => choose(m.id)} />
        <span>{places.has(m.id) && <Mark {...mixPoint(places.get(m.id)!)} />}{m.name}<ExampleTag said={m.example} /><span className="from">{[m.project, m.tests.join(", ") || "No tests yet"].filter(Boolean).join(" · ")}</span></span></label>)}</div>
    </fieldset>
  );
}

function Comparison({ chosen, tests, places }: { chosen: string[]; tests: Test[]; places: Map<string, number> }) {
  const key = chosen.join(" ");
  const all = useLoad(() => api.compare(chosen), key), doubts = useLoad(() => api.compareDoubts(chosen), key);
  // Kept here, so they stay as they are when another mix is added.
  const [results, setResults] = useState<Record<string, string>>({}), [open, setOpen] = useState<Set<string>>(new Set());
  if (all.problem) return <div className="alert err" role="alert">{all.problem}</div>;
  if (!all.data) return <div className="row"><span className="spin" /> Comparing the mixes…</div>;
  const known: Known = new Map(all.data.mixes.map(m => [m.id, { ...m, place: places.get(m.id) ?? 0 }]));
  const nameOfTest = (id: string) => tests.find(t => t.id === id)?.name ?? "Dynamic Modulus";
  const toggle = (row: string) => setOpen(now => { const next = new Set(now); if (!next.delete(row)) next.add(row); return next; });
  const { alone } = all.data;
  return <>
    {!all.data.tests.length && <div className="empty">{alone.length ? "These mixes have no results that are known to come from the same conditions. The list below says why." : "These mixes have no test results yet."}</div>}
    {!!all.data.tests.length && doubts.problem && <div className="alert err" role="alert">The stored files could not be checked, so a wrong template or size would not be pointed out here. {doubts.problem}</div>}
    {!!all.data.tests.length && !doubts.problem && !doubts.data && <div className="row small" role="status"><span className="spin" /> Checking these results against their stored files…</div>}
    {all.data.tests.map(t => <OneTest key={t.test} test={tests.find(a => a.id === t.test)!} compared={t} known={known} doubts={(doubts.data ?? []).filter(d => d.test === t.test)}
      result={results[t.test] ?? t.columns[0].key} choose={key => setResults(now => ({ ...now, [t.test]: key }))} open={open} toggle={toggle} />)}
    {!!alone.length && <section className="panel" aria-labelledby="alone"><div className="ph"><h2 id="alone">Not compared</h2></div>
      <div className="pb col"><p className="lead">These results are saved, but nothing here can stand next to them. What was not entered can be added with Edit on the page of the mix.</p>
        <div className="tw"><table className="t alone" aria-label="Not compared"><thead><tr><th>Test</th><th>Mix</th><th>Results</th><th>Why</th></tr></thead>
          <tbody>{alone.map(a => <tr key={[a.test, a.mix, a.name].join()}><td>{nameOfTest(a.test)}</td><td><Link to={`/mix/${a.mix}`} state={{ show: a.test }}>{known.get(a.mix)!.name}</Link><ExampleTag said={known.get(a.mix)!.example} /></td><td>{a.name}</td><td>{a.why}</td></tr>)}</tbody></table></div></div></section>}
  </>;
}

function OneTest({ test, compared, known, doubts, result: chosen, choose, open, toggle }: {
  test: Test; compared: Compared; known: Known; doubts: Doubt[]; result: string; choose: (result: string) => void; open: Set<string>; toggle: (row: string) => void;
}) {
  const { columns, groups } = compared;
  return (
    <section className="panel" aria-labelledby={`mixes-${test.id}`}>
      <div className="ph"><h2 id={`mixes-${test.id}`}>{test.name} <span className="muted small">{test.standard}</span></h2></div>
      <div className="pb col">{groups.map(g => {
        const noted = g.mixes.flatMap(m => m.notes.map(note => ({ mix: m.mix, note }))), doubtful = doubts.filter(d => d.name === g.name);
        return <section key={g.name} className="col mixgroup" aria-label={g.name}>
          <h3>{g.name}</h3>
          {doubtful.map(d => <div key={d.mix} className="alert warn col"><b>Check {known.get(d.mix)!.name} before using its average.</b>{d.notes.map(n => <span key={n}>{n}</span>)}</div>)}
          <Table test={test} columns={columns} group={g} known={known} open={open} toggle={toggle} />
          {!!(g.notes.length + noted.length) && <div className="col small mixnotes"><Notes notes={g.notes} />{noted.map(({ mix, note }) => <div key={mix + note}><b>{known.get(mix)!.name}: </b>{note}</div>)}</div>}
          <Points test={test} columns={columns} chosen={chosen} choose={choose} group={g} known={known} />
        </section>;
      })}</div>
    </section>
  );
}

/** One row for each mix, with its averages. Below it, if asked for, every sample or wheel behind them. */
function Table({ test, columns, group, known, open, toggle }: { test: Test; columns: Compared["columns"]; group: Compared["groups"][number]; known: Known; open: Set<string>; toggle: (row: string) => void }) {
  return (
    <div className="tw"><table className="t mixes" aria-label={`${test.name}, ${group.name}`}>
      <thead><tr><th>Mix</th><th>In the average</th><th className="n">Air voids (%)</th>{columns.map(c => <th key={c.key} className="n">{c.label}</th>)}</tr></thead>
      <tbody>{group.mixes.map(m => {
        const mix = known.get(m.mix)!, row = [test.id, group.name, m.mix].join("|"), isOpen = open.has(row), all = m.rows.length;
        const files = [...new Map(m.rows.map(r => [r.run, r])).values()], outside = files.filter(f => m.rows.every(r => r.run !== f.run || r.left_out || r.failed));
        return <Fragment key={m.mix}>
          <tr className="average">
            <th scope="row"><Mark {...mixPoint(mix.place)} /><Link to={`/mix/${m.mix}/side-by-side`}>{mix.name}</Link><ExampleTag said={mix.example} /></th>
            <td className="listed">{m.counted < all && `${m.counted} of `}{over(test, all)}{m.new && <span className="tag">New in v4</span>}
              <span className="from">{files.filter(f => !outside.includes(f)).map(f => f.name).join("; ")}{!!outside.length && ` (not in it: ${outside.map(f => f.name).join("; ")})`}</span>
              <button className="link tiny" aria-expanded={isOpen} aria-label={`${isOpen ? "Hide" : "Show"} every ${test.several ? "wheel" : "sample"} of ${mix.name}, ${group.name}`} onClick={() => toggle(row)}>{isOpen ? "Hide them" : "Show each one"}</button></td>
            <Average s={m.air_voids} field={{ decimals: 2, scientific: false }} counted={m.counted} of={test.several ? "file" : "sample"} />
            {columns.map((c, k) => <Average key={c.key} s={m.columns[c.key]} field={c} counted={m.counted} wide={m.wide.includes(c.key)} main={!k} />)}
          </tr>
          {isOpen && m.rows.map(r => <tr key={keyOf(r)} className={"each" + (r.left_out ? " out" : "")}>
            <th scope="row" colSpan={2}>{nameOf(r, { label: r.name })}{r.left_out && <span className="from">Left out: {r.left_out.reason} ({r.left_out.person})</span>}{r.failed && <span className="from needs">Not calculated</span>}{r.estimated && <span className="from">Estimated beyond the test</span>}{r.needs_pick && <span className="from needs">Only an estimate until a point is chosen</span>}</th>
            <td className={"n" + (r.air_voids_apart !== null ? " marked" : "")}>{r.air_voids === null ? "–" : test.several ? average(r.air_voids) : shown(r.air_voids, 1)}</td>
            {columns.map((c, k) => <td key={c.key} className={k ? "n" : "n main"}>{result(r.values[c.key], c)}</td>)}
          </tr>)}
        </Fragment>;
      })}</tbody>
    </table></div>
  );
}

/** An average with its scatter. `of`: what it is over, when that is not what the other averages of the row are over. Air voids are measured once for a file, however many wheels it has. */
function Average({ s, field, counted, of = "", wide = false, main = false }: { s: ComparedMix["air_voids"]; field: { decimals: number; scientific: boolean }; counted: number; of?: string; wide?: boolean; main?: boolean }) {
  return <td className={main ? "n main" : "n"}>{averaged(s.average, field)}
    {s.sd !== null && <span className="from">SD {averaged(s.sd, field)}</span>}
    {s.cov !== null && <span className={"from" + (wide ? " needs" : "")}>COV {averaged(s.cov, { decimals: 1, scientific: false })}%</span>}
    {!!s.n && s.n < counted && <span className="from">over {of ? count(s.n, of) : s.n}</span>}</td>;
}

/** One result of every sample against its air voids. No line and no average is drawn. */
function Points({ test, columns, chosen, choose, group, known }: { test: Test; columns: Compared["columns"]; chosen: string; choose: (result: string) => void; group: Compared["groups"][number]; known: Known }) {
  const column = columns.find(c => c.key === chosen)!;
  const found = group.mixes.map(m => ({ ...pointsOf(m, column.key), mix: known.get(m.mix)! }));
  const thing = test.several ? "wheel" : "sample";
  const without = found.reduce((n, f) => n + f.without, 0), words = found.reduce((n, f) => n + f.words, 0);
  const drawn = found.filter(f => f.points.length), missing = [without && `${count(without, thing)} without air voids`, words && `${count(words, thing)} without a number`].filter(Boolean).join(" and ");
  const left = missing && `${missing} ${without + words === 1 ? "is" : "are"} not on the chart.`;
  return (
    <div className="col mixpoints">
      <div className="row spread"><h4>Results against air voids<span className="tag">New in v4</span></h4>
        {columns.length > 1 && <label className="row small"><span>Result</span><select className="i" aria-label={`Result of ${test.name} on the chart, ${group.name}`} value={chosen} onChange={e => choose(e.target.value)}>{columns.map(c => <option key={c.key} value={c.key}>{c.label}</option>)}</select></label>}</div>
      {!drawn.length ? <p className="lead small muted">No {thing} has both this result and its air voids.</p> : <>
        <div className="pointkeys">{drawn.map(f => <span key={f.mix.place}><Mark {...mixPoint(f.mix.place)} />{f.mix.name}</span>)}</div>
        <Chart legend={false} example={drawn.some(f => f.mix.example)} xLabel="Air voids (%)" yLabel={column.label} height={300}
          series={drawn.flatMap(f => f.points.map(p => ({ name: `${f.mix.name}, ${nameOf(p.row, { label: p.row.name })}`, x: [p.air_voids], y: [p.value], style: "marker", size: 10, ...mixPoint(f.mix.place) })))} />
        <p className="small muted lead">Each point is one {thing}. Point at it to see which one. {test.several && "Each wheel is at the average air voids of its file. "}{left}</p></>}
    </div>
  );
}

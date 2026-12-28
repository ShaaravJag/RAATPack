import { useState } from "react";
import { nameOf } from "../lib/compare";
import { count, shown } from "../lib/format";
import { equation, rSquared } from "../lib/trend";
import type { Group, Run, Series, SideBySide, Test, TrendLine } from "../lib/types";
import Chart, { comparedLine } from "./Chart";

/** The mark of a point, as it is on the chart. */
export const Mark = ({ symbol, color }: { symbol: string; color: string }) => <svg width="12" height="12" aria-hidden="true"><path d={SHAPES[symbol]} fill={color} /></svg>;
const SHAPES: Record<string, string> = { circle: "M6 1a5 5 0 1 0 .01 0z", square: "M1.5 1.5h9v9h-9z", diamond: "M6 0l6 6-6 6-6-6z", "triangle-up": "M6 .5l6 10.5h-12z" };

/** One result against air voids, with a straight line where the samples support one. Everything here is new in version 4, which works it out in added/trend.py. */
export default function TrendChart({ test, columns, groups, runs, places }: { test: Test; columns: SideBySide["tests"][number]["columns"]; groups: Group[]; runs: Run[]; places: Map<string, number> }) {
  const [chosen, setChosen] = useState(columns[0].key);
  const column = columns.find(c => c.key === chosen)!;
  return (
    <section className="col trends" aria-labelledby={`trend-${test.id}`}>
      <div className="row spread"><h3 id={`trend-${test.id}`}>Results against air voids<span className="tag">New in v4</span></h3>
        {columns.length > 1 && <label className="row small"><span>Result</span><select className="i" aria-label={`Result of ${test.name} against air voids`} value={chosen} onChange={e => setChosen(e.target.value)}>{columns.map(c => <option key={c.key} value={c.key}>{c.label}</option>)}</select></label>}</div>
      <div className="trendgrid">{groups.map(g => {
        const found = g.trends[chosen];
        return <section key={g.name} className="col" aria-label={`${g.name} against air voids`}>
          {groups.length > 1 && <h4>{g.name}</h4>}
          {found.why_not ? <p className="lead muted">No line is drawn. {found.why_not}</p> : <Line trend={found as TrendLine} label={column.label} test={test} runs={runs} places={places} noted={!!g.notes.length} />}
        </section>;
      })}</div>
    </section>
  );
}

function Line({ trend: t, label, test, runs, places, noted }: { trend: TrendLine; label: string; test: Test; runs: Run[]; places: Map<string, number>; noted: boolean }) {
  const points = t.points.map(p => ({ ...p, name: nameOf(p, runs.find(r => r.id === p.run)!), ...comparedLine(places.get(`${p.run} ${p.wheel}`)!) }));
  const series: Series[] = [{ name: "Straight line", ...t.line, style: "line", color: getComputedStyle(document.documentElement).getPropertyValue("--ink-2").trim(), width: 2 },
    ...points.map(p => ({ name: p.name, x: [p.air_voids], y: [p.value], style: "marker", color: p.color, symbol: p.symbol, size: 10, front: true }))];
  return <>
    <div><div className="equation" title={`Slope ${t.slope}, start ${t.intercept}`}>{equation(label, t)}</div>
      <div className="small">{rSquared(t.r2)}, from {count(t.points.length, test.several ? "wheel" : "sample")}{test.several && ` in ${count(new Set(t.points.map(p => p.run)).size, "file")}`} between {shown(t.lowest, 1)}% and {shown(t.highest, 1)}% air voids. It says nothing outside that range.</div></div>
    <div className="pointkeys">{points.map(p => <span key={p.name}><Mark {...p} />{p.name}</span>)}</div>
    <Chart legend={false} series={series} xLabel="Air voids (%)" yLabel={label} height={300} />
    <p className="small muted lead">Point at the line to read it at any air voids in between. {test.several && "Each wheel is at the average air voids of its file. "}
      {!!t.without_air_voids && `${count(t.without_air_voids, "result")} without air voids ${t.without_air_voids === 1 ? "is" : "are"} not used. `}{noted && "The notes about these results in the table hold for the line too."}</p>
  </>;
}

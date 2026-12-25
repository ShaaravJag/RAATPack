import { curveOf, keyOf, nameOf } from "../lib/compare";
import { loadRange, tailRange } from "../lib/tests";
import type { Compared, Group, Run, Series, Test } from "../lib/types";
import type { Drawings } from "../lib/useDrawings";
import Chart, { comparedLine, Drawing } from "./Chart";

const DRAWN: Record<string, string> = { solid: "", dash: "7 4", dot: "2 3", dashdot: "8 3 2 3" };

/** The line of a curve, as it is on the chart. */
export function Line({ at }: { at: number }) {
  const { color, dash } = comparedLine(at);
  return <svg className="curveline" width="26" height="8" aria-hidden="true"><line x1="0" x2="26" y1="4" y2="4" stroke={color} strokeWidth="3" strokeDasharray={DRAWN[dash]} /></svg>;
}

/** Every curve of a test on one chart. The chosen one is thicker and in front, and the others step back. Each name shows or hides its curve. */
export default function CompareChart({ test, groups, runs, drawn, places, chosen, hidden, hide }: {
  test: Test; groups: Group[]; runs: Run[]; drawn: Drawings; places: Map<string, number>; chosen: string; hidden: Set<string>; hide: (hidden: Set<string>) => void;
}) {
  const named = (row: Compared) => nameOf(row, runs.find(r => r.id === row.run)!);
  const every = groups.flatMap(g => g.rows).flatMap(row => { const curve = curveOf(row, drawn[row.run]?.drawing); return curve ? [{ key: keyOf(row), row, curve }] : []; });
  const any = runs.map(r => drawn[r.id]?.drawing).find(Boolean);
  if (!any && runs.some(r => !drawn[r.id])) return <Drawing height={380} />;
  if (!any || !every.length) return null;
  const series: Series[] = every.map(({ key, row, curve }) => {
    const { color, dash } = comparedLine(places.get(key)!), back = chosen && chosen !== key;
    return { ...curve, name: named(row), dash, color: back ? color + "38" : color, width: chosen === key ? 3.5 : 2, front: chosen === key };
  });
  const toggle = (key: string) => { const next = new Set(hidden); if (!next.delete(key)) next.add(key); hide(next); };
  return (
    <div className="col comparechart">
      <div className="curvekeys" role="group" aria-label={`Curves of ${test.name}`}>
        {groups.map(g => <div key={g.name} className="row">
          {groups.length > 1 && <span className="tiny muted">{g.name}</span>}
          {every.filter(e => g.rows.includes(e.row)).map(({ key, row }) => (
            <button key={key} className={"curvekey" + (chosen === key ? " sel" : "")} aria-pressed={!hidden.has(key)} title={hidden.has(key) ? "Show this curve" : "Hide this curve"} onClick={() => toggle(key)}>
              <Line at={places.get(key)!} />{named(row)}{row.left_out && " (left out)"}</button>))}
        </div>)}
        {every.length > 2 && <button className="link tiny" onClick={() => hide(new Set(hidden.size ? [] : every.map(e => e.key)))}>{hidden.size ? "Show every curve" : "Hide every curve"}</button>}
      </div>
      <Chart legend={false} series={series} hidden={new Set(every.filter(e => hidden.has(e.key)).map(e => named(e.row)))} xLabel={any.x_label} yLabel={any.y_label} logX={any.log_x} logY={any.log_y}
        xRange={tailRange(test, series)} yRange={loadRange(test, series)} height={380} />
    </div>
  );
}

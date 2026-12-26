import type { MouseEvent } from "react";
import { averaged, keyOf, nameOf, over, WHEELS } from "../lib/compare";
import { average, day, result, shown } from "../lib/format";
import { chosenPoints, fileSays, measure, measuredRut, rutFrom, tailText, wheel } from "../lib/tests";
import type { Compared, Group, Run, SideBySide, Statistic, Test } from "../lib/types";
import type { Drawings } from "../lib/useDrawings";
import { Line } from "./CompareChart";
import Notes from "./Notes";
import OpenSamples from "./OpenSamples";

interface Props {
  mixId: string; test: Test; columns: SideBySide["tests"][number]["columns"]; groups: Group[]; runs: Run[]; drawn: Drawings; places: Map<string, number>; chosen: string; choose: (key: string) => void;
  /** Asks for a reason, also to change one. */
  leaveOut: (row: Compared) => void; putBack: (row: Compared) => void; busy: boolean;
}
const STATISTICS: [keyof Statistic & ("average" | "sd" | "cov"), string][] = [["average", "Average"], ["sd", "Standard deviation"], ["cov", "COV (%)"]];

/** One row for each sample or wheel, in groups that were tested in the same way, each with its average, standard deviation and COV. */
export default function CompareTable({ mixId, test, columns, groups, runs, drawn, places, chosen, choose, leaveOut, putBack, busy }: Props) {
  const before = test.several ? 4 : 3, width = before + columns.length;

  /** What to know about a result before using it, under its name. */
  function about(run: Run, isChosen: boolean) {
    const recorded = drawn[run.id]?.drawing?.recorded;
    const says = test.conditions.flatMap(c => { const entered = run.inputs.conditions[c.key], said = entered === undefined ? null : fileSays(c.key, entered, recorded); return said === null ? [] : `the file says ${measure(said, c.unit)}`; });
    const sizes = test.dimensions.flatMap(d => { const said = fileSays(d.key, run.inputs.dimensions[d.key], recorded); return said === null ? [] : `${d.label}: ${shown(run.inputs.dimensions[d.key], 1) || "blank"}, the file says ${said}`; });
    const needed = run.needs_pick ? [`${test.wheels.length ? "Slopes" : Object.values(test.picks).join(", ")} needed`] : [];
    return <>
      {!run.label.includes(run.file_name) && <span className="from">{run.file_name}</span>}
      {[...needed, ...says, ...sizes].map(t => <span key={t} className="from needs">{t}</span>)}
      {[...chosenPoints(test, run.inputs), tailText(test, run)].filter(Boolean).map(t => <span key={t} className="from">{t}</span>)}
      {run.error && <span className="from needs">Not calculated: {run.error}</span>}
      {isChosen && <OpenSamples mixId={mixId} samples={run.inputs.samples} />}</>;
  }

  function row(g: Group, r: Compared, i: number) {
    const run = runs.find(x => x.id === r.run)!, key = keyOf(r), name = nameOf(r, run);
    const isChosen = g.rows.some(x => x.run === r.run && keyOf(x) === chosen);
    const first = !i || g.rows[i - 1].run !== r.run, wheels = g.rows.filter(x => x.run === r.run).length;
    const line = places.get(key)!;
    const pick = <button className={r.wheel ? "link wheelname" : "link"} aria-pressed={chosen === key} aria-label={name} onClick={() => choose(key)}><Line at={line} />{r.wheel ? WHEELS[r.wheel] : run.label}</button>;
    const out = r.left_out && <span className="from outwhy">Left out: {r.left_out.reason} ({r.left_out.person}, {day(r.left_out.at)}) <button className="link" disabled={busy} aria-label={`Change the reason for ${name}`} onClick={() => leaveOut(r)}>Change</button></span>;
    const click = (e: MouseEvent) => { if (!(e.target as Element).closest("button, input, a, [rowspan]")) choose(key); };
    return (
      <tr key={key} className={[chosen === key && "sel", r.left_out && "out"].filter(Boolean).join(" ")} onClick={click}>
        <td>{g.averaged && !r.failed && (r.wheel || !test.several) && <input type="checkbox" checked={!r.left_out} disabled={busy} aria-label={`Count ${name} in the average`} onChange={() => r.left_out ? putBack(r) : leaveOut(r)} />}</td>
        {test.several ? <>
          {first && <th scope="row" rowSpan={wheels}>{run.label}{about(run, isChosen)}</th>}
          <th scope="row">{r.wheel ? <>{pick}{out}</> : "–"}</th>
          {first && <td className={marked(r.air_voids_apart !== null)} rowSpan={wheels}>{r.air_voids === null ? "–" : average(r.air_voids)}</td>}
        </> : <><th scope="row">{pick}{out}{about(run, isChosen)}</th><td className={marked(r.air_voids_apart !== null)}>{shown(r.air_voids, 1) || "–"}</td></>}
        {columns.map((c, k) => <td key={c.key} className={k ? "n" : "n main"}>{result(r.values[c.key], c)}
          {!k && !!test.wheels.length && rutFrom(wheel(run.values, r.wheel)) && <span className={"from" + (r.estimated ? " needs" : "")}>{rutFrom(wheel(run.values, r.wheel))}</span>}
          {!k && !!test.wheels.length && measuredRut(wheel(run.values, r.wheel)) && <span className="from">{measuredRut(wheel(run.values, r.wheel))}</span>}</td>)}
      </tr>);
  }

  /** Air voids far from the group's average, or a wide scatter. The note below the group says what the limit is. */
  const marked = (yes: boolean) => yes ? "n marked" : "n";
  const statistic = (s: Statistic, which: "average" | "sd" | "cov", field: { decimals: number; scientific: boolean }) => which === "cov" ? averaged(s.cov, { decimals: 1, scientific: false }) : averaged(s[which], field);
  return (
    <div className="tw"><table className={"t samples wheels compare" + (test.several ? "" : " single")} aria-label={`${test.name} side by side`}>
      <thead><tr><th>In the average</th><th>{test.several ? "Samples" : "Sample"}</th>{test.several && <th>Wheel</th>}<th className="n">Air voids (%)</th>{columns.map(c => <th key={c.key} className="n">{c.label}</th>)}</tr></thead>
      {groups.map(g => (
        <tbody key={g.name} aria-label={g.name}>
          <tr className="group"><th colSpan={width} scope="rowgroup"><span>{g.name}</span></th></tr>
          {g.rows.map((r, i) => row(g, r, i))}
          {g.averaged && g.rows.length > 1 && STATISTICS.map(([which, name]) => (
            <tr key={which} className="stat">
              <th scope="row" colSpan={before - 1}>{name}{which === "average" && <span className="from">{g.counted < g.rows.length && `${g.counted} of `}{over(test, g.counted < g.rows.length ? g.rows.length : g.counted)}{g.new && ", over every file"}{g.new && <span className="tag">New in v4</span>}</span>}</th>
              <td className="n">{statistic(g.air_voids, which, { decimals: 2, scientific: false })}</td>
              {columns.map((c, k) => { const s = g.columns[c.key]; return <td key={c.key} className={marked(which === "cov" && g.wide.includes(c.key)) + (k ? "" : " main")}>{statistic(s, which, c)}
                {which === "average" && !!s.n && s.n < g.counted && <span className="from">over {s.n}</span>}</td>; })}
            </tr>))}
          {!!g.notes.length && <tr className="note why"><td colSpan={width}><Notes notes={g.notes} /></td></tr>}
        </tbody>))}
    </table></div>
  );
}

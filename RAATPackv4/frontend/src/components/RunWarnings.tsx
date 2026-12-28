import { byWarning } from "../lib/tests";
import type { Run, Test } from "../lib/types";
import type { Drawings } from "../lib/useDrawings";

/** What reading the stored files again shows about saved results: other numbers, the wrong template, or a file that cannot be read. `edit` says where a template can be changed. */
export default function RunWarnings({ test, runs, drawn, edit }: { test: Test; runs: Run[]; drawn: Drawings; edit: string }) {
  const problems = [...new Set(runs.flatMap(r => drawn[r.id]?.problem ?? []))];
  const doubtful = byWarning(runs.map(r => ({ name: r.label, warning: drawn[r.id]?.drawing?.warning })));
  const different = runs.filter(r => drawn[r.id]?.drawing?.differs);
  return <>
    {!!different.length && <div className="alert err" role="alert">Calculating again from the stored file gives different numbers for {different.map(r => r.label).join(", ")}. The table
      shows the saved ones. Do not report them until the difference is explained.</div>}
    {doubtful.map(({ names, warning }) => <div key={warning} className="alert warn"><b>Check {test.template_kind && "the file template of "}{names.join(", ")}. </b>{warning}{test.template_kind && ` You can choose another one ${edit}.`}</div>)}
    {problems.map(p => <div key={p} className="alert err" role="alert">{p}</div>)}
  </>;
}

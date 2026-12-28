import type { ReactNode } from "react";

/** One numbered step. Each is saved on its own, so the steps can be done in any order. */
export default function StepPanel({ n, title, optional, children }: { n: number; title: string; optional?: string; children: ReactNode }) {
  return (
    <section className="panel" aria-labelledby={`step-${n}`}>
      <div className="ph"><h2 id={`step-${n}`} className="row"><span className="step" aria-hidden="true">{n}</span>{title}</h2>{optional && <span className="small muted">{optional}</span>}</div>
      <div className="pb col">{children}</div>
    </section>
  );
}

/** The button of a step, why it could not be saved, and whether something in it is not saved yet. */
export function SaveStep({ label, busy, unsaved, problem, save, children }: { label: string; busy: boolean; unsaved: boolean; problem: string; save: () => void; children?: ReactNode }) {
  return <>
    {problem && <div className="alert err" role="alert">{problem}</div>}
    <div className="row"><button className="btn primary" disabled={busy} onClick={save}>{label}</button>{children}{unsaved && <span className="small warntext">Not saved yet</span>}</div></>;
}

/** Results in a row, each with its name. */
export function Facts({ label, facts }: { label: string; facts: [string, string][] }) {
  return <dl className="dmfacts" aria-label={label}>{facts.map(([name, value]) => <div key={name}><dt>{name}</dt><dd className="num">{value}</dd></div>)}</dl>;
}

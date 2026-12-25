import { shown } from "../lib/format";
import { TABS } from "../lib/tests";
import type { Kind, Sample } from "../lib/types";
import SampleChoice from "./SampleChoice";

/** The samples that one wheel test file tested: each one chosen so far with its air voids, and a list to add another. `before` names samples that are no longer in the mix. */
export default function SampleList({ label, samples, usually, value, choose, before = [] }: {
  label: string; samples: Sample[]; usually: Kind; value: string[]; choose: (ids: string[]) => void; before?: { id: string; label: string }[];
}) {
  return (
    <div className="samplelist">
      {!!value.length && <ul aria-label={`${label}: chosen`}>{value.map(id => {
        const s = samples.find(x => x.id === id), name = s?.label ?? `${before.find(b => b.id === id)?.label} (removed)`;
        return <li key={id}><span><b>{name}</b> {s && <span className="muted">{TABS[s.tab]}, {s.kind}, {s.air_voids_pct === null ? "air voids blank" : `${shown(s.air_voids_pct, 1)}%`}</span>}</span>
          <button type="button" className="link" aria-label={`Take out ${name}`} onClick={() => choose(value.filter(v => v !== id))}>Take out</button></li>;
      })}</ul>}
      <SampleChoice label={label} none={value.length ? "Add another sample" : "Add a sample"} samples={samples.filter(s => !value.includes(s.id))} usually={usually} value="" choose={id => { if (id) choose([...value, id]); }} />
    </div>
  );
}

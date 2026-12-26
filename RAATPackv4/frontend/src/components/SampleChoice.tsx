import { sampleGroups } from "../lib/tests";
import type { Kind, Sample } from "../lib/types";

/** Which sample a machine file tested. "" means none: the file can still be analysed on its own. */
export default function SampleChoice({ label, samples, usually, value, choose, missing, none = "No sample" }: {
  label: string; samples: Sample[]; usually: Kind; value: string; choose: (id: string) => void; missing?: string; none?: string;
}) {
  return (
    <select className="i" aria-label={label} value={value} onChange={e => choose(e.target.value)}>
      <option value="">{none}</option>
      {missing && <option value={value}>{missing} (removed)</option>}
      {sampleGroups(samples, usually).map(g => <optgroup key={g.name} label={g.name}>{g.samples.map(s => <option key={s.id} value={s.id}>{s.label}</option>)}</optgroup>)}
    </select>
  );
}

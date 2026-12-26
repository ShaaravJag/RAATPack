import type { Dm, Run, Sample } from "./types";

/** A sample with the compacted sample it was cut from, or the ones cut from it. `related` is all of them, the compacted one first. */
export function family(samples: Sample[], sample: Sample): { compacted: Sample | undefined; cut: Sample[]; related: Sample[] } {
  const compacted = sample.kind === "compacted" ? sample : samples.find(s => s.id === sample.cut_from);
  const cut = compacted ? samples.filter(s => s.cut_from === compacted.id) : [sample];
  return { compacted, cut, related: compacted ? [compacted, ...cut] : cut };
}

/** The samples whose tests belong on the page of this one: itself, and what was cut from it. */
export const testedWith = (samples: Sample[], sample: Sample) => new Set([sample.id, ...samples.filter(s => s.cut_from === sample.id).map(s => s.id)]);

export const usesRun = (run: Pick<Run, "inputs">, ids: Set<string>) => run.inputs.samples.some(s => ids.has(s.id));
export const usesDm = (test: Pick<Dm, "inputs">, ids: Set<string>) => test.inputs.specimens.some(s => !!s && ids.has(s.id));

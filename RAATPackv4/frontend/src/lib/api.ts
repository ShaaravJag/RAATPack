import type { FromWeights, Kind, Mix, MixDetails, MixListed, Numbers, Preview, Samples, Values } from "./types";

/** Every request to the program running on this computer goes through here. */

/** Raised when a request got no answer at all, as opposed to an answer saying no. */
export const UNREACHABLE = "raatpack4:unreachable";

async function call<T>(method: string, path: string, body?: unknown): Promise<T> {
  let answer: Response;
  try {
    answer = await fetch("/api" + path, body === undefined ? { method } : {
      method, headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
    });
  } catch {
    window.dispatchEvent(new CustomEvent(UNREACHABLE, { detail: true }));
    throw new Error("RAAT-Pack is not responding. Close it and open it again.");
  }
  window.dispatchEvent(new CustomEvent(UNREACHABLE, { detail: false }));
  const data = await answer.json().catch(() => null);
  if (!answer.ok) throw new Error(typeof data?.detail === "string" ? data.detail : `The request failed (${answer.status}).`);
  return data as T;
}

export const api = {
  health: () => call<{ ok: boolean; version: string }>("GET", "/health"),
  person: () => call<{ name: string }>("GET", "/person"),
  savePerson: (name: string) => call<{ name: string }>("PUT", "/person", { name }),
  mixes: () => call<MixListed[]>("GET", "/mixes"),
  mix: (id: string) => call<Mix>("GET", `/mixes/${id}`),
  createMix: (details: Partial<MixDetails>) => call<Mix>("POST", "/mixes", details),
  changeMix: (id: string, details: Partial<MixDetails>) => call<Mix>("PATCH", `/mixes/${id}`, details),
  samples: (mix: string) => call<Samples>("GET", `/mixes/${mix}/samples`),
  previewPaste: (mix: string, text: string, leave_out: number[], tab: string) =>
    call<Preview>("POST", `/mixes/${mix}/samples/preview`, { text, leave_out, tab }),
  savePaste: (mix: string, text: string, leave_out: number[], tab: string, kinds: Record<string, Kind>) =>
    call<Samples>("POST", `/mixes/${mix}/samples`, { text, leave_out, tab, kinds }),
  changeSample: (mix: string, sample: string, values: Values) => call<Samples>("PATCH", `/mixes/${mix}/samples/${sample}`, values),
  addSample: (mix: string, values: Values) => call<Samples>("POST", `/mixes/${mix}/samples/typed`, values),
  removeSamples: (mix: string, samples: string[]) => call<Samples>("POST", `/mixes/${mix}/samples/remove`, { samples }),
  linkSamples: (mix: string, links: Record<string, string>) => call<Samples>("POST", `/mixes/${mix}/samples/links`, { links }),
  fromWeights: (weights: Partial<Numbers>) => call<FromWeights>("POST", "/weights", weights),
};

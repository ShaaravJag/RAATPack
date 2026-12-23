import type { Chart, Correction, Entered, FilePreview, FromWeights, Kind, Mix, MixDetails, MixListed, Numbers, Points, Preview, Run, Samples, Template, TemplateList, TemplateTry, Tests, Tried, Values } from "./types";

/** Every request to the program running on this computer goes through here. */

/** Raised when a request got no answer at all, as opposed to an answer saying no. */
export const UNREACHABLE = "raatpack4:unreachable";

async function call<T>(method: string, path: string, body?: unknown): Promise<T> {
  let answer: Response;
  try {
    answer = await fetch("/api" + path, body === undefined || body instanceof FormData ? { method, body } : {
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

function form(files: File[], fields: Record<string, string>) {
  const out = new FormData();
  Object.entries(fields).forEach(([name, value]) => out.append(name, value));
  files.forEach(f => out.append("files", f, f.name));
  return out;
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
  tests: () => call<Tests>("GET", "/tests"),
  runs: (mix: string) => call<Run[]>("GET", `/mixes/${mix}/tests`),
  previewFiles: (mix: string, test: string, template: string, files: File[]) =>
    call<FilePreview[]>("POST", `/mixes/${mix}/tests/preview`, form(files, { test, template })),
  loadFiles: (mix: string, test: string, template: string, files: File[], entered: Entered[]) =>
    call<Run[]>("POST", `/mixes/${mix}/tests`, form(files, { test, template, entered: JSON.stringify(entered) })),
  changeRun: (mix: string, run: string, values: Correction) => call<Run[]>("PATCH", `/mixes/${mix}/tests/${run}`, values),
  tryRun: (mix: string, run: string, values: Correction) => call<Tried>("POST", `/mixes/${mix}/tests/${run}/try`, values),
  removeRun: (mix: string, run: string) => call<Run[]>("POST", `/mixes/${mix}/tests/${run}/remove`),
  chart: (mix: string, run: string) => call<Chart>("GET", `/mixes/${mix}/tests/${run}/chart`),
  points: (mix: string, run: string) => call<Points>("GET", `/mixes/${mix}/tests/${run}/points`),
  originalFile: (mix: string, run: string) => `/api/mixes/${mix}/tests/${run}/file`,
  templates: () => call<TemplateList>("GET", "/templates"),
  saveTemplate: (template: Partial<Template>) => call<TemplateList>("POST", "/templates", template),
  tryTemplate: (template: Template, file: File) => { const f = form([], { template: JSON.stringify(template) }); f.append("file", file, file.name); return call<TemplateTry>("POST", "/templates/preview", f); },
  importTemplate: (file: File) => { const f = new FormData(); f.append("file", file, file.name); return call<TemplateList>("POST", "/templates/import", f); },
  removeTemplate: (id: string) => call<TemplateList>("POST", `/templates/${id}/remove`),
  templateFile: (id: string) => `/api/templates/${id}/file`,
  fromWeights: (weights: Partial<Numbers>) => call<FromWeights>("POST", "/weights", weights),
};

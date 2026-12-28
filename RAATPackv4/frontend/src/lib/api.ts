import type { Chart, Correction, Dm, DmChanges, DmKnown, DmShown, Doubt, Entered, ExampleMix, FilePreview, Found, FromWeights, Kind, Mix, MixDetails, MixesCompared, MixFileOpened, MixListed, Numbers, Points, Preview, Recheck, ReportFormat, ReportTyped, Run, Samples, SavedReport, Settings, SettingsChanges, SideBySide, Template, TemplateList, TemplateTry, Tests, Tried, Values } from "./types";

/** Every request to the program running on this computer goes through here. */

/** Raised when a request got no answer at all, as opposed to an answer saying no. */
export const UNREACHABLE = "raatpack4:unreachable";
/** Raised after a request that can have changed a mix. */
export const CHANGED = "raatpack4:changed";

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
  if (method !== "GET") window.dispatchEvent(new CustomEvent(CHANGED));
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
  examples: () => call<ExampleMix[]>("GET", "/examples"),
  addExamples: () => call<ExampleMix[]>("POST", "/examples"),
  practiceFiles: () => call<{ folder: string }>("POST", "/practice-files"),
  openPracticeFiles: () => call<{ ok: boolean }>("POST", "/practice-files/open"),
  search: (text: string) => call<Found>("GET", `/search?${new URLSearchParams({ text })}`),
  mix: (id: string) => call<Mix>("GET", `/mixes/${id}`),
  createMix: (details: Partial<MixDetails>) => call<Mix>("POST", "/mixes", details),
  changeMix: (id: string, details: Partial<MixDetails>) => call<Mix>("PATCH", `/mixes/${id}`, details),
  /** A mix with its machine files as one file. It is saved in the folder with the reports. */
  saveMixFile: (id: string) => call<{ name: string; folder: string }>("POST", `/mixes/${id}/file`),
  /** Every saved result calculated again and compared. Nothing is saved. */
  recheck: (id: string) => call<Recheck>("GET", `/mixes/${id}/recheck`),
  openMixFile: (file: File, copy: boolean) => { const f = form([], { second_copy: String(copy) }); f.append("file", file, file.name); return call<MixFileOpened>("POST", "/mixes/open", f); },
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
  /** Every result in groups that were tested in the same way, each with its average. A test without wheels has an empty name for its wheel. */
  sideBySide: (mix: string) => call<SideBySide>("GET", `/mixes/${mix}/side-by-side`),
  leaveOut: (mix: string, run: string, wheel: string, reason: string) => call<SideBySide>("POST", `/mixes/${mix}/side-by-side/leave-out`, { run, wheel, reason }),
  putBack: (mix: string, run: string, wheel: string) => call<SideBySide>("POST", `/mixes/${mix}/side-by-side/put-back`, { run, wheel }),
  /** The averages of several mixes. Reading their files again takes longer, so what is doubtful about them is asked for apart. */
  compare: (mixes: string[]) => call<MixesCompared>("GET", `/compare?${new URLSearchParams(mixes.map(m => ["mix", m]))}`),
  compareDoubts: (mixes: string[]) => call<Doubt[]>("GET", `/compare/doubts?${new URLSearchParams(mixes.map(m => ["mix", m]))}`),
  points: (mix: string, run: string) => call<Points>("GET", `/mixes/${mix}/tests/${run}/points`),
  originalFile: (mix: string, run: string) => `/api/mixes/${mix}/tests/${run}/file`,
  /** Dynamic Modulus tests. The first thing saved for "new" starts one. */
  dms: (mix: string) => call<Dm[]>("GET", `/mixes/${mix}/dynamic-modulus`),
  dm: (mix: string, test: string) => call<DmShown>("GET", `/mixes/${mix}/dynamic-modulus/${test}`),
  dmKnown: (mix: string, samples: string[], test?: string) => call<DmKnown>("GET", `/mixes/${mix}/dynamic-modulus/known?${new URLSearchParams([...samples.map(s => ["sample", s]), ...(test ? [["test", test]] : [])])}`),
  changeDm: (mix: string, test: string, values: DmChanges) => call<DmShown>("PATCH", `/mixes/${mix}/dynamic-modulus/${test}`, values),
  addDmFiles: (mix: string, test: string, files: File[]) => call<DmShown>("POST", `/mixes/${mix}/dynamic-modulus/${test}/files`, form(files, {})),
  setHirsch: (mix: string, test: string, file: File, radPerS: boolean) => { const f = form([], { rad_per_s: String(radPerS) }); f.append("file", file, file.name); return call<DmShown>("POST", `/mixes/${mix}/dynamic-modulus/${test}/hirsch`, f); },
  removeDm: (mix: string, test: string) => call<Dm[]>("POST", `/mixes/${mix}/dynamic-modulus/${test}/remove`),
  dmFile: (mix: string, test: string, sha256: string) => `/api/mixes/${mix}/dynamic-modulus/${test}/files/${sha256}`,
  /** Reports are saved as files in the program's folder, and can be opened with the computer's own programs. */
  testReport: (mix: string, about: ReportTyped & { test: string; runs: string[]; format: ReportFormat; criteria: number | null }) => call<SavedReport>("POST", `/mixes/${mix}/reports/test`, about),
  curveReport: (mix: string, about: ReportTyped & { test: string; curve: string; format: ReportFormat }) => call<SavedReport>("POST", `/mixes/${mix}/reports/dynamic-modulus`, about),
  mixReport: (mix: string, about: ReportTyped & { format: ReportFormat }) => call<SavedReport>("POST", `/mixes/${mix}/reports/mix`, about),
  report: (name: string) => `/api/reports/${encodeURIComponent(name)}`,
  openReport: (name: string) => call<{ ok: boolean }>("POST", `/reports/${encodeURIComponent(name)}/open`),
  openReports: () => call<{ ok: boolean }>("POST", "/reports-folder/open"),
  templates: () => call<TemplateList>("GET", "/templates"),
  saveTemplate: (template: Partial<Template>) => call<TemplateList>("POST", "/templates", template),
  tryTemplate: (template: Template, file: File) => { const f = form([], { template: JSON.stringify(template) }); f.append("file", file, file.name); return call<TemplateTry>("POST", "/templates/preview", f); },
  importTemplate: (file: File) => { const f = new FormData(); f.append("file", file, file.name); return call<TemplateList>("POST", "/templates/import", f); },
  removeTemplate: (id: string) => call<TemplateList>("POST", `/templates/${id}/remove`),
  templateFile: (id: string) => `/api/templates/${id}/file`,
  settings: () => call<Settings>("GET", "/settings"),
  changeSettings: (values: SettingsChanges) => call<Settings>("PATCH", "/settings", values),
  setLogo: (file: File) => { const f = new FormData(); f.append("file", file, file.name); return call<Settings>("POST", "/settings/logo", f); },
  removeLogo: () => call<Settings>("DELETE", "/settings/logo"),
  logo: "/api/settings/logo",
  fromWeights: (weights: Partial<Numbers>) => call<FromWeights>("POST", "/weights", weights),
};

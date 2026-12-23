import { readdirSync, readFileSync } from "node:fs";
import { basename, join, resolve } from "node:path";
import { expect, type Program } from "./program";

const DEMO = resolve("../../Demo Data");
/** The lab's sample files for one test, in order. */
export const demo = (folder: string) => readdirSync(join(DEMO, folder)).filter(f => /^[^~.].*\.(csv|xlsx)$/i.test(f)).sort().map(f => join(DEMO, folder, f));

/** Add a sample without the screens. Gives back its id. */
export async function sample(program: Program, mix: { id: string }, type: string, number: string, kind: "compacted" | "cut", air_voids_pct: number | null = 7, tab = "115"): Promise<string> {
  const after = await program.ask(`/mixes/${mix.id}/samples/typed`, "POST", { tab, kind, type, number, air_voids_pct });
  return after.samples[after.samples.length - 1].id;
}
export const saved = (program: Program, mix: { id: string }) => program.ask(`/mixes/${mix.id}/tests`);

export const TEMPLATES = { ideal_ct: "MTS_TWSX_stroke_mm_load_kN_-_IDEAL-CT_Bond", scb: "MTS_TWSX_stroke_m_load_kN_-_SCB", bond: "MTS_TWSX_stroke_mm_load_kN_-_IDEAL-CT_Bond", htidt: "SmartJIG_to_RAAT", beam: "Default_-_Beam" };
/** Save machine files without the screens. */
export async function load(program: Program, mix: { id: string }, kind: keyof typeof TEMPLATES, files: string[], entered: object[]) {
  const form = new FormData();
  form.append("test", kind);
  form.append("template", TEMPLATES[kind]);
  form.append("entered", JSON.stringify(entered));
  files.forEach(f => form.append("files", new Blob([readFileSync(f)]), basename(f)));
  const answer = await fetch(`${program.url}/api/mixes/${mix.id}/tests`, { method: "POST", body: form });
  expect(answer.status).toBe(200);
  return answer.json();
}

import { readdirSync, readFileSync } from "node:fs";
import { basename, join, resolve } from "node:path";
import { execFileSync } from "node:child_process";
import { BACKEND, expect, PYTHON, type Program } from "./program";

const DEMO = resolve("../../Demo Data");
/** The lab's sample files for one test, in order. */
export const demo = (folder: string) => readdirSync(join(DEMO, folder)).filter(f => /^[^~.].*\.(csv|xlsx)$/i.test(f)).sort().map(f => join(DEMO, folder, f));

/** A Hamburg sample file that stops early: nothing after that pass. */
export function stopped(program: Program, file: string, passes: number): string {
  const target = join(program.folder, `stopped at ${passes}.xlsx`);
  execFileSync(PYTHON, ["-W", "ignore", "-m", "scripts.shorten_hamburg", file, target, String(passes)], { cwd: BACKEND });
  return target;
}

/** Add a sample without the screens. Gives back its id. */
export async function sample(program: Program, mix: { id: string }, type: string, number: string, kind: "compacted" | "cut", air_voids_pct: number | null = 7, tab = "115"): Promise<string> {
  const after = await program.ask(`/mixes/${mix.id}/samples/typed`, "POST", { tab, kind, type, number, air_voids_pct });
  return after.samples[after.samples.length - 1].id;
}
export const saved = (program: Program, mix: { id: string }) => program.ask(`/mixes/${mix.id}/tests`);

export const TEMPLATES = { ideal_ct: "MTS_TWSX_stroke_mm_load_kN_-_IDEAL-CT_Bond", scb: "MTS_TWSX_stroke_m_load_kN_-_SCB", cold_scb: "MTS_TWSX_4-channel_stroke_m_load_N_-_Cold_SCB", dct: "MTS_TWSX_4-channel_stroke_mm_load_kN_-_DCT", bond: "MTS_TWSX_stroke_mm_load_kN_-_IDEAL-CT_Bond", htidt: "SmartJIG_to_RAAT", beam: "Default_-_Beam", hamburg: "", apa: "" };          // the last two need no template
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

/** A test with its volumetrics, binder and nine files, saved without the screens. */
export async function ready(program: Program, mix: { id: string }, more: object = {}) {
  const form = new FormData();
  demo("Dynamic Modulus/Winslow").forEach(f => form.append("files", new Blob([readFileSync(f)]), basename(f)));
  const added = await (await fetch(`${program.url}/api/mixes/${mix.id}/dynamic-modulus/new/files`, { method: "POST", body: form })).json();
  return program.ask(`/mixes/${mix.id}/dynamic-modulus/${added.id}`, "PATCH", { files: Object.entries(added.suggested).map(([sha256, s]) => ({ sha256, ...(s as object) })),
    volumetrics: { Gmm: 2.473, Gsb: 2.7, air_voids: 4, ac_pct: 5 }, binder: { method: "pg", grade: "PG 64-22" }, ...more });
}

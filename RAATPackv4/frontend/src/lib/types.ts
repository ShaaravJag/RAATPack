/** One line or set of points on a chart. */
export interface Series { name: string; x: number[]; y: number[]; style: string; color?: string | null }

export interface MixDetails {
  name: string; project: string; client: string; mix_type: string; binder: string; gmm: number | null; notes: string;
}
export interface Mix extends MixDetails { id: string; created_at: string; created_by: string }
export interface MixListed extends Mix { changed_at: string; samples: number }

export type Kind = "compacted" | "cut";
/** The eight number columns of the lab's table. */
export type NumberField = "dry_g" | "in_water_g" | "surface_dry_g" | "water_temp_c" | "k" | "gmb" | "gmm" | "air_voids_pct";
export type Numbers = Record<NumberField, number | null>;

/** One corrected value. A column beside the table is named "extra:" and its heading. */
export interface Edit { at: string; person: string; field: string; old: string | null; new: string | null }
/** cut_from is the compacted sample a cut one came from. A suggestion is only a match by number and ageing, waiting for a person to confirm it. */
export interface Sample extends Numbers {
  id: string; tab: string; edits: Edit[]; kind: Kind; type: string; number: string; label: string; cut_from: string | null; cut_from_suggested: string | null; extra: Record<string, string>; notes: string[];
}
export interface SampleType { tab: string; kind: Kind; type: string; samples: string[]; with_air_voids: number; average: number | null; sd: number | null }
/** One tab for each compaction sheet: "62", "115", "170" and "beams". */
export interface Tab { tab: string; name: string; samples: number }
export interface Samples { samples: Sample[]; types: SampleType[]; tabs: Tab[] }
/** Any values of a sample. For a correction, only the ones that change. */
export interface Values extends Partial<Numbers> { tab?: string; kind?: Kind; type?: string; number?: string; extra?: Record<string, string>; cut_from?: string | null }
export interface FromWeights { impossible: string; gmb: number | null; air_voids_pct: number | null }

/** One pasted row: a sample, or a row that was left out and why. */
export interface PastedRow {
  line: number; cells: string[]; left_out: string; type: string; type_from_above: boolean; number: string;
  values: Partial<Numbers>; extra: Record<string, string>; problems: string[]; notes: string[];
}
export interface Preview {
  rows: PastedRow[]; problem: string; types: { type: string; kind: Kind; samples: number }[];
  columns: { field: string; heading: string }[];
}

/** A test that can be run, as the program lists it. Its main result comes first. `templates` are the ones named for it. */
export interface Test {
  id: string; name: string; standard: string; usually: Kind; template_kind: string; templates: string[]; x_label: string; y_label: string; about: string;
  /** Points that can be chosen by hand, by the name the calculation uses, and whether the start of the curve can be trimmed. */
  picks: Record<string, string>; trim: boolean;
  dimensions: { key: string; label: string; required: boolean }[]; results: { key: string; label: string; decimals: number; scientific: boolean }[];
}
/** How version 2 corrects one column of readings. */
export interface Correct { offset_start: number; negative: number; offset_end: number }
export interface Template {
  id: string; name: string; kind: string; builtin: boolean; columns: Record<string, number | null>; data_start: number | null; data_end: number | null;
  delimiter: string; sheet: number | null; transforms: Record<string, Correct>; units: Record<string, string>;
}
/** What each kind of template reads. `corrections` names the readings each correction really changes. */
export interface TemplateKind { name: string; tests: string; columns: Record<string, string>; corrections: Record<string, string>; units: Record<string, string[]> }
export interface TemplateList { kinds: Record<string, TemplateKind>; templates: Template[]; added?: string }
export interface TemplateTry {
  sheets: string[]; rows: string[][]; problem: string; readings: number; x: number[]; y: number[]; x_label: string; y_label: string;
  columns: { name: string; first: number; smallest: number; largest: number }[];
}
export interface Tests { tests: Test[]; templates: Template[] }
/** How a machine file was read, before anything is saved. `sample` is only a suggestion from the file's name. `warning` says why the template looks wrong. */
export interface FilePreview { name: string; problem: string; notes: string[]; warning: string; points: number; x: number[]; y: number[]; sample: string | null }

type Dimensions = Record<string, number | null>;
/** What the engineer gives for one file. The air voids are only used when there is no sample. */
export interface Entered { sample: string | null; air_voids_pct: number | null; dimensions: Dimensions }
/** Only what is sent is changed. */
export type Correction = Partial<Entered> & { template?: string; picks?: Record<string, number | null>; trim_x?: number | null };
export interface Change { field: string; old: string | number | null; new: string | number | null }
/** One machine file and its newest result. `since` says what has changed about its sample after the result was saved. */
export interface Run {
  id: string; test: string; label: string; file_name: string; file_sha256: string; error: string; notes: string[]; since: string[];
  inputs: { samples: { id: string; label: string; tab: string; kind: Kind }[]; air_voids: { pct: number | null; from: "" | "cut" | "compacted" | "typed" }; dimensions: Dimensions; template: Template | null;
    picks: Record<string, number>; trim_x: number | null };
  /** Its result is only an estimate until someone chooses a point on the curve. */
  needs_pick: boolean;
  values: Record<string, number | null>; at: string; person: string; program: string; calculations: string; made_with: string;
  results: { at: string; person: string; changed: Change[]; main: number | null }[];
}
interface Drawing { series: Series[]; x_label: string; y_label: string }
/** `differs`: calculating again from the stored file no longer gives the saved numbers. `warning`: why the template looks wrong. */
export interface Chart extends Drawing {
  overlays: Series[]; shade?: { name: string; x: number[]; y: number[] }; secondary: (Drawing & { title: string }) | null; log_x: boolean; log_y: boolean; differs: boolean; warning?: string;
}
/** What a correction would give. Nothing is saved. */
export interface Tried { chart: Chart; values: Run["values"]; error: string }
export interface Points { columns: string[]; total: number; step: number; rows: (number | null)[][] }

/** One line or set of points on a chart. */
export interface Series { name: string; x: number[]; y: number[]; style: string; color?: string | null; dash?: string; width?: number; front?: boolean; symbol?: string; size?: number }

export interface MixDetails {
  name: string; project: string; client: string; mix_type: string; binder: string; gmm: number | null; notes: string;
}
/** example: what to say about the example data in it, or nothing. */
export interface Mix extends MixDetails { id: string; created_at: string; created_by: string; example: string }
export interface MixListed extends Mix { changed_at: string; samples: number; tests: string[] }
/** What a search found: the mixes whose details match, and the samples with that number or name. `more`: how many samples are not listed. */
export interface Found { mixes: string[]; samples: { id: string; mix_id: string; mix: string; example: string; label: string; tab: string; kind: Kind; air_voids_pct: number | null }[]; more: number }

export interface ExampleMix { id: string; name: string; here: boolean }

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
  id: string; name: string; standard: string; usually: Kind; template_kind: string | null; templates: string[]; x_label: string; y_label: string; about: string;
  /** Points that can be chosen by hand, by the name the calculation uses, whether the start of the curve can be trimmed, and whether a fitted tail can be counted or left out. */
  picks: Record<string, string>; trim: boolean; tail: boolean;
  /** Whether one file tests several samples, and the wheels that each have their own results. */
  several: boolean; wheels: string[];
  /** Whether its report is about one file, as in versions 2 and 3, and what a limit in its report is called, if it can have one. */
  one_file: boolean; criteria: string;
  /** What is set on the machine. It is saved with a result and never changes a number. */
  conditions: { key: string; label: string; unit: string }[];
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
  columns: { name: string; first: number; smallest: number; largest: number }[]; example: boolean;
}
export interface Tests { tests: Test[]; templates: Template[]; dynamic_modulus: DmAbout }
/** How a machine file was read, before anything is saved. A wheel test has a curve for each wheel instead of x and y. `sample` is only a suggestion from the file's name. `warning` says why the template looks wrong. `recorded` is what the file itself says about the conditions and the sample's size. */
export interface FilePreview { name: string; problem: string; notes: string[]; warning: string; points: number; x: number[]; y: number[]; wheels: Series[]; recorded: Recorded; sample: string | null; example: boolean }

type Dimensions = Record<string, number | null>;
export type Recorded = Record<string, number>;
/** What the engineer gives for one file. A wheel test has several samples. The air voids are only used when there is no sample. */
export interface Entered { sample?: string | null; samples?: string[]; air_voids_pct: number | null; dimensions: Dimensions; conditions: Dimensions }
/** Only what is sent is changed. */
export type Correction = Partial<Entered> & { template?: string; picks?: Record<string, number | null>; trim_x?: number | null; tail?: boolean };
export interface Change { field: string; old: string | number | null; new: string | number | null }
/** One machine file and its newest result. `since` says what has changed about its sample after the result was saved. `too_low` names the wheels whose estimated rut is lower than what was already measured. */
export interface Run {
  id: string; test: string; label: string; file_name: string; file_sha256: string; error: string; notes: string[]; since: string[]; too_low: string;
  inputs: { samples: { id: string; label: string; tab: string; kind: Kind; air_voids_pct?: number | null }[]; air_voids: { pct: number | null; from: string }; dimensions: Dimensions; conditions: Record<string, number>; template: Template | null;
    picks: Record<string, number>; trim_x: number | null; tail?: boolean };
  /** Its result is only an estimate until someone chooses a point on the curve. */
  needs_pick: boolean;
  values: Record<string, number | null>; at: string; person: string; program: string; calculations: string; made_with: string;
  results: { at: string; person: string; changed: Change[]; main: number | string | null; estimated: boolean }[];
}
/** What one wheel gave. The rut can read "Max rut", as in version 2. `estimated`: it comes from the fitted curve, past the last pass. `manual`: a slope was chosen by hand. */
export interface Wheel {
  max_rut_mm: number | string | null; creep_slope: number | null; stripping_slope: number | null; sip_cycles: number | null; sip_ratio: number | null;
  measured_rut_mm: number | null; last_pass: number | null; estimated: boolean; manual: boolean; needs_pick: boolean; notes: string[];
}
interface Area { name: string; x: number[]; y: number[] }
interface Drawing { series: Series[]; x_label: string; y_label: string }
/** `differs`: calculating again from the stored file no longer gives the saved numbers. `warning`: why the template looks wrong. `recorded`: what the file says about the conditions and the sample's size. */
export interface Chart extends Drawing {
  overlays: Series[]; shade?: Area; shade_tail?: Area; secondary: (Drawing & { title: string }) | null; log_x: boolean; log_y: boolean; differs: boolean; warning?: string; recorded?: Recorded;
  /** The last pass, when the rut was estimated beyond it, and the pass it was estimated for. */
  extrapolated_from?: number | null; x_max?: number;
}
/** An average over `n` results. A rut can read "Max rut". */
export interface Statistic { average: number | string | null; sd: number | null; cov: number | null; n: number }
/** One result, side by side: a file, or one of its wheels. `left_out` says why it does not count in the average. `air_voids_apart`: how far its air voids are from the group's average, when that is more than the limit in the settings. */
export interface Compared {
  run: string; wheel: string; values: Record<string, number | string | null>; air_voids: number | null; left_out: { reason: string; person: string; at: string } | null;
  failed: boolean; estimated: boolean; needs_pick: boolean; air_voids_apart: number | null;
}
/** Results that were tested in the same way. `averaged`: whether they can share an average at all. `new`: an average that version 2 did not make. `wide`: the results whose scatter is above the limit in the settings. */
export interface Group { name: string; averaged: boolean; rows: Compared[]; counted: number; columns: Record<string, Statistic>; air_voids: Statistic; new: boolean; wide: string[]; notes: string[]; trends: Record<string, Trend> }
/** A straight line through one result of a group against air voids: y = intercept + slope × air voids. `why_not` says why there is none, and then nothing else is given. `samples` have different air voids. */
export type Trend = { why_not: string } & Partial<TrendLine>;
export interface TrendLine {
  slope: number; intercept: number; r2: number | null; lowest: number; highest: number; samples: number; without_air_voids: number;
  points: { run: string; wheel: string; air_voids: number; value: number }[]; line: { x: number[]; y: number[] };
}
export interface SideBySide { runs: Run[]; tests: { test: string; columns: Test["results"]; groups: Group[] }[] }
/** The averages of one mix in a comparison, the same as side by side. `name` of a row is the name of its file there. */
export type ComparedMix = Pick<Group, "counted" | "columns" | "air_voids" | "new" | "wide" | "notes"> & { mix: string; rows: (Compared & { name: string })[] };
/** Several mixes next to each other. A group has only mixes that are known to have been tested in the same way. `alone` is what cannot be compared, and why. */
export interface MixesCompared {
  mixes: { id: string; name: string; example: string }[]; tests: { test: string; columns: Test["results"]; groups: { name: string; mixes: ComparedMix[]; notes: string[] }[] }[];
  alone: { test: string; mix: string; name: string; why: string }[];
}
/** What reading the stored files again shows about the averages of one mix in a comparison. */
export interface Doubt { test: string; name: string; mix: string; notes: string[] }
/** What a correction would give. Nothing is saved. */
export interface Tried { chart: Chart; values: Run["values"]; error: string }
export interface Points { columns: string[]; total: number; step: number; rows: (number | null)[][] }

/** What can be chosen in a Dynamic Modulus test, and version 2's limits for its warnings. */
export interface DmAbout {
  id: string; name: string; standard: string; usually: Kind; volumetrics: Record<string, string>; gradation: Record<string, string>; grades: string[];
  binder_tests: Record<string, { name: string; columns: string[] }>; curves: Record<string, string>; limits: { rsq: number; cov: number };
}
/** A value the mix already has, and where it comes from. */
export type DmKnown = Record<string, { value: number | string; from: string }>;
/** An AMPT summary file. A specimen of null is not decided yet, and 0 is left out on purpose. */
export interface DmFile { name: string; sha256: string; specimen: number | null; temp_c: number | null }
export interface DmBinder { method: string; grade?: string; rows?: (number | null)[][]; A?: number | null; VTS?: number | null }
/** One point of the averages, or of one specimen, which has no scatter. */
export interface DmRow {
  target_temp_f: number; chamber_temp_f: number; frequency: number; E_psi: number; phase: number; logE: number; cov_E?: number | null; cov_phase?: number | null;
}
export interface DmFit {
  title: string; params: Record<string, number>; sse: number; phase_rsq: number | null; shift_factors: Record<string, number>; temperature_f: number[]; frequency: number[];
  reduced_frequency: number[]; E_measured: number[]; logE_measured: number[]; logE_predicted: number[]; phase: (number | null)[];
}
/** One Dynamic Modulus test as it was saved. A step that has not been entered yet is null. */
export interface Dm {
  id: string; label: string; warnings: string[]; since: string[]; at: string; person: string; program: string; calculations: string; made_with: string;
  inputs: {
    specimens: (Run["inputs"]["samples"][number] | null)[]; volumetrics: (Record<string, number> & { from: Record<string, string> }) | null; binder: DmBinder | null; files: DmFile[];
    gradation: Record<string, number> | null; hirsch: { name: string; sha256: string; rad_per_s: boolean } | null; curves: string[]; ref_temp_c: number; temp_source: string;
  };
  values: {
    files: Record<string, { identification: string; frequencies: number[]; file_temp_c: number | null; measured_c: [number, number] }>;
    volumetrics: Record<string, number> | null; binder: { A: number; VTS: number; rsq: number | null; source: string; log_temp: number[]; loglog_visc: number[] } | null;
    table: { temps_c: number[]; different_frequencies: boolean; average: DmRow[]; specimens: { specimen: number; rows: DmRow[] }[] } | null;
    black_space: { specimen: number | null; rsq: number | null }[]; witczak: { volumetrics: Record<string, number>; delta: number; alpha: number; E_psi: number[]; temperature_f: number[]; frequency: number[] } | null;
    hirsch: { temps_f: number[]; frequency: number[]; g_star_psi: number[]; E_psi: number[] } | null; curves: Record<string, DmFit>; errors: Record<string, string>;
  };
  results: { at: string; person: string; changed: Change[] }[];
}
/** The same with its charts, drawn again from the stored files. `problems`: files that could not be added. */
export interface DmShown extends Dm {
  differs: boolean; suggested: Record<string, { specimen: number | null; temp_c: number | null }>; charts: Record<string, Chart>; black_space: { points: Series; fit: Series | null }[]; problems?: string[];
}
/** Only what is sent is changed. */
export interface DmChanges {
  samples?: (string | null)[]; volumetrics?: Record<string, number | null>; binder?: DmBinder; files?: Omit<DmFile, "name">[]; remove_files?: string[]; gradation?: Record<string, number | null>;
  hirsch?: null; rad_per_s?: boolean; curves?: string[]; ref_temp_c?: number; temp_source?: string;
}
export type ReportFormat = "xlsx" | "pdf" | "csv" | "png";
/** What is typed in for a report. It is not kept with any result. */
export interface ReportTyped { date: string; technician: string }
export interface SavedReport { name: string; folder: string; id: string }
/** `mix` is the mix that was opened. If it is already on this computer, nothing is opened and `already` says how the two differ. */
export interface MixFileOpened { mix: string | null; already: { id: string; name: string; same: boolean; later_here: number; later_in_file: number } | null }
/** One saved result, calculated again. `apart`: how many of its numbers are not the same, of which `differences` has the largest. `size` is a part of the number, and null for what is not a number. */
export interface Rechecked {
  at: string; person: string; state: "same" | "close" | "different" | "not_run"; problems: string[]; values: number; apart: number; largest: number | null; error: string;
  differences: { name: string; saved: string; now: string; size: number | null }[]; calculations: string; made_with: string; same_calculations: boolean; same_computer: boolean;
}
export interface Recheck {
  at: string; calculations: string; made_with: string; changed_calculations: string[]; files: number; results: number; values: number; states: Record<Rechecked["state"], number>;
  tests: { id: string; test: string; label: string; removed: boolean; results: Rechecked[] }[];
}
/** `usual`: for each test, the conditions and sizes that are filled in when files are loaded. */
export interface Settings {
  institution: string; export_format: string; theme: string; cov_pct: number; cov_by_test: Record<string, number>; air_voids_apart_pct: number; weights_allowance_pct: number;
  usual: Record<string, Record<string, number>>; has_logo: boolean; data_folder: string;
}
/** Only what is sent is changed. A blank value for a test takes its own one away. */
export type SettingsChanges = Partial<Pick<Settings, "institution" | "export_format" | "theme" | "cov_pct" | "air_voids_apart_pct" | "weights_allowance_pct">>
  & { cov_by_test?: Record<string, number | null>; usual?: Record<string, Record<string, number | null>> };

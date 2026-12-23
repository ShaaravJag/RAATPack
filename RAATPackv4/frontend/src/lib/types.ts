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

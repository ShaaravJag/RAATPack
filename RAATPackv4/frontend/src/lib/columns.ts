import type { NumberField } from "./types";

/** The number columns, in the order of the lab's table, with the decimals the lab shows. */
export const COLUMNS: { field: NumberField; name: string; unit?: string; decimals: number }[] = [
  { field: "dry_g", name: "Wt in air", unit: "g", decimals: 1 },
  { field: "in_water_g", name: "Wt in water", unit: "g", decimals: 1 },
  { field: "surface_dry_g", name: "SSD", unit: "g", decimals: 1 },
  { field: "water_temp_c", name: "Water temp", unit: "°C", decimals: 1 },
  { field: "k", name: "k factor", decimals: 6 },
  { field: "gmb", name: "Gmb", decimals: 3 },
  { field: "gmm", name: "Gmm", decimals: 3 },
  { field: "air_voids_pct", name: "Air voids", unit: "%", decimals: 1 },
];

const NAMES: Record<string, string> = { tab: "Tab", kind: "Compacted or cut", type: "Sample type", number: "Sample ID" };
/** The name of a changed field, as the screens show it. */
export const fieldName = (field: string) => NAMES[field] ?? COLUMNS.find(c => c.field === field)?.name ?? field.replace(/^extra:/, "");

export const extraNames = (rows: { extra: Record<string, string> }[]) => [...new Set(rows.flatMap(r => Object.keys(r.extra)))];

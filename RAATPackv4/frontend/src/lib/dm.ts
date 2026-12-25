import type { Dm, DmRow, DmShown } from "./types";

/** What every step of a Dynamic Modulus test gets. `save` gives back why it could not be saved, or nothing. `at` is "new" until something is saved. */
export interface Step { mixId: string; test: DmShown | null; busy: boolean; save: (ask: (at: string) => Promise<DmShown>, message: string) => Promise<string> }
export const SPECIMENS = [1, 2, 3];

/** A specimen by its sample's number, which is always shown, or by its place in the test. */
export const specimenName = (inputs: Dm["inputs"] | undefined, n: number) => inputs?.specimens[n - 1]?.label ?? `Specimen ${n}`;
/** The points of the average, or of one specimen. */
export const rowsOf = (table: NonNullable<Dm["values"]["table"]>, specimen: number | null): DmRow[] => specimen === null ? table.average : table.specimens.find(s => s.specimen === specimen)!.rows;

/** A place for every specimen that is used at every temperature, coldest first, and the names of the files in each one. An empty place is a missing file. */
export function places(files: { name: string; specimen: number | null; temp: number | null | undefined }[]): { temps: number[]; specimens: number[]; at: (specimen: number, temp: number) => string[] } {
  const used = files.filter(f => f.specimen && typeof f.temp === "number");
  const sorted = (values: number[]) => [...new Set(values)].sort((a, b) => a - b);
  return { temps: sorted(used.map(f => f.temp as number)), specimens: sorted(used.map(f => f.specimen!)), at: (specimen, temp) => used.filter(f => f.specimen === specimen && f.temp === temp).map(f => f.name) };
}

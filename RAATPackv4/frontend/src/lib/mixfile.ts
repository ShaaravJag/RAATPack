import { count } from "./format";
import type { MixFileOpened } from "./types";

/** How a mix that is here differs from the same mix in a file. */
export function alreadyHere({ same, later_here, later_in_file }: NonNullable<MixFileOpened["already"]>): string {
  if (same) return "The file has the same data.";
  const file = `the file has ${count(later_in_file, "change")} that ${later_in_file === 1 ? "is" : "are"} not here`;
  const here = `the one here has ${count(later_here, "change")} that ${later_here === 1 ? "is" : "are"} not in the file`;
  if (later_here && later_in_file) return `Both were changed since: ${file}, and ${here}.`;
  if (later_in_file) return `The file is newer: ${file}.`;
  if (later_here) return `The file is older: ${here}.`;
  return "The file has different data, although both have the same history.";
}

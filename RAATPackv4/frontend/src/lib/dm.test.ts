import { describe, expect, it } from "vitest";
import { places, specimenName } from "./dm";
import type { Dm } from "./types";

describe("places", () => {
  const files = [{ name: "c", specimen: 2, temp: 20 }, { name: "a", specimen: 1, temp: 20 }, { name: "b", specimen: 1, temp: 4 }];

  it("puts files together by temperature, not by the order they were added", () => {
    const grid = places(files);
    expect(grid.temps).toEqual([4, 20]);
    expect(grid.specimens).toEqual([1, 2]);
    expect(grid.at(1, 4)).toEqual(["b"]);
    expect(grid.at(2, 20)).toEqual(["c"]);
  });
  it("leaves the place of a missing file empty", () => expect(places(files).at(2, 4)).toEqual([]));
  it("shows two files in one place", () => expect(places([...files, { name: "d", specimen: 1, temp: 4 }]).at(1, 4)).toEqual(["b", "d"]));
  it("leaves out files without a specimen or a temperature", () =>
    expect(places([{ name: "a", specimen: null, temp: 4 }, { name: "b", specimen: 0, temp: 4 }, { name: "c", specimen: 1, temp: null }, { name: "d", specimen: 1, temp: undefined }]).temps).toEqual([]));
  it("keeps a temperature of zero", () => expect(places([{ name: "a", specimen: 1, temp: 0 }]).at(1, 0)).toEqual(["a"]));
});

describe("specimenName", () => {
  const inputs = { specimens: [{ label: "AMPT · 7" }, null, null] } as unknown as Dm["inputs"];
  it("is the sample's number when it is known", () => expect(specimenName(inputs, 1)).toBe("AMPT · 7"));
  it("is its place in the test otherwise", () => { expect(specimenName(inputs, 2)).toBe("Specimen 2"); expect(specimenName(undefined, 3)).toBe("Specimen 3"); });
});

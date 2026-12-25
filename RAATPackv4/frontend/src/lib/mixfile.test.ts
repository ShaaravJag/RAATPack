import { expect, test } from "vitest";
import { alreadyHere } from "./mixfile";

const differs = (later_here: number, later_in_file: number, same = false) => alreadyHere({ id: "a", name: "Mix", same, later_here, later_in_file });

test("a mix that is already here is compared with the file in words", () => {
  expect(differs(0, 0, true)).toBe("The file has the same data.");
  expect(differs(0, 1)).toBe("The file is newer: the file has 1 change that is not here.");
  expect(differs(3, 0)).toBe("The file is older: the one here has 3 changes that are not in the file.");
  expect(differs(1, 2)).toBe("Both were changed since: the file has 2 changes that are not here, and the one here has 1 change that is not in the file.");
  expect(differs(0, 0)).toBe("The file has different data, although both have the same history.");
});

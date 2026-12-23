import { expect, test } from "vitest";
import { shown, typedNumber } from "./format";

test.each([["2.512", 2.512], [" 2 ", 2], [".5", 0.5], ["-1.", -1], ["", null], ["  ", null]])("%j is read as %j", (text, value) => {
  expect(typedNumber(text)).toBe(value);
});

test.each(["2,512", "2.5.1", "2.5 g", "1e3", "abc", "."])("%j is not taken for a number", text => {
  expect(typedNumber(text)).toBeUndefined();
});

test("shown never rounds a digit away", () => {
  expect(shown(4500, 1)).toBe("4500.0");
  expect(shown(10.18, 1)).toBe("10.18");
  expect(shown(0.99825, 3)).toBe("0.99825");
  expect(shown(0, 1)).toBe("0.0");
  expect(shown(null, 1)).toBe("");
});

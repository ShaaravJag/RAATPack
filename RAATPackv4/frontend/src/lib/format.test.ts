import { expect, test } from "vitest";
import { average, shown, typedNumber } from "./format";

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

test("an average is rounded as Excel shows it, also when it is exactly halfway", () => {
  expect([(6.4 + 6.3 + 6.2 + 7.0) / 4, 7.075, 1.005, 6.4749, 0.045, 7, -6.475].map(v => average(v))).toEqual(["6.48", "7.08", "1.01", "6.47", "0.05", "7.00", "-6.48"]);
  expect(average(12.25, 1)).toBe("12.3");
});

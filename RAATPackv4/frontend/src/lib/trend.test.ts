import { expect, test } from "vitest";
import { coefficient, equation, rSquared } from "./trend";

test("the equation keeps five digits that count, however small or large the numbers are", () => {
  expect([22.3, -2.2, 0, 0.00123456, -0.0000123456, 2164.349, 123456].map(coefficient)).toEqual(["22.300", "-2.2000", "0", "0.0012346", "-1.2346e-5", "2164.3", "1.2346e+5"]);
  expect(equation("Rut Depth (mm)", { intercept: 22.3, slope: -2.2 })).toBe("Rut Depth (mm) = 22.300 − 2.2000 × air voids (%)");
  expect(equation("y", { intercept: -1.5, slope: 0.25 })).toBe("y = −1.5000 + 0.25000 × air voids (%)");
});

test("R² is rounded as Excel shows it, and is not made up when it does not exist", () => {
  expect([0.9307692, 0.8125, 1].map(rSquared)).toEqual(["R² = 0.931", "R² = 0.813", "R² = 1.000"]);
  expect(rSquared(null)).toContain("every result is the same");
});

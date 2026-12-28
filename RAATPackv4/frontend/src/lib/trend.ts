import { average } from "./format";

/** Five digits that count, so a slope of -0.0000123 is not shown as zero. */
export function coefficient(value: number): string {
  const size = Math.abs(value);
  if (!size) return "0";
  return size < 1e-3 || size >= 1e5 ? value.toExponential(4) : value.toPrecision(5);
}

/** "Flexibility Index (FI) = 22.300 − 2.2000 × air voids (%)" */
export const equation = (label: string, { intercept, slope }: { intercept: number; slope: number }) =>
  `${label} = ${coefficient(intercept).replace("-", "−")} ${slope < 0 ? "−" : "+"} ${coefficient(Math.abs(slope))} × air voids (%)`;

export const rSquared = (r2: number | null) => r2 === null ? "no R², because every result is the same" : `R² = ${average(r2, 3)}`;

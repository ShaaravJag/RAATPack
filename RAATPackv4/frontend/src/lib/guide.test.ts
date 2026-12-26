import { expect, test } from "vitest";
import guide from "../../../docs/quick-guide.md?raw";
import { parts, pieces } from "./guide";

test("headings, paragraphs and lists are read, with Windows line ends too", () => {
  const text = "# A\n\nOne\ntwo **three**.\n\n## 1. B\n\n1. First\n2. Second\n\n- Dot\n";
  const read = [{ kind: "h1", lines: ["A"] }, { kind: "p", lines: ["One two **three**."] }, { kind: "h2", lines: ["1. B"] }, { kind: "ol", lines: ["First", "Second"] }, { kind: "ul", lines: ["Dot"] }];
  expect(parts(text)).toEqual(read);
  expect(parts(text.replace(/\n/g, "\r\n"))).toEqual(read);
  expect(pieces("One **two** three")).toEqual(["One ", "two", " three"]);
});

test("the guide uses nothing that is not read, and stays short enough for one page", () => {
  const lines = parts(guide).flatMap(p => p.lines);
  expect(lines.filter(l => /[`|<>\]_]|^\s*[-#]/.test(l))).toEqual([]);
  expect(lines.filter(l => pieces(l).length % 2 === 0)).toEqual([]);          // every ** is closed
  expect(guide.split(/\s+/).length).toBeLessThan(600);
});

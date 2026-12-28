/** One part of the guide: a heading, a paragraph, or a list. */
export interface Part { kind: "h1" | "h2" | "p" | "ol" | "ul"; lines: string[] }

/** Reads the few kinds of Markdown that docs/quick-guide.md uses, so the program shows the same words as the document. */
export function parts(text: string): Part[] {
  return text.trim().split(/\r?\n\s*\n/).map(block => {
    const lines = block.split(/\r?\n/), [, sign = ""] = /^(#{1,2}|\d+\.|-) /.exec(lines[0]) ?? [];
    const kind = sign === "#" ? "h1" : sign === "##" ? "h2" : sign === "-" ? "ul" : sign ? "ol" : "p";
    return { kind, lines: kind === "p" ? [lines.join(" ")] : lines.map(l => l.replace(/^\S+ /, "")) } as Part;
  });
}

/** The words of a line, and which of them are bold: every second piece. */
export const pieces = (line: string) => line.split("**");

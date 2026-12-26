import { afterEach, expect, test, vi } from "vitest";
import { api } from "./api";

const heard = vi.fn();
vi.stubGlobal("window", { dispatchEvent: (e: CustomEvent) => heard(e.detail) });
afterEach(() => heard.mockClear());

test("a refusal shows the program's own words", async () => {
  vi.stubGlobal("fetch", async () => new Response(JSON.stringify({ detail: "Enter a name." }), { status: 400 }));
  await expect(api.health()).rejects.toThrow("Enter a name.");
  expect(heard).toHaveBeenCalledWith(false);
});

test("no answer at all is reported as not responding", async () => {
  vi.stubGlobal("fetch", async () => { throw new TypeError("Failed to fetch"); });
  await expect(api.health()).rejects.toThrow("not responding");
  expect(heard).toHaveBeenCalledWith(true);
});

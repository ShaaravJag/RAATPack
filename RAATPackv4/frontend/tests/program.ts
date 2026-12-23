import { ChildProcess, spawn } from "node:child_process";
import { existsSync, mkdtempSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";
import { test as base } from "@playwright/test";

const BACKEND = resolve("../backend");       // the tests are run from the frontend folder
const PYTHON = [".venv/bin/python", ".venv/Scripts/python.exe"].map(p => join(BACKEND, p)).find(existsSync) ?? "python";

/** A copy of RAAT-Pack with its own empty data folder and a free port. It never touches real mixes. */
export class Program {
  folder = mkdtempSync(join(tmpdir(), "raatpack4-test-"));
  url = "";
  private running?: ChildProcess;

  async start() {
    const child = this.running = spawn(PYTHON, ["-m", "uvicorn", "raatpack4.api.app:app", "--port", "0"],
      { cwd: BACKEND, env: { ...process.env, RAATPACK4_DATA_DIR: this.folder } });
    this.url = await new Promise<string>((found, failed) => {
      let said = "";
      child.stderr!.on("data", part => {
        said += part;
        const at = /running on (http:\/\/127\.0\.0\.1:\d+)/.exec(said);
        if (at) found(at[1]);
      });
      child.on("exit", () => failed(new Error("RAAT-Pack did not start:\n" + said)));
    });
  }
  async stop() {
    const child = this.running!;
    const gone = new Promise(done => child.once("exit", done));
    child.kill();
    await gone;
  }
  async ask(path: string, method = "GET", body?: unknown) {
    const answer = await fetch(this.url + "/api" + path, { method, headers: { "Content-Type": "application/json" }, body: body ? JSON.stringify(body) : undefined });
    return answer.json();
  }
  /** Skips the first questions, for tests about something else. Gives back the new mix. */
  async withMix(name: string) {
    await this.ask("/person", "PUT", { name: "Test Person" });
    return this.ask("/mixes", "POST", { name });
  }
}

export const test = base.extend<{ program: Program }>({
  program: async ({}, use) => {
    const program = new Program();
    await program.start();
    await use(program);
    await program.stop();
    rmSync(program.folder, { recursive: true, force: true });
  },
  baseURL: async ({ program }, use) => use(program.url),
});
export { expect } from "@playwright/test";

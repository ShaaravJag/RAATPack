import { ChildProcess, execFile, spawn } from "node:child_process";
import { existsSync, mkdirSync, mkdtempSync, readFileSync, rmSync, symlinkSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";
import { promisify } from "node:util";
import { test as base } from "@playwright/test";

export const BACKEND = resolve("../backend");       // the tests are run from the frontend folder
const PYTHON = [".venv/bin/python", ".venv/Scripts/python.exe", "../build/.venv/bin/python", "../build/.venv/Scripts/python.exe"].map(p => join(BACKEND, p)).find(existsSync) ?? "python";
/** Something the tests do apart from the program. It is waited for in the background: while the tests stand still, the program closes
 *  their connection to it after five seconds, and the next request fails. */
export const python = async (...given: string[]) => (await promisify(execFile)(PYTHON, given, { cwd: BACKEND, maxBuffer: 1e8 })).stdout;

// The same tests can try the packaged program: RAATPACK4_APP=../build/dist/RAATPack4.app/Contents/MacOS/RAATPack4 npx playwright test
const APP = process.env.RAATPACK4_APP;
const [COMMAND, ...OPTIONS] = APP ? [resolve(APP), "--no-window"] : [PYTHON, "-m", "uvicorn", "raatpack4.api.app:app", "--port", "0"];
// It makes a list of the computer's fonts once, which takes ten seconds. The copies share it, or every test would be on a new computer.
const FONTS = join(tmpdir(), "raatpack4-test-fonts");

/** A copy of RAAT-Pack with its own empty data folder and a free port. It never touches real mixes. */
export class Program {
  folder = mkdtempSync(join(tmpdir(), "raatpack4-test-"));
  url = "";
  private running?: ChildProcess;

  async start() {
    const fonts = join(this.folder, "cache", "matplotlib");
    if (APP && !existsSync(fonts)) {
      [FONTS, join(this.folder, "cache")].forEach(f => mkdirSync(f, { recursive: true }));
      symlinkSync(FONTS, fonts, "junction");
    }
    const child = this.running = spawn(COMMAND, OPTIONS, { cwd: BACKEND, env: { ...process.env, RAATPACK4_DATA_DIR: this.folder } });
    this.url = await new Promise<string>((found, failed) => {
      let said = "";
      const listen = (part: unknown) => {
        said += part;
        const at = /(?:running on|open at) (http:\/\/127\.0\.0\.1:\d+)/.exec(said);
        if (at) found(at[1]);
      };
      child.stdout!.on("data", listen);
      child.stderr!.on("data", listen);
      child.on("exit", () => failed(new Error("RAAT-Pack did not start:\n" + said)));
      if (APP) this.noted(child).then(at => at && found(at));
    });
  }
  /** Where the packaged program is, from the note it leaves for a second copy. On Windows it has no console, so it cannot say it. */
  private async noted(child: ChildProcess) {
    while (child.exitCode === null) {
      try {
        const note = JSON.parse(readFileSync(join(this.folder, "running.json"), "utf-8")), at = `http://127.0.0.1:${note.port}`;
        if (note.pid === child.pid && (await fetch(at + "/api/health", { signal: AbortSignal.timeout(2000) })).ok) return at;
      } catch { /* not there yet */ }
      await new Promise(later => setTimeout(later, 50));
    }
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

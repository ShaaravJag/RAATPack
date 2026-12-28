import { Link } from "react-router-dom";
import { typedNumber } from "../lib/format";
import { fileSays, measure } from "../lib/tests";
import type { FilePreview, Test } from "../lib/types";

/** The conditions that every file in the list was tested under. What the files say is shown when it is something else, and is never filled in. */
export default function Conditions({ test, values, change, files }: { test: Test; values: Record<string, string>; change: (key: string, value: string) => void; files: FilePreview[] }) {
  return (
    <fieldset className="kinds"><legend>Test conditions, the same for every file in this list</legend>
      <div className="grid4">{test.conditions.map(c => {
        const entered = typedNumber(values[c.key] ?? "");
        const said = [...new Set(files.map(f => fileSays(c.key, entered, f.recorded)).filter(v => v !== null))];
        return (
          <div className="f" key={c.key}><label className="f"><span>{c.label}</span>
            <input className="i num" inputMode="decimal" value={values[c.key] ?? ""} onChange={e => change(c.key, e.target.value)} /></label>
            {!!said.length && <span className={"from" + (entered === null ? "" : " needs")}>{files.length === 1 ? "The file says" : "The files say"} {said.map(v => measure(v, c.unit)).join(" and ")}</span>}</div>);
      })}</div>
      <p className="small muted lead">They are saved with each result and never change a number. Load files that were tested under other conditions separately, or correct one later with Edit. The usual ones for each test are kept in <Link to="/settings">Settings</Link>.</p>
    </fieldset>
  );
}

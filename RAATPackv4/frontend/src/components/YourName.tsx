import { FormEvent, useState } from "react";
import { api } from "../lib/api";

/** Asked once, before anything can be saved. */
export default function YourName({ name, saved, cancel }: { name: string; saved: (name: string) => void; cancel?: () => void }) {
  const [text, setText] = useState(name);
  const [problem, setProblem] = useState("");
  async function submit(e: FormEvent) {
    e.preventDefault();
    try { saved((await api.savePerson(text)).name); } catch (err) { setProblem((err as Error).message); }
  }
  return (
    <div className="page narrow">
      <div className="pagehead"><div><h1>Your name</h1>
        <p>It is stored beside everything you save, so the record shows who did what. It stays on this computer.</p></div></div>
      <form className="panel" onSubmit={submit}><div className="pb col">
        <label className="f"><span>Name</span><input className="i" value={text} onChange={e => setText(e.target.value)} autoFocus /></label>
        {problem && <div className="alert err" role="alert">{problem}</div>}
        <div className="row">
          <button className="btn primary">Save</button>
          {cancel && <button className="btn" type="button" onClick={cancel}>Cancel</button>}
        </div>
      </div></form>
    </div>
  );
}

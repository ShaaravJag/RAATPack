import { useState } from "react";
import guide from "../../../docs/quick-guide.md?raw";
import { api } from "../lib/api";
import { parts, pieces, type Part } from "../lib/guide";

const [title, about, ...steps] = parts(guide);
const Words = ({ line }: { line: string }) => <>{pieces(line).map((p, at) => at % 2 ? <b key={at}>{p}</b> : p)}</>;

/** The quick guide, from the same text as the document, with the files to practice it with. */
export default function Guide() {
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState("");
  const [folder, setFolder] = useState("");
  async function get() {
    setBusy(true); setProblem("");
    try { setFolder((await api.practiceFiles()).folder); await api.openPracticeFiles(); } catch (err) { setProblem((err as Error).message); }
    setBusy(false);
  }
  return (
    <div className="page">
      <div className="pagehead"><div><h1>{title.lines[0]}</h1><p><Words line={about.lines[0]} /></p></div></div>
      <div className="col">
        <div className="row"><button className="btn primary" disabled={busy} onClick={get}>{busy && <span className="spin" />}Get the practice files</button>
          <span className="small muted wrap" role="status">{folder ? <>The folder is open. It is in {folder}</> : "Made-up machine files and air void tables. RAAT-Pack puts them in a folder and opens it."}</span></div>
        {problem && <div className="alert err" role="alert">{problem}</div>}
      </div>
      <article className="panel guide"><div className="pb">{steps.map((p, at) => <Shown key={at} part={p} />)}</div></article>
    </div>
  );
}

function Shown({ part: { kind, lines } }: { part: Part }) {
  if (kind === "ol" || kind === "ul") { const List = kind; return <List>{lines.map(l => <li key={l}><Words line={l} /></li>)}</List>; }
  const Tag = kind;
  return <Tag><Words line={lines[0]} /></Tag>;
}

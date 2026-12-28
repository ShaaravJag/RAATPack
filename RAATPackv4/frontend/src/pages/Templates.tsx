import { useState } from "react";
import EditTemplate from "../components/EditTemplate";
import { useToast } from "../components/Toast";
import { api } from "../lib/api";
import type { Template, TemplateList } from "../lib/types";
import useLoad from "../lib/useLoad";

/** Where the readings are in each machine's files. The built-in ones are version 2's and are never changed. */
export default function Templates() {
  const { data, problem, again } = useLoad(api.templates, "templates");
  const [editing, setEditing] = useState<Template | null>(null);
  const [removing, setRemoving] = useState("");
  const say = useToast();

  async function keep(ask: () => Promise<TemplateList>, message: string) {
    try { await ask(); await again(); setRemoving(""); say(message); }
    catch (err) { say((err as Error).message, "err"); }
  }
  if (editing && data) return <EditTemplate start={editing} kinds={data.kinds} close={() => setEditing(null)} saved={async name => { await again(); setEditing(null); say(`${name} saved`); }} />;
  const groups = data ? Object.entries(data.kinds).map(([kind, about]) => ({ kind, about, templates: data.templates.filter(t => t.kind === kind) })) : [];
  return (
    <div className="page">
      <div className="pagehead"><div><h1>File templates</h1>
        <p>A template says where the readings are in a machine's file, their units, and whether a sign or a starting value has to be corrected. Version 2's templates are built in. To change one, make a copy.</p></div>
        <label className="btn">Import a template<input type="file" accept=".xlsx" className="sronly" onChange={e => {
          const file = e.target.files?.[0]; e.target.value = "";
          if (file) keep(() => api.importTemplate(file), `${file.name} imported`); }} /></label></div>
      {problem && <div className="alert err" role="alert">{problem}</div>}
      {groups.map(g => (
        <section className="panel" key={g.kind} aria-labelledby={`kind-${g.kind}`}><div className="ph"><h2 id={`kind-${g.kind}`}>{g.about.name}</h2><span className="small muted">{g.about.tests}</span></div>
          <div className="pb"><div className="tw"><table className="t"><thead><tr><th>Template</th><th /><th className="n">Starts at row</th><th className="n">Sheet</th>
            {Object.entries(g.about.columns).map(([key, label]) => <th key={key}>{label}</th>)}</tr></thead>
            <tbody>{g.templates.map(t => (
              <tr key={t.id}><th scope="row">{t.name}{!t.builtin && <span className="tag">Yours</span>}</th>
                <td className="act">{removing === t.id ? <>Remove it? Saved results keep their own copy. <button className="btn sm" autoFocus onClick={() => keep(() => api.removeTemplate(t.id), `${t.name} removed`)}>Yes, remove it</button> <button className="btn sm" onClick={() => setRemoving("")}>Cancel</button></> : <>
                  <button className="btn sm" aria-label={`Copy ${t.name}`} onClick={() => setEditing({ ...t, id: "", builtin: false, name: `${t.name} (copy)` })}>Copy</button>{" "}
                  {!t.builtin && <><button className="btn sm" aria-label={`Edit ${t.name}`} onClick={() => setEditing(t)}>Edit</button>{" "}</>}
                  <a className="btn sm plain" aria-label={`Download ${t.name}`} href={api.templateFile(t.id)} download>Download</a>{" "}
                  {!t.builtin && <button className="btn sm" aria-label={`Remove ${t.name}`} onClick={() => setRemoving(t.id)}>Remove</button>}</>}</td>
                <td className="n">{t.data_start}</td><td className="n">{t.sheet}</td>
                {Object.keys(g.about.columns).map(key => <td key={key}>column {t.columns[key]}{t.units[key] && `, ${t.units[key]}`}</td>)}</tr>))}</tbody></table></div></div></section>))}
    </div>
  );
}

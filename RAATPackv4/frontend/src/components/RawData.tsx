import { api } from "../lib/api";
import type { Run, Test } from "../lib/types";
import useLoad from "../lib/useLoad";
import Dialog from "./Dialog";

/** The readings a result was calculated from, after the template was applied. */
export default function RawData({ mixId, test, run, close }: { mixId: string; test: Test; run: Run; close: () => void }) {
  const { data, problem } = useLoad(() => api.points(mixId, run.id), run.id);
  return (
    <Dialog title={`Data of ${run.label}`} close={close}>
      {problem ? <div className="alert err" role="alert">{problem}</div> : !data ? <div className="row"><span className="spin" /> Reading {run.file_name}…</div> : <>
        <p className="lead small">{data.total.toLocaleString("en-US")} readings from {run.file_name}{test.template_kind && ", after the file template was applied"}{test.trim && " and the curve was trimmed"}.
          {data.step > 1 && ` To keep this quick, every ${data.step}th one is listed. The calculation used all of them.`}</p>
        <div className="tw readings"><table className="t" aria-label="Readings"><thead><tr><th className="n">Reading</th>{data.columns.map(c => <th key={c} className="n">{c}</th>)}</tr></thead>
          <tbody>{data.rows.map(r => <tr key={r[0]}>{r.map((v, i) => <td key={i} className="n">{v ?? "–"}</td>)}</tr>)}</tbody></table></div></>}
      <div className="row"><a className="btn plain" href={api.originalFile(mixId, run.id)} download>Save the original file</a><button className="btn" autoFocus onClick={close}>Close</button></div>
    </Dialog>
  );
}

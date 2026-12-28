import { fieldName } from "../lib/columns";
import { time } from "../lib/format";
import type { Edit } from "../lib/types";

/** Every corrected value of a sample: what it was, what it became, who changed it and when. */
export default function Changes({ edits }: { edits: Edit[] }) {
  return <ul className="changes small">{edits.map((e, i) => (
    <li key={i}><b>{fieldName(e.field)}</b>: {e.old || "blank"} → {e.new || "blank"} <span className="muted">{e.person}, {time(e.at)}</span></li>))}</ul>;
}

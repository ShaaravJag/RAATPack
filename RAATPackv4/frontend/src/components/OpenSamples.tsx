import { Link, useParams } from "react-router-dom";
import type { Run } from "../lib/types";

/** Links to the pages of the samples in one file, under the row that was chosen. On the page of a sample, only the others. */
export default function OpenSamples({ mixId, samples }: { mixId: string; samples: Run["inputs"]["samples"] }) {
  const here = useParams().sampleId;
  return <>{samples.filter(s => s.id !== here).map(s => <Link key={s.id} className="from open" to={`/mix/${mixId}/sample/${s.id}`}>Everything about {s.label}</Link>)}</>;
}

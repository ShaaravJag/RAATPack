import { useEffect, useState } from "react";
import { api } from "./api";
import type { Chart, Run } from "./types";

export type Drawings = Record<string, { drawing?: Chart; problem?: string }>;

/** The drawings that were already asked for. A saved result never changes, so neither does its drawing: the mix and side by side show the same one. */
const asked = new Map<string, Promise<Chart>>();
const MOST = 60;

function draw(mixId: string, run: Run): Promise<Chart> {
  const key = [mixId, run.id, run.results.length].join(" ");
  let drawing = asked.get(key);
  if (!drawing) {
    drawing = api.chart(mixId, run.id);
    drawing.catch(() => asked.delete(key));                   // so that a problem is tried again the next time
    asked.set(key, drawing);
    if (asked.size > MOST) asked.delete(asked.keys().next().value!);
  }
  return drawing;
}

/** The curves of these runs, by run. A curve is drawn again when its result is. */
export default function useDrawings(mixId: string, runs: Run[]): Drawings {
  const [drawn, setDrawn] = useState<Drawings>({});
  const wanted = JSON.stringify(runs.map(r => [r.id, r.results.length]));
  useEffect(() => {
    let current = true;
    Promise.all(runs.map(r => draw(mixId, r).then(drawing => [r.id, { drawing }] as const, err => [r.id, { problem: err.message as string }] as const)))
      .then(all => { if (current) setDrawn(Object.fromEntries(all)); });
    return () => { current = false; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [mixId, wanted]);
  return drawn;
}

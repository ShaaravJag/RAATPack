/** Something to know about the row or group above, one line each. A note never says whether a result is good enough. */
export default function Notes({ notes }: { notes: string[] }) {
  return <>{notes.map(n => <div key={n}><b>Note: </b>{n}</div>)}</>;
}

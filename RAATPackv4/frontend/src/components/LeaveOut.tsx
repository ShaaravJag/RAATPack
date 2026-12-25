import { FormEvent, useState } from "react";
import Dialog from "./Dialog";

/** Asks why a result is left out of the average. Without a reason it cannot be. */
export default function LeaveOut({ name, was, save, close }: { name: string; was: string; save: (reason: string) => Promise<void>; close: () => void }) {
  const [reason, setReason] = useState(was);
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState("");

  async function send(e: FormEvent) {
    e.preventDefault();
    if (!reason.trim()) return setProblem("Give a short reason first.");
    setBusy(true);
    try { await save(reason); } catch (err) { setProblem((err as Error).message); setBusy(false); }
  }
  return (
    <Dialog title={was ? "Change the reason" : `Leave ${name} out of the average`} close={close}>
      <form className="col" onSubmit={send}>
        <p className="lead">Its result stays in the table and does not change. Your reason is saved with your name, and you can put it back at any time.</p>
        <label className="f"><span>Why is it left out?</span>
          <input className="i" autoFocus value={reason} maxLength={200} placeholder="For example: cracked while it was cut" aria-invalid={!!problem} onChange={e => { setReason(e.target.value); setProblem(""); }} /></label>
        {problem && <div className="alert err" role="alert">{problem}</div>}
        <div className="row"><button className="btn primary" disabled={busy}>{was ? "Save the reason" : "Leave it out"}</button><button type="button" className="btn" onClick={close}>Cancel</button></div>
      </form>
    </Dialog>
  );
}

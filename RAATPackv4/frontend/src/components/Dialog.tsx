import { ReactNode, useEffect, useRef, useState } from "react";

/** A box over the page. Escape closes it, and the button that opened it gets the focus back. */
export default function Dialog({ title, close, children }: { title: string; close: () => void; children: ReactNode }) {
  const box = useRef<HTMLDialogElement>(null);
  const [openedBy] = useState(() => document.activeElement as HTMLElement | null);
  useEffect(() => { box.current?.showModal(); return () => openedBy?.focus(); }, [openedBy]);
  return <dialog ref={box} className="modal" aria-label={title} onCancel={e => { e.preventDefault(); close(); }}><h2>{title}</h2>{children}</dialog>;
}

import { KeyboardEvent, useRef } from "react";
import type { Tab } from "../lib/types";

/** One tab for each compaction sheet in the lab's workbook. */
export default function SheetTabs({ tabs, open, choose }: { tabs: Tab[]; open: string; choose: (tab: string) => void }) {
  const buttons = useRef<(HTMLButtonElement | null)[]>([]);
  function onKeyDown(e: KeyboardEvent) {
    const at = tabs.findIndex(t => t.tab === open), last = tabs.length - 1;
    const to = { ArrowRight: at === last ? 0 : at + 1, ArrowLeft: at === 0 ? last : at - 1, Home: 0, End: last }[e.key];
    if (to === undefined) return;
    e.preventDefault();
    choose(tabs[to].tab);
    buttons.current[to]?.focus();
  }
  return (
    <div className="tabs sheets" role="tablist" aria-label="Compaction sheet" onKeyDown={onKeyDown}>
      {tabs.map((t, i) => (
        <button key={t.tab} ref={b => { buttons.current[i] = b; }} role="tab" type="button" id={`tab-${t.tab}`} aria-controls="sheet"
          aria-selected={t.tab === open} tabIndex={t.tab === open ? 0 : -1} className={t.tab === open ? "on" : ""}
          onClick={() => choose(t.tab)}>{t.name} <span className="howmany">{t.samples}</span></button>))}
    </div>
  );
}

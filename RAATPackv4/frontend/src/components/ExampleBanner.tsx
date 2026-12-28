import { createContext, useContext, useEffect, useState, type ReactNode } from "react";
import { useMatch } from "react-router-dom";
import { api, CHANGED } from "../lib/api";

const Example = createContext("");
/** What there is to say about the example data in the mix that is open, or nothing. */
export const useExample = () => useContext(Example);

/** Around every screen, so no page of a mix with example data can be without the words. It asks again after every change to the mix. */
export default function ExampleBanner({ children }: { children: ReactNode }) {
  const id = useMatch("/mix/:id/*")?.params.id ?? "";
  const [about, setAbout] = useState({ id: "", said: "" });
  useEffect(() => {
    if (!id) return;
    let open = true, newest = 0;
    const ask = () => { const mine = ++newest; api.mix(id).then(m => { if (open && mine === newest) setAbout({ id, said: m.example }); }, () => {}); };      // a page that cannot be opened says so itself
    ask();
    window.addEventListener(CHANGED, ask);
    return () => { open = false; window.removeEventListener(CHANGED, ask); };
  }, [id]);
  const said = about.id === id ? about.said : "";
  return <Example.Provider value={said}><div className="content">{said && <div className="example" role="note">{said}</div>}{children}</div></Example.Provider>;
}

/** In a list, beside the name of a mix with example data. */
export const ExampleTag = ({ said }: { said: string }) => said ? <> <span className="chip warn beside" title={said}>Example data</span></> : null;

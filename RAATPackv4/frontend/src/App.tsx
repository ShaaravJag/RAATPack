import { useCallback, useEffect, useState } from "react";
import { NavLink, Route, Routes, useLocation, useNavigate } from "react-router-dom";
import ErrorBoundary from "./components/ErrorBoundary";
import { ToastProvider } from "./components/Toast";
import YourName from "./components/YourName";
import { api, UNREACHABLE } from "./lib/api";
import AddTest from "./pages/AddTest";
import MixPage from "./pages/MixPage";
import Mixes from "./pages/Mixes";
import Templates from "./pages/Templates";

export default function App() {
  const [name, setName] = useState<string | null>(null);      // null until the program answers
  const [renaming, setRenaming] = useState(false);
  const [unreachable, setUnreachable] = useState(false);
  const place = useLocation();
  const go = useNavigate();

  // Any request that gets no answer raises the banner, and the next one that does lowers it.
  useEffect(() => {
    const heard = (e: Event) => setUnreachable((e as CustomEvent).detail);
    window.addEventListener(UNREACHABLE, heard);
    return () => window.removeEventListener(UNREACHABLE, heard);
  }, []);

  const connect = useCallback(() => { api.person().then(p => setName(p.name)).catch(() => {}); }, []);
  useEffect(connect, [connect]);

  useEffect(() => setRenaming(false), [place.key]);

  return (
    <ToastProvider>
      <div className="shell">
        <aside className="side">
          <div className="brand"><div className="mark">RA</div><div><b>RAAT-Pack</b><span>Version 4 · Rutgers Asphalt Pavement Lab</span></div></div>
          <nav className="nav"><NavLink to="/" className={({ isActive }) => isActive || place.pathname.startsWith("/mix/") ? "active" : ""}>Mixes</NavLink>
            <NavLink to="/templates" className={({ isActive }) => isActive ? "active" : ""}>File templates</NavLink></nav>
          <div className="sidefoot">
            {unreachable ? "Not connected" : name === null ? "Connecting…" : name && (
              <>Saving as <b>{name}</b> <button className="link" onClick={() => setRenaming(true)}>Change</button></>)}
          </div>
        </aside>
        <main className="main">
          {unreachable && (
            <div className="page" style={{ paddingBottom: 18 }}>
              <div className="alert err col" role="alert">
                <b>RAAT-Pack is not responding.</b>
                <span>Nothing on this screen will work until it does. Close RAAT-Pack and open it again. Saved mixes are safe.</span>
                <div><button className="btn sm" onClick={connect}>Try again</button></div>
              </div>
            </div>
          )}
          {/* A new page clears a screen that crashed. */}
          <ErrorBoundary key={place.pathname} onReset={() => go("/")}>
            {name === null ? null
              : !name || renaming
                ? <YourName name={name} saved={n => { setName(n); setRenaming(false); }} cancel={name ? () => setRenaming(false) : undefined} />
                : <Routes>
                    <Route path="/" element={<Mixes />} />
                    <Route path="/mix/:id" element={<MixPage />} />
                    <Route path="/mix/:id/add-test" element={<AddTest />} />
                    <Route path="/templates" element={<Templates />} />
                    <Route path="*" element={<Mixes />} />
                  </Routes>}
          </ErrorBoundary>
        </main>
      </div>
    </ToastProvider>
  );
}

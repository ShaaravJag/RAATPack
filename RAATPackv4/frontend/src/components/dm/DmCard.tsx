import { useEffect, useRef } from "react";
import { Link, useLocation } from "react-router-dom";
import { shown } from "../../lib/format";
import type { Dm, DmAbout } from "../../lib/types";

/** The Dynamic Modulus tests of a mix, one row for each. Their charts and data are on their own page. */
export default function DmCard({ mixId, about, tests }: { mixId: string; about: DmAbout; tests: Dm[] }) {
  const card = useRef<HTMLElement>(null), { state } = useLocation();
  useEffect(() => { if (state?.show === about.id) card.current?.scrollIntoView(); }, [state, about.id]);
  const page = `/mix/${mixId}/dynamic-modulus`;
  return (
    <section className="col testcard" ref={card} aria-labelledby="test-dm">
      <div className="row spread"><h3 id="test-dm">{about.name} <span className="muted small">{about.standard}</span></h3><Link className="btn sm plain" to={page}>Start another test</Link></div>
      {tests.filter(t => t.since.length).map(t => <div key={t.id} className="alert warn"><b>{t.label}: </b>{t.since.join(" ")}</div>)}
      <div className="tw"><table className="t dmtests" aria-label={`${about.name} tests`}><thead><tr><th>Specimens</th><th className="n">E*max (psi)</th><th className="n">Air voids (%)</th><th>Binder</th><th>Files</th><th>Master curves</th><th /></tr></thead>
        <tbody>{tests.map(t => {
          const v = t.inputs.volumetrics, b = t.values.binder, used = t.inputs.files.filter(f => f.specimen).length, fitted = Object.keys(t.values.curves), stuck = Object.keys(t.values.errors).length;
          return <tr key={t.id}><th scope="row"><Link to={`${page}?test=${t.id}`}>{t.label}</Link></th>
            <td className="n main">{t.values.volumetrics ? Math.round(t.values.volumetrics.EMAX).toLocaleString("en-US") : "–"}</td>
            <td className="n">{v ? <>{shown(v.air_voids, 1)}<span className="from">{v.from.air_voids}</span></> : "–"}</td>
            <td>{b ? <>{t.inputs.binder!.grade ?? b.source}<span className="from">A {b.A.toFixed(3)}, VTS {b.VTS.toFixed(3)}</span></> : "–"}</td>
            <td>{t.inputs.files.length ? `${used} used${used < t.inputs.files.length ? ` of ${t.inputs.files.length}` : ""}` : "–"}{!!t.warnings.length && <span className="from needs">{t.warnings.length === 1 ? "1 warning" : `${t.warnings.length} warnings`}</span>}</td>
            <td>{fitted.length ? fitted.map(k => <div key={k}>{about.curves[k]}</div>) : "–"}{!!fitted.length && <span className="from">at {shown(t.inputs.ref_temp_c, 0)} °C, {t.inputs.temp_source === "target" ? "target" : "chamber"} temperatures</span>}{!!stuck && <span className="from needs">{stuck} not fitted</span>}</td>
            <td><Link className="btn sm plain" to={`${page}?test=${t.id}`} aria-label={`Open ${t.label}`}>Open</Link></td></tr>;
        })}</tbody></table></div>
    </section>
  );
}

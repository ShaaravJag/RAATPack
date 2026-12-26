import { type FormEvent, type ReactNode, useState } from "react";
import { useToast } from "../components/Toast";
import { api } from "../lib/api";
import { shown, typedNumber } from "../lib/format";
import { applyTheme } from "../lib/theme";
import type { Settings as All, SettingsChanges, Test } from "../lib/types";
import useLoad from "../lib/useLoad";

type Save = (values: SettingsChanges) => Promise<string>;
const LIMITS = { cov_pct: "Scatter (COV) above (%)", air_voids_apart_pct: "Air voids further from the group's average than (percentage points)", weights_allowance_pct: "Pasted air voids further from what the weights give than (percentage points)" };
const text = (value: number | null | undefined) => shown(value, 0);

/** Version 3's settings, the limits for notes, and the usual conditions of each test. None of them changes a saved result. */
export default function Settings() {
  const { data, problem, again } = useLoad(() => Promise.all([api.settings(), api.tests(), api.health()]), "settings");
  const say = useToast();
  if (problem) return <div className="page"><div className="alert err" role="alert">The settings could not be opened. {problem}</div></div>;
  if (!data) return <div className="page"><div className="row"><span className="spin" /> Opening…</div></div>;
  const [settings, { tests, dynamic_modulus }, { version }] = data;

  /** Gives back what went wrong, or nothing. */
  const keep = async (ask: () => Promise<All>) => {
    try { applyTheme((await ask()).theme); await again(); say("Settings saved"); return ""; }
    catch (err) { return (err as Error).message; }
  };
  const save: Save = values => keep(() => api.changeSettings(values));
  return (
    <div className="page">
      <div className="pagehead"><div><h1>Settings</h1><p>They are for this computer. No setting changes a result that is already saved.</p></div></div>
      <Usual tests={tests} settings={settings} save={save} />
      <Limits tests={tests} settings={settings} save={save} dynamic={`${dynamic_modulus.name} keeps version 2's limits: a COV above ${dynamic_modulus.limits.cov}% and an R² below ${dynamic_modulus.limits.rsq}.`} />
      <Reports settings={settings} save={save} keep={keep} />
      <section className="panel" aria-labelledby="computer"><div className="ph"><h2 id="computer">This computer</h2></div><div className="pb col">
        <label className="f half"><span>Light or dark</span><select className="i" value={settings.theme} onChange={async e => { const why = await save({ theme: e.target.value }); if (why) say(why, "err"); }}>
          <option value="system">As this computer is set</option><option value="light">Light</option><option value="dark">Dark</option></select></label>
        <dl className="kv"><dt>Mixes are kept in</dt><dd className="wrap">{settings.data_folder}</dd><dt>Version of RAAT-Pack</dt><dd>{version}</dd></dl></div></section>
    </div>
  );
}

/** A panel with its own Save button. `ready` gives what to save, or words that say what is wrong. */
function Form({ id, title, about, ready, save, children }: { id: string; title: string; about: ReactNode; ready: () => SettingsChanges | string; save: Save; children: ReactNode }) {
  const [problem, setProblem] = useState("");
  const [busy, setBusy] = useState(false);
  async function submit(e: FormEvent) {
    e.preventDefault();
    const values = ready();
    if (typeof values === "string") return setProblem(values);
    setBusy(true); setProblem(await save(values)); setBusy(false);
  }
  return (
    <section className="panel" aria-labelledby={id}><div className="ph"><h2 id={id}>{title}</h2></div>
      <form className="pb col" onSubmit={submit} noValidate><p className="small muted lead">{about}</p>{children}
        {problem && <div className="alert err" role="alert">{problem}</div>}
        <div><button className="btn primary" disabled={busy}>Save {title.toLowerCase()}</button></div></form></section>
  );
}

function Usual({ tests, settings, save }: { tests: Test[]; settings: All; save: Save }) {
  const fields = (t: Test) => [...t.conditions, ...t.dimensions];
  const [typed, setTyped] = useState(() => Object.fromEntries(tests.map(t => [t.id, Object.fromEntries(fields(t).map(f => [f.key, text(settings.usual[t.id]?.[f.key])]))])));
  function ready() {
    const usual: Record<string, Record<string, number | null>> = {};
    for (const t of tests) for (const f of fields(t)) {
      const value = typedNumber(typed[t.id][f.key]);
      if (value === undefined) return `${t.name}: ${f.label} should be a number or blank.`;
      usual[t.id] = { ...usual[t.id], [f.key]: value };
    }
    return { usual };
  }
  return (
    <Form id="usual" title="Usual test conditions" ready={ready} save={save}
      about="These are filled in when you load files, and can be changed there. Leave blank what differs from sample to sample, such as a thickness. A sample's size is used in the calculation, so check it each time.">
      <div className="usual">{tests.map(t => <fieldset className="kinds" key={t.id}><legend>{t.name}</legend><div className="grid4">{fields(t).map(f => (
        <label className="f" key={f.key}><span>{f.label}</span><input className="i num" inputMode="decimal" value={typed[t.id][f.key]} onChange={e => setTyped(now => ({ ...now, [t.id]: { ...now[t.id], [f.key]: e.target.value } }))} /></label>))}</div></fieldset>)}</div>
    </Form>
  );
}

function Limits({ tests, settings, save, dynamic }: { tests: Test[]; settings: All; save: Save; dynamic: string }) {
  const [typed, setTyped] = useState<Record<string, string>>(() => Object.fromEntries(Object.keys(LIMITS).map(k => [k, text(settings[k as keyof typeof LIMITS])])));
  const [own, setOwn] = useState<Record<string, string>>(() => Object.fromEntries(tests.map(t => [t.id, text(settings.cov_by_test[t.id])])));
  function ready() {
    const out: SettingsChanges = { cov_by_test: {} };
    for (const [key, label] of Object.entries(LIMITS)) {
      const value = typedNumber(typed[key]);
      if (value === undefined || value === null) return `${label.replace(/ than \(.*| \(%\)$/, "")}: enter a number.`;
      out[key as keyof typeof LIMITS] = value;
    }
    for (const t of tests) {
      const value = typedNumber(own[t.id]);
      if (value === undefined) return `The COV limit for ${t.name} should be a number or blank.`;
      out.cov_by_test![t.id] = value;
    }
    return out;
  }
  return (
    <Form id="limits" title="Limits for notes" ready={ready} save={save} about="A limit only decides when something is pointed out. It never says pass or fail. The first two are for comparing samples side by side. The one for air voids is also how far the averages of two mixes may be apart before it is pointed out.">
      <div className="grid3">{Object.entries(LIMITS).map(([key, label]) => <label className="f" key={key}><span>{label}</span>
        <input className="i num" inputMode="decimal" value={typed[key]} onChange={e => setTyped(now => ({ ...now, [key]: e.target.value }))} /></label>)}</div>
      <fieldset className="kinds"><legend>Another COV limit for some tests (%)</legend><div className="grid4">{tests.map(t => <label className="f" key={t.id}><span>{t.name}</span>
        <input className="i num" inputMode="decimal" placeholder={typed.cov_pct} value={own[t.id]} onChange={e => setOwn(now => ({ ...now, [t.id]: e.target.value }))} /></label>)}</div>
        <p className="small muted lead">A blank one uses the COV limit above. {dynamic}</p></fieldset>
    </Form>
  );
}

function Reports({ settings, save, keep }: { settings: All; save: Save; keep: (ask: () => Promise<All>) => Promise<string> }) {
  const [institution, setInstitution] = useState(settings.institution);
  const [format, setFormat] = useState(settings.export_format);
  const [problem, setProblem] = useState("");
  const [version, setVersion] = useState(0);                // so a new logo is not shown as the old one
  const picture = async (ask: () => Promise<All>) => { setProblem(await keep(ask)); setVersion(v => v + 1); };
  return (
    <Form id="reports" title="Reports" ready={() => ({ institution, export_format: format })} save={save} about="What the reports start with. They are made on the Reports page of a mix.">
      <div className="grid3"><label className="f"><span>Institution</span><input className="i" value={institution} onChange={e => setInstitution(e.target.value)} /></label>
        <label className="f"><span>Format that is offered first</span><select className="i" value={format} onChange={e => setFormat(e.target.value)}><option value="xlsx">Excel</option><option value="pdf">PDF</option><option value="csv">CSV</option></select></label>
        <div className="f"><span className="small muted">Logo, at the top left of every report</span><div className="row">
          {settings.has_logo && <img className="logo" src={`${api.logo}?${version}`} alt="The logo for reports" />}
          <label className="btn">{settings.has_logo ? "Change the logo" : "Choose a logo"}<input type="file" accept=".png,.jpg,.jpeg" className="sronly" onChange={e => { const file = e.target.files?.[0]; e.target.value = ""; if (file) picture(() => api.setLogo(file)); }} /></label>
          {settings.has_logo && <button className="btn" type="button" onClick={() => picture(api.removeLogo)}>Remove the logo</button>}</div></div></div>
      {problem && <div className="alert err" role="alert">{problem}</div>}
    </Form>
  );
}

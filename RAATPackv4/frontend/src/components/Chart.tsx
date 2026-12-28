import { useEffect, useRef } from "react";
import Plotly from "plotly.js-basic-dist-min";
import { nearest } from "../lib/tests";
import type { Series } from "../lib/types";
import { useExample } from "./ExampleBanner";

export interface Shade { name: string; x: number[]; y: number[]; color?: string }
interface Props {
  series: Series[]; overlays?: Series[]; shades?: Shade[]; xLabel?: string; yLabel?: string; title?: string;
  logX?: boolean; logY?: boolean; powers?: boolean; height?: number; onClick?: (x: number, y: number) => void; hidden?: Set<string>;
  xRange?: [number, number] | null; yRange?: [number, number] | null; legend?: boolean; vlines?: { x: number; label: string; color?: string }[];
  bands?: { x0: number; x1: number; color?: string; label?: string }[]; y2?: { series: Series[]; label: string } | null;
  example?: boolean;            // for a file that is not in a mix yet. In a mix the chart knows it by itself
}
const PALETTE = ["#1f4e79", "#c00000", "#2e7d32", "#ed7d31", "#7030a0", "#00838f", "#8d6e63", "#455a64", "#c2185b", "#5d4037", "#0288d1", "#689f38"];

/** The same colours, light enough to see on the dark background. */
const ON_DARK = ["#7fb3e6", "#ff6b80", "#6fc27a", "#f2a25c", "#c39be6", "#4dc4cf", "#c4a497", "#a3b8c2", "#f48fb1", "#d0ae9d", "#64c8fa", "#b5d67a"];
const dark = () => document.documentElement.dataset.theme !== "light" && (document.documentElement.dataset.theme === "dark" || matchMedia("(prefers-color-scheme: dark)").matches);
/** For many samples on one chart: eight colours chosen so that neighbours differ for every kind of colour vision, and after eight the same ones again in another dash. Never a ninth colour. */
const COMPARED = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"], COMPARED_ON_DARK = ["#338ced", "#e76624", "#00a888", "#d28e05", "#e24d8b", "#0aac23", "#9887ef", "#eb6263"];
const DASHES = ["solid", "dash", "dot", "dashdot"], SYMBOLS = ["circle", "square", "diamond", "triangle-up"];
export const comparedLine = (i: number) => ({ color: (dark() ? COMPARED_ON_DARK : COMPARED)[i % 8], dash: DASHES[Math.floor(i / 8) % DASHES.length], symbol: SYMBOLS[Math.floor(i / 8) % SYMBOLS.length] });
/** For several mixes on one chart: every mix has its own shape as well, because its points are apart from each other. */
export const mixPoint = (i: number) => ({ color: comparedLine(i).color, symbol: SYMBOLS[(i + Math.floor(i / 8)) % SYMBOLS.length] });
export const curveColor = (i: number) => (dark() ? ON_DARK : PALETTE)[i % PALETTE.length];

/** The lines that explain a result, in colours that differ from the curves. The point that was used is drawn last, so another marker never hides it. */
export const explained = (overlays: Series[], first: number) => overlays.map((o, i) => ({ ...o, color: curveColor(first + i) })).sort((a, b) => Number(a.name === "Inflection point") - Number(b.name === "Inflection point"));

function css(name: string) { return getComputedStyle(document.documentElement).getPropertyValue(name).trim(); }

const sigOf = (list: Series[] | undefined) =>
  (list || []).map(s => [s.name, s.style, s.color, s.dash, s.width, s.front, dataOf(s)].join(",")).join("|");
const dataOf = (s: Series) => [s.x?.length, s.x?.[0], s.x?.[(s.x?.length || 1) - 1], s.y?.[0], s.y?.[(s.y?.length || 1) - 1]].join(",");

/** In the place of a chart that is still being drawn. */
export const Drawing = ({ height }: { height: number }) => <div className="drawing" style={{ height }} role="status"><span className="spin" /> Drawing the curves…</div>;

export default function Chart(p: Props) {
  const ref = useRef<HTMLDivElement>(null);
  const example = !!useExample() || !!p.example;
  // Keep the latest click handler reachable without making it an effect dependency: it is a new
  // closure on every render, and re-running the effect is what used to reset the zoom.
  const onClickRef = useRef(p.onClick);
  onClickRef.current = p.onClick;
  const lastSig = useRef<string>("");
  // The curves alone, without the lines that explain them. A zoom is kept while only those lines or the colours change.
  const view = [p.series.map(s => s.name + dataOf(s)).join("|"), sigOf(p.y2?.series), p.logX, p.logY, p.xRange, p.yRange].join("~");

  // Everything the drawing actually depends on, as a string. Identity-unstable props (arrays
  // rebuilt each render) collapse to the same signature when nothing material changed.
  const sig = [
    sigOf(p.series), sigOf(p.overlays), sigOf(p.shades as any), sigOf(p.y2?.series),
    p.xLabel, p.yLabel, p.title, p.logX, p.logY, p.powers, p.height,
    [...(p.hidden || [])].sort().join(","),
    JSON.stringify(p.xRange), JSON.stringify(p.yRange),
    JSON.stringify(p.vlines), JSON.stringify(p.bands), p.y2?.label, !!p.onClick, example,
  ].join("~");

  useEffect(() => {
    const el = ref.current; if (!el) return;
    const ink = css("--ink"), muted = css("--muted"), grid = css("--plot-grid"), bg = css("--plot-bg");
    const traces: any[] = [];
    (p.shades || []).forEach(s => traces.push({ x: s.x, y: s.y, type: "scatter", mode: "lines", fill: "tozeroy", fillcolor: (s.color || curveColor(0)) + "22", line: { width: 0 }, name: s.name, hoverinfo: "skip", showlegend: true }));
    p.series.forEach((s, i) => {
      if (p.hidden?.has(s.name)) return;
      const color = s.color || curveColor(i);
      traces.push({ x: s.x, y: s.y, type: "scatter", mode: s.style === "marker" ? "markers" : "lines", name: s.name,
        line: { color, width: s.width ?? 2, dash: s.dash ?? (s.style === "dashed" ? "dash" : "solid") }, marker: { color, size: s.size ?? 5, symbol: s.symbol ?? "circle" }, zorder: s.front ? 1 : 0 });
    });
    (p.overlays || []).forEach((s, i) => {
      if (p.hidden?.has(s.name)) return;
      const color = s.color || curveColor(i + 3);
      if (s.style === "marker") traces.push({ x: s.x, y: s.y, type: "scatter", mode: "markers", name: s.name, marker: { color, size: 10, symbol: "circle-open", line: { width: 2.5, color } } });
      else if (s.style === "band") traces.push({ x: s.x, y: s.y, type: "scatter", mode: "lines", name: s.name, line: { color, width: 6 }, opacity: .45 });
      else traces.push({ x: s.x, y: s.y, type: "scatter", mode: "lines", name: s.name, line: { color, width: 1.6, dash: s.style === "dashed" ? "dash" : "solid" } });
      if (p.onClick) traces[traces.length - 1].hoverinfo = "skip";      // a click always lands on the curve itself
    });
    (p.y2?.series || []).forEach((s, i) => traces.push({ x: s.x, y: s.y, yaxis: "y2", type: "scatter", mode: s.style === "marker" ? "markers" : "lines", name: s.name, marker: { color: s.color || curveColor(i + 5), size: 6, symbol: "diamond" }, line: { color: s.color || curveColor(i + 5), dash: "dot" } }));
    const shapes: any[] = [];
    const annotations: any[] = [];
    (p.vlines || []).forEach(v => { shapes.push({ type: "line", x0: v.x, x1: v.x, y0: 0, y1: 1, yref: "paper", line: { color: v.color || muted, width: 1, dash: "dot" } }); annotations.push({ x: v.x, y: 1, yref: "paper", text: v.label, showarrow: false, font: { size: 10, color: v.color || muted }, xanchor: "left", yanchor: "top" }); });
    (p.bands || []).forEach(b => { shapes.push({ type: "rect", x0: b.x0, x1: b.x1, y0: 0, y1: 1, yref: "paper", fillcolor: b.color || "#ed7d31", opacity: .12, line: { width: 0 } }); if (b.label) annotations.push({ x: (b.x0 + b.x1) / 2, y: .98, yref: "paper", text: b.label, showarrow: false, font: { size: 10, color: muted } }); });
    // Inside the drawing, so it is also on the chart when that is saved as a picture. Below the axis no curve can be under it.
    if (example) annotations.push({ x: 1, y: 0, xref: "paper", yref: "paper", xanchor: "right", yanchor: "top", yshift: -26, text: "<b>Example data</b>", showarrow: false, font: { size: 12, color: css("--crit") } });
    const layout: any = {
      paper_bgcolor: bg, plot_bgcolor: bg, font: { color: ink, family: '"Source Sans 3", Helvetica, Arial', size: 12 },
      margin: { l: 60, r: p.y2 ? 60 : 20, t: p.title ? 40 : 16, b: 48 },
      xaxis: { title: { text: p.xLabel || "" }, type: p.logX ? "log" : "linear", gridcolor: grid, zerolinecolor: grid, autorange: !p.xRange },
      yaxis: { title: { text: p.yLabel || "" }, type: p.logY ? "log" : "linear", gridcolor: grid, zerolinecolor: grid, autorange: !p.yRange },
      legend: { orientation: "h", x: 0, y: 1.02, yanchor: "bottom", font: { size: 11 } }, ...(p.legend === false && { showlegend: false }), hoverlabel: { namelength: -1 }, hovermode: "closest", shapes, annotations, height: p.height || 380,
    };
    // While a point is chosen, a click anywhere takes the reading at that displacement, as version 2 did.
    if (p.onClick) { Object.assign(layout, { hovermode: "x", hoverdistance: -1 }); Object.assign(layout.xaxis, { showspikes: true, spikemode: "across", spikethickness: 1, spikecolor: muted, spikedash: "dot" }); }
    // Only whole powers of ten, written as 10⁴ and not as 10k.
    if (p.powers) for (const [axis, log] of [[layout.xaxis, p.logX], [layout.yaxis, p.logY]]) if (log) Object.assign(axis, { exponentformat: "power", dtick: axis === layout.xaxis ? 2 : 1 });
    if (p.title) layout.title = { text: p.title, font: { size: 13, color: ink } };
    if (p.xRange) layout.xaxis.range = p.logX ? p.xRange.map(v => Math.log10(v)) : p.xRange;
    if (p.yRange) layout.yaxis.range = p.logY ? p.yRange.map(v => Math.log10(v)) : p.yRange;
    if (p.y2) layout.yaxis2 = { title: { text: p.y2.label }, overlaying: "y", side: "right", gridcolor: "transparent" };

    // Hold whatever the user zoomed to. Plotly clears autorange on the axis when they zoom, so
    // that flag is the record of "they chose this view" — worth keeping while they line up a
    // pick, and worth dropping as soon as the data underneath genuinely changes.
    const prev: any = (el as any).layout;
    if (prev && view === lastSig.current) {
      if (prev.xaxis?.autorange === false && prev.xaxis?.range)
        Object.assign(layout.xaxis, { range: [...prev.xaxis.range], autorange: false });
      if (prev.yaxis?.autorange === false && prev.yaxis?.range)
        Object.assign(layout.yaxis, { range: [...prev.yaxis.range], autorange: false });
    }
    lastSig.current = view;

    // Two quick clicks are two points, not a double-click, which would reset the zoom under the second one.
    Plotly.react(el, traces, layout, { responsive: true, displaylogo: false, modeBarButtonsToRemove: ["select2d", "lasso2d", ...(p.legend === false ? ["toImage"] : [])], ...(p.onClick && { doubleClickDelay: 0 }) });
    // The reading nearest to the click itself. Plotly's own answer can be the point the mouse was over up to 0.05 s earlier.
    const handler = (ev: any) => {
      const axis = (el as any)._fullLayout.xaxis, { x, y } = p.series[0];
      const i = nearest(x, axis.p2d(ev.event.clientX - el.getBoundingClientRect().left - axis._offset));
      onClickRef.current?.(x[i], y[i]);
    };
    (el as any).on?.("plotly_click", handler);
    return () => { (el as any).removeListener?.("plotly_click", handler); };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [sig]);
  // Fit the chart to its box whenever the box changes, for example when a scroll bar appears, and again once the
  // fonts have loaded, because the legend is measured with them.
  useEffect(() => {
    const el = ref.current!;
    const fit = () => { if ((el as any).layout && el.offsetWidth) Plotly.Plots.resize(el); };
    const watch = new ResizeObserver(fit);
    watch.observe(el);
    let open = true;
    document.fonts.load('12px "Source Sans 3"').then(() => { if (open && (el as any).layout) Plotly.redraw(el); });
    return () => { open = false; watch.disconnect(); Plotly.purge(el); };
  }, []);
  return <div className="chartbox" ref={ref} style={{ height: p.height || 380, cursor: p.onClick ? "crosshair" : "default" }} />;
}

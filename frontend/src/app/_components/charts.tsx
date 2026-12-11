"use client";

import {
  Chart as ChartJS,
  CategoryScale,
  LinearScale,
  PointElement,
  LineElement,
  BarElement,
  Filler,
  Tooltip,
  Legend,
  type ChartData,
  type ChartOptions,
} from "chart.js";
import { Bar, Line } from "react-chartjs-2";

ChartJS.register(CategoryScale, LinearScale, PointElement, LineElement, BarElement, Filler, Tooltip, Legend);

// Canvas text can't inherit CSS, so resolve the page font and ink once, in the browser only.
if (typeof window !== "undefined") {
  ChartJS.defaults.font.family = getComputedStyle(document.body).fontFamily || "sans-serif";
  ChartJS.defaults.color = "#5f4f3b";
}

/** Canvas cannot read CSS variables, so the palette from DESIGN.md is repeated here. */
export const PALETTE = {
  ink: "#483c2d",
  inkStrong: "#231b13",
  grid: "#dfd1b6",
  rule: "#cdbb99",
  paper: "#fcf9f2",
  accent: "#2f5d4a",
  moss: "#738528",
  ochre: "#b4851a",
  sienna: "#b4672a",
  brick: "#9a432e",
  umber: "#7a684f",
} as const;

export const SERIES = [PALETTE.accent, PALETTE.ochre, PALETTE.moss, PALETTE.sienna, PALETTE.brick, PALETTE.umber];

export const tooltipStyle = {
  backgroundColor: PALETTE.paper,
  titleColor: PALETTE.inkStrong,
  bodyColor: PALETTE.ink,
  borderColor: PALETTE.rule,
  borderWidth: 1,
  padding: 10,
  displayColors: true,
} as const;

export const axisStyle = {
  ticks: { color: PALETTE.ink, font: { family: "inherit" }, maxRotation: 0, autoSkip: true },
  grid: { color: PALETTE.grid },
  border: { color: PALETTE.grid },
} as const;

function isPlain(v: unknown): v is Record<string, unknown> {
  return typeof v === "object" && v !== null && !Array.isArray(v);
}

/** Deep-merge chart options so a caller can tweak one axis or plugin without dropping the defaults. */
function deepMerge<T>(base: T, extra: unknown): T {
  if (!isPlain(base) || !isPlain(extra)) return (extra === undefined ? base : (extra as T));
  const out: Record<string, unknown> = { ...base };
  for (const [k, v] of Object.entries(extra)) out[k] = isPlain(out[k]) && isPlain(v) ? deepMerge(out[k], v) : v;
  return out as T;
}

type Common = {
  /** Accessible summary read by screen readers in place of the canvas. */
  label: string;
  height?: number;
  /** Format the value axis, for example `(v) => v + "%"`. */
  formatValue?: (v: number) => string;
  max?: number;
  /** Tick spacing on the value axis. */
  step?: number;
  legend?: boolean;
  options?: ChartOptions<"line"> | ChartOptions<"bar">;
};

function scales(formatValue?: (v: number) => string, max?: number, step?: number) {
  return {
    x: { ...axisStyle, grid: { display: false } },
    y: {
      ...axisStyle,
      min: 0,
      ...(max !== undefined ? { max } : {}),
      ticks: { ...axisStyle.ticks, ...(step ? { stepSize: step } : {}), ...(formatValue ? { callback: (v: string | number) => formatValue(Number(v)) } : {}) },
    },
  };
}

/** Flat line chart: no fill, no glow, straight segments, palette colours only. */
export function FlatLine({ data, label, height = 240, formatValue, max, step, legend = false, options }: Common & { data: ChartData<"line"> }) {
  const merged = deepMerge(
    {
      responsive: true,
      maintainAspectRatio: false,
      interaction: { mode: "index" as const, intersect: false },
      plugins: { legend: { display: legend, position: "top" as const, labels: { color: PALETTE.ink, boxWidth: 10, usePointStyle: true } }, tooltip: tooltipStyle },
      layout: { padding: { top: 8, right: 8 } },
      scales: scales(formatValue, max, step),
    },
    options,
  ) as ChartOptions<"line">;
  return (
    <div role="img" aria-label={label} style={{ height }}>
      <Line data={data} options={merged} />
    </div>
  );
}

export function FlatBar({ data, label, height = 240, formatValue, max, step, legend = false, options }: Common & { data: ChartData<"bar"> }) {
  const merged = deepMerge(
    {
      responsive: true,
      maintainAspectRatio: false,
      plugins: { legend: { display: legend, position: "top" as const, labels: { color: PALETTE.ink, boxWidth: 10 } }, tooltip: tooltipStyle },
      layout: { padding: { top: 8 } },
      scales: scales(formatValue, max, step),
    },
    options,
  ) as ChartOptions<"bar">;
  return (
    <div role="img" aria-label={label} style={{ height }}>
      <Bar data={data} options={merged} />
    </div>
  );
}

/** Short "12 Mar" style label for chart axes. */
export function shortDate(iso: string): string {
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? iso : d.toLocaleDateString("en-GB", { day: "numeric", month: "short" });
}

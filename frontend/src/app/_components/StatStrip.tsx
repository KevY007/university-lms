import React, { ReactNode } from "react";

export type Stat = { label: string; value: ReactNode; hint?: string };

/** A single ruled strip of figures: label above, figure below, hairline between. */
export default function StatStrip({ stats, className = "mb-6" }: { stats: Stat[]; className?: string }) {
  return (
    <dl
      className={`${className} grid grid-cols-2 overflow-hidden rounded-xl border border-gray-200 bg-white sm:grid-flow-col sm:auto-cols-fr`}
    >
      {stats.map((s, i) => (
        <div
          key={s.label}
          className={`px-5 py-4 ${i % 2 === 1 ? "border-l border-gray-200 sm:border-l" : "sm:border-l"} ${
            i < 2 ? "" : "border-t border-gray-200 sm:border-t-0"
          } ${i === 0 ? "sm:border-l-0" : ""} ${stats.length % 2 === 1 && i === stats.length - 1 ? "col-span-2 sm:col-span-1" : ""}`}
        >
          <dt className="text-sm text-gray-700">{s.label}</dt>
          <dd className="mt-1 font-serif text-2xl font-semibold tabular-nums text-ink">{s.value}</dd>
          {s.hint && <p className="mt-0.5 text-xs text-gray-600">{s.hint}</p>}
        </div>
      ))}
    </dl>
  );
}

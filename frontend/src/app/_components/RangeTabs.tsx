"use client";

import type { InsightRange } from "@/lib/api";

const OPTIONS: Array<{ id: InsightRange; label: string }> = [
  { id: "30d", label: "30 days" },
  { id: "90d", label: "90 days" },
  { id: "term", label: "This term" },
];

/** Segmented control for the insight time range. */
export default function RangeTabs({ value, onChange }: { value: InsightRange; onChange: (r: InsightRange) => void }) {
  return (
    <div role="group" aria-label="Time range" className="inline-flex overflow-hidden rounded-md border border-gray-300 bg-white">
      {OPTIONS.map((o, i) => (
        <button
          key={o.id}
          type="button"
          aria-pressed={value === o.id}
          onClick={() => onChange(o.id)}
          className={`min-h-11 px-3 text-sm font-medium sm:min-h-9 ${i > 0 ? "border-l border-gray-300" : ""} ${
            value === o.id ? "bg-blue-600 text-white" : "text-gray-800 hover:bg-gray-100"
          }`}
        >
          {o.label}
        </button>
      ))}
    </div>
  );
}

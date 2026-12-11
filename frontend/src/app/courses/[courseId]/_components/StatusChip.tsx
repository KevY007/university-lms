import React from "react";

export type ChipTone = "neutral" | "accent" | "success" | "warning" | "danger";

const TONES: Record<ChipTone, string> = {
  neutral: "bg-gray-100 text-gray-700 border-gray-200",
  accent: "bg-blue-50 text-blue-800 border-blue-200",
  success: "bg-green-50 text-green-800 border-green-200",
  warning: "bg-yellow-50 text-yellow-800 border-yellow-200",
  danger: "bg-red-50 text-red-800 border-red-200",
};

/** Small tinted label. Always carries text, never colour alone. */
export default function StatusChip({ tone = "neutral", children, title }: { tone?: ChipTone; children: React.ReactNode; title?: string }) {
  return (
    <span title={title} className={`inline-flex items-center whitespace-nowrap rounded border px-1.5 py-0.5 text-xs font-medium ${TONES[tone]}`}>
      {children}
    </span>
  );
}

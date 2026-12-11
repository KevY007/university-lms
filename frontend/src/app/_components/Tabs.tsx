"use client";

import React from "react";

export type TabItem = { id: string; label: string };

type Props = {
  tabs: TabItem[];
  active: string;
  onChange: (id: string) => void;
  ariaLabel?: string;
  className?: string;
};

/** Underlined tab strip with arrow-key navigation. Pair the panel with role="tabpanel". */
export default function Tabs({ tabs, active, onChange, ariaLabel = "Sections", className = "mb-4" }: Props) {
  const move = (e: React.KeyboardEvent, index: number) => {
    if (e.key !== "ArrowRight" && e.key !== "ArrowLeft") return;
    e.preventDefault();
    const next = (index + (e.key === "ArrowRight" ? 1 : -1) + tabs.length) % tabs.length;
    onChange(tabs[next].id);
    (e.currentTarget.parentElement?.children[next] as HTMLElement | undefined)?.focus();
  };

  return (
    <div role="tablist" aria-label={ariaLabel} className={`flex overflow-x-auto overflow-y-hidden border-b border-gray-200 ${className}`}>
      {tabs.map((tab, i) => {
        const selected = tab.id === active;
        return (
          <button
            key={tab.id}
            type="button"
            role="tab"
            id={`tab-${tab.id}`}
            aria-selected={selected}
            aria-controls={`panel-${tab.id}`}
            tabIndex={selected ? 0 : -1}
            onClick={() => onChange(tab.id)}
            onKeyDown={(e) => move(e, i)}
            className={`-mb-px min-h-11 whitespace-nowrap border-b-2 px-4 py-2 text-sm font-semibold transition-colors ${
              selected ? "border-blue-600 text-blue-700" : "border-transparent text-gray-700 hover:border-gray-300 hover:text-ink"
            }`}
          >
            {tab.label}
          </button>
        );
      })}
    </div>
  );
}

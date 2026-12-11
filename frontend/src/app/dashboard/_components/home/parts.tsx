"use client";

import Link from "next/link";
import type { ReactNode } from "react";

/** A ruled section: hairline above, serif heading, optional action. Not a card. */
export function HomeSection({
  title,
  action,
  children,
  id,
  className = "",
}: {
  title: string;
  action?: ReactNode;
  children: ReactNode;
  id: string;
  className?: string;
}) {
  return (
    <section aria-labelledby={id} className={`border-t border-gray-200 pt-5 ${className}`}>
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <h2 id={id} className="text-xl font-semibold text-ink">{title}</h2>
        {action}
      </div>
      {children}
    </section>
  );
}

export function TextLink({ href, children }: { href: string; children: ReactNode }) {
  return (
    <Link href={href} className="inline-flex min-h-11 items-center text-sm font-semibold text-blue-700 underline sm:min-h-0">
      {children}
    </Link>
  );
}

export function LoadError({ message, onRetry }: { message: string; onRetry: () => void }) {
  return (
    <div role="alert" className="rounded-lg border border-red-200 bg-red-50 p-4 text-sm text-red-900">
      <p>{message}</p>
      <button type="button" onClick={onRetry} className="mt-2 min-h-11 rounded-md border border-red-300 bg-white px-3 font-medium hover:bg-red-100 sm:min-h-9">
        Try again
      </button>
    </div>
  );
}

/** "today", "tomorrow", "in 3 days", "2 days ago" */
export function daysPhrase(days: number): string {
  if (days === 0) return "today";
  if (days === 1) return "tomorrow";
  if (days === -1) return "yesterday";
  return days > 0 ? `in ${days} days` : `${Math.abs(days)} days ago`;
}

export function pctText(v: number | null | undefined): string {
  return v === null || v === undefined ? "—" : `${Math.round(v * 10) / 10}%`;
}

import React, { ReactNode } from "react";

type Props = { title: string; children?: ReactNode; action?: ReactNode; className?: string };

/** What this area is for, and the next step, instead of "nothing here". */
export default function EmptyState({ title, children, action, className = "" }: Props) {
  return (
    <div className={`rounded-lg border border-dashed border-gray-300 px-5 py-8 text-center ${className}`}>
      <p className="font-serif text-lg font-semibold text-ink">{title}</p>
      {children && <p className="mx-auto mt-1 max-w-md text-sm text-gray-700">{children}</p>}
      {action && <div className="mt-4 flex justify-center">{action}</div>}
    </div>
  );
}

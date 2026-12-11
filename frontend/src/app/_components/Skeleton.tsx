import React from "react";

export function SkeletonLine({ className = "" }: { className?: string }) {
  return <div className={`h-4 animate-pulse rounded bg-gray-200 ${className}`} />;
}

/** Placeholder rows for a list or table while data loads. */
export function SkeletonRows({ rows = 4, className = "" }: { rows?: number; className?: string }) {
  return (
    <div className={`space-y-4 ${className}`} role="status" aria-label="Loading">
      {Array.from({ length: rows }).map((_, i) => (
        <div key={i} className="space-y-2">
          <SkeletonLine className="w-2/5" />
          <SkeletonLine className="h-3 w-3/5" />
        </div>
      ))}
    </div>
  );
}

export function PageSkeleton() {
  return (
    <div className="p-6 xl:max-w-6xl xl:mx-auto" role="status" aria-label="Loading">
      <div className="mb-6 h-9 w-56 animate-pulse rounded bg-gray-200" />
      <div className="mb-6 h-24 animate-pulse rounded-xl border border-gray-200 bg-white" />
      <div className="grid gap-6 lg:grid-cols-2">
        <div className="h-72 animate-pulse rounded-xl border border-gray-200 bg-white" />
        <div className="h-72 animate-pulse rounded-xl border border-gray-200 bg-white" />
      </div>
    </div>
  );
}

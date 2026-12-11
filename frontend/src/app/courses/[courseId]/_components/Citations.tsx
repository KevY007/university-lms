"use client";

import React, { useState } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import type { Components } from "react-markdown";
import type { TutorSource } from "@/lib/api";

/** "file.pdf · page 3" */
export function sourceLabel(s: { file_name: string; page: number | null }): string {
  return s.page ? `${s.file_name} · page ${s.page}` : s.file_name;
}

/** Collapsible list of the passages a reply is based on. */
export function SourceList({ sources }: { sources: TutorSource[] }) {
  const [open, setOpen] = useState<number | null>(null);
  if (!sources.length) return null;
  return (
    <div className="mt-3 border-t border-gray-200 pt-2">
      <p className="text-xs font-semibold text-gray-700">Sources</p>
      <ol className="mt-1 space-y-1">
        {sources.map((s) => (
          <li key={s.ref} id={`src-${s.ref}`} className="text-xs">
            <button
              type="button"
              aria-expanded={open === s.ref}
              onClick={() => setOpen(open === s.ref ? null : s.ref)}
              className="flex min-h-8 w-full items-baseline gap-2 text-left text-gray-800 hover:text-blue-700"
            >
              <span className="inline-flex h-4 min-w-4 shrink-0 items-center justify-center rounded bg-gray-100 px-1 font-semibold text-gray-700">{s.ref}</span>
              <span className="min-w-0 flex-1 truncate underline decoration-gray-300 underline-offset-2">{sourceLabel(s)}</span>
              <span aria-hidden="true" className="text-gray-500">{open === s.ref ? "Hide" : "Show"}</span>
            </button>
            {open === s.ref && (
              <blockquote className="mt-1 whitespace-pre-wrap rounded border border-gray-200 bg-gray-50 px-3 py-2 text-gray-700">{s.snippet}</blockquote>
            )}
          </li>
        ))}
      </ol>
    </div>
  );
}

const baseComponents: Components = {
  strong: ({ children }) => <strong className="font-semibold">{children}</strong>,
  em: ({ children }) => <em className="italic">{children}</em>,
  h1: ({ children }) => <h3 className="mb-1 mt-3 text-base font-semibold">{children}</h3>,
  h2: ({ children }) => <h3 className="mb-1 mt-3 text-base font-semibold">{children}</h3>,
  h3: ({ children }) => <h4 className="mb-1 mt-2 text-sm font-semibold">{children}</h4>,
  ul: ({ children }) => <ul className="my-1 list-disc space-y-0.5 pl-5">{children}</ul>,
  ol: ({ children }) => <ol className="my-1 list-decimal space-y-0.5 pl-5">{children}</ol>,
  li: ({ children }) => <li className="leading-relaxed">{children}</li>,
  p: ({ children }) => <p className="mb-2 leading-relaxed last:mb-0">{children}</p>,
  code: ({ children, className }) =>
    className ? (
      <pre className="my-2 overflow-x-auto rounded border border-gray-200 bg-gray-100 p-3 font-mono text-xs leading-relaxed text-ink">
        <code>{children}</code>
      </pre>
    ) : (
      <code className="rounded bg-gray-100 px-1 py-0.5 font-mono text-xs">{children}</code>
    ),
  hr: () => <hr className="my-3 border-gray-200" />,
  blockquote: ({ children }) => <blockquote className="my-2 border-l border-gray-300 pl-3 text-gray-700">{children}</blockquote>,
  table: ({ children }) => (
    <div className="my-2 overflow-x-auto"><table className="min-w-full border border-gray-200 text-xs">{children}</table></div>
  ),
};

/**
 * Markdown reply with [n] markers turned into small superscript chips that jump to the matching source.
 * Only markers that match a real source ref are linked; a marker with no matching source is dropped
 * (models sometimes cite a number they were not given) so no stray "[2]" is shown.
 */
export function CitedMarkdown({ text, sources }: { text: string; sources: TutorSource[] }) {
  const refs = new Set(sources.map((s) => s.ref));
  const prepared = text.replace(/(\s*)\[(\d{1,2})\]/g, (_m, sp, n) => (refs.has(Number(n)) ? `${sp}[${n}](#src-${n})` : ""));
  const components: Components = {
    ...baseComponents,
    a: ({ children, href }) => {
      if (href?.startsWith("#src-")) {
        const n = href.slice(5);
        return (
          <sup>
            <a
              href={href}
              aria-label={`Source ${n}`}
              onClick={(e) => {
                e.preventDefault();
                document.getElementById(`src-${n}`)?.scrollIntoView({ block: "nearest", behavior: "smooth" });
              }}
              className="mx-0.5 inline-flex min-w-4 items-center justify-center rounded border border-blue-200 bg-blue-100 px-1 text-[11px] font-semibold leading-4 text-blue-900 no-underline hover:bg-blue-200"
            >
              {n}
            </a>
          </sup>
        );
      }
      return (
        <a href={href} target="_blank" rel="noopener noreferrer" className="text-blue-700 underline hover:text-blue-800">
          {children}
        </a>
      );
    },
  };
  return (
    <ReactMarkdown remarkPlugins={[remarkGfm]} components={components}>
      {prepared}
    </ReactMarkdown>
  );
}

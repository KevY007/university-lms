"use client";

import { useCallback, useEffect, useId, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { mdiMagnify } from "@mdi/js";
import Icon from "../../_components/Icon";
import { ApiError, searchEverything, type SearchResult, type SearchType } from "@/lib/api";

const GROUPS: Array<{ type: SearchType; label: string }> = [
  { type: "courses", label: "Courses" },
  { type: "people", label: "People" },
  { type: "materials", label: "Materials" },
  { type: "announcements", label: "Announcements" },
];

function isTyping(el: EventTarget | null): boolean {
  if (!(el instanceof HTMLElement)) return false;
  return el.isContentEditable || ["INPUT", "TEXTAREA", "SELECT"].includes(el.tagName);
}

/** Top-bar search button plus the dialog it opens. Opens with "/" or Ctrl/Cmd+K. */
export default function SearchPalette() {
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState("");
  const [results, setResults] = useState<SearchResult[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [active, setActive] = useState(0);
  const inputRef = useRef<HTMLInputElement>(null);
  const triggerRef = useRef<HTMLButtonElement>(null);
  const seq = useRef(0);
  const router = useRouter();
  const titleId = useId();
  const listId = useId();

  const close = useCallback(() => {
    setOpen(false);
    triggerRef.current?.focus();
  }, []);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.key === "k" || e.key === "K") && (e.ctrlKey || e.metaKey)) {
        e.preventDefault();
        setOpen((o) => !o);
      } else if (e.key === "/" && !e.ctrlKey && !e.metaKey && !e.altKey && !isTyping(e.target)) {
        e.preventDefault();
        setOpen(true);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  useEffect(() => {
    if (open) {
      setQuery("");
      setResults([]);
      setError(null);
      setActive(0);
      setTimeout(() => inputRef.current?.focus(), 0);
    }
  }, [open]);

  useEffect(() => {
    const q = query.trim();
    if (!open || q.length < 2) {
      setResults([]);
      setLoading(false);
      setError(null);
      return;
    }
    setLoading(true);
    const mine = ++seq.current;
    const t = setTimeout(async () => {
      try {
        const res = await searchEverything(q, undefined, 6);
        if (mine !== seq.current) return;
        setResults(res.results);
        setError(null);
        setActive(0);
      } catch (e) {
        if (mine !== seq.current) return;
        setResults([]);
        setError(e instanceof ApiError && e.status === 422 ? "Type at least two characters." : "Search isn't available right now. Try again in a moment.");
      } finally {
        if (mine === seq.current) setLoading(false);
      }
    }, 250);
    return () => clearTimeout(t);
  }, [query, open]);

  // Flat, ordered list for keyboard navigation (grouped as displayed).
  const ordered = GROUPS.flatMap((g) => results.filter((r) => r.type === g.type));

  const go = (r: SearchResult | undefined) => {
    if (!r || !r.href_hint) return;
    setOpen(false);
    router.push(r.href_hint);
  };

  const onKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === "Escape") {
      e.preventDefault();
      close();
    } else if (e.key === "ArrowDown") {
      e.preventDefault();
      setActive((a) => (ordered.length ? (a + 1) % ordered.length : 0));
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      setActive((a) => (ordered.length ? (a - 1 + ordered.length) % ordered.length : 0));
    } else if (e.key === "Enter") {
      e.preventDefault();
      go(ordered[active]);
    }
  };

  useEffect(() => {
    document.getElementById(`${listId}-${active}`)?.scrollIntoView({ block: "nearest" });
  }, [active, listId]);

  const q = query.trim();
  let index = -1;

  return (
    <>
      <button
        ref={triggerRef}
        type="button"
        onClick={() => setOpen(true)}
        aria-label="Search"
        aria-keyshortcuts="/ Control+K"
        className="my-2 ml-1 flex min-h-11 items-center gap-2 rounded-md border border-gray-300 bg-white px-3 text-sm text-gray-700 hover:border-gray-400 hover:text-ink sm:min-h-9 sm:min-w-56 sm:justify-start"
      >
        <Icon path={mdiMagnify} size="18" />
        <span className="hidden sm:inline">Search</span>
        <kbd className="ml-auto hidden rounded border border-gray-300 px-1.5 text-xs text-gray-600 lg:inline">Ctrl K</kbd>
      </button>

      {open && (
        <div className="fixed inset-0 z-[70] flex items-start justify-center px-3 pt-[12vh]" role="presentation">
          <div className="absolute inset-0 bg-ink/50" onClick={close} aria-hidden="true" />
          <div
            role="dialog"
            aria-modal="true"
            aria-labelledby={titleId}
            onKeyDown={onKeyDown}
            className="relative w-full max-w-xl overflow-hidden rounded-xl border border-gray-300 bg-white shadow-2xl"
          >
            <h2 id={titleId} className="sr-only">Search</h2>
            <div className="flex items-center gap-3 border-b border-gray-200 px-4">
              <Icon path={mdiMagnify} size="20" className="text-gray-600" />
              <input
                ref={inputRef}
                type="text"
                inputMode="search"
                enterKeyHint="search"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder="Search courses, people, materials, announcements"
                role="combobox"
                aria-expanded={ordered.length > 0}
                aria-controls={listId}
                aria-activedescendant={ordered.length ? `${listId}-${active}` : undefined}
                aria-autocomplete="list"
                autoComplete="off"
                className="h-14 w-full border-0 bg-transparent px-0 text-base focus:ring-0 focus:outline-none"
              />
              <button type="button" onClick={close} className="min-h-11 shrink-0 rounded px-2 text-sm font-medium text-gray-700 hover:text-ink">
                Close
              </button>
            </div>

            <div id={listId} role="listbox" aria-label="Search results" className="max-h-[55vh] overflow-y-auto">
              {q.length < 2 && <p className="px-4 py-6 text-sm text-gray-700">Type at least two characters. Press Esc to close.</p>}
              {q.length >= 2 && loading && ordered.length === 0 && <p className="px-4 py-6 text-sm text-gray-700">Searching…</p>}
              {error && <p role="alert" className="px-4 py-6 text-sm text-red-800">{error}</p>}
              {q.length >= 2 && !loading && !error && ordered.length === 0 && (
                <p className="px-4 py-6 text-sm text-gray-700">Nothing found for “{q}”. Try a shorter word or a name.</p>
              )}
              {GROUPS.map((g) => {
                const items = results.filter((r) => r.type === g.type);
                if (items.length === 0) return null;
                return (
                  <div key={g.type} role="group" aria-label={g.label}>
                    <p className="border-t border-gray-200 bg-gray-50 px-4 py-1.5 text-xs font-semibold tracking-wide text-gray-600 uppercase first:border-t-0">{g.label}</p>
                    {items.map((r) => {
                      index += 1;
                      const i = index;
                      const selected = i === active;
                      return (
                        <div
                          key={`${r.type}-${r.id}`}
                          id={`${listId}-${i}`}
                          role="option"
                          aria-selected={selected}
                          aria-disabled={!r.href_hint}
                          onMouseMove={() => setActive(i)}
                          onClick={() => go(r)}
                          className={`flex min-h-11 flex-col justify-center px-4 py-2 ${r.href_hint ? "cursor-pointer" : "cursor-default"} ${selected ? "bg-gray-100" : ""}`}
                        >
                          <span className="text-sm font-medium text-ink">{r.title}</span>
                          {r.subtitle && <span className="text-xs text-gray-700">{r.subtitle}</span>}
                        </div>
                      );
                    })}
                  </div>
                );
              })}
            </div>
          </div>
        </div>
      )}
    </>
  );
}

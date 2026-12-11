"use client";

import { useCallback, useEffect, useId, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { mdiBellOutline } from "@mdi/js";
import Icon from "../../_components/Icon";
import { fetchNotifications, fetchUnreadCount, markNotificationsSeen, type NotificationItem } from "@/lib/api";
import { relativeTime } from "../../_lib/dates";

const KIND_LABEL: Record<string, string> = {
  announcement: "Announcement",
  assignment_published: "New assignment",
  quiz_published: "New quiz",
  due_soon: "Due soon",
  graded: "Graded",
  needs_grading: "To grade",
  plagiarism_flag: "Similarity flag",
  drafts_waiting: "Drafts waiting",
  members_joined: "New members",
  ai_quota_warning: "AI allowance",
  course_full: "Course full",
};

/** Top-bar bell. The badge polls sparingly; opening the list marks everything as seen. */
export default function NotificationBell() {
  const [unread, setUnread] = useState(0);
  const [open, setOpen] = useState(false);
  const [items, setItems] = useState<NotificationItem[] | null>(null);
  const [error, setError] = useState(false);
  const rootRef = useRef<HTMLDivElement>(null);
  const buttonRef = useRef<HTMLButtonElement>(null);
  const router = useRouter();
  const panelId = useId();

  const refreshCount = useCallback(() => {
    if (document.visibilityState !== "visible") return;
    fetchUnreadCount().then((r) => setUnread(r.unread)).catch(() => undefined);
  }, []);

  useEffect(() => {
    refreshCount();
    const id = setInterval(refreshCount, 60_000);
    const onVisible = () => refreshCount();
    document.addEventListener("visibilitychange", onVisible);
    return () => {
      clearInterval(id);
      document.removeEventListener("visibilitychange", onVisible);
    };
  }, [refreshCount]);

  const toggle = async () => {
    if (open) {
      setOpen(false);
      return;
    }
    setOpen(true);
    setError(false);
    try {
      const res = await fetchNotifications(20);
      setItems(res.items);
      if (res.unread > 0) {
        markNotificationsSeen().then(() => setUnread(0)).catch(() => undefined);
      } else {
        setUnread(0);
      }
    } catch {
      setError(true);
    }
  };

  useEffect(() => {
    if (!open) return;
    const onDown = (e: MouseEvent) => {
      if (!rootRef.current?.contains(e.target as Node)) setOpen(false);
    };
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        setOpen(false);
        buttonRef.current?.focus();
      }
    };
    document.addEventListener("mousedown", onDown);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("mousedown", onDown);
      document.removeEventListener("keydown", onKey);
    };
  }, [open]);

  const go = (n: NotificationItem) => {
    setOpen(false);
    const target = n.href_hint ?? (n.course_id ? `/courses/${n.course_id}` : null);
    if (target) router.push(target);
  };

  return (
    <div ref={rootRef} className="relative flex items-center">
      <button
        ref={buttonRef}
        type="button"
        onClick={toggle}
        aria-label={unread > 0 ? `Notifications, ${unread} unread` : "Notifications"}
        aria-expanded={open}
        aria-controls={open ? panelId : undefined}
        className="navbar-item-label relative flex min-h-11 min-w-11 items-center justify-center px-3"
      >
        <Icon path={mdiBellOutline} size="22" />
        {unread > 0 && (
          <span
            aria-hidden="true"
            className="absolute top-1.5 right-1 min-w-5 rounded-full bg-red-600 px-1 text-center text-[11px] leading-5 font-semibold text-white"
          >
            {unread > 9 ? "9+" : unread}
          </span>
        )}
      </button>

      {open && (
        <div
          id={panelId}
          role="region"
          aria-label="Notifications"
          className="absolute top-full right-0 z-50 mt-1 w-96 max-w-[calc(100vw-1rem)] overflow-hidden rounded-xl border border-gray-300 bg-white shadow-xl"
        >
          <div className="border-b border-gray-200 px-4 py-3">
            <h2 className="font-serif text-lg font-semibold">Notifications</h2>
          </div>
          <div className="max-h-[60vh] overflow-y-auto">
            {error && <p role="alert" className="px-4 py-6 text-sm text-red-800">Couldn&rsquo;t load notifications. Try again in a moment.</p>}
            {!error && items === null && <p className="px-4 py-6 text-sm text-gray-700">Loading…</p>}
            {!error && items?.length === 0 && (
              <p className="px-4 py-6 text-sm text-gray-700">Nothing new. Announcements, due dates and marks will show up here.</p>
            )}
            <ul className="divide-y divide-gray-200">
              {items?.map((n) => (
                <li key={n.id}>
                  <button
                    type="button"
                    onClick={() => go(n)}
                    className={`flex min-h-11 w-full flex-col items-start gap-0.5 px-4 py-3 text-left hover:bg-gray-100 ${n.unread ? "bg-green-50" : ""}`}
                  >
                    <span className="flex w-full items-center justify-between gap-2 text-xs text-gray-700">
                      <span className="font-semibold">
                        {n.unread && <span className="sr-only">Unread. </span>}
                        {KIND_LABEL[n.kind] ?? "Update"}
                      </span>
                      <span>{relativeTime(n.created_at)}</span>
                    </span>
                    <span className={`text-sm text-ink ${n.unread ? "font-semibold" : ""}`}>{n.title}</span>
                    {n.body && <span className="line-clamp-2 text-sm text-gray-700">{n.body}</span>}
                  </button>
                </li>
              ))}
            </ul>
          </div>
        </div>
      )}
    </div>
  );
}

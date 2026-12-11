"use client";

/**
 * FloatingChatWidget — persistent quick-access chatroom button for all roles.
 *
 * HCI principles applied:
 * - Visibility: always visible badge shows unread activity count
 * - Feedback: notifications both in-app and via browser Notification API
 * - Efficiency: one click to jump to any course chatroom (no navigation steps)
 * - Recognition not recall: course names + last message shown in dropdown
 * - Keyboard shortcut: Alt+C toggles the panel from anywhere
 */

import { useEffect, useRef, useState, useCallback } from "react";
import { useRouter } from "next/navigation";
import { fetchChatroomSummary, ChatroomSummaryItem } from "@/lib/api";

// ── Local storage helpers ──────────────────────────────────────────────────────

function getLastRead(courseId: number): number {
  try {
    const v = localStorage.getItem(`chat_last_read_${courseId}`);
    return v ? parseInt(v, 10) : 0;
  } catch { return 0; }
}

export function markChatRead(courseId: number) {
  try { localStorage.setItem(`chat_last_read_${courseId}`, Date.now().toString()); }
  catch { /* ignore */ }
}

function getUnreadSince(item: ChatroomSummaryItem): boolean {
  if (!item.last_message) return false;
  const lastRead = getLastRead(item.course_id);
  const msgTime = new Date(item.last_message.created_at).getTime();
  return msgTime > lastRead;
}

// ── Browser notification helpers ───────────────────────────────────────────────

let notifPermission: NotificationPermission = "default";

function requestNotifPermission() {
  if (typeof window === "undefined" || !("Notification" in window)) return;
  if (Notification.permission === "default") {
    Notification.requestPermission().then(p => { notifPermission = p; });
  } else {
    notifPermission = Notification.permission;
  }
}

function showBrowserNotif(title: string, body: string, courseId: number, router: ReturnType<typeof useRouter>) {
  if (typeof window === "undefined" || !("Notification" in window)) return;
  if (Notification.permission !== "granted") return;
  if (document.visibilityState === "visible") return; // only when tab hidden

  const n = new Notification(title, {
    body,
    icon: "/favicon.ico",
    tag: `chat-${courseId}`,
  });
  n.onclick = () => {
    window.focus();
    router.push(`/courses/${courseId}/chatroom`);
    n.close();
  };
}

// ── Time formatting ────────────────────────────────────────────────────────────

function relativeTime(iso: string) {
  const diff = Date.now() - new Date(iso).getTime();
  const mins = Math.floor(diff / 60000);
  if (mins < 1) return "just now";
  if (mins < 60) return `${mins}m ago`;
  const hrs = Math.floor(mins / 60);
  if (hrs < 24) return `${hrs}h ago`;
  return `${Math.floor(hrs / 24)}d ago`;
}

// ── Course row in dropdown ─────────────────────────────────────────────────────

function CourseRow({
  item,
  hasNew,
  onClick,
}: {
  item: ChatroomSummaryItem;
  hasNew: boolean;
  onClick: () => void;
}) {
  const lastMsg = item.last_message;
  const preview = lastMsg?.is_deleted
    ? "Message deleted"
    : lastMsg?.message_type === "file"
    ? `File: ${lastMsg.upload_name ?? lastMsg.content ?? "attachment"}`
    : lastMsg?.message_type === "announcement"
    ? `Announcement: ${lastMsg.content}`
    : lastMsg?.content ?? "";

  const senderName = lastMsg?.sender_email?.split("@")[0] ?? "";

  return (
    <button
      onClick={onClick}
      className={`flex min-h-14 w-full items-start gap-3 border-b border-gray-200 px-4 py-3 text-left last:border-0 hover:bg-gray-100 ${hasNew ? "bg-blue-50" : ""}`}
    >
      <div className={`flex h-9 w-9 shrink-0 items-center justify-center rounded-md border text-xs font-semibold ${hasNew ? "border-blue-600 bg-blue-600 text-white" : "border-gray-300 bg-gray-100 text-gray-800"}`} aria-hidden="true">
        {item.course_name.slice(0, 2).toUpperCase()}
      </div>

      <div className="min-w-0 flex-1">
        <div className="flex items-center justify-between gap-2">
          <span className={`truncate text-sm ${hasNew ? "font-semibold text-ink" : "font-medium text-gray-900"}`}>{item.course_name}</span>
          <span className="flex shrink-0 items-center gap-2 text-xs text-gray-700">
            {item.online > 0 && <span>{item.online} online</span>}
            {lastMsg && <span className="whitespace-nowrap">{relativeTime(lastMsg.created_at)}</span>}
          </span>
        </div>
        {preview ? (
          <p className="mt-0.5 truncate text-xs text-gray-700">
            {senderName && <span className="font-medium">{senderName}: </span>}
            {preview}
          </p>
        ) : (
          <p className="mt-0.5 text-xs text-gray-700">No messages yet</p>
        )}
      </div>

      {hasNew && <span className="mt-2 h-2 w-2 shrink-0 rounded-full bg-blue-600" aria-label="New messages" />}
    </button>
  );
}

// ── In-app toast ───────────────────────────────────────────────────────────────

interface Toast {
  id: number;
  courseId: number;
  courseName: string;
  message: string;
}

function ToastNotification({ toast, onDismiss, onGo }: { toast: Toast; onDismiss: () => void; onGo: () => void }) {
  useEffect(() => {
    const t = setTimeout(onDismiss, 6000);
    return () => clearTimeout(t);
  }, [onDismiss]);

  return (
    <div role="status" className="flex w-full max-w-xs animate-fade-in items-start gap-3 rounded-lg border border-gray-300 bg-white p-3 shadow-md">
      <div className="min-w-0 flex-1">
        <p className="truncate text-xs font-semibold text-ink">{toast.courseName}</p>
        <p className="mt-0.5 line-clamp-2 text-xs text-gray-800">{toast.message}</p>
        <button onClick={onGo} className="mt-1 min-h-8 text-xs font-semibold text-blue-700 underline">Open chat</button>
      </div>
      <button onClick={onDismiss} aria-label="Dismiss notification" className="flex h-8 w-8 shrink-0 items-center justify-center text-gray-700 hover:text-ink">×</button>
    </div>
  );
}

// ── Main widget ────────────────────────────────────────────────────────────────

export default function FloatingChatWidget() {
  const router = useRouter();
  const [open, setOpen] = useState(false);
  const [items, setItems] = useState<ChatroomSummaryItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [toasts, setToasts] = useState<Toast[]>([]);
  const prevItems = useRef<Map<number, string | null>>(new Map()); // courseId → last_message.created_at
  const panelRef = useRef<HTMLDivElement>(null);
  const toastIdRef = useRef(0);

  const dismissToast = useCallback((id: number) => {
    setToasts(t => t.filter(x => x.id !== id));
  }, []);

  const pushToast = useCallback((item: ChatroomSummaryItem, msg: string) => {
    const id = ++toastIdRef.current;
    setToasts(t => [...t.slice(-2), { id, courseId: item.course_id, courseName: item.course_name, message: msg }]);
    showBrowserNotif(item.course_name, msg, item.course_id, router);
  }, [router]);

  const poll = useCallback(async () => {
    try {
      const data = await fetchChatroomSummary();
      setItems(data);
      setLoading(false);

      // Detect new messages
      data.forEach(item => {
        const lm = item.last_message;
        if (!lm) return;
        const prev = prevItems.current.get(item.course_id);
        const isNew = prev !== undefined && lm.created_at !== prev;
        if (isNew && getUnreadSince(item)) {
          const sender = lm.sender_email?.split("@")[0] ?? "Someone";
          const preview = lm.message_type === "file"
            ? `${sender} shared a file`
            : lm.is_announcement
            ? `Announcement: ${lm.content?.slice(0, 80)}`
            : `${sender}: ${lm.content?.slice(0, 80)}`;
          pushToast(item, preview ?? "New message");
        }
        prevItems.current.set(item.course_id, lm.created_at);
      });
      // First load — seed previous timestamps without triggering toasts
      if (prevItems.current.size === 0) {
        data.forEach(item => {
          prevItems.current.set(item.course_id, item.last_message?.created_at ?? null);
        });
      }
    } catch { /* ignore */ }
  }, [pushToast]);

  useEffect(() => {
    requestNotifPermission();
    poll();
    const interval = setInterval(poll, 30000);
    return () => clearInterval(interval);
  }, [poll]);

  // Alt+C global shortcut
  useEffect(() => {
    const handler = (e: KeyboardEvent) => {
      if (e.altKey && e.key.toLowerCase() === "c") {
        e.preventDefault();
        setOpen(v => !v);
      }
    };
    window.addEventListener("keydown", handler);
    return () => window.removeEventListener("keydown", handler);
  }, []);

  // Click outside to close
  useEffect(() => {
    const handler = (e: MouseEvent) => {
      if (panelRef.current && !panelRef.current.contains(e.target as Node)) setOpen(false);
    };
    if (open) document.addEventListener("mousedown", handler);
    return () => document.removeEventListener("mousedown", handler);
  }, [open]);

  const unreadItems = items.filter(getUnreadSince);
  const totalUnread = unreadItems.length;
  const totalOnline = items.reduce((a, b) => a + b.online, 0);

  const goToChat = (courseId: number) => {
    markChatRead(courseId);
    setOpen(false);
    router.push(`/courses/${courseId}/chatroom`);
  };

  return (
    <>
      <div className="pointer-events-none fixed bottom-20 right-3 z-[9998] flex flex-col items-end gap-2 sm:right-4">
        {toasts.map(t => (
          <div key={t.id} className="pointer-events-auto">
            <ToastNotification
              toast={t}
              onDismiss={() => dismissToast(t.id)}
              onGo={() => { dismissToast(t.id); goToChat(t.courseId); }}
            />
          </div>
        ))}
      </div>

      <div ref={panelRef} className="fixed bottom-3 right-3 z-[9999] flex flex-col items-end gap-2 sm:bottom-4 sm:right-4">
        {open && (
          <div
            role="dialog"
            aria-label="Course chats"
            className="flex w-80 max-w-[calc(100vw-1.5rem)] animate-fade-in flex-col overflow-hidden rounded-xl border border-gray-300 bg-white shadow-lg"
            style={{ maxHeight: "min(480px, calc(100dvh - 7rem))" }}
          >
            <div className="flex items-start justify-between gap-2 border-b border-gray-200 px-4 py-3">
              <div>
                <h2 className="text-base font-semibold">Course chats</h2>
                <p className="text-xs text-gray-700">
                  {totalOnline > 0 ? `${totalOnline} online` : "No one online"}
                  {totalUnread > 0 && ` · ${totalUnread} with new messages`}
                </p>
              </div>
              <button onClick={() => setOpen(false)} aria-label="Close course chats" className="flex h-11 w-11 items-center justify-center text-gray-700 hover:text-ink">×</button>
            </div>

            {typeof window !== "undefined" && "Notification" in window && Notification.permission === "default" && (
              <button
                onClick={() => Notification.requestPermission().then(p => { notifPermission = p; })}
                className="min-h-11 border-b border-gray-200 px-4 py-2 text-left text-sm font-semibold text-blue-700 underline"
              >
                Turn on desktop notifications
              </button>
            )}

            <div className="flex-1 overflow-y-auto">
              {loading ? (
                <p className="px-4 py-6 text-sm text-gray-700" role="status">Loading chats…</p>
              ) : items.length === 0 ? (
                <p className="px-4 py-6 text-sm text-gray-700">No chats yet. Each course you are part of has its own chat.</p>
              ) : (
                items.map(item => (
                  <CourseRow key={item.course_id} item={item} hasNew={getUnreadSince(item)} onClick={() => goToChat(item.course_id)} />
                ))
              )}
            </div>

            <p className="border-t border-gray-200 px-4 py-2 text-xs text-gray-700">Updates every 30 seconds. Alt+C opens this from anywhere.</p>
          </div>
        )}

        <button
          onClick={() => setOpen(v => !v)}
          aria-expanded={open}
          aria-label={totalUnread > 0 ? `Course chats, ${totalUnread} with new messages` : "Course chats"}
          title="Course chats (Alt+C)"
          className="relative flex h-12 w-12 items-center justify-center rounded-full border border-blue-800 bg-blue-600 text-white hover:bg-blue-700"
        >
          <svg className="h-5 w-5" fill="none" stroke="currentColor" viewBox="0 0 24 24" aria-hidden="true">
            {open ? (
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M6 18L18 6M6 6l12 12" />
            ) : (
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M8 12h.01M12 12h.01M16 12h.01M21 12c0 4.418-4.03 8-9 8a9.863 9.863 0 01-4.255-.949L3 20l1.395-3.72C3.512 15.042 3 13.574 3 12c0-4.418 4.03-8 9-8s9 3.582 9 8z" />
            )}
          </svg>
          {!open && totalUnread > 0 && (
            <span className="absolute -right-1 -top-1 flex h-5 min-w-5 items-center justify-center rounded-full border border-white bg-red-600 px-1 text-xs font-semibold text-white">
              {totalUnread > 9 ? "9+" : totalUnread}
            </span>
          )}
        </button>
      </div>
    </>
  );
}

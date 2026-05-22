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
    ? `📎 ${lastMsg.upload_name ?? lastMsg.content ?? "File"}`
    : lastMsg?.message_type === "announcement"
    ? `📢 ${lastMsg.content}`
    : lastMsg?.content ?? "";

  const senderName = lastMsg?.sender_email?.split("@")[0] ?? "";

  return (
    <button
      onClick={onClick}
      className={`w-full text-left px-4 py-3 flex items-start gap-3 hover:bg-gray-50 dark:hover:bg-slate-700/60 transition-colors border-b border-gray-100 dark:border-slate-700/50 last:border-0 group ${
        hasNew ? "bg-indigo-50/60 dark:bg-indigo-950/30" : ""
      }`}
    >
      {/* Course avatar */}
      <div className={`w-10 h-10 rounded-xl flex items-center justify-center shrink-0 font-bold text-sm text-white transition-transform group-hover:scale-105 ${
        hasNew ? "bg-indigo-600 dark:bg-indigo-500" : "bg-slate-400 dark:bg-slate-600"
      }`}>
        {item.course_name.slice(0, 2).toUpperCase()}
      </div>

      {/* Content */}
      <div className="flex-1 min-w-0">
        <div className="flex items-center justify-between gap-2">
          <span className={`text-sm font-semibold truncate ${
            hasNew ? "text-indigo-700 dark:text-indigo-300" : "text-gray-800 dark:text-slate-200"
          }`}>
            {item.course_name}
          </span>
          <div className="flex items-center gap-1.5 shrink-0">
            {item.online > 0 && (
              <span className="text-[10px] text-green-600 dark:text-green-400 flex items-center gap-0.5">
                <span className="w-1.5 h-1.5 rounded-full bg-green-500 dark:bg-green-400 animate-pulse" />
                {item.online}
              </span>
            )}
            {lastMsg && (
              <span className="text-[10px] text-gray-400 dark:text-slate-500 whitespace-nowrap">
                {relativeTime(lastMsg.created_at)}
              </span>
            )}
          </div>
        </div>

        {preview ? (
          <p className="text-xs text-gray-500 dark:text-slate-400 truncate mt-0.5">
            {senderName && <span className="font-medium">{senderName}: </span>}
            {preview}
          </p>
        ) : (
          <p className="text-xs text-gray-400 dark:text-slate-500 mt-0.5 italic">No messages yet</p>
        )}
      </div>

      {/* Unread dot */}
      {hasNew && (
        <div className="w-2.5 h-2.5 rounded-full bg-indigo-500 dark:bg-indigo-400 shrink-0 mt-1.5 shadow-sm shadow-indigo-300" />
      )}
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
    const t = setTimeout(onDismiss, 5000);
    return () => clearTimeout(t);
  }, [onDismiss]);

  return (
    <div className="flex items-start gap-3 bg-white dark:bg-slate-800 border border-indigo-200 dark:border-indigo-700 rounded-2xl shadow-xl p-3.5 max-w-xs w-full animate-slide-in">
      <div className="w-9 h-9 rounded-xl bg-indigo-600 dark:bg-indigo-500 flex items-center justify-center text-white font-bold text-sm shrink-0">
        {toast.courseName.slice(0, 2).toUpperCase()}
      </div>
      <div className="flex-1 min-w-0">
        <p className="text-xs font-bold text-indigo-700 dark:text-indigo-300 truncate">{toast.courseName}</p>
        <p className="text-xs text-gray-600 dark:text-slate-300 mt-0.5 line-clamp-2">{toast.message}</p>
        <button
          onClick={onGo}
          className="mt-1.5 text-[11px] font-semibold text-indigo-600 dark:text-indigo-400 hover:underline"
        >
          Open chat →
        </button>
      </div>
      <button onClick={onDismiss} className="text-gray-400 dark:text-slate-500 hover:text-gray-600 dark:hover:text-slate-300 text-sm shrink-0 mt-0.5">✕</button>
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
    showBrowserNotif(`💬 ${item.course_name}`, msg, item.course_id, router);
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
            ? `📢 ${lm.content?.slice(0, 80)}`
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
      {/* ── Toast stack (bottom-right, above FAB) ─────────────────────────── */}
      <div className="fixed bottom-24 right-4 z-[9998] flex flex-col gap-2 items-end pointer-events-none">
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

      {/* ── Floating button + panel wrapper ───────────────────────────────── */}
      <div ref={panelRef} className="fixed bottom-5 right-5 z-[9999] flex flex-col items-end gap-3">

        {/* Panel */}
        {open && (
          <div className="w-80 max-w-[calc(100vw-2.5rem)] bg-white dark:bg-slate-900 rounded-3xl shadow-2xl border border-gray-200 dark:border-slate-700 overflow-hidden flex flex-col"
            style={{ maxHeight: "min(520px, calc(100vh - 120px))" }}>

            {/* Panel header */}
            <div className="px-4 py-3.5 bg-gradient-to-r from-indigo-600 to-violet-600 dark:from-indigo-700 dark:to-violet-700">
              <div className="flex items-center justify-between">
                <div>
                  <h2 className="text-sm font-bold text-white">Course Chatrooms</h2>
                  <p className="text-xs text-indigo-200 mt-0.5">
                    {totalOnline > 0 ? `${totalOnline} people online` : "No one online"}
                    {totalUnread > 0 && ` · ${totalUnread} new`}
                  </p>
                </div>
                <div className="flex items-center gap-2">
                  <span className="text-[10px] text-indigo-300 bg-indigo-700/60 rounded-full px-2 py-0.5">
                    Alt+C
                  </span>
                  <button onClick={() => setOpen(false)}
                    className="w-7 h-7 rounded-full bg-indigo-500/30 hover:bg-indigo-500/50 text-white flex items-center justify-center text-sm transition-colors">
                    ✕
                  </button>
                </div>
              </div>

              {/* Request notification permission if not granted */}
              {typeof window !== "undefined" && "Notification" in window && Notification.permission === "default" && (
                <button
                  onClick={() => Notification.requestPermission().then(p => { notifPermission = p; })}
                  className="mt-2.5 w-full flex items-center gap-2 px-3 py-2 bg-white/10 hover:bg-white/20 rounded-xl text-xs text-white transition-colors"
                >
                  <span className="text-base">🔔</span>
                  <span>Enable browser notifications</span>
                </button>
              )}
            </div>

            {/* Course list */}
            <div className="overflow-y-auto flex-1">
              {loading ? (
                <div className="flex items-center justify-center h-24 gap-2">
                  <div className="w-4 h-4 rounded-full border-2 border-indigo-500 border-t-transparent animate-spin" />
                  <span className="text-xs text-gray-400 dark:text-slate-500">Loading chatrooms…</span>
                </div>
              ) : items.length === 0 ? (
                <div className="flex flex-col items-center justify-center h-32 gap-2">
                  <span className="text-3xl">💬</span>
                  <p className="text-xs text-gray-400 dark:text-slate-500 text-center px-4">
                    No chatrooms yet. Enroll in a course to start chatting.
                  </p>
                </div>
              ) : (
                items.map(item => (
                  <CourseRow
                    key={item.course_id}
                    item={item}
                    hasNew={getUnreadSince(item)}
                    onClick={() => goToChat(item.course_id)}
                  />
                ))
              )}
            </div>

            {/* Footer hint */}
            <div className="px-4 py-2.5 border-t border-gray-100 dark:border-slate-700 bg-gray-50 dark:bg-slate-800/50">
              <p className="text-[10px] text-gray-400 dark:text-slate-500 text-center">
                Click a course to open its chatroom · Updates every 30s
              </p>
            </div>
          </div>
        )}

        {/* FAB button */}
        <button
          onClick={() => setOpen(v => !v)}
          title="Course Chatrooms (Alt+C)"
          className={`relative w-14 h-14 rounded-full shadow-lg hover:shadow-xl transition-all duration-200 flex items-center justify-center text-white ${
            open
              ? "bg-violet-600 dark:bg-violet-700 scale-95"
              : "bg-indigo-600 dark:bg-indigo-700 hover:bg-indigo-700 dark:hover:bg-indigo-600 hover:scale-110"
          }`}
        >
          {/* Chat icon */}
          {open ? (
            <svg className="w-6 h-6" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M6 18L18 6M6 6l12 12" />
            </svg>
          ) : (
            <svg className="w-6 h-6" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2}
                d="M8 12h.01M12 12h.01M16 12h.01M21 12c0 4.418-4.03 8-9 8a9.863 9.863 0 01-4.255-.949L3 20l1.395-3.72C3.512 15.042 3 13.574 3 12c0-4.418 4.03-8 9-8s9 3.582 9 8z" />
            </svg>
          )}

          {/* Unread badge */}
          {!open && totalUnread > 0 && (
            <span className="absolute -top-1 -right-1 min-w-[20px] h-5 bg-red-500 text-white text-[10px] font-bold rounded-full flex items-center justify-center px-1 shadow-md animate-pulse">
              {totalUnread > 9 ? "9+" : totalUnread}
            </span>
          )}

          {/* Online pulse ring when someone is online */}
          {!open && totalOnline > 0 && totalUnread === 0 && (
            <span className="absolute -top-0.5 -right-0.5 w-3.5 h-3.5 bg-green-500 rounded-full border-2 border-white dark:border-slate-800" />
          )}
        </button>

        {/* Keyboard shortcut tooltip (shown briefly on first load) */}
        {!open && (
          <div className="absolute bottom-16 right-0 pointer-events-none">
            <span className="text-[10px] text-gray-400 dark:text-slate-500 bg-white dark:bg-slate-800 border border-gray-200 dark:border-slate-700 rounded-full px-2 py-1 shadow whitespace-nowrap opacity-0 group-hover:opacity-100">
              Alt+C
            </span>
          </div>
        )}
      </div>

      {/* Slide-in animation */}
      <style>{`
        @keyframes slide-in {
          from { opacity: 0; transform: translateY(10px) scale(0.97); }
          to   { opacity: 1; transform: translateY(0)    scale(1); }
        }
        .animate-slide-in { animation: slide-in 0.2s ease-out; }
      `}</style>
    </>
  );
}

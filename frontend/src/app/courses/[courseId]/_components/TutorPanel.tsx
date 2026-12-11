"use client";

import { mdiChevronLeft, mdiDelete, mdiMicrophone, mdiPlus, mdiSend, mdiStop } from "@mdi/js";
import { useCallback, useEffect, useRef, useState } from "react";
import Icon from "../../../_components/Icon";
import Button from "../../../_components/Button";
import EmptyState from "../../../_components/EmptyState";
import { SkeletonRows } from "../../../_components/Skeleton";
import {
  ApiError,
  ChatMessageInfo,
  ChatSessionInfo,
  TutorStatus,
  createChatSession,
  deleteChatSession,
  fetchAIChatMessages,
  fetchChatSessions,
  sendChatMessage,
  transcribeAudio,
} from "@/lib/api";
import { CitedMarkdown, SourceList } from "./Citations";
import ConfirmDialog from "./ConfirmDialog";
import { relativeTime } from "../_lib/format";

type Props = {
  courseId: number;
  courseName: string;
  userRole: "Student" | "Faculty" | "Admin";
  /** Students get a shortcut into the practice quiz. */
  onPractice?: () => void;
  /** Teachers can jump to the Materials tab when the tutor has nothing to read. */
  onOpenMaterials?: () => void;
};

type Notice = { tone: "info" | "error"; text: string; retryAfter?: number; canRetry?: boolean };

const STUDENT_PROMPTS = [
  "Explain a key idea from this course in simple terms.",
  "What should I revise before the next quiz?",
  "Summarise the most recent material.",
];

const TEACHER_PROMPTS = [
  "Suggest a lesson plan for the next topic.",
  "What are common misconceptions about this material?",
  "Give me analogies I can use in class.",
];

function describeError(e: unknown): Notice {
  if (e instanceof ApiError) {
    const wait = e.retryAfter && e.retryAfter > 0 ? ` Try again in ${e.retryAfter} second${e.retryAfter === 1 ? "" : "s"}.` : "";
    if (e.status === 429) return { tone: "info", text: `You're asking quickly, so I'm pacing replies.${wait}`, retryAfter: e.retryAfter, canRetry: true };
    if (e.status === 503) return { tone: "info", text: `The tutor is busy or not available at the moment.${wait}`, retryAfter: e.retryAfter, canRetry: true };
    return { tone: "error", text: e.message || "Something went wrong.", canRetry: true };
  }
  return { tone: "error", text: "Something went wrong. Check your connection and try again.", canRetry: true };
}

export default function TutorPanel({ courseId, courseName, userRole, onPractice, onOpenMaterials }: Props) {
  const isTeacher = userRole === "Faculty" || userRole === "Admin";
  const prompts = isTeacher ? TEACHER_PROMPTS : STUDENT_PROMPTS;
  const botLabel = isTeacher ? "Teaching coach" : "AI tutor";

  const [sessions, setSessions] = useState<ChatSessionInfo[]>([]);
  const [loadingSessions, setLoadingSessions] = useState(true);
  const [active, setActive] = useState<ChatSessionInfo | null>(null);
  const [mobileView, setMobileView] = useState<"list" | "chat">("list");
  const [messages, setMessages] = useState<ChatMessageInfo[]>([]);
  const [statuses, setStatuses] = useState<Record<number, TutorStatus>>({});
  const [loadingMessages, setLoadingMessages] = useState(false);
  const [input, setInput] = useState("");
  const [sending, setSending] = useState(false);
  const [slow, setSlow] = useState(false);
  const [notice, setNotice] = useState<Notice | null>(null);
  const [countdown, setCountdown] = useState(0);
  const [pendingDelete, setPendingDelete] = useState<ChatSessionInfo | null>(null);
  const [recording, setRecording] = useState(false);
  const [transcribing, setTranscribing] = useState(false);

  const bottomRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLTextAreaElement>(null);
  const recorderRef = useRef<MediaRecorder | null>(null);
  const chunksRef = useRef<Blob[]>([]);
  const lastSent = useRef<string>("");

  const loadSessions = useCallback(async () => {
    setLoadingSessions(true);
    try {
      setSessions(await fetchChatSessions(courseId));
    } catch (e) {
      setNotice(describeError(e));
    } finally {
      setLoadingSessions(false);
    }
  }, [courseId]);

  useEffect(() => {
    loadSessions();
  }, [loadSessions]);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ block: "end", behavior: "smooth" });
  }, [messages, sending]);

  // Wait-time countdown for 429/503 notices.
  useEffect(() => {
    if (countdown <= 0) return;
    const t = setTimeout(() => setCountdown((c) => c - 1), 1000);
    return () => clearTimeout(t);
  }, [countdown]);

  // After a few seconds of waiting, explain why: the first answer after a quiet period loads the search index.
  useEffect(() => {
    if (!sending) { setSlow(false); return; }
    const t = setTimeout(() => setSlow(true), 6000);
    return () => clearTimeout(t);
  }, [sending]);

  async function openSession(s: ChatSessionInfo) {
    setActive(s);
    setMobileView("chat");
    setNotice(null);
    setLoadingMessages(true);
    try {
      setMessages(await fetchAIChatMessages(courseId, s.id));
      setStatuses({});
    } catch (e) {
      setNotice(describeError(e));
    } finally {
      setLoadingMessages(false);
    }
  }

  function newConversation() {
    setActive(null);
    setMessages([]);
    setStatuses({});
    setNotice(null);
    setInput("");
    setMobileView("chat");
    setTimeout(() => inputRef.current?.focus(), 0);
  }

  async function send(text?: string) {
    const content = (text ?? input).trim();
    if (!content || sending) return;
    lastSent.current = content;
    setInput("");
    setSending(true);
    setNotice(null);

    let session = active;
    if (!session) {
      try {
        const { session_id, title } = await createChatSession(courseId);
        session = { id: session_id, title, created_at: new Date().toISOString(), message_count: 0 };
        setActive(session);
        setSessions((prev) => [session!, ...prev]);
      } catch (e) {
        setInput(content);
        setSending(false);
        setNotice(describeError(e));
        return;
      }
    }

    const optimistic: ChatMessageInfo = { id: -Date.now(), role: "user", content, created_at: new Date().toISOString(), sources: [] };
    setMessages((prev) => [...prev, optimistic]);

    try {
      const res = await sendChatMessage(courseId, session.id, content);
      setMessages((prev) => [...prev.filter((m) => m.id !== optimistic.id), res.user_message, res.assistant_message]);
      setStatuses((prev) => ({ ...prev, [res.assistant_message.id]: res.status }));
      setSessions((prev) =>
        prev.map((s) => (s.id === session!.id ? { ...s, message_count: s.message_count + 2, title: s.message_count === 0 ? content.slice(0, 60) : s.title } : s)),
      );
    } catch (e) {
      setMessages((prev) => prev.filter((m) => m.id !== optimistic.id));
      setInput(content);
      const n = describeError(e);
      setNotice(n);
      if (n.retryAfter) setCountdown(n.retryAfter);
    } finally {
      setSending(false);
      inputRef.current?.focus();
    }
  }

  async function confirmDelete() {
    if (!pendingDelete) return;
    try {
      await deleteChatSession(courseId, pendingDelete.id);
      setSessions((prev) => prev.filter((s) => s.id !== pendingDelete.id));
      if (active?.id === pendingDelete.id) newConversation();
    } catch (e) {
      setNotice(describeError(e));
    } finally {
      setPendingDelete(null);
    }
  }

  async function toggleMic() {
    if (recording) { recorderRef.current?.stop(); return; }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const mime = MediaRecorder.isTypeSupported("audio/webm;codecs=opus") ? "audio/webm;codecs=opus" : "audio/webm";
      const rec = new MediaRecorder(stream, { mimeType: mime });
      chunksRef.current = [];
      rec.ondataavailable = (e) => { if (e.data.size > 0) chunksRef.current.push(e.data); };
      rec.onstop = async () => {
        stream.getTracks().forEach((t) => t.stop());
        setRecording(false);
        setTranscribing(true);
        try {
          const text = await transcribeAudio(new Blob(chunksRef.current, { type: mime }));
          if (text) setInput((p) => (p ? `${p} ${text}` : text));
        } catch {
          setNotice({ tone: "error", text: "Voice transcription failed. Try again or type your question." });
        } finally {
          setTranscribing(false);
          inputRef.current?.focus();
        }
      };
      recorderRef.current = rec;
      rec.start();
      setRecording(true);
    } catch {
      setNotice({ tone: "error", text: "Microphone access was blocked. Allow it in your browser settings to dictate." });
    }
  }

  const blocked = countdown > 0;

  return (
    <div className="grid min-h-[32rem] overflow-hidden rounded-xl border border-gray-200 bg-white md:grid-cols-[16rem_1fr]" style={{ height: "min(46rem, calc(100dvh - 19rem))" }}>
      {/* Conversations */}
      <aside className={`${mobileView === "chat" ? "hidden md:flex" : "flex"} min-h-0 flex-col border-b border-gray-200 bg-paper md:border-b-0 md:border-r`}>
        <div className="flex items-center justify-between gap-2 border-b border-gray-200 px-4 py-3">
          <h2 className="text-base font-semibold">Conversations</h2>
          <Button icon={mdiPlus} label="New" color="info" small onClick={newConversation} ariaLabel="Start a new conversation" />
        </div>
        <div className="min-h-0 flex-1 overflow-y-auto">
          {loadingSessions ? (
            <SkeletonRows rows={3} className="p-4" />
          ) : sessions.length === 0 ? (
            <p className="px-4 py-6 text-sm text-gray-700">No conversations yet. Ask your first question to start one.</p>
          ) : (
            <ul>
              {sessions.map((s) => (
                <li key={s.id} className={`flex items-stretch border-b border-gray-200 ${active?.id === s.id ? "bg-white" : "hover:bg-gray-100"}`}>
                  <button type="button" onClick={() => openSession(s)} className="min-h-11 min-w-0 flex-1 px-4 py-2.5 text-left" aria-current={active?.id === s.id}>
                    <span className="block truncate text-sm font-medium text-ink">{s.title || "Untitled"}</span>
                    <span className="block text-xs text-gray-600">{relativeTime(s.created_at)} · {s.message_count} messages</span>
                  </button>
                  <button
                    type="button"
                    onClick={() => setPendingDelete(s)}
                    className="flex min-h-11 w-11 items-center justify-center text-gray-600 hover:text-red-700"
                    aria-label={`Delete conversation ${s.title || ""}`}
                  >
                    <Icon path={mdiDelete} size="18" />
                  </button>
                </li>
              ))}
            </ul>
          )}
        </div>
      </aside>

      {/* Conversation */}
      <section className={`${mobileView === "list" ? "hidden md:flex" : "flex"} min-h-0 flex-col`} aria-label={`${botLabel} conversation`}>
        <div className="flex items-center gap-2 border-b border-gray-200 px-4 py-3">
          <button type="button" className="flex min-h-11 min-w-11 items-center justify-center md:hidden" onClick={() => setMobileView("list")} aria-label="Back to conversations">
            <Icon path={mdiChevronLeft} />
          </button>
          <div className="min-w-0 flex-1">
            <h2 className="truncate text-base font-semibold">{botLabel}</h2>
            <p className="truncate text-xs text-gray-600">Answers from the PDFs in {courseName}</p>
          </div>
          {!isTeacher && onPractice && <Button label="Practice quiz" color="white" small onClick={onPractice} />}
        </div>

        <div className="min-h-0 flex-1 overflow-y-auto px-4 py-4" aria-live="polite">
          {loadingMessages ? (
            <SkeletonRows rows={3} />
          ) : messages.length === 0 ? (
            <div className="mx-auto max-w-lg">
              <EmptyState title={isTeacher ? "Ask your teaching coach" : "Ask about your course"}>
                {isTeacher
                  ? "Get lesson ideas and explanations. Answers about course content come from the PDFs you have uploaded."
                  : "Answers come only from the PDFs your teacher uploaded, and each one shows where it came from."}
              </EmptyState>
              <ul className="mt-4 space-y-2">
                {prompts.map((p) => (
                  <li key={p}>
                    <button type="button" onClick={() => send(p)} disabled={sending || blocked} className="min-h-11 w-full rounded-md border border-gray-200 px-3 py-2 text-left text-sm text-gray-800 hover:border-gray-400 disabled:opacity-60">
                      {p}
                    </button>
                  </li>
                ))}
              </ul>
              {isTeacher && onOpenMaterials && (
                <p className="mt-4 text-sm text-gray-700">
                  Only PDF files are searchable. <button type="button" onClick={onOpenMaterials} className="font-semibold text-blue-700 underline">Check the Materials tab</button>.
                </p>
              )}
            </div>
          ) : (
            <ol className="space-y-5">
              {messages.map((m) => {
                const status = statuses[m.id];
                const isUser = m.role === "user";
                return (
                  <li key={m.id} className={isUser ? "flex justify-end" : ""}>
                    <div className={isUser ? "max-w-[85%] rounded-lg border border-gray-200 bg-gray-100 px-3 py-2 text-sm" : "max-w-full text-sm text-ink"}>
                      {isUser ? (
                        <p className="whitespace-pre-wrap">{m.content}</p>
                      ) : (
                        <>
                          <p className="mb-1 text-xs font-semibold text-gray-700">{botLabel}</p>
                          <CitedMarkdown text={m.content} sources={m.sources ?? []} />
                          {status === "not_in_material" && (
                            <p className="mt-2 rounded border border-yellow-200 bg-yellow-50 px-3 py-2 text-xs text-yellow-900">
                              <strong>This isn&rsquo;t in your course material.</strong>{" "}
                              {isTeacher ? "Upload a PDF that covers it on the Materials tab." : "Ask your teacher, or check that the relevant PDF has been uploaded."}
                            </p>
                          )}
                          {status === "out_of_scope" && (
                            <p className="mt-2 rounded border border-gray-200 bg-gray-50 px-3 py-2 text-xs text-gray-800">
                              I can only help with the subject of this course, not account or system questions.
                            </p>
                          )}
                          <SourceList sources={m.sources ?? []} />
                        </>
                      )}
                    </div>
                  </li>
                );
              })}
              {sending && (
                <li role="status" className="text-sm text-gray-700">
                  <span className="inline-flex items-center gap-2">
                    <span className="flex gap-1" aria-hidden="true">
                      <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-gray-500" />
                      <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-gray-500 [animation-delay:150ms]" />
                      <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-gray-500 [animation-delay:300ms]" />
                    </span>
                    Reading the course material…
                  </span>
                  {slow && <p className="mt-1 text-xs text-gray-600">Still working. The first answer after a quiet period can take up to 20 seconds.</p>}
                </li>
              )}
            </ol>
          )}
          <div ref={bottomRef} />
        </div>

        {notice && (
          <div role="alert" className={`mx-4 mb-2 rounded border px-3 py-2 text-sm ${notice.tone === "error" ? "border-red-200 bg-red-50 text-red-900" : "border-yellow-200 bg-yellow-50 text-yellow-900"}`}>
            {notice.text}
            {blocked && <span className="ml-1 font-semibold tabular-nums">({countdown}s)</span>}
            {notice.canRetry && lastSent.current && !blocked && (
              <button type="button" onClick={() => send(lastSent.current)} className="ml-2 font-semibold underline">Retry</button>
            )}
          </div>
        )}

        <form
          className="border-t border-gray-200 p-3"
          onSubmit={(e) => { e.preventDefault(); send(); }}
        >
          <label htmlFor="tutor-input" className="sr-only">Your question</label>
          <div className="flex items-end gap-2">
            <textarea
              id="tutor-input"
              ref={inputRef}
              value={input}
              rows={1}
              maxLength={2000}
              onChange={(e) => setInput(e.target.value)}
              onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); send(); } }}
              placeholder={transcribing ? "Transcribing…" : "Ask a question about this course"}
              className="max-h-32 min-h-11 flex-1 resize-none rounded-md border border-gray-300 bg-white px-3 py-2.5 text-sm placeholder:text-gray-600"
            />
            <button
              type="button"
              onClick={toggleMic}
              disabled={transcribing}
              aria-label={recording ? "Stop recording" : "Dictate a question"}
              aria-pressed={recording}
              className={`flex min-h-11 w-11 items-center justify-center rounded-md border ${recording ? "border-red-600 bg-red-50 text-red-700" : "border-gray-300 text-gray-700 hover:bg-gray-100"}`}
            >
              <Icon path={recording ? mdiStop : mdiMicrophone} size="18" />
            </button>
            <button
              type="submit"
              disabled={!input.trim() || sending || blocked}
              aria-label="Send question"
              className="flex min-h-11 w-11 items-center justify-center rounded-md bg-blue-600 text-white hover:bg-blue-700 disabled:cursor-not-allowed disabled:opacity-60"
            >
              <Icon path={mdiSend} size="18" />
            </button>
          </div>
          <p className="mt-1 text-xs text-gray-600">Enter to send, Shift+Enter for a new line.</p>
        </form>
      </section>

      <ConfirmDialog
        isActive={!!pendingDelete}
        title="Delete this conversation?"
        message={<>The conversation <strong>{pendingDelete?.title || "Untitled"}</strong> and its messages will be removed. This can&rsquo;t be undone.</>}
        confirmLabel="Delete"
        danger
        onConfirm={confirmDelete}
        onCancel={() => setPendingDelete(null)}
      />
    </div>
  );
}

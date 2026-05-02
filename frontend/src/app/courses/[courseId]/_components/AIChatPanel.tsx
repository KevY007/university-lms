"use client";

import {
  mdiRobotHappy,
  mdiSend,
  mdiPlus,
  mdiDelete,
  mdiClose,
  mdiChevronLeft,
  mdiMessageTextOutline,
  mdiLoading,
} from "@mdi/js";
import Icon from "../../../_components/Icon";
import { useEffect, useRef, useState } from "react";
import {
  ChatMessageInfo,
  ChatSessionInfo,
  createChatSession,
  deleteChatSession,
  fetchChatMessages,
  fetchChatSessions,
  sendChatMessage,
} from "@/lib/api";

interface Props {
  courseId: number;
  courseName: string;
}

type View = "sessions" | "chat";

export default function AIChatPanel({ courseId, courseName }: Props) {
  const [open, setOpen] = useState(false);
  const [view, setView] = useState<View>("sessions");
  const [sessions, setSessions] = useState<ChatSessionInfo[]>([]);
  const [activeSession, setActiveSession] = useState<ChatSessionInfo | null>(null);
  const [messages, setMessages] = useState<ChatMessageInfo[]>([]);
  const [input, setInput] = useState("");
  const [sending, setSending] = useState(false);
  const [loadingSessions, setLoadingSessions] = useState(false);
  const [loadingMessages, setLoadingMessages] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const bottomRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLTextAreaElement>(null);

  useEffect(() => {
    if (open) loadSessions();
  }, [open]);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages]);

  async function loadSessions() {
    setLoadingSessions(true);
    setError(null);
    try {
      const data = await fetchChatSessions(courseId);
      setSessions(data);
    } catch (e: any) {
      setError(e.message || "Failed to load sessions");
    } finally {
      setLoadingSessions(false);
    }
  }

  async function openSession(session: ChatSessionInfo) {
    setActiveSession(session);
    setView("chat");
    setLoadingMessages(true);
    setError(null);
    try {
      const msgs = await fetchChatMessages(courseId, session.id);
      setMessages(msgs);
    } catch (e: any) {
      setError(e.message || "Failed to load messages");
    } finally {
      setLoadingMessages(false);
    }
  }

  async function startNewSession() {
    setError(null);
    try {
      const { session_id, title } = await createChatSession(courseId);
      const newSession: ChatSessionInfo = {
        id: session_id,
        title,
        created_at: new Date().toISOString(),
        message_count: 0,
      };
      setSessions((prev) => [newSession, ...prev]);
      setActiveSession(newSession);
      setMessages([]);
      setView("chat");
    } catch (e: any) {
      setError(e.message || "Failed to create session");
    }
  }

  async function handleSend() {
    if (!input.trim() || !activeSession || sending) return;
    const text = input.trim();
    setInput("");
    setSending(true);
    setError(null);

    const optimisticUser: ChatMessageInfo = {
      id: Date.now(),
      role: "user",
      content: text,
      created_at: new Date().toISOString(),
    };
    setMessages((prev) => [...prev, optimisticUser]);

    try {
      const { user_message, assistant_message } = await sendChatMessage(courseId, activeSession.id, text);
      setMessages((prev) => [
        ...prev.filter((m) => m.id !== optimisticUser.id),
        user_message,
        assistant_message,
      ]);
      setSessions((prev) =>
        prev.map((s) =>
          s.id === activeSession.id
            ? { ...s, message_count: s.message_count + 2, title: s.message_count === 0 ? text.slice(0, 60) : s.title }
            : s
        )
      );
    } catch (e: any) {
      setMessages((prev) => prev.filter((m) => m.id !== optimisticUser.id));
      setError(e.message || "Failed to send message");
    } finally {
      setSending(false);
      inputRef.current?.focus();
    }
  }

  async function handleDeleteSession(sessionId: number, e: React.MouseEvent) {
    e.stopPropagation();
    if (!confirm("Delete this conversation?")) return;
    try {
      await deleteChatSession(courseId, sessionId);
      setSessions((prev) => prev.filter((s) => s.id !== sessionId));
    } catch (e: any) {
      setError(e.message || "Failed to delete");
    }
  }

  function handleKeyDown(e: React.KeyboardEvent<HTMLTextAreaElement>) {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      handleSend();
    }
  }

  function backToSessions() {
    setView("sessions");
    setActiveSession(null);
    setMessages([]);
    setError(null);
    loadSessions();
  }

  function formatTime(iso: string) {
    return new Date(iso).toLocaleString("en-US", {
      month: "short",
      day: "numeric",
      hour: "numeric",
      minute: "2-digit",
      hour12: true,
    });
  }

  return (
    <>
      {/* Floating toggle button */}
      <button
        onClick={() => setOpen((o) => !o)}
        className="fixed bottom-6 right-6 z-50 flex items-center gap-2 bg-blue-600 hover:bg-blue-700 text-white rounded-full px-4 py-3 shadow-lg transition-all duration-200 font-medium text-sm"
        title="AI Learning Tutor"
      >
        <Icon path={mdiRobotHappy} size="1.1rem" />
        <span className="hidden sm:inline">AI Tutor</span>
      </button>

      {/* Panel */}
      {open && (
        <div className="fixed bottom-20 right-6 z-50 w-[380px] max-w-[calc(100vw-1.5rem)] h-[580px] max-h-[calc(100vh-6rem)] bg-white dark:bg-slate-900 rounded-2xl shadow-2xl flex flex-col border border-gray-200 dark:border-slate-700 overflow-hidden">
          {/* Header */}
          <div className="flex items-center justify-between px-4 py-3 bg-blue-600 text-white rounded-t-2xl shrink-0">
            <div className="flex items-center gap-2">
              {view === "chat" && (
                <button onClick={backToSessions} className="p-1 hover:bg-blue-500 rounded transition-colors">
                  <Icon path={mdiChevronLeft} size="1.1rem" />
                </button>
              )}
              <Icon path={mdiRobotHappy} size="1.1rem" />
              <div>
                <div className="font-semibold text-sm leading-tight">AI Learning Tutor</div>
                <div className="text-blue-200 text-[11px] leading-tight truncate max-w-[200px]">{courseName}</div>
              </div>
            </div>
            <button onClick={() => setOpen(false)} className="p-1 hover:bg-blue-500 rounded transition-colors">
              <Icon path={mdiClose} size="1rem" />
            </button>
          </div>

          {/* Error banner */}
          {error && (
            <div className="px-4 py-2 bg-red-50 dark:bg-red-900/20 text-red-600 dark:text-red-400 text-xs border-b border-red-200 dark:border-red-800 shrink-0">
              {error}
            </div>
          )}

          {/* Sessions view */}
          {view === "sessions" && (
            <div className="flex flex-col flex-1 overflow-hidden">
              <div className="px-4 py-3 border-b border-gray-100 dark:border-slate-800 shrink-0">
                <button
                  onClick={startNewSession}
                  className="w-full flex items-center justify-center gap-2 py-2.5 px-4 bg-blue-50 dark:bg-blue-900/30 hover:bg-blue-100 dark:hover:bg-blue-900/50 text-blue-700 dark:text-blue-300 rounded-xl border border-blue-200 dark:border-blue-700 transition-colors text-sm font-medium"
                >
                  <Icon path={mdiPlus} size="1rem" />
                  New Conversation
                </button>
              </div>

              <div className="flex-1 overflow-y-auto">
                {loadingSessions ? (
                  <div className="flex items-center justify-center h-32 text-gray-400">
                    <Icon path={mdiLoading} size="1.5rem" className="animate-spin" />
                  </div>
                ) : sessions.length === 0 ? (
                  <div className="flex flex-col items-center justify-center h-48 text-center px-6">
                    <Icon path={mdiMessageTextOutline} size="2rem" className="text-gray-300 dark:text-slate-600 mb-3" />
                    <p className="text-sm text-gray-500 dark:text-slate-400 font-medium">No conversations yet</p>
                    <p className="text-xs text-gray-400 dark:text-slate-500 mt-1">
                      Start a new conversation to ask the AI tutor about course topics.
                    </p>
                  </div>
                ) : (
                  <div className="divide-y divide-gray-100 dark:divide-slate-800">
                    {sessions.map((s) => (
                      <button
                        key={s.id}
                        onClick={() => openSession(s)}
                        className="w-full text-left px-4 py-3 hover:bg-gray-50 dark:hover:bg-slate-800 transition-colors group"
                      >
                        <div className="flex items-start justify-between gap-2">
                          <div className="flex-1 min-w-0">
                            <p className="text-sm font-medium text-gray-800 dark:text-gray-100 truncate">
                              {s.title}
                            </p>
                            <p className="text-xs text-gray-400 dark:text-slate-500 mt-0.5">
                              {s.message_count} message{s.message_count !== 1 ? "s" : ""} · {formatTime(s.created_at)}
                            </p>
                          </div>
                          <button
                            onClick={(e) => handleDeleteSession(s.id, e)}
                            className="opacity-0 group-hover:opacity-100 p-1 hover:bg-red-100 dark:hover:bg-red-900/30 text-red-500 rounded transition-all shrink-0"
                            title="Delete conversation"
                          >
                            <Icon path={mdiDelete} size="0.9rem" />
                          </button>
                        </div>
                      </button>
                    ))}
                  </div>
                )}
              </div>
            </div>
          )}

          {/* Chat view */}
          {view === "chat" && (
            <div className="flex flex-col flex-1 overflow-hidden">
              {/* Messages */}
              <div className="flex-1 overflow-y-auto px-4 py-3 space-y-3">
                {loadingMessages ? (
                  <div className="flex items-center justify-center h-32 text-gray-400">
                    <Icon path={mdiLoading} size="1.5rem" className="animate-spin" />
                  </div>
                ) : messages.length === 0 ? (
                  <div className="flex flex-col items-center justify-center h-full text-center px-4">
                    <Icon path={mdiRobotHappy} size="2.5rem" className="text-blue-300 dark:text-blue-700 mb-3" />
                    <p className="text-sm font-semibold text-gray-700 dark:text-gray-200">Ask me anything about the course</p>
                    <p className="text-xs text-gray-400 dark:text-slate-500 mt-2 leading-relaxed">
                      I can explain concepts, give examples, create flashcards, or quiz you on topics. I won&apos;t solve your assignments directly.
                    </p>
                    <div className="mt-4 flex flex-col gap-1.5 w-full">
                      {["Explain a concept I missed", "Make flashcards on a topic", "Quiz me on recent material"].map((s) => (
                        <button
                          key={s}
                          onClick={() => setInput(s)}
                          className="text-xs px-3 py-2 border border-blue-200 dark:border-blue-700 text-blue-600 dark:text-blue-400 rounded-lg hover:bg-blue-50 dark:hover:bg-blue-900/20 transition-colors text-left"
                        >
                          {s}
                        </button>
                      ))}
                    </div>
                  </div>
                ) : (
                  messages.map((msg) => (
                    <div key={msg.id} className={`flex ${msg.role === "user" ? "justify-end" : "justify-start"}`}>
                      <div
                        className={`max-w-[85%] rounded-2xl px-3.5 py-2.5 text-sm leading-relaxed whitespace-pre-wrap ${
                          msg.role === "user"
                            ? "bg-blue-600 text-white rounded-br-sm"
                            : "bg-gray-100 dark:bg-slate-800 text-gray-800 dark:text-gray-100 rounded-bl-sm"
                        }`}
                      >
                        {msg.content}
                      </div>
                    </div>
                  ))
                )}
                {sending && (
                  <div className="flex justify-start">
                    <div className="bg-gray-100 dark:bg-slate-800 rounded-2xl rounded-bl-sm px-4 py-3">
                      <div className="flex gap-1 items-center">
                        <span className="w-2 h-2 bg-gray-400 rounded-full animate-bounce" style={{ animationDelay: "0ms" }} />
                        <span className="w-2 h-2 bg-gray-400 rounded-full animate-bounce" style={{ animationDelay: "150ms" }} />
                        <span className="w-2 h-2 bg-gray-400 rounded-full animate-bounce" style={{ animationDelay: "300ms" }} />
                      </div>
                    </div>
                  </div>
                )}
                <div ref={bottomRef} />
              </div>

              {/* Input */}
              <div className="px-3 pb-3 pt-2 border-t border-gray-100 dark:border-slate-800 shrink-0">
                <div className="flex items-end gap-2 bg-gray-50 dark:bg-slate-800 rounded-xl border border-gray-200 dark:border-slate-700 px-3 py-2">
                  <textarea
                    ref={inputRef}
                    value={input}
                    onChange={(e) => setInput(e.target.value)}
                    onKeyDown={handleKeyDown}
                    rows={1}
                    placeholder="Ask about a course topic..."
                    disabled={sending}
                    className="flex-1 resize-none bg-transparent text-sm text-gray-800 dark:text-gray-100 placeholder-gray-400 dark:placeholder-slate-500 outline-none max-h-28 overflow-y-auto"
                    style={{ fieldSizing: "content" } as React.CSSProperties}
                  />
                  <button
                    onClick={handleSend}
                    disabled={!input.trim() || sending}
                    className="shrink-0 p-1.5 bg-blue-600 hover:bg-blue-700 disabled:opacity-40 disabled:cursor-not-allowed text-white rounded-lg transition-colors"
                    title="Send (Enter)"
                  >
                    <Icon path={mdiSend} size="0.95rem" />
                  </button>
                </div>
                <p className="text-[10px] text-gray-400 dark:text-slate-600 mt-1.5 text-center">
                  Enter to send · Shift+Enter for new line
                </p>
              </div>
            </div>
          )}
        </div>
      )}
    </>
  );
}

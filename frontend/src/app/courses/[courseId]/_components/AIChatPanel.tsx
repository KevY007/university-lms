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
  mdiMicrophone,
  mdiStop,
  mdiStar,
  mdiLightbulbOutline,
  mdiCardTextOutline,
  mdiHelpCircleOutline,
} from "@mdi/js";
import Icon from "../../../_components/Icon";
import { useEffect, useRef, useState } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import type { Components } from "react-markdown";
import {
  ChatMessageInfo,
  ChatSessionInfo,
  createChatSession,
  deleteChatSession,
  fetchAIChatMessages,
  fetchChatSessions,
  sendChatMessage,
  transcribeAudio,
} from "@/lib/api";

interface Props {
  courseId: number;
  courseName: string;
  userRole?: "Student" | "Faculty" | "Admin";
}

type View = "sessions" | "chat";

const STUDENT_QUICK_PROMPTS = [
  { icon: mdiLightbulbOutline, label: "Explain a concept", text: "Can you explain a key concept from this course?" },
  { icon: mdiCardTextOutline, label: "Make flashcards", text: "Make flashcards on an important topic" },
  { icon: mdiHelpCircleOutline, label: "Quiz me", text: "Quiz me on recent course material" },
];

const TEACHER_QUICK_PROMPTS = [
  { icon: mdiLightbulbOutline, label: "Explain topic", text: "Explain this topic at expert depth so I can teach it confidently:" },
  { icon: mdiCardTextOutline, label: "Lesson plan", text: "Suggest a lesson plan structure for teaching this topic:" },
  { icon: mdiHelpCircleOutline, label: "Common misconceptions", text: "What are the most common student misconceptions about this topic and how should I address them?" },
  { icon: mdiStar, label: "Teaching analogies", text: "Give me effective real-world analogies and examples I can use in class to explain:" },
];

export default function AIChatPanel({ courseId, courseName, userRole = "Student" }: Props) {
  const isTeacher = userRole === "Faculty" || userRole === "Admin";
  const QUICK_PROMPTS = isTeacher ? TEACHER_QUICK_PROMPTS : STUDENT_QUICK_PROMPTS;
  const botLabel = isTeacher ? "Teaching Coach" : "AI Tutor";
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
  const [recording, setRecording] = useState(false);
  const [transcribing, setTranscribing] = useState(false);
  const bottomRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLTextAreaElement>(null);
  const mediaRecorderRef = useRef<MediaRecorder | null>(null);
  const audioChunksRef = useRef<Blob[]>([]);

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
      const msgs = await fetchAIChatMessages(courseId, session.id);
      setMessages(msgs);
    } catch (e: any) {
      setError(e.message || "Failed to load messages");
    } finally {
      setLoadingMessages(false);
    }
  }

  function startNewSession() {
    // No API call yet — session is created lazily on first message send
    setActiveSession(null);
    setMessages([]);
    setError(null);
    setInput("");
    setView("chat");
  }

  async function handleSend() {
    if (!input.trim() || sending) return;
    const text = input.trim();
    setInput("");
    setSending(true);
    setError(null);

    // Lazy session creation: if no session exists yet, create one now
    let session = activeSession;
    if (!session) {
      try {
        const { session_id, title } = await createChatSession(courseId);
        session = {
          id: session_id,
          title,
          created_at: new Date().toISOString(),
          message_count: 0,
        };
        setActiveSession(session);
        setSessions((prev) => [session!, ...prev]);
      } catch (e: any) {
        setError(e.message || "Failed to create conversation");
        setSending(false);
        setInput(text); // restore input so user doesn't lose their message
        return;
      }
    }

    const optimisticUser: ChatMessageInfo = {
      id: Date.now(),
      role: "user",
      content: text,
      created_at: new Date().toISOString(),
    };
    setMessages((prev) => [...prev, optimisticUser]);

    try {
      const { user_message, assistant_message } = await sendChatMessage(courseId, session.id, text);
      setMessages((prev) => [
        ...prev.filter((m) => m.id !== optimisticUser.id),
        user_message,
        assistant_message,
      ]);
      setSessions((prev) =>
        prev.map((s) =>
          s.id === session!.id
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

  async function handleMicClick() {
    if (recording) {
      mediaRecorderRef.current?.stop();
      return;
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const mimeType = MediaRecorder.isTypeSupported("audio/webm;codecs=opus")
        ? "audio/webm;codecs=opus"
        : "audio/webm";
      const recorder = new MediaRecorder(stream, { mimeType });
      audioChunksRef.current = [];
      recorder.ondataavailable = (e) => { if (e.data.size > 0) audioChunksRef.current.push(e.data); };
      recorder.onstop = async () => {
        stream.getTracks().forEach((t) => t.stop());
        setRecording(false);
        setTranscribing(true);
        try {
          const blob = new Blob(audioChunksRef.current, { type: mimeType });
          const transcript = await transcribeAudio(blob);
          if (transcript) setInput((prev) => (prev ? `${prev} ${transcript}` : transcript));
        } catch {
          setError("Voice transcription failed. Please try again.");
        } finally {
          setTranscribing(false);
          inputRef.current?.focus();
        }
      };
      mediaRecorderRef.current = recorder;
      recorder.start();
      setRecording(true);
    } catch {
      setError("Microphone access denied. Please allow microphone in your browser settings.");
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
    // Only reload if we actually have a real session (draft with no messages needs no reload)
    if (activeSession) loadSessions();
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

  function formatMsgTime(iso: string) {
    return new Date(iso).toLocaleTimeString("en-US", { hour: "numeric", minute: "2-digit", hour12: true });
  }

  const markdownComponents: Components = {
    strong: ({ children }) => <strong className="font-bold">{children}</strong>,
    em: ({ children }) => <em className="italic">{children}</em>,
    h1: ({ children }) => <h1 className="text-lg font-bold mt-3 mb-1.5">{children}</h1>,
    h2: ({ children }) => <h2 className="text-base font-bold mt-2.5 mb-1">{children}</h2>,
    h3: ({ children }) => <h3 className="text-sm font-bold mt-2 mb-1">{children}</h3>,
    ul: ({ children }) => <ul className="list-disc pl-4 my-1 space-y-0.5">{children}</ul>,
    ol: ({ children }) => <ol className="list-decimal pl-4 my-1 space-y-0.5">{children}</ol>,
    li: ({ children }) => <li className="leading-relaxed">{children}</li>,
    p: ({ children }) => <p className="mb-1.5 last:mb-0">{children}</p>,
    code: ({ children, className }) => {
      const isInline = !className;
      if (isInline) {
        return <code className="bg-indigo-50 text-indigo-700 px-1 py-0.5 rounded text-xs font-mono">{children}</code>;
      }
      return (
        <pre className="bg-gray-900 text-gray-100 rounded-lg p-3 my-2 overflow-x-auto text-xs font-mono leading-relaxed">
          <code>{children}</code>
        </pre>
      );
    },
    hr: () => <hr className="my-3 border-gray-200" />,
    blockquote: ({ children }) => (
      <blockquote className="border-l-3 border-indigo-300 pl-3 my-2 text-gray-600 italic">{children}</blockquote>
    ),
    a: ({ children, href }) => (
      <a href={href} target="_blank" rel="noopener noreferrer" className="text-indigo-600 underline hover:text-indigo-800">
        {children}
      </a>
    ),
  };

  return (
    <>
      {/* Toggle button — hidden on mobile when panel is open (header has close btn) */}
      <button
        onClick={() => setOpen((o) => !o)}
        title="AI Learning Tutor"
        className={[
          "fixed z-50 flex items-center gap-2 sm:gap-2.5 text-white rounded-full px-3 py-2.5 sm:px-4 sm:py-3",
          "shadow-2xl transition-all duration-300 font-semibold text-sm",
          "bottom-6 right-4 sm:bottom-24 sm:right-5",
          open ? "hidden sm:flex" : "flex",
        ].join(" ")}
        style={{
          background: open
            ? "linear-gradient(135deg, #1d4ed8, #7c3aed)"
            : "linear-gradient(135deg, #2563eb, #4f46e5)",
          boxShadow: open
            ? "0 0 0 4px rgba(99,102,241,0.25), 0 20px 40px rgba(79,70,229,0.4)"
            : "0 8px 30px rgba(37,99,235,0.45)",
        }}
      >
        <span style={{ display: "inline-flex", transform: open ? "rotate(20deg)" : "rotate(0deg)", transition: "transform 0.3s" }}>
          <Icon path={mdiRobotHappy} size="1.2rem" />
        </span>
        <span className="hidden sm:inline">{open ? `Close ${botLabel}` : botLabel}</span>
        {!open && (
          <span className="absolute -top-1 -right-1 w-3 h-3 rounded-full bg-emerald-400 border-2 border-white animate-pulse" />
        )}
      </button>

      {/* Mobile backdrop */}
      {open && (
        <div
          className="fixed inset-0 z-40 bg-black/50 sm:hidden"
          onClick={() => setOpen(false)}
        />
      )}

      {/* Panel */}
      {open && (
        <div
          className={[
            "fixed z-50 flex flex-col overflow-hidden",
            // mobile: true full-screen modal
            "inset-0 rounded-none",
            // sm+: floating card anchored bottom-right with rounded corners
            "sm:inset-auto sm:rounded-[20px] sm:bottom-[5.5rem] sm:right-5 sm:w-[400px] sm:h-[580px] sm:max-h-[calc(100vh-8rem)]",
          ].join(" ")}
          style={{
            background: "linear-gradient(180deg, #f8faff 0%, #ffffff 100%)",
            boxShadow: "0 32px 80px rgba(37,99,235,0.18), 0 8px 24px rgba(0,0,0,0.12)",
            border: "1px solid rgba(99,102,241,0.15)",
          }}
        >
          {/* Header */}
          <div
            className="shrink-0 px-3 sm:px-4 py-2.5 sm:py-3.5 flex items-center justify-between rounded-t-none sm:rounded-t-[20px]"
            style={{
              background: "linear-gradient(135deg, #2563eb 0%, #4f46e5 60%, #7c3aed 100%)",
            }}
          >
            <div className="flex items-center gap-3">
              {view === "chat" && (
                <button
                  onClick={backToSessions}
                  className="p-1.5 rounded-lg text-white/80 hover:text-white hover:bg-white/15 transition-all"
                >
                  <Icon path={mdiChevronLeft} size="1.1rem" />
                </button>
              )}
              {/* Bot avatar */}
              <div
                className="w-9 h-9 rounded-xl flex items-center justify-center shrink-0"
                style={{
                  background: "rgba(255,255,255,0.2)",
                  backdropFilter: "blur(8px)",
                  border: "1px solid rgba(255,255,255,0.3)",
                }}
              >
                <Icon path={mdiRobotHappy} size="1.1rem" className="text-white" />
              </div>
              <div>
                <div className="font-bold text-white text-sm leading-tight flex items-center gap-1.5">
                  University LMS {botLabel}
                  <span className="inline-flex items-center gap-0.5 px-1.5 py-0.5 rounded-full text-[9px] font-semibold bg-emerald-400/30 text-emerald-100 border border-emerald-300/30">
                    <span className="w-1.5 h-1.5 rounded-full bg-emerald-300 animate-pulse" />
                    Live
                  </span>
                </div>
                <div className="text-indigo-200 text-[11px] leading-tight truncate max-w-[140px] xs:max-w-[180px] sm:max-w-[240px]">{courseName}</div>
              </div>
            </div>
            <button
              onClick={() => setOpen(false)}
              className="p-1.5 rounded-lg text-white/70 hover:text-white hover:bg-white/15 transition-all"
            >
              <Icon path={mdiClose} size="1rem" />
            </button>
          </div>

          {/* Error banner */}
          {error && (
            <div className="px-4 py-2.5 bg-red-50 text-red-600 text-xs flex items-center gap-2 border-b border-red-100 shrink-0">
              <span className="w-1.5 h-1.5 rounded-full bg-red-500 shrink-0" />
              {error}
            </div>
          )}

          {/* Sessions view */}
          {view === "sessions" && (
            <div className="flex flex-col flex-1 overflow-hidden">
              {/* New chat button */}
              <div className="px-4 py-3 shrink-0" style={{ borderBottom: "1px solid rgba(99,102,241,0.1)" }}>
                <button
                  onClick={startNewSession}
                  className="w-full flex items-center justify-center gap-2 py-2.5 px-4 rounded-xl text-sm font-semibold transition-all duration-200 text-white"
                  style={{
                    background: "linear-gradient(135deg, #2563eb, #4f46e5)",
                    boxShadow: "0 4px 14px rgba(79,70,229,0.35)",
                  }}
                  onMouseOver={(e) => (e.currentTarget.style.transform = "translateY(-1px)")}
                  onMouseOut={(e) => (e.currentTarget.style.transform = "translateY(0)")}
                >
                  <Icon path={mdiPlus} size="1rem" />
                  Start New Conversation
                </button>
              </div>

              {/* Session list */}
              <div className="flex-1 overflow-y-auto py-2" style={{ scrollbarWidth: "thin" }}>
                {loadingSessions ? (
                  <div className="flex flex-col items-center justify-center h-40 gap-3 text-indigo-400">
                    <Icon path={mdiLoading} size="1.8rem" className="animate-spin" />
                    <span className="text-xs font-medium">Loading conversations…</span>
                  </div>
                ) : sessions.length === 0 ? (
                  <div className="flex flex-col items-center justify-center h-52 text-center px-6">
                    <div
                      className="w-14 h-14 rounded-2xl flex items-center justify-center mb-4"
                      style={{ background: "linear-gradient(135deg, #ede9fe, #dbeafe)" }}
                    >
                      <Icon path={mdiMessageTextOutline} size="1.6rem" className="text-indigo-400" />
                    </div>
                    <p className="text-sm font-bold text-gray-700 mb-1">No conversations yet</p>
                    <p className="text-xs text-gray-400 leading-relaxed">
                      Start a conversation to get help with course concepts, flashcards, or quizzes.
                    </p>
                  </div>
                ) : (
                  <div className="px-2 space-y-1">
                    {sessions.map((s) => (
                      <div
                        key={s.id}
                        onClick={() => openSession(s)}
                        role="button"
                        tabIndex={0}
                        onKeyDown={(e) => e.key === "Enter" && openSession(s)}
                        className="group flex items-center gap-3 px-3 py-3 rounded-xl cursor-pointer transition-all duration-150"
                        style={{ border: "1px solid transparent" }}
                        onMouseOver={(e) => {
                          e.currentTarget.style.background = "rgba(99,102,241,0.06)";
                          e.currentTarget.style.border = "1px solid rgba(99,102,241,0.15)";
                        }}
                        onMouseOut={(e) => {
                          e.currentTarget.style.background = "transparent";
                          e.currentTarget.style.border = "1px solid transparent";
                        }}
                      >
                        <div
                          className="w-9 h-9 rounded-xl flex items-center justify-center shrink-0 text-indigo-500"
                          style={{ background: "linear-gradient(135deg, #ede9fe, #dbeafe)" }}
                        >
                          <Icon path={mdiMessageTextOutline} size="0.95rem" />
                        </div>
                        <div className="flex-1 min-w-0">
                          <p className="text-sm font-semibold text-gray-800 truncate">{s.title}</p>
                          <p className="text-xs text-gray-400 mt-0.5">
                            {s.message_count} msg{s.message_count !== 1 ? "s" : ""} · {formatTime(s.created_at)}
                          </p>
                        </div>
                        <button
                          onClick={(e) => handleDeleteSession(s.id, e)}
                          className="opacity-0 group-hover:opacity-100 p-1.5 rounded-lg text-red-400 hover:text-red-600 hover:bg-red-50 transition-all shrink-0"
                          title="Delete"
                        >
                          <Icon path={mdiDelete} size="0.85rem" />
                        </button>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </div>
          )}

          {/* Chat view */}
          {view === "chat" && (
            <div className="flex flex-col flex-1 overflow-hidden" style={{ background: "#f5f7ff" }}>
              {/* Messages */}
              <div className="flex-1 overflow-y-auto px-3 sm:px-4 py-3 sm:py-4 space-y-3 sm:space-y-4" style={{ scrollbarWidth: "thin" }}>
                {loadingMessages ? (
                  <div className="flex flex-col items-center justify-center h-40 gap-3 text-indigo-400">
                    <Icon path={mdiLoading} size="1.8rem" className="animate-spin" />
                    <span className="text-xs font-medium">Loading messages…</span>
                  </div>
                ) : messages.length === 0 ? (
                  <div className="flex flex-col items-center justify-center h-full text-center px-1 sm:px-2 pb-2 sm:pb-4">
                    {/* Bot welcome card */}
                    <div
                      className="w-full rounded-2xl p-3 sm:p-4 mb-3 sm:mb-4 text-left"
                      style={{
                        background: "linear-gradient(135deg, #2563eb 0%, #4f46e5 100%)",
                        boxShadow: "0 8px 24px rgba(79,70,229,0.25)",
                      }}
                    >
                      <div className="flex items-center gap-2 sm:gap-2.5 mb-1.5 sm:mb-2">
                        <div className="w-7 h-7 sm:w-8 sm:h-8 rounded-xl bg-white/20 flex items-center justify-center shrink-0">
                          <Icon path={mdiRobotHappy} size="0.9rem" className="text-white" />
                        </div>
                        <div className="min-w-0">
                          <p className="text-white font-bold text-xs sm:text-sm truncate">University LMS {botLabel}</p>
                          <p className="text-indigo-200 text-[9px] sm:text-[10px]">{isTeacher ? "Teaching Assistant" : "AI Learning Assistant"}</p>
                        </div>
                        <span className="ml-auto shrink-0">
                          <Icon path={mdiStar} size="0.9rem" className="text-yellow-300" />
                        </span>
                      </div>
                      <p className="text-white/90 text-[11px] sm:text-xs leading-relaxed">
                        Hello! 👋 I&apos;m here to help with <strong className="text-white">{courseName}</strong>. Ask anything — English, Urdu, or Roman Urdu!
                      </p>
                    </div>

                    {/* Quick prompts */}
                    <p className="text-[10px] sm:text-xs font-semibold text-gray-400 uppercase tracking-wider mb-2 sm:mb-3">Quick start</p>
                    <div className="w-full space-y-1.5 sm:space-y-2">
                      {QUICK_PROMPTS.map((p) => (
                        <button
                          key={p.label}
                          onClick={() => setInput(p.text)}
                          className="w-full flex items-center gap-2 sm:gap-3 px-3 sm:px-3.5 py-2 sm:py-2.5 rounded-xl text-left transition-all duration-150 group"
                          style={{
                            background: "white",
                            border: "1px solid rgba(99,102,241,0.18)",
                            boxShadow: "0 2px 8px rgba(99,102,241,0.06)",
                          }}
                          onMouseOver={(e) => {
                            e.currentTarget.style.border = "1px solid rgba(99,102,241,0.4)";
                            e.currentTarget.style.transform = "translateX(2px)";
                          }}
                          onMouseOut={(e) => {
                            e.currentTarget.style.border = "1px solid rgba(99,102,241,0.18)";
                            e.currentTarget.style.transform = "translateX(0)";
                          }}
                        >
                          <span
                            className="w-6 h-6 sm:w-7 sm:h-7 rounded-lg flex items-center justify-center shrink-0"
                            style={{ background: "linear-gradient(135deg, #ede9fe, #dbeafe)" }}
                          >
                            <Icon path={p.icon} size="0.8rem" className="text-indigo-500" />
                          </span>
                          <span className="text-xs sm:text-sm font-medium text-gray-700 truncate">{p.label}</span>
                          <span className="ml-auto text-indigo-400 opacity-0 group-hover:opacity-100 transition-opacity text-xs shrink-0">→</span>
                        </button>
                      ))}
                    </div>
                  </div>
                ) : (
                  messages.map((msg) => (
                    <div
                      key={msg.id}
                      className={`flex gap-2.5 ${msg.role === "user" ? "justify-end" : "justify-start"}`}
                    >
                      {/* Bot avatar */}
                      {msg.role === "assistant" && (
                        <div
                          className="w-7 h-7 rounded-xl flex items-center justify-center shrink-0 mt-1"
                          style={{ background: "linear-gradient(135deg, #2563eb, #4f46e5)" }}
                        >
                          <Icon path={mdiRobotHappy} size="0.8rem" className="text-white" />
                        </div>
                      )}
                      <div className={`flex flex-col gap-1 max-w-[80%] min-w-0 overflow-hidden ${msg.role === "user" ? "items-end" : "items-start"}`}>
                        <div
                          className={`px-3 sm:px-3.5 py-2 sm:py-2.5 text-xs sm:text-sm leading-relaxed break-words overflow-hidden ${msg.role === "user" ? "whitespace-pre-wrap" : ""}`}
                          style={
                            msg.role === "user"
                              ? {
                                  background: "linear-gradient(135deg, #2563eb, #4f46e5)",
                                  color: "white",
                                  borderRadius: "18px 18px 4px 18px",
                                  boxShadow: "0 4px 14px rgba(79,70,229,0.3)",
                                }
                              : {
                                  background: "white",
                                  color: "#1e293b",
                                  borderRadius: "4px 18px 18px 18px",
                                  boxShadow: "0 2px 8px rgba(0,0,0,0.07)",
                                  border: "1px solid rgba(99,102,241,0.1)",
                                }
                          }
                        >
                          {msg.role === "assistant" ? (
                            <ReactMarkdown
                              remarkPlugins={[remarkGfm]}
                              components={markdownComponents}
                            >
                              {msg.content}
                            </ReactMarkdown>
                          ) : (
                            msg.content
                          )}
                        </div>
                        <span className="text-[10px] text-gray-400 px-1">{formatMsgTime(msg.created_at)}</span>
                      </div>
                      {/* User avatar */}
                      {msg.role === "user" && (
                        <div
                          className="w-7 h-7 rounded-xl flex items-center justify-center shrink-0 mt-1 text-xs font-bold text-white"
                          style={{ background: "linear-gradient(135deg, #0ea5e9, #2563eb)" }}
                        >
                          U
                        </div>
                      )}
                    </div>
                  ))
                )}

                {/* Typing indicator */}
                {sending && (
                  <div className="flex gap-2.5 justify-start">
                    <div
                      className="w-7 h-7 rounded-xl flex items-center justify-center shrink-0"
                      style={{ background: "linear-gradient(135deg, #2563eb, #4f46e5)" }}
                    >
                      <Icon path={mdiRobotHappy} size="0.8rem" className="text-white" />
                    </div>
                    <div
                      className="px-4 py-3 flex items-center gap-1.5"
                      style={{
                        background: "white",
                        borderRadius: "4px 18px 18px 18px",
                        boxShadow: "0 2px 8px rgba(0,0,0,0.07)",
                        border: "1px solid rgba(99,102,241,0.1)",
                      }}
                    >
                      <span className="w-2 h-2 rounded-full bg-indigo-400 animate-bounce" style={{ animationDelay: "0ms" }} />
                      <span className="w-2 h-2 rounded-full bg-indigo-400 animate-bounce" style={{ animationDelay: "150ms" }} />
                      <span className="w-2 h-2 rounded-full bg-indigo-400 animate-bounce" style={{ animationDelay: "300ms" }} />
                    </div>
                  </div>
                )}
                <div ref={bottomRef} />
              </div>

              {/* Input area */}
              <div
                className="shrink-0 px-3 pb-3 pt-2"
                style={{ background: "white", borderTop: "1px solid rgba(99,102,241,0.1)" }}
              >
                {/* Recording / transcribing status */}
                {(recording || transcribing) && (
                  <div
                    className="flex items-center gap-2 mb-2 px-3 py-1.5 rounded-lg"
                    style={{
                      background: recording ? "rgba(239,68,68,0.08)" : "rgba(79,70,229,0.08)",
                      border: `1px solid ${recording ? "rgba(239,68,68,0.2)" : "rgba(79,70,229,0.2)"}`,
                    }}
                  >
                    {recording ? (
                      <>
                        <span className="w-2 h-2 rounded-full bg-red-500 animate-pulse shrink-0" />
                        <span className="text-xs font-medium text-red-600">Recording — tap stop when done</span>
                      </>
                    ) : (
                      <>
                        <Icon path={mdiLoading} size="0.8rem" className="text-indigo-500 animate-spin shrink-0" />
                        <span className="text-xs font-medium text-indigo-600">Transcribing your voice…</span>
                      </>
                    )}
                  </div>
                )}

                {/* Input box */}
                <div
                  className="flex items-end gap-2 px-3 py-2 rounded-2xl transition-all"
                  style={{
                    background: "#f5f7ff",
                    border: "1.5px solid rgba(99,102,241,0.2)",
                    boxShadow: "0 2px 8px rgba(99,102,241,0.06)",
                  }}
                >
                  <textarea
                    ref={inputRef}
                    value={input}
                    onChange={(e) => setInput(e.target.value)}
                    onKeyDown={handleKeyDown}
                    rows={1}
                    placeholder={
                      recording ? "Listening…" :
                      transcribing ? "Transcribing…" :
                      "Ask anything… (Urdu / English / Roman Urdu)"
                    }
                    disabled={sending || transcribing}
                    className="flex-1 resize-none bg-transparent text-sm text-gray-800 placeholder-gray-400 outline-none max-h-28 overflow-y-auto"
                    style={{ fieldSizing: "content" } as React.CSSProperties}
                  />

                  {/* Mic button */}
                  <button
                    onClick={handleMicClick}
                    disabled={sending || transcribing}
                    title={recording ? "Stop recording" : "Speak (Urdu / English / Roman Urdu)"}
                    className="shrink-0 w-8 h-8 rounded-xl flex items-center justify-center transition-all duration-200 disabled:opacity-40"
                    style={
                      recording
                        ? { background: "#ef4444", color: "white", boxShadow: "0 0 0 4px rgba(239,68,68,0.2)" }
                        : { background: "rgba(99,102,241,0.1)", color: "#4f46e5" }
                    }
                  >
                    <Icon path={recording ? mdiStop : mdiMicrophone} size="0.9rem" />
                  </button>

                  {/* Send button */}
                  <button
                    onClick={handleSend}
                    disabled={!input.trim() || sending || recording}
                    title="Send (Enter)"
                    className="shrink-0 w-8 h-8 rounded-xl flex items-center justify-center text-white transition-all duration-200 disabled:opacity-40 disabled:cursor-not-allowed"
                    style={{
                      background: input.trim() && !sending && !recording
                        ? "linear-gradient(135deg, #2563eb, #4f46e5)"
                        : "#cbd5e1",
                      boxShadow: input.trim() && !sending && !recording
                        ? "0 4px 12px rgba(79,70,229,0.35)"
                        : "none",
                    }}
                  >
                    <Icon path={mdiSend} size="0.9rem" />
                  </button>
                </div>

                <p className="text-[10px] text-gray-400 mt-1 sm:mt-1.5 text-center hidden sm:block">
                  Enter to send · Shift+Enter for new line · 🎤 Urdu / English / Roman Urdu
                </p>
              </div>
            </div>
          )}
        </div>
      )}
    </>
  );
}

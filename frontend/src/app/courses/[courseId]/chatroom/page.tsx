"use client";

import { useEffect, useRef, useState, useCallback } from "react";
import { useParams, useRouter } from "next/navigation";
import {
  API_BASE_URL,
  fetchChatMessages,
  deleteChatMessage,
  pinChatMessage,
  fetchChatPolls,
  createChatPoll,
  voteChatPoll,
  closeChatPoll,
  fetchChatroomOnline,
  uploadCourseFile,
  getMediaStreamUrl,
  ChatMessage,
  ChatPoll,
} from "@/lib/api";
import { markChatRead } from "@/app/_components/FloatingChatWidget";

// ── Types ──────────────────────────────────────────────────────────────────────

interface UserInfo { id: number; email: string; role: string; }
type WsFrame = { type: string; data: unknown };
type Tab = "chat" | "polls" | "pinned";

interface PendingFile {
  file: File;
  previewUrl: string | null; // object URL for images
  uploading: boolean;
  error: string | null;
}

const IMAGE_EXTS = new Set(["jpg", "jpeg", "png", "gif", "webp", "svg", "bmp"]);
const AUDIO_EXTS = new Set(["mp3", "wav", "ogg", "m4a", "aac", "flac", "opus"]);
const VIDEO_EXTS = new Set(["mp4", "mov", "avi", "mkv", "ogv"]);

function isImageFile(name: string) {
  return IMAGE_EXTS.has(name.split(".").pop()?.toLowerCase() ?? "");
}
// video-note-*.webm must be checked BEFORE audio — filename prefix wins over extension
function isVideoNote(name: string) {
  return name.startsWith("video-note");
}
function isVoiceNote(name: string) {
  return name.startsWith("voice-note");
}
function isAudioFile(name: string) {
  if (isVideoNote(name)) return false;
  const ext = name.split(".").pop()?.toLowerCase() ?? "";
  return AUDIO_EXTS.has(ext) || (ext === "webm" && isVoiceNote(name));
}
function isVideoFile(name: string) {
  if (isVideoNote(name)) return true;
  const ext = name.split(".").pop()?.toLowerCase() ?? "";
  return VIDEO_EXTS.has(ext);
}
function fmtSecs(s: number) {
  return `${String(Math.floor(s / 60)).padStart(2, "0")}:${String(s % 60).padStart(2, "0")}`;
}

// ── Search highlight helper ────────────────────────────────────────────────────

function HighlightText({ text, query }: { text: string; query: string }) {
  if (!query.trim()) return <>{text}</>;
  const escaped = query.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  const parts = text.split(new RegExp(`(${escaped})`, "gi"));
  return (
    <>
      {parts.map((part, i) =>
        part.toLowerCase() === query.toLowerCase() ? (
          <mark key={i} className="bg-yellow-300 dark:bg-yellow-600/70 text-yellow-900 dark:text-yellow-100 rounded-sm px-0.5 not-italic">
            {part}
          </mark>
        ) : (
          <span key={i}>{part}</span>
        )
      )}
    </>
  );
}

// ── Helpers ────────────────────────────────────────────────────────────────────

function formatTime(iso: string) {
  return new Date(iso).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
}

function formatDate(iso: string) {
  const d = new Date(iso);
  const today = new Date();
  const yest = new Date(today); yest.setDate(today.getDate() - 1);
  if (d.toDateString() === today.toDateString()) return "Today";
  if (d.toDateString() === yest.toDateString()) return "Yesterday";
  return d.toLocaleDateString([], { weekday: "long", month: "short", day: "numeric" });
}

function getInitials(email: string | null) {
  if (!email) return "?";
  return email.split("@")[0].slice(0, 2).toUpperCase();
}

/** Normalise stored role strings — handles "UserRole.Faculty" → "Faculty" */
function normalizeRole(role: string | null): string | null {
  if (!role) return null;
  // Strip "UserRole." prefix left by old str(enum) serialisation bug
  const clean = role.includes(".") ? role.split(".").pop()! : role;
  // Capitalise first letter, lowercase rest  → "Faculty" / "Admin" / "Student"
  return clean.charAt(0).toUpperCase() + clean.slice(1).toLowerCase();
}

function avatarBg(email: string | null, role: string | null) {
  const r = normalizeRole(role);
  if (r === "Faculty") return "bg-blue-500 dark:bg-blue-600";
  if (r === "Admin") return "bg-red-500 dark:bg-red-600";
  const colors = ["bg-violet-500","bg-emerald-500","bg-amber-500","bg-pink-500","bg-cyan-500","bg-orange-500"];
  const hash = (email ?? "").split("").reduce((a, c) => a + c.charCodeAt(0), 0);
  return colors[hash % colors.length];
}

function rolePill(role: string | null) {
  const r = normalizeRole(role);
  if (!r) return null;
  const s: Record<string, string> = {
    Admin:   "bg-red-100 text-red-700 dark:bg-red-900/40 dark:text-red-300",
    Faculty: "bg-blue-100 text-blue-700 dark:bg-blue-900/40 dark:text-blue-300",
    Student: "bg-gray-100 text-gray-500 dark:bg-slate-700 dark:text-slate-400",
  };
  return (
    <span className={`text-[10px] px-1.5 py-0.5 rounded-full font-semibold ${s[r] ?? s.Student}`}>
      {r}
    </span>
  );
}

function FileSize(bytes: number) {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / 1024 / 1024).toFixed(1)} MB`;
}

// ── Sub-components ─────────────────────────────────────────────────────────────

function TypingDots() {
  return (
    <span className="inline-flex items-center gap-0.5 ml-1">
      {[0,1,2].map(i => (
        <span key={i} className="w-1.5 h-1.5 rounded-full bg-gray-400 dark:bg-slate-500 animate-bounce"
          style={{ animationDelay: `${i * 0.15}s`, animationDuration: "0.9s" }} />
      ))}
    </span>
  );
}

function Avatar({ email, role, size = "sm" }: { email: string | null; role: string | null; size?: "sm" | "md" }) {
  const sz = size === "md" ? "w-9 h-9 text-sm" : "w-7 h-7 text-xs";
  return (
    <div className={`${sz} ${avatarBg(email, role)} rounded-full flex items-center justify-center text-white font-bold shrink-0 shadow-sm select-none`}>
      {getInitials(email)}
    </div>
  );
}

// ── Video Note Player ──────────────────────────────────────────────────────────

function VideoNotePlayer({ url, isOwn }: { url: string; isOwn: boolean }) {
  const [playing, setPlaying] = useState(false);
  const [progress, setProgress] = useState(0);
  const [duration, setDuration] = useState(0);
  const [currentTime, setCurrentTime] = useState(0);
  const videoRef = useRef<HTMLVideoElement>(null);

  const toggle = () => {
    const v = videoRef.current;
    if (!v) return;
    if (playing) { v.pause(); setPlaying(false); }
    else { v.play().then(() => setPlaying(true)).catch(() => {}); }
  };

  const onTimeUpdate = () => {
    const v = videoRef.current;
    if (!v) return;
    setCurrentTime(v.currentTime);
    setProgress(v.duration ? (v.currentTime / v.duration) * 100 : 0);
  };

  const onEnded = () => { setPlaying(false); setProgress(0); setCurrentTime(0); };

  const ringColor = isOwn
    ? "rgba(165,180,252,0.9)"   // indigo-300
    : "rgba(99,102,241,0.85)";  // indigo-500

  const glowColor = isOwn
    ? "rgba(99,102,241,0.45)"
    : "rgba(79,70,229,0.5)";

  const SIZE = 172;
  const R = (SIZE / 2) - 5;
  const CIRC = 2 * Math.PI * R;

  return (
    <div className="mt-1 mb-7 flex flex-col items-center select-none">
      {/* Circular player */}
      <div
        className="relative group cursor-pointer transition-transform duration-200 hover:scale-105 active:scale-95"
        style={{ width: SIZE, height: SIZE }}
        onClick={toggle}
      >
        {/* SVG progress ring */}
        <svg
          className="absolute inset-0 pointer-events-none"
          width={SIZE} height={SIZE}
          style={{ transform: "rotate(-90deg)" }}
        >
          {/* Track */}
          <circle
            cx={SIZE / 2} cy={SIZE / 2} r={R}
            fill="none" stroke="rgba(255,255,255,0.12)" strokeWidth="3.5"
          />
          {/* Progress */}
          <circle
            cx={SIZE / 2} cy={SIZE / 2} r={R}
            fill="none" stroke={ringColor} strokeWidth="3.5"
            strokeLinecap="round"
            strokeDasharray={CIRC}
            strokeDashoffset={CIRC - (CIRC * progress) / 100}
            style={{ transition: "stroke-dashoffset 0.25s linear" }}
          />
        </svg>

        {/* Video clipped to circle */}
        <video
          ref={videoRef}
          src={url}
          playsInline
          loop={false}
          onTimeUpdate={onTimeUpdate}
          onLoadedMetadata={(e) => setDuration((e.target as HTMLVideoElement).duration)}
          onEnded={onEnded}
          className="absolute"
          style={{
            width: SIZE - 12,
            height: SIZE - 12,
            top: 6, left: 6,
            borderRadius: "50%",
            objectFit: "cover",
            background: "#0f172a",
            boxShadow: `0 0 0 2px rgba(15,23,42,0.8), 0 12px 32px ${glowColor}`,
          }}
        />

        {/* Overlay: dark scrim + play/pause icon */}
        <div
          className="absolute inset-0 flex items-center justify-center rounded-full transition-all duration-200"
          style={{
            top: 6, left: 6,
            width: SIZE - 12, height: SIZE - 12,
            background: playing
              ? "rgba(0,0,0,0)"
              : "rgba(0,0,0,0.38)",
            backdropFilter: playing ? "none" : "blur(0.5px)",
          }}
        >
          {!playing ? (
            /* Play button */
            <div
              className="flex items-center justify-center rounded-full transition-transform duration-150 group-hover:scale-110"
              style={{
                width: 48, height: 48,
                background: "rgba(255,255,255,0.92)",
                boxShadow: "0 4px 16px rgba(0,0,0,0.35)",
              }}
            >
              <svg width="20" height="20" viewBox="0 0 24 24" fill={isOwn ? "#4f46e5" : "#3730a3"}>
                <path d="M8 5v14l11-7z"/>
              </svg>
            </div>
          ) : (
            /* Pause — subtle, only shows on hover */
            <div
              className="flex items-center justify-center rounded-full opacity-0 group-hover:opacity-100 transition-opacity duration-150"
              style={{
                width: 44, height: 44,
                background: "rgba(0,0,0,0.55)",
              }}
            >
              <svg width="18" height="18" viewBox="0 0 24 24" fill="white">
                <path d="M6 19h4V5H6v14zm8-14v14h4V5h-4z"/>
              </svg>
            </div>
          )}
        </div>

        {/* Duration badge — bottom of circle */}
        {duration > 0 && (
          <div
            className="absolute flex items-center gap-1 px-2 py-0.5 rounded-full text-white"
            style={{
              bottom: 12, left: "50%", transform: "translateX(-50%)",
              background: "rgba(0,0,0,0.65)",
              backdropFilter: "blur(4px)",
              fontSize: "10px", fontWeight: 600,
              letterSpacing: "0.02em",
              whiteSpace: "nowrap",
            }}
          >
            {playing && (
              <span className="w-1.5 h-1.5 rounded-full bg-red-400 animate-pulse" />
            )}
            {fmtSecs(playing ? Math.floor(currentTime) : Math.floor(duration))}
          </div>
        )}
      </div>

      {/* Label */}
      <div className="flex items-center gap-1.5 mt-1.5">
        <span className="text-[10px] font-medium text-gray-400 dark:text-slate-500 tracking-wide">
          Video note
        </span>
      </div>
    </div>
  );
}

// ── File message attachment ────────────────────────────────────────────────────

function FileAttachment({ msg, isOwn }: { msg: ChatMessage; isOwn: boolean }) {
  const name = msg.upload_name ?? msg.content ?? "File";
  const isImg = isImageFile(name);
  const isAudio = isAudioFile(name);
  const isVideo = isVideoFile(name);
  const url = msg.upload_id ? getMediaStreamUrl(msg.upload_id) : null;

  // Voice note player — WhatsApp style
  if (isAudio && url) {
    return (
      <div className={`flex items-center gap-3 mt-1 px-3 py-2.5 rounded-2xl min-w-[240px] max-w-[280px] ${
        isOwn
          ? "bg-indigo-500/25 border border-indigo-400/30"
          : "bg-slate-800 border border-slate-700"
      }`}>
        {/* Avatar mic */}
        <div className={`w-10 h-10 rounded-full flex items-center justify-center shrink-0 ${
          isOwn ? "bg-indigo-400/40" : "bg-indigo-600"
        }`}>
          <svg className="w-5 h-5 text-white" fill="currentColor" viewBox="0 0 24 24">
            <path d="M12 14a3 3 0 003-3V5a3 3 0 00-6 0v6a3 3 0 003 3zm5-3a5 5 0 01-10 0H5a7 7 0 0014 0h-2z"/>
          </svg>
        </div>
        {/* Waveform bars (decorative) + native audio */}
        <div className="flex-1 min-w-0 flex flex-col gap-1">
          <div className="flex items-end gap-0.5 h-5">
            {[3,5,8,6,9,7,5,8,4,7,6,4,8,5,3].map((h, i) => (
              <span key={i} className={`w-1 rounded-full ${isOwn ? "bg-indigo-300" : "bg-indigo-400"}`}
                style={{ height: `${h * 2}px`, opacity: 0.7 }} />
            ))}
          </div>
          <audio controls src={url} className="w-full h-7"
            style={{ accentColor: isOwn ? "#a5b4fc" : "#6366f1", colorScheme: "dark" }} />
        </div>
      </div>
    );
  }

  // Video note player
  if (isVideo && url) {
    return <VideoNotePlayer url={url} isOwn={isOwn} />;
  }

  if (isImg && url) {
    return (
      <a href={url} target="_blank" rel="noopener noreferrer" className="block mt-1">
        {/* eslint-disable-next-line @next/next/no-img-element */}
        <img
          src={url}
          alt={name}
          className="max-w-full sm:max-w-xs max-h-60 rounded-xl object-cover shadow-md cursor-pointer hover:opacity-95 transition-opacity"
        />
        <p className={`text-[11px] mt-1 ${isOwn ? "text-indigo-200" : "text-gray-400 dark:text-slate-500"}`}>{name}</p>
      </a>
    );
  }

  // Generic file card
  const ext = name.split(".").pop()?.toUpperCase() ?? "FILE";

  const extMeta: Record<string, { bg: string; fg: string; gradient: string }> = {
    PDF:  { bg: "#fee2e2", fg: "#b91c1c", gradient: "linear-gradient(135deg,#ef4444,#dc2626)" },
    DOCX: { bg: "#dbeafe", fg: "#1d4ed8", gradient: "linear-gradient(135deg,#3b82f6,#2563eb)" },
    DOC:  { bg: "#dbeafe", fg: "#1d4ed8", gradient: "linear-gradient(135deg,#3b82f6,#2563eb)" },
    XLSX: { bg: "#dcfce7", fg: "#15803d", gradient: "linear-gradient(135deg,#22c55e,#16a34a)" },
    XLS:  { bg: "#dcfce7", fg: "#15803d", gradient: "linear-gradient(135deg,#22c55e,#16a34a)" },
    PPTX: { bg: "#ffedd5", fg: "#c2410c", gradient: "linear-gradient(135deg,#f97316,#ea580c)" },
    PPT:  { bg: "#ffedd5", fg: "#c2410c", gradient: "linear-gradient(135deg,#f97316,#ea580c)" },
    ZIP:  { bg: "#fef9c3", fg: "#a16207", gradient: "linear-gradient(135deg,#eab308,#ca8a04)" },
    TXT:  { bg: "#f3f4f6", fg: "#374151", gradient: "linear-gradient(135deg,#6b7280,#4b5563)" },
    MP4:  { bg: "#ede9fe", fg: "#6d28d9", gradient: "linear-gradient(135deg,#8b5cf6,#7c3aed)" },
  };
  const meta = extMeta[ext] ?? { bg: "#e0e7ff", fg: "#3730a3", gradient: "linear-gradient(135deg,#6366f1,#4f46e5)" };

  const handleDownload = async (e: React.MouseEvent) => {
    e.preventDefault();
    if (!msg.upload_id) return;
    const token = localStorage.getItem("auth_token");
    if (!token) return alert("Auth required");
    try {
      const res = await fetch(`${API_BASE_URL}/course-uploads/${msg.upload_id}/download/`, {
        headers: { Authorization: `Bearer ${token}` },
      });
      if (!res.ok) return alert("Download failed");
      const blob = await res.blob();
      const blobUrl = URL.createObjectURL(blob);
      Object.assign(document.createElement("a"), { href: blobUrl, download: name }).click();
      URL.revokeObjectURL(blobUrl);
    } catch {
      alert("Download failed");
    }
  };

  // Basename without extension for display
  const baseName = name.includes(".") ? name.slice(0, name.lastIndexOf(".")) : name;

  return (
    <button
      onClick={handleDownload}
      title={name}
      className={`group flex items-center gap-2.5 w-full text-left rounded-2xl overflow-hidden transition-all duration-200 active:scale-[0.98] px-3 py-2.5 ${
        isOwn
          ? "bg-white/15 border border-white/20 hover:bg-white/20"
          : "bg-white dark:bg-slate-800 border border-slate-200 dark:border-slate-600 hover:border-indigo-300 dark:hover:border-indigo-600 shadow-sm hover:shadow"
      }`}
    >
      {/* File type icon — gradient pill */}
      <div
        className="shrink-0 w-10 h-10 rounded-xl flex flex-col items-center justify-center gap-0.5 shadow-sm"
        style={{ background: meta.gradient }}
      >
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="white" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
          <path d="M14 2H6a2 2 0 00-2 2v16a2 2 0 002 2h12a2 2 0 002-2V8z"/>
          <polyline points="14,2 14,8 20,8"/>
        </svg>
        <span className="text-white font-bold leading-none" style={{ fontSize: "7px", letterSpacing: "0.05em" }}>
          {ext.slice(0, 4)}
        </span>
      </div>

      {/* File info */}
      <div className="flex-1 min-w-0 overflow-hidden">
        <p className={`text-[13px] font-semibold truncate leading-snug ${
          isOwn ? "text-white" : "text-slate-800 dark:text-slate-100"
        }`}>
          {baseName}
        </p>
        <p className={`text-[11px] mt-0.5 flex items-center gap-1 ${
          isOwn ? "text-white/60" : "text-slate-400 dark:text-slate-500"
        }`}>
          <span className={`font-semibold ${isOwn ? "text-white/80" : "text-indigo-500 dark:text-indigo-400"}`}>
            .{ext.toLowerCase()}
          </span>
          <span>· tap to download</span>
        </p>
      </div>

      {/* Download icon */}
      <div className={`shrink-0 w-7 h-7 rounded-lg flex items-center justify-center transition-transform duration-150 group-hover:scale-110 group-hover:translate-y-0.5 ${
        isOwn
          ? "bg-white/20 text-white"
          : "bg-slate-100 dark:bg-slate-700 text-slate-500 dark:text-slate-400"
      }`}>
        <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round">
          <path d="M12 5v14M5 12l7 7 7-7"/>
        </svg>
      </div>
    </button>
  );
}

// ── Poll Card ──────────────────────────────────────────────────────────────────

function PollCard({ poll, currentUser, onVote, onClose }: {
  poll: ChatPoll; currentUser: UserInfo | null;
  onVote: (pid: number, oid: number) => void;
  onClose: (pid: number) => void;
}) {
  const total = poll.total_votes;
  const canClose = !poll.is_closed && currentUser && (currentUser.role === "Faculty" || currentUser.role === "Admin");
  const hasVoted = poll.user_voted_option !== null;

  return (
    <div className="rounded-2xl border border-indigo-200 dark:border-indigo-800 bg-white dark:bg-slate-800 shadow-sm overflow-hidden">
      <div className="bg-gradient-to-r from-indigo-50 to-violet-50 dark:from-indigo-950/60 dark:to-violet-950/60 px-4 py-3 border-b border-indigo-100 dark:border-indigo-800">
        <div className="flex items-start justify-between gap-3">
          <div className="flex items-start gap-2">
            <span className="text-lg mt-0.5">📊</span>
            <p className="font-semibold text-gray-800 dark:text-slate-100 text-sm leading-snug">{poll.question}</p>
          </div>
          <div className="flex items-center gap-2 shrink-0">
            {poll.is_closed
              ? <span className="text-xs bg-gray-200 dark:bg-slate-700 text-gray-500 dark:text-slate-400 px-2.5 py-1 rounded-full font-medium">Closed</span>
              : <span className="text-xs bg-green-100 dark:bg-green-900/40 text-green-700 dark:text-green-400 px-2.5 py-1 rounded-full font-medium">Open</span>
            }
            {canClose && (
              <button onClick={() => onClose(poll.id)} className="text-xs text-red-500 hover:text-red-700 dark:hover:text-red-400 font-medium hover:underline">
                Close
              </button>
            )}
          </div>
        </div>
      </div>

      <div className="p-4 space-y-2.5">
        {poll.options.map(opt => {
          const count = opt.votes ?? 0;
          const pct = total > 0 ? Math.round((count / total) * 100) : 0;
          const isMyVote = poll.user_voted_option === opt.id;
          const canVote = !poll.is_closed && !hasVoted;
          return (
            <button key={opt.id} disabled={!canVote} onClick={() => canVote && onVote(poll.id, opt.id)}
              className={`w-full text-left rounded-xl px-4 py-3 relative overflow-hidden border-2 transition-all duration-200 ${
                isMyVote ? "border-indigo-400 dark:border-indigo-500 bg-indigo-50 dark:bg-indigo-950/40 shadow-sm"
                  : canVote ? "border-gray-200 dark:border-slate-600 hover:border-indigo-300 hover:bg-indigo-50/50 dark:hover:bg-indigo-950/20 cursor-pointer"
                  : "border-gray-100 dark:border-slate-700 bg-gray-50 dark:bg-slate-700/30 cursor-default"
              }`}>
              <div className={`absolute inset-y-0 left-0 transition-all duration-500 rounded-l-xl ${isMyVote ? "bg-indigo-200/60 dark:bg-indigo-700/40" : "bg-gray-200/50 dark:bg-slate-600/30"}`}
                style={{ width: `${pct}%` }} />
              <div className="relative flex items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  {isMyVote && <span className="text-indigo-500 dark:text-indigo-400 text-sm">✓</span>}
                  <span className={`text-sm font-medium ${isMyVote ? "text-indigo-800 dark:text-indigo-200" : "text-gray-700 dark:text-slate-200"}`}>
                    {opt.text}
                  </span>
                </div>
                {(hasVoted || poll.is_closed) && (
                  <span className={`text-xs font-bold ${isMyVote ? "text-indigo-600 dark:text-indigo-400" : "text-gray-500 dark:text-slate-400"}`}>{pct}%</span>
                )}
              </div>
            </button>
          );
        })}
      </div>

      <div className="px-4 pb-3 text-xs text-gray-400 dark:text-slate-500">
        {total} {total === 1 ? "vote" : "votes"}
        {!hasVoted && !poll.is_closed && <span className="ml-2 text-indigo-400 dark:text-indigo-500">• Tap to vote</span>}
      </div>
    </div>
  );
}

// ── Message Bubble ─────────────────────────────────────────────────────────────

function MessageBubble({ msg, prevMsg, currentUser, onDelete, onDeleteForMe, onPin, onReply, highlightQuery, msgRef }: {
  msg: ChatMessage; prevMsg?: ChatMessage; currentUser: UserInfo | null;
  onDelete: (id: number) => void; onDeleteForMe: (id: number) => void;
  onPin: (id: number) => void; onReply: (id: number, email: string) => void;
  highlightQuery?: string; msgRef?: (el: HTMLDivElement | null) => void;
}) {
  const [hover, setHover] = useState(false);
  const [deleteMenuOpen, setDeleteMenuOpen] = useState(false);
  const isOwn = !!(currentUser && msg.sender_id === currentUser.id);
  const canMod = !!(currentUser && (currentUser.role === "Faculty" || currentUser.role === "Admin"));
  const isAnn = msg.is_announcement || msg.message_type === "announcement";
  const isSystem = msg.message_type === "system" || msg.message_type === "poll";
  const isFile = msg.message_type === "file";

  const isSameGroup = !!(
    prevMsg && !isAnn &&
    prevMsg.sender_id === msg.sender_id &&
    !prevMsg.is_announcement &&
    prevMsg.message_type !== "system" && prevMsg.message_type !== "poll" &&
    new Date(msg.created_at).getTime() - new Date(prevMsg.created_at).getTime() < 2 * 60 * 1000
  );

  // Deleted
  if (msg.is_deleted) {
    return (
      <div className={`flex ${isOwn ? "justify-end" : "justify-start"} px-4 my-1`}>
        <span className="text-xs text-gray-400 dark:text-slate-500 italic bg-gray-100 dark:bg-slate-700/50 px-3 py-1.5 rounded-full border border-gray-200 dark:border-slate-600">
          Message deleted
        </span>
      </div>
    );
  }

  // System / poll reference
  if (isSystem) {
    return (
      <div className="flex items-center gap-2 px-4 py-1">
        <div className="flex-1 h-px bg-gray-200 dark:bg-slate-700" />
        <span className="text-xs text-gray-400 dark:text-slate-500 bg-gray-100 dark:bg-slate-800 px-3 py-1 rounded-full whitespace-nowrap border border-gray-200 dark:border-slate-700">
          {msg.content}
        </span>
        <div className="flex-1 h-px bg-gray-200 dark:bg-slate-700" />
      </div>
    );
  }

  // Announcement banner
  if (isAnn) {
    return (
      <div className="mx-4 my-2">
        <div className="rounded-2xl bg-gradient-to-r from-amber-50 to-orange-50 dark:from-amber-950/40 dark:to-orange-950/40 border-2 border-amber-200 dark:border-amber-800 p-4 shadow-sm">
          <div className="flex items-center gap-2 mb-2">
            <span className="text-lg">📢</span>
            <span className="text-xs font-bold text-amber-700 dark:text-amber-400 uppercase tracking-wider">Announcement</span>
            <span className="ml-auto text-xs text-amber-500 dark:text-amber-600">{formatTime(msg.created_at)}</span>
          </div>
          <p className="text-sm text-amber-900 dark:text-amber-200 font-medium leading-relaxed whitespace-pre-wrap">{msg.content}</p>
          <div className="flex items-center gap-1.5 mt-2.5">
            <Avatar email={msg.sender_email} role={msg.sender_role} size="sm" />
            <span className="text-xs text-amber-600 dark:text-amber-500 font-medium">{msg.sender_email?.split("@")[0]}</span>
            {rolePill(msg.sender_role)}
          </div>
        </div>
      </div>
    );
  }

  return (
    <div ref={msgRef} className={`group flex gap-2.5 px-3 sm:px-4 ${isOwn ? "flex-row-reverse" : "flex-row"} ${isSameGroup ? "mt-0.5" : "mt-3"}`}
      onMouseEnter={() => setHover(true)} onMouseLeave={() => setHover(false)}>

      {/* Avatar */}
      <div className="w-7 shrink-0 mt-1">
        {!isSameGroup && <Avatar email={msg.sender_email} role={msg.sender_role} size="sm" />}
      </div>

      <div className={`flex flex-col max-w-[82%] sm:max-w-[70%] min-w-0 overflow-hidden ${isOwn ? "items-end" : "items-start"}`}>
        {/* Sender header */}
        {!isSameGroup && (
          <div className={`flex items-center gap-1.5 mb-1 ${isOwn ? "flex-row-reverse" : "flex-row"}`}>
            <span className="text-xs font-semibold text-gray-700 dark:text-slate-200">
              {isOwn ? "You" : msg.sender_email?.split("@")[0] ?? "Unknown"}
            </span>
            {rolePill(msg.sender_role)}
            {msg.is_pinned && <span className="text-amber-500 text-xs">📌</span>}
          </div>
        )}

        <div className="flex items-end gap-1.5 w-full min-w-0 overflow-hidden">
          {/* Action toolbar — always visible on mobile, hover-only on desktop */}
          <div className={`flex items-center gap-0.5 mb-1 sm:opacity-0 sm:group-hover:opacity-100 transition-opacity ${isOwn ? "order-first" : "order-last"}`}>
            <button onClick={() => onReply(msg.id, msg.sender_email ?? "?")}
              className="w-7 h-7 flex items-center justify-center rounded-full bg-white dark:bg-slate-700 shadow border border-gray-200 dark:border-slate-600 text-gray-400 dark:text-slate-400 hover:text-indigo-500 hover:border-indigo-300 transition-colors text-xs"
              title="Reply">↩</button>
            {canMod && (
              <button onClick={() => onPin(msg.id)}
                className="w-7 h-7 flex items-center justify-center rounded-full bg-white dark:bg-slate-700 shadow border border-gray-200 dark:border-slate-600 text-gray-400 dark:text-slate-400 hover:text-amber-500 hover:border-amber-300 transition-colors text-xs"
                title={msg.is_pinned ? "Unpin" : "Pin"}>📌</button>
            )}
            {/* Delete button */}
            <div className="relative">
              <button
                onClick={() => setDeleteMenuOpen(true)}
                className="w-7 h-7 flex items-center justify-center rounded-full bg-white dark:bg-slate-700 shadow border border-gray-200 dark:border-slate-600 text-gray-400 dark:text-slate-400 hover:text-red-500 hover:border-red-300 transition-colors"
                title="Delete"
              >
                <svg className="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24" strokeWidth={2}>
                  <path strokeLinecap="round" strokeLinejoin="round" d="M19 7l-.867 12.142A2 2 0 0116.138 21H7.862a2 2 0 01-1.995-1.858L5 7m5 4v6m4-6v6m1-10V4a1 1 0 00-1-1h-4a1 1 0 00-1 1v3M4 7h16" />
                </svg>
              </button>

              {/* WhatsApp-style delete modal */}
              {deleteMenuOpen && (
                <div className="fixed inset-0 z-50 flex items-center justify-center px-6" style={{ background: "rgba(0,0,0,0.55)" }}
                  onClick={() => setDeleteMenuOpen(false)}>
                  <div
                    className="w-full max-w-[320px] rounded-2xl overflow-hidden shadow-2xl"
                    style={{ background: "#1f2c34" }}
                    onClick={e => e.stopPropagation()}
                  >
                    {/* Title */}
                    <div className="px-6 pt-5 pb-3">
                      <p className="text-white font-semibold text-base">Delete message?</p>
                    </div>

                    <div className="h-px mx-6" style={{ background: "rgba(255,255,255,0.1)" }} />

                    {/* Options */}
                    <button
                      onClick={() => { onDelete(msg.id); setDeleteMenuOpen(false); }}
                      className="w-full text-left px-6 py-4 text-sm font-medium transition-colors"
                      style={{ color: "#00a884" }}
                      onMouseOver={e => (e.currentTarget.style.background = "rgba(255,255,255,0.05)")}
                      onMouseOut={e => (e.currentTarget.style.background = "transparent")}
                    >
                      Delete for everyone
                    </button>

                    <div className="h-px mx-6" style={{ background: "rgba(255,255,255,0.06)" }} />

                    <button
                      onClick={() => { onDeleteForMe(msg.id); setDeleteMenuOpen(false); }}
                      className="w-full text-left px-6 py-4 text-sm font-medium transition-colors"
                      style={{ color: "#00a884" }}
                      onMouseOver={e => (e.currentTarget.style.background = "rgba(255,255,255,0.05)")}
                      onMouseOut={e => (e.currentTarget.style.background = "transparent")}
                    >
                      Delete for me
                    </button>

                    <div className="h-px mx-6" style={{ background: "rgba(255,255,255,0.06)" }} />

                    <button
                      onClick={() => setDeleteMenuOpen(false)}
                      className="w-full text-left px-6 py-4 text-sm font-medium transition-colors"
                      style={{ color: "#8696a0" }}
                      onMouseOver={e => (e.currentTarget.style.background = "rgba(255,255,255,0.05)")}
                      onMouseOut={e => (e.currentTarget.style.background = "transparent")}
                    >
                      Cancel
                    </button>
                  </div>
                </div>
              )}
            </div>
          </div>

          {/* Bubble */}
          <div className={`overflow-hidden min-w-0 max-w-full text-sm ${isFile
            ? "rounded-2xl"
            : `px-4 py-2.5 rounded-2xl shadow-sm ${
                isOwn
                  ? "bg-indigo-600 dark:bg-indigo-700 text-white rounded-tr-sm"
                  : "bg-white dark:bg-slate-700 border border-gray-200 dark:border-slate-600 text-gray-800 dark:text-slate-100 rounded-tl-sm"
              } ${isSameGroup && isOwn ? "rounded-tr-2xl" : ""} ${isSameGroup && !isOwn ? "rounded-tl-2xl" : ""}`
          }`}>
            {/* Quoted reply preview */}
            {msg.parent_preview && (
              <div className={`mb-2 px-2.5 py-1.5 rounded-lg border-l-2 text-xs ${
                isOwn
                  ? "border-indigo-300 dark:border-indigo-400 bg-indigo-500/30 dark:bg-indigo-600/30"
                  : "border-indigo-400 dark:border-indigo-500 bg-gray-100 dark:bg-slate-600/50"
              }`}>
                {msg.parent_preview.is_deleted ? (
                  <p className={`italic ${isOwn ? "text-indigo-200" : "text-gray-400 dark:text-slate-500"}`}>
                    Original message deleted
                  </p>
                ) : (
                  <>
                    <p className={`font-semibold mb-0.5 truncate ${isOwn ? "text-indigo-200" : "text-indigo-600 dark:text-indigo-400"}`}>
                      {msg.parent_preview.sender_email?.split("@")[0] ?? "Unknown"}
                    </p>
                    <p className={`truncate leading-relaxed ${isOwn ? "text-indigo-100 opacity-90" : "text-gray-600 dark:text-slate-400"}`}>
                      {msg.parent_preview.message_type === "file"
                        ? `📎 ${msg.parent_preview.upload_name ?? "File attachment"}`
                        : msg.parent_preview.content ?? ""}
                    </p>
                  </>
                )}
              </div>
            )}
            {/* Text content */}
            {msg.content && !isFile && (
              <p className="whitespace-pre-wrap break-all leading-relaxed">
                {highlightQuery ? <HighlightText text={msg.content} query={highlightQuery} /> : msg.content}
              </p>
            )}
            {/* File attachment */}
            {isFile && <FileAttachment msg={msg} isOwn={isOwn} />}
          </div>
        </div>

        {/* Timestamp */}
        <span className={`text-[10px] text-gray-400 dark:text-slate-500 mt-0.5 transition-opacity ${hover ? "opacity-100" : "sm:opacity-0"}`}>
          {formatTime(msg.created_at)}
        </span>
      </div>
    </div>
  );
}

// ── Main Page ──────────────────────────────────────────────────────────────────

export default function ChatroomPage() {
  const params = useParams();
  const router = useRouter();
  const courseId = parseInt(params.courseId as string);

  const [currentUser, setCurrentUser] = useState<UserInfo | null>(null);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [polls, setPolls] = useState<ChatPoll[]>([]);
  const [onlineCount, setOnlineCount] = useState(0);
  const [hasMore, setHasMore] = useState(false);
  const [loadingMore, setLoadingMore] = useState(false);
  const [wsStatus, setWsStatus] = useState<"connecting" | "open" | "closed">("connecting");
  const [otherTypers, setOtherTypers] = useState<Map<number, string>>(new Map());
  const [isMeTyping, setIsMeTyping] = useState(false);
  const [searchInput, setSearchInput] = useState("");
  const [searchQuery, setSearchQuery] = useState("");
  const [searchOpen, setSearchOpen] = useState(false);
  const [searchLoading, setSearchLoading] = useState(false);
  const [searchIdx, setSearchIdx] = useState(0);
  const [showPollForm, setShowPollForm] = useState(false);
  const [newPollQ, setNewPollQ] = useState("");
  const [newPollOpts, setNewPollOpts] = useState(["", ""]);
  const [inputText, setInputText] = useState("");
  const [isAnnouncement, setIsAnnouncement] = useState(false);
  const [replyTo, setReplyTo] = useState<{ id: number; email: string } | null>(null);
  const [activeTab, setActiveTab] = useState<Tab>("chat");
  const [pendingFile, setPendingFile] = useState<PendingFile | null>(null);
  const [deletedForMeIds, setDeletedForMeIds] = useState<Set<number>>(() => {
    try {
      const stored = localStorage.getItem(`chatroom_dfm_${courseId}`);
      return stored ? new Set(JSON.parse(stored)) : new Set();
    } catch { return new Set(); }
  });
  const [voiceRecording, setVoiceRecording] = useState(false);
  const [voiceSecs, setVoiceSecs] = useState(0);
  const [videoRecording, setVideoRecording] = useState(false);
  const [videoSecs, setVideoSecs] = useState(0);
  const [mediaUploading, setMediaUploading] = useState(false);

  const wsRef = useRef<WebSocket | null>(null);
  const messagesEndRef = useRef<HTMLDivElement>(null);
  const messagesContainerRef = useRef<HTMLDivElement>(null);
  const msgRefsMap = useRef<Map<number, HTMLDivElement>>(new Map());
  const meTypingTimer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const otherTypingTimers = useRef<Map<number, ReturnType<typeof setTimeout>>>(new Map());
  const inputRef = useRef<HTMLTextAreaElement>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);
  const voiceRecorderRef = useRef<MediaRecorder | null>(null);
  const voiceChunksRef = useRef<Blob[]>([]);
  const voiceTimerRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const videoRecorderRef = useRef<MediaRecorder | null>(null);
  const videoChunksRef = useRef<Blob[]>([]);
  const videoTimerRef = useRef<ReturnType<typeof setInterval> | null>(null);

  const canModerate = currentUser?.role === "Faculty" || currentUser?.role === "Admin";

  // ── Auth + mark chatroom read ─────────────────────────────────────────────────
  useEffect(() => {
    const token = localStorage.getItem("auth_token");
    if (!token) { router.push("/login"); return; }
    try {
      const p = JSON.parse(atob(token.split(".")[1]));
      setCurrentUser({ id: p.user_id, email: p.sub, role: p.role });
    } catch { router.push("/login"); }
    // Clear unread badge for this course in the floating widget
    markChatRead(courseId);
  }, [router, courseId]);

  // Keep marking read while the tab is active (every 30s)
  useEffect(() => {
    markChatRead(courseId);
    const i = setInterval(() => {
      if (document.visibilityState === "visible") markChatRead(courseId);
    }, 30000);
    return () => clearInterval(i);
  }, [courseId]);

  // ── Load ───────────────────────────────────────────────────────────────────────
  const loadMessages = useCallback(async (beforeId?: number) => {
    if (!beforeId && searchQuery) setSearchLoading(true);
    try {
      const res = await fetchChatMessages(courseId, { limit: 100, before_id: beforeId, search: searchQuery || undefined });
      if (beforeId) setMessages(p => [...res.messages, ...p]);
      else { setMessages(res.messages); setSearchIdx(0); }
      setHasMore(res.has_more);
    } catch { /* ignore */ }
    finally { setSearchLoading(false); }
  }, [courseId, searchQuery]);

  const loadPolls = useCallback(async () => {
    try { setPolls(await fetchChatPolls(courseId)); } catch { /* ignore */ }
  }, [courseId]);

  useEffect(() => { loadMessages(); loadPolls(); }, [loadMessages, loadPolls]);
  useEffect(() => {
    if (searchQuery) return;
    const el = messagesContainerRef.current;
    if (el) el.scrollTop = el.scrollHeight;
  }, [messages, searchQuery]);

  // Auto-scroll to first result after search results load
  useEffect(() => {
    if (!searchQuery || messages.length === 0) return;
    const ids = messages
      .filter(m => m.content && m.content.toLowerCase().includes(searchQuery.toLowerCase()))
      .map(m => m.id);
    if (ids.length > 0) {
      setTimeout(() => {
        const el = msgRefsMap.current.get(ids[0]);
        if (el) el.scrollIntoView({ behavior: "smooth", block: "center" });
      }, 80);
    }
  }, [messages, searchQuery]);

  // ── WebSocket ──────────────────────────────────────────────────────────────────
  useEffect(() => {
    const token = localStorage.getItem("auth_token");
    if (!token || !courseId) return;
    const ws = new WebSocket(`${API_BASE_URL.replace(/^http/, "ws")}/chatroom/${courseId}/ws?token=${token}`);
    wsRef.current = ws;
    setWsStatus("connecting");
    ws.onopen = () => setWsStatus("open");
    ws.onerror = () => setWsStatus("closed");
    ws.onclose = (e) => {
      setWsStatus("closed");
      if (e.code === 4001 || e.code === 4003) router.push(`/courses/${courseId}`);
    };
    ws.onmessage = (ev) => {
      // eslint-disable-next-line @typescript-eslint/no-explicit-any
      const f: WsFrame = JSON.parse(ev.data); const d = f.data as any;
      switch (f.type) {
        case "message": case "announcement":
          setMessages(p => [...p, d as ChatMessage]); break;
        case "typing":
          setOtherTypers(p => { const n = new Map(p); n.set(d.user_id, d.email); return n; });
          { const e = otherTypingTimers.current.get(d.user_id); if (e) clearTimeout(e);
            const t = setTimeout(() => setOtherTypers(p => { const n = new Map(p); n.delete(d.user_id); return n; }), 3500);
            otherTypingTimers.current.set(d.user_id, t); } break;
        case "room_info": setOnlineCount(d.online); break;
        case "delete": setMessages(p => p.map(m => m.id === d.message_id ? { ...m, is_deleted: true, content: null } : m)); break;
        case "pin": setMessages(p => p.map(m => m.id === d.message_id ? { ...m, is_pinned: d.is_pinned } : m)); break;
        case "poll_update":
          setPolls(p => { const i = p.findIndex(x => x.id === d.id); if (i === -1) return [d, ...p]; const n = [...p]; n[i] = d; return n; }); break;
      }
    };
    return () => ws.close();
  }, [courseId, router]);

  // Online poller
  useEffect(() => {
    const run = async () => { try { const d = await fetchChatroomOnline(courseId); setOnlineCount(d.online); } catch { /* ignore */ } };
    run(); const i = setInterval(run, 30000); return () => clearInterval(i);
  }, [courseId]);

  // ── Send text ──────────────────────────────────────────────────────────────────
  const sendMessage = useCallback(() => {
    const text = inputText.trim();
    if (!text || wsRef.current?.readyState !== WebSocket.OPEN) return;
    const frame: Record<string, unknown> = { type: isAnnouncement ? "announcement" : "message", content: text };
    if (replyTo) frame.parent_id = replyTo.id;
    wsRef.current.send(JSON.stringify(frame));
    setInputText(""); setReplyTo(null); setIsAnnouncement(false); setIsMeTyping(false);
    inputRef.current?.focus();
  }, [inputText, isAnnouncement, replyTo]);

  const handleTyping = (val: string) => {
    setInputText(val);
    setIsMeTyping(val.trim().length > 0);
    if (wsRef.current?.readyState === WebSocket.OPEN)
      wsRef.current.send(JSON.stringify({ type: "typing", is_typing: true }));
    if (meTypingTimer.current) clearTimeout(meTypingTimer.current);
    meTypingTimer.current = setTimeout(() => setIsMeTyping(false), 2000);
  };

  // ── File upload ────────────────────────────────────────────────────────────────
  const handleFileSelect = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    const previewUrl = file.type.startsWith("image/") ? URL.createObjectURL(file) : null;
    setPendingFile({ file, previewUrl, uploading: false, error: null });
    e.target.value = ""; // reset so same file can be re-selected
  };

  const sendFile = async () => {
    if (!pendingFile || pendingFile.uploading) return;
    setPendingFile(p => p ? { ...p, uploading: true, error: null } : null);
    try {
      const role = (currentUser?.role ?? "Student") as "Student" | "Faculty" | "Admin";
      const upload = await uploadCourseFile(courseId, pendingFile.file, role, false);
      if (wsRef.current?.readyState === WebSocket.OPEN) {
        wsRef.current.send(JSON.stringify({ type: "file", upload_id: upload.id }));
      }
      if (pendingFile.previewUrl) URL.revokeObjectURL(pendingFile.previewUrl);
      setPendingFile(null);
    } catch {
      setPendingFile(p => p ? { ...p, uploading: false, error: "Upload failed. Try again." } : null);
    }
  };

  const cancelFile = () => {
    if (pendingFile?.previewUrl) URL.revokeObjectURL(pendingFile.previewUrl);
    setPendingFile(null);
  };

  // ── Voice note ─────────────────────────────────────────────────────────────────
  const sendMediaBlob = async (blob: Blob, filename: string) => {
    setMediaUploading(true);
    try {
      const file = new File([blob], filename, { type: blob.type });
      const role = (currentUser?.role ?? "Student") as "Student" | "Faculty" | "Admin";
      const upload = await uploadCourseFile(courseId, file, role, false);
      if (wsRef.current?.readyState === WebSocket.OPEN) {
        wsRef.current.send(JSON.stringify({ type: "file", upload_id: upload.id }));
      }
    } catch { /* silently fail */ } finally {
      setMediaUploading(false);
    }
  };

  const handleVoiceMic = async () => {
    if (voiceRecording) {
      voiceRecorderRef.current?.stop();
      if (voiceTimerRef.current) clearInterval(voiceTimerRef.current);
      setVoiceRecording(false);
      setVoiceSecs(0);
      return;
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const mimeType = MediaRecorder.isTypeSupported("audio/webm;codecs=opus") ? "audio/webm;codecs=opus" : "audio/webm";
      const recorder = new MediaRecorder(stream, { mimeType });
      voiceChunksRef.current = [];
      recorder.ondataavailable = (e) => { if (e.data.size > 0) voiceChunksRef.current.push(e.data); };
      recorder.onstop = () => {
        stream.getTracks().forEach(t => t.stop());
        const blob = new Blob(voiceChunksRef.current, { type: mimeType });
        sendMediaBlob(blob, `voice-note-${Date.now()}.webm`);
      };
      voiceRecorderRef.current = recorder;
      recorder.start();
      setVoiceRecording(true);
      setVoiceSecs(0);
      voiceTimerRef.current = setInterval(() => setVoiceSecs(s => s + 1), 1000);
    } catch { /* mic denied */ }
  };

  // ── Video note ─────────────────────────────────────────────────────────────────
  const handleVideoNote = async () => {
    if (videoRecording) {
      videoRecorderRef.current?.stop();
      if (videoTimerRef.current) clearInterval(videoTimerRef.current);
      setVideoRecording(false);
      setVideoSecs(0);
      return;
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: "environment" }, audio: true });
      const mimeType = MediaRecorder.isTypeSupported("video/webm;codecs=vp9,opus") ? "video/webm;codecs=vp9,opus" : "video/webm";
      const recorder = new MediaRecorder(stream, { mimeType });
      videoChunksRef.current = [];
      recorder.ondataavailable = (e) => { if (e.data.size > 0) videoChunksRef.current.push(e.data); };
      recorder.onstop = () => {
        stream.getTracks().forEach(t => t.stop());
        const blob = new Blob(videoChunksRef.current, { type: mimeType });
        sendMediaBlob(blob, `video-note-${Date.now()}.webm`);
      };
      videoRecorderRef.current = recorder;
      recorder.start();
      setVideoRecording(true);
      setVideoSecs(0);
      videoTimerRef.current = setInterval(() => setVideoSecs(s => s + 1), 1000);
    } catch { /* camera denied */ }
  };

  // ── Message actions ────────────────────────────────────────────────────────────
  const handleDelete = async (id: number) => {
    try { await deleteChatMessage(courseId, id); setMessages(p => p.map(m => m.id === id ? { ...m, is_deleted: true } : m)); }
    catch { /* ignore */ }
  };
  const handleDeleteForMe = (id: number) => {
    setDeletedForMeIds(prev => {
      const next = new Set(prev);
      next.add(id);
      try { localStorage.setItem(`chatroom_dfm_${courseId}`, JSON.stringify(Array.from(next))); } catch { /* ignore */ }
      return next;
    });
  };
  const handlePin = async (id: number) => {
    try { const { is_pinned } = await pinChatMessage(courseId, id); setMessages(p => p.map(m => m.id === id ? { ...m, is_pinned } : m)); }
    catch { /* ignore */ }
  };
  const handleVote = async (pid: number, oid: number) => {
    try { const u = await voteChatPoll(courseId, pid, oid); if (u) setPolls(p => p.map(x => x.id === pid ? u : x)); }
    catch { /* ignore */ }
  };
  const handleClosePoll = async (pid: number) => {
    try { await closeChatPoll(courseId, pid); setPolls(p => p.map(x => x.id === pid ? { ...x, is_closed: true } : x)); }
    catch { /* ignore */ }
  };
  const handleCreatePoll = async () => {
    const q = newPollQ.trim(); const opts = newPollOpts.map(o => o.trim()).filter(Boolean);
    if (!q || opts.length < 2) return;
    try {
      const poll = await createChatPoll(courseId, { question: q, options: opts });
      setPolls(p => [poll, ...p]); setNewPollQ(""); setNewPollOpts(["", ""]); setShowPollForm(false); loadMessages();
    } catch { /* ignore */ }
  };
  const handleLoadMore = async () => {
    const oldest = messages[0]; if (!oldest || loadingMore) return;
    setLoadingMore(true); await loadMessages(oldest.id); setLoadingMore(false);
  };

  const triggerSearch = (q: string) => {
    setSearchQuery(q.trim());
    setSearchIdx(0);
  };

  const clearSearch = () => {
    setSearchInput("");
    setSearchQuery("");
    setSearchIdx(0);
    setSearchOpen(false);
  };

  const scrollToResult = useCallback((idx: number, results: number[]) => {
    if (results.length === 0) return;
    const id = results[idx];
    const el = msgRefsMap.current.get(id);
    if (el) el.scrollIntoView({ behavior: "smooth", block: "center" });
  }, []);

  // Derived
  const otherTypingList = Array.from(otherTypers.values())
    .filter(e => e !== currentUser?.email).map(e => e.split("@")[0]);
  const pinnedMsgs = messages.filter(m => m.is_pinned && !m.is_deleted);
  const displayedMsgs = (activeTab === "pinned" ? pinnedMsgs : messages)
    .filter(m => !deletedForMeIds.has(m.id));
  const searchResultIds = searchQuery
    ? displayedMsgs.filter(m => m.content && m.content.toLowerCase().includes(searchQuery.toLowerCase())).map(m => m.id)
    : [];

  const statusDot = {
    open: "bg-green-500 animate-pulse",
    connecting: "bg-amber-400 animate-pulse",
    closed: "bg-red-400",
  }[wsStatus];

  // ── Render ─────────────────────────────────────────────────────────────────────
  return (
    <div className="fixed inset-x-0 top-14 bottom-0 xl:left-60 flex bg-gray-50 dark:bg-slate-900 overflow-hidden z-[60]">
      <div className="flex flex-col flex-1 min-w-0">

        {/* ── Header ─────────────────────────────────────────────────────────── */}
        <div className="bg-white dark:bg-slate-900 border-b border-gray-100 dark:border-slate-700 shadow-sm">
          {/* Title row */}
          <div className="flex items-center px-3 py-2.5 gap-2">
            {/* Back */}
            <button onClick={() => router.push(`/courses/${courseId}`)}
              className="w-8 h-8 flex items-center justify-center rounded-full bg-gray-100 dark:bg-slate-800 hover:bg-indigo-100 dark:hover:bg-indigo-900/40 text-gray-500 dark:text-slate-400 hover:text-indigo-600 dark:hover:text-indigo-400 transition-colors shrink-0">
              ←
            </button>

            {/* Title + status */}
            <div className="flex-1 min-w-0">
              <div className="flex items-center gap-1.5 min-w-0">
                <h1 className="font-bold text-gray-900 dark:text-slate-100 text-sm sm:text-base truncate">Course Chatroom</h1>
                <div className={`w-2 h-2 rounded-full shrink-0 ${statusDot}`} />
              </div>
              <span className="text-xs text-gray-400 dark:text-slate-500 flex items-center gap-1 flex-wrap">
                <span className="flex items-center gap-1">
                  <span className="w-1.5 h-1.5 rounded-full bg-green-500 inline-block" />
                  {onlineCount} online
                </span>
                {pinnedMsgs.length > 0 && (
                  <button onClick={() => setActiveTab("pinned")} className="text-amber-500 hover:text-amber-600 dark:hover:text-amber-400">
                    📌 {pinnedMsgs.length} pinned
                  </button>
                )}
              </span>
            </div>

            {/* Search toggle button (always visible) */}
            <button
              onClick={() => setSearchOpen(v => !v)}
              className={`w-8 h-8 flex items-center justify-center rounded-full transition-colors shrink-0 ${
                searchQuery
                  ? "bg-indigo-600 text-white"
                  : searchOpen
                  ? "bg-indigo-100 dark:bg-indigo-900/40 text-indigo-600 dark:text-indigo-400"
                  : "bg-gray-100 dark:bg-slate-800 text-gray-500 dark:text-slate-400 hover:bg-indigo-100 dark:hover:bg-indigo-900/40 hover:text-indigo-500"
              }`}
              title="Search messages"
            >
              {searchLoading
                ? <svg className="w-3.5 h-3.5 animate-spin" fill="none" viewBox="0 0 24 24"><circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4"/><path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4z"/></svg>
                : <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M21 21l-6-6m2-5a7 7 0 11-14 0 7 7 0 0114 0z" /></svg>
              }
            </button>
          </div>

          {/* Search bar — expands below title row */}
          {searchOpen && (
            <div className="flex items-center gap-2 px-3 pb-2.5 pt-0.5">
              {/* Input */}
              <div className={`flex-1 flex items-center gap-2 rounded-xl border px-3 py-1.5 transition-all ${
                searchQuery
                  ? "border-indigo-400 dark:border-indigo-600 bg-indigo-50 dark:bg-indigo-950/30"
                  : "border-gray-200 dark:border-slate-600 bg-gray-50 dark:bg-slate-800"
              }`}>
                <svg className="w-3.5 h-3.5 text-gray-400 dark:text-slate-500 shrink-0" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M21 21l-6-6m2-5a7 7 0 11-14 0 7 7 0 0114 0z" />
                </svg>
                <input
                  type="text"
                  placeholder="Search messages…"
                  value={searchInput}
                  autoFocus
                  onChange={e => setSearchInput(e.target.value)}
                  onKeyDown={e => { if (e.key === "Enter") triggerSearch(searchInput); if (e.key === "Escape") clearSearch(); }}
                  className="flex-1 text-sm bg-transparent text-gray-800 dark:text-slate-100 placeholder:text-gray-400 dark:placeholder:text-slate-500 focus:outline-none"
                />
                {searchInput && (
                  <button onClick={clearSearch} className="text-gray-400 dark:text-slate-500 hover:text-gray-600 dark:hover:text-slate-300 shrink-0 text-xs">✕</button>
                )}
              </div>

              {/* Search button */}
              <button
                onClick={() => triggerSearch(searchInput)}
                disabled={!searchInput.trim()}
                className="shrink-0 px-3 py-1.5 bg-indigo-600 hover:bg-indigo-700 disabled:opacity-40 text-white text-xs font-semibold rounded-xl transition-colors"
              >
                {searchLoading ? "…" : "Search"}
              </button>

              {/* Nav arrows — only when results exist */}
              {searchResultIds.length > 0 && (
                <div className="flex items-center gap-1 shrink-0">
                  <button
                    onClick={() => {
                      const prev = (searchIdx - 1 + searchResultIds.length) % searchResultIds.length;
                      setSearchIdx(prev);
                      scrollToResult(prev, searchResultIds);
                    }}
                    className="w-7 h-7 flex items-center justify-center rounded-lg bg-indigo-100 dark:bg-indigo-900/40 text-indigo-600 dark:text-indigo-400 hover:bg-indigo-200 dark:hover:bg-indigo-800/60 transition-colors text-xs font-bold"
                    title="Previous result"
                  >↑</button>
                  <span className="text-[10px] text-gray-500 dark:text-slate-400 font-medium min-w-[32px] text-center">
                    {searchIdx + 1}/{searchResultIds.length}
                  </span>
                  <button
                    onClick={() => {
                      const next = (searchIdx + 1) % searchResultIds.length;
                      setSearchIdx(next);
                      scrollToResult(next, searchResultIds);
                    }}
                    className="w-7 h-7 flex items-center justify-center rounded-lg bg-indigo-100 dark:bg-indigo-900/40 text-indigo-600 dark:text-indigo-400 hover:bg-indigo-200 dark:hover:bg-indigo-800/60 transition-colors text-xs font-bold"
                    title="Next result"
                  >↓</button>
                </div>
              )}
            </div>
          )}

          {/* Tabs */}
          <div className="flex border-t border-gray-100 dark:border-slate-700/50">
            {([
              { key: "chat" as Tab, icon: "💬", label: "Chat" },
              { key: "polls" as Tab, icon: "📊", label: polls.length > 0 ? `Polls (${polls.length})` : "Polls" },
              { key: "pinned" as Tab, icon: "📌", label: pinnedMsgs.length > 0 ? `Pinned (${pinnedMsgs.length})` : "Pinned" },
            ]).map(({ key, icon, label }) => (
              <button key={key} onClick={() => setActiveTab(key)}
                className={`flex-1 flex items-center justify-center gap-1 sm:gap-1.5 px-2 sm:px-4 py-2.5 text-xs sm:text-sm font-medium border-b-2 transition-all ${
                  activeTab === key
                    ? "border-indigo-500 text-indigo-600 dark:text-indigo-400"
                    : "border-transparent text-gray-500 dark:text-slate-400 hover:text-gray-700 dark:hover:text-slate-300 hover:border-gray-300 dark:hover:border-slate-600"
                }`}>
                <span>{icon}</span>
                <span className="truncate">{label}</span>
              </button>
            ))}
          </div>
        </div>

        {/* ═══════════════ CHAT TAB ════════════════════════════════════════════ */}
        {activeTab === "chat" && (
          <>
            {/* Message list */}
            <div ref={messagesContainerRef} className="flex-1 overflow-y-auto py-4 bg-gray-50 dark:bg-slate-900">
              {hasMore && (
                <div className="flex justify-center mb-3">
                  <button onClick={handleLoadMore} disabled={loadingMore}
                    className="text-xs text-indigo-500 dark:text-indigo-400 bg-white dark:bg-slate-800 border border-indigo-200 dark:border-indigo-800 rounded-full px-4 py-1.5 shadow-sm hover:shadow transition-all disabled:opacity-50">
                    {loadingMore ? "Loading…" : "↑ Load older messages"}
                  </button>
                </div>
              )}

              {messages.length === 0 && (
                <div className="flex flex-col items-center justify-center h-64 gap-3">
                  <div className="w-16 h-16 rounded-full bg-indigo-100 dark:bg-indigo-900/40 flex items-center justify-center">
                    <svg className="w-8 h-8 text-indigo-400 dark:text-indigo-500" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                      <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.5} d="M8 12h.01M12 12h.01M16 12h.01M21 12c0 4.418-4.03 8-9 8a9.863 9.863 0 01-4.255-.949L3 20l1.395-3.72C3.512 15.042 3 13.574 3 12c0-4.418 4.03-8 9-8s9 3.582 9 8z" />
                    </svg>
                  </div>
                  <div className="text-center">
                    <p className="font-semibold text-gray-700 dark:text-slate-300">No messages yet</p>
                    <p className="text-sm text-gray-400 dark:text-slate-500 mt-1">Be the first to start the conversation!</p>
                  </div>
                </div>
              )}

              {/* Search status banner */}
              {searchQuery && !searchLoading && (
                <div className="flex justify-center mb-3">
                  {searchResultIds.length === 0 ? (
                    <div className="flex items-center gap-2 px-4 py-2 bg-amber-50 dark:bg-amber-950/30 border border-amber-200 dark:border-amber-800 rounded-xl text-xs text-amber-700 dark:text-amber-400">
                      <svg className="w-3.5 h-3.5 shrink-0" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 8v4m0 4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z"/></svg>
                      No messages found for <strong>&ldquo;{searchQuery}&rdquo;</strong>
                    </div>
                  ) : (
                    <div className="flex items-center gap-2 px-4 py-1.5 bg-indigo-50 dark:bg-indigo-950/30 border border-indigo-200 dark:border-indigo-800 rounded-xl text-xs text-indigo-700 dark:text-indigo-300">
                      <svg className="w-3 h-3 shrink-0 text-indigo-500" fill="currentColor" viewBox="0 0 24 24"><path d="M15.5 14h-.79l-.28-.27A6.47 6.47 0 0016 9.5 6.5 6.5 0 109.5 16c1.61 0 3.09-.59 4.23-1.57l.27.28v.79l5 4.99L20.49 19l-4.99-5zm-6 0C7.01 14 5 11.99 5 9.5S7.01 5 9.5 5 14 7.01 14 9.5 11.99 14 9.5 14z"/></svg>
                      <span><strong>{searchResultIds.length}</strong> result{searchResultIds.length !== 1 ? "s" : ""} for &ldquo;{searchQuery}&rdquo;</span>
                      <button onClick={clearSearch} className="ml-1 text-indigo-400 hover:text-indigo-600 dark:hover:text-indigo-300 font-bold">✕ Clear</button>
                    </div>
                  )}
                </div>
              )}

              {displayedMsgs.map((msg, i) => {
                const prev = displayedMsgs[i - 1];
                const showDate = !prev || formatDate(msg.created_at) !== formatDate(prev.created_at);
                const isSearchHit = searchQuery
                  ? !!(msg.content && msg.content.toLowerCase().includes(searchQuery.toLowerCase()))
                  : false;
                const isCurrentResult = searchResultIds[searchIdx] === msg.id;
                return (
                  <div key={msg.id} className={isCurrentResult ? "ring-2 ring-indigo-400/40 dark:ring-indigo-500/40 rounded-2xl mx-2 transition-all" : ""}>
                    {showDate && (
                      <div className="flex items-center gap-3 px-4 py-3">
                        <div className="flex-1 h-px bg-gray-200 dark:bg-slate-700" />
                        <span className="text-xs text-gray-400 dark:text-slate-500 bg-white dark:bg-slate-800 border border-gray-200 dark:border-slate-700 rounded-full px-3 py-1 shadow-sm">
                          {formatDate(msg.created_at)}
                        </span>
                        <div className="flex-1 h-px bg-gray-200 dark:bg-slate-700" />
                      </div>
                    )}
                    <MessageBubble msg={msg} prevMsg={prev} currentUser={currentUser}
                      onDelete={handleDelete} onDeleteForMe={handleDeleteForMe} onPin={handlePin}
                      onReply={(id, email) => setReplyTo({ id, email })}
                      highlightQuery={isSearchHit ? searchQuery : undefined}
                      msgRef={isSearchHit ? (el) => {
                        if (el) msgRefsMap.current.set(msg.id, el);
                        else msgRefsMap.current.delete(msg.id);
                      } : undefined}
                    />
                  </div>
                );
              })}

              {/* Typing indicators */}
              {(otherTypingList.length > 0 || isMeTyping) && (
                <div className="px-4 pt-2 pb-1 flex flex-col gap-1.5">
                  {otherTypingList.length > 0 && (
                    <div className="flex items-center gap-2">
                      <div className="flex -space-x-1.5">
                        {otherTypingList.slice(0, 3).map(name => (
                          <div key={name} className="w-6 h-6 rounded-full bg-gray-300 dark:bg-slate-600 border-2 border-white dark:border-slate-900 flex items-center justify-center text-[9px] font-bold text-gray-600 dark:text-slate-300">
                            {name[0]?.toUpperCase()}
                          </div>
                        ))}
                      </div>
                      <div className="bg-white dark:bg-slate-700 border border-gray-200 dark:border-slate-600 rounded-2xl rounded-tl-sm px-3 py-2 shadow-sm">
                        <div className="flex items-center gap-1 text-xs text-gray-500 dark:text-slate-400">
                          <span>{otherTypingList.length === 1 ? otherTypingList[0] : `${otherTypingList.length} people`}</span>
                          <TypingDots />
                        </div>
                      </div>
                    </div>
                  )}
                  {isMeTyping && (
                    <div className="flex justify-end">
                      <span className="text-[10px] text-gray-400 dark:text-slate-500 flex items-center gap-1">
                        You are typing <TypingDots />
                      </span>
                    </div>
                  )}
                </div>
              )}
              <div ref={messagesEndRef} />
            </div>

            {/* Reply banner */}
            {replyTo && (
              <div className="flex items-center gap-3 px-4 py-2 bg-indigo-50 dark:bg-indigo-950/40 border-t border-indigo-200 dark:border-indigo-800">
                <div className="w-0.5 h-8 bg-indigo-400 dark:bg-indigo-600 rounded-full shrink-0" />
                <p className="text-xs font-semibold text-indigo-600 dark:text-indigo-400 flex-1">
                  Replying to {replyTo.email.split("@")[0]}
                </p>
                <button onClick={() => setReplyTo(null)}
                  className="w-6 h-6 flex items-center justify-center rounded-full bg-indigo-200 dark:bg-indigo-800 hover:bg-indigo-300 dark:hover:bg-indigo-700 text-indigo-600 dark:text-indigo-400 text-xs transition-colors">
                  ✕
                </button>
              </div>
            )}

            {/* File preview */}
            {pendingFile && (
              <div className="px-4 py-3 bg-white dark:bg-slate-800 border-t border-gray-100 dark:border-slate-700">
                <div className="flex items-start gap-3 p-3 rounded-xl bg-gray-50 dark:bg-slate-700/50 border border-gray-200 dark:border-slate-600">
                  {pendingFile.previewUrl ? (
                    // eslint-disable-next-line @next/next/no-img-element
                    <img src={pendingFile.previewUrl} alt="preview" className="w-16 h-16 rounded-lg object-cover shrink-0" />
                  ) : (
                    <div className="w-16 h-16 rounded-lg bg-indigo-100 dark:bg-indigo-900/40 flex items-center justify-center shrink-0">
                      <svg className="w-7 h-7 text-indigo-500 dark:text-indigo-400" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                        <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.5} d="M9 12h6m-6 4h6m2 5H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z" />
                      </svg>
                    </div>
                  )}
                  <div className="flex-1 min-w-0">
                    <p className="text-sm font-semibold text-gray-800 dark:text-slate-100 truncate">{pendingFile.file.name}</p>
                    <p className="text-xs text-gray-400 dark:text-slate-500 mt-0.5">{FileSize(pendingFile.file.size)}</p>
                    {pendingFile.error && <p className="text-xs text-red-500 dark:text-red-400 mt-1">{pendingFile.error}</p>}
                    <div className="flex gap-2 mt-2">
                      <button onClick={sendFile} disabled={pendingFile.uploading}
                        className="px-3 py-1.5 bg-indigo-600 hover:bg-indigo-700 disabled:opacity-50 text-white text-xs font-semibold rounded-lg transition-colors flex items-center gap-1.5">
                        {pendingFile.uploading ? (
                          <><span className="w-3 h-3 border-2 border-white/30 border-t-white rounded-full animate-spin" />Uploading…</>
                        ) : (
                          <>↑ Send file</>
                        )}
                      </button>
                      <button onClick={cancelFile} disabled={pendingFile.uploading}
                        className="px-3 py-1.5 border border-gray-200 dark:border-slate-600 text-gray-600 dark:text-slate-300 text-xs rounded-lg hover:bg-gray-50 dark:hover:bg-slate-700 transition-colors disabled:opacity-50">
                        Cancel
                      </button>
                    </div>
                  </div>
                </div>
              </div>
            )}

            {/* Input area */}
            <div className="bg-white dark:bg-slate-900 border-t border-gray-100 dark:border-slate-700 px-4 pt-2.5 pb-3">
              {/* Announcement toggle — moderators only */}
              {canModerate && (
                <div className="flex items-center gap-2 mb-2">
                  <button onClick={() => setIsAnnouncement(v => !v)}
                    className={`flex items-center gap-1.5 px-2.5 py-1 rounded-full text-[11px] font-semibold border transition-all ${
                      isAnnouncement
                        ? "bg-amber-50 dark:bg-amber-900/30 border-amber-400 dark:border-amber-700 text-amber-700 dark:text-amber-400"
                        : "border-gray-200 dark:border-slate-700 text-gray-400 dark:text-slate-500 hover:border-amber-300 dark:hover:border-amber-700 hover:text-amber-600 dark:hover:text-amber-500"
                    }`}>
                    📢 {isAnnouncement ? "Announcement ON" : "Announce"}
                  </button>
                  {isAnnouncement && (
                    <span className="text-[11px] text-amber-500 dark:text-amber-600">Broadcasts to all</span>
                  )}
                </div>
              )}

              {/* Voice / video recording status bar */}
              {(voiceRecording || videoRecording) && (
                <div className={`flex items-center gap-3 mb-2 px-3 py-2 rounded-xl border ${
                  voiceRecording
                    ? "bg-red-50 dark:bg-red-950/30 border-red-200 dark:border-red-800"
                    : "bg-violet-50 dark:bg-violet-950/30 border-violet-200 dark:border-violet-800"
                }`}>
                  <span className="w-2.5 h-2.5 rounded-full bg-red-500 animate-pulse shrink-0" />
                  <span className={`text-xs font-bold ${voiceRecording ? "text-red-600 dark:text-red-400" : "text-violet-600 dark:text-violet-400"}`}>
                    {voiceRecording ? "🎙 Voice" : "📹 Video"} · {fmtSecs(voiceRecording ? voiceSecs : videoSecs)}
                  </span>
                  {/* Animated bars */}
                  <div className="flex items-end gap-0.5 h-4 flex-1">
                    {[3,5,7,4,6,5,3,7,4,6].map((h, i) => (
                      <span key={i} className={`w-1 rounded-full animate-pulse ${voiceRecording ? "bg-red-400" : "bg-violet-400"}`}
                        style={{ height: `${h * 2}px`, animationDelay: `${i * 0.1}s` }} />
                    ))}
                  </div>
                  <button
                    onClick={voiceRecording ? handleVoiceMic : handleVideoNote}
                    className="text-xs font-semibold px-2.5 py-1 rounded-lg bg-red-500 hover:bg-red-600 text-white transition-colors"
                  >
                    Stop
                  </button>
                </div>
              )}

              {/* Uploading media indicator */}
              {mediaUploading && (
                <div className="flex items-center gap-2 mb-2 px-3 py-1.5 rounded-xl bg-indigo-50 dark:bg-indigo-950/30 border border-indigo-200 dark:border-indigo-800">
                  <svg className="w-3.5 h-3.5 text-indigo-500 animate-spin" fill="none" viewBox="0 0 24 24">
                    <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4"/>
                    <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4z"/>
                  </svg>
                  <span className="text-xs font-medium text-indigo-600 dark:text-indigo-400">Sending media…</span>
                </div>
              )}

              {/* Unified input pill */}
              <div className={`flex items-end gap-0 rounded-2xl border-2 transition-all overflow-hidden ${
                isAnnouncement
                  ? "border-amber-400 dark:border-amber-700 bg-amber-50/60 dark:bg-amber-950/20 focus-within:border-amber-500 dark:focus-within:border-amber-600"
                  : "border-gray-200 dark:border-slate-700 bg-gray-50 dark:bg-slate-800 focus-within:border-indigo-400 dark:focus-within:border-indigo-600 focus-within:bg-white dark:focus-within:bg-slate-800"
              }`}>
                {/* Attachment button */}
                <button
                  onClick={() => fileInputRef.current?.click()}
                  disabled={wsStatus !== "open" || voiceRecording || videoRecording}
                  title="Attach file or image"
                  className="flex items-center justify-center w-10 h-10 shrink-0 text-gray-400 dark:text-slate-500 hover:text-indigo-500 dark:hover:text-indigo-400 disabled:opacity-30 transition-colors ml-1"
                >
                  <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M15.172 7l-6.586 6.586a2 2 0 102.828 2.828l6.414-6.586a4 4 0 00-5.656-5.656l-6.415 6.585a6 6 0 108.486 8.486L20.5 13" />
                  </svg>
                </button>
                <input ref={fileInputRef} type="file" className="hidden"
                  accept="image/*,.pdf,.doc,.docx,.xls,.xlsx,.ppt,.pptx,.zip,.txt,.mp4"
                  onChange={handleFileSelect} />

                {/* Textarea */}
                <textarea ref={inputRef} value={inputText}
                  onChange={e => handleTyping(e.target.value)}
                  onKeyDown={e => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); sendMessage(); } }}
                  placeholder={
                    voiceRecording ? "🎙 Recording voice…" :
                    videoRecording ? "📹 Recording video…" :
                    wsStatus !== "open" ? "⚠️ Connecting…" :
                    isAnnouncement ? "Type your announcement…" : "Type a message…"
                  }
                  disabled={wsStatus !== "open" || voiceRecording || videoRecording} rows={1}
                  className="flex-1 px-2 py-2.5 bg-transparent text-sm text-gray-800 dark:text-slate-100 placeholder:text-gray-400 dark:placeholder:text-slate-500 focus:outline-none resize-none disabled:opacity-50 min-w-0"
                  style={{ maxHeight: "120px", overflowY: "auto" }}
                />

                {/* Voice note button */}
                <button
                  onClick={handleVoiceMic}
                  disabled={wsStatus !== "open" || videoRecording || mediaUploading}
                  title={voiceRecording ? "Stop voice recording" : "Record voice note"}
                  className={`flex items-center justify-center w-9 h-9 rounded-xl m-0.5 shrink-0 transition-all disabled:opacity-30 ${
                    voiceRecording
                      ? "bg-red-500 text-white animate-pulse shadow-md shadow-red-300"
                      : "text-gray-400 dark:text-slate-500 hover:text-red-500 hover:bg-red-50 dark:hover:bg-red-950/30"
                  }`}
                >
                  <svg className="w-4 h-4" fill="currentColor" viewBox="0 0 24 24">
                    <path d="M12 14a3 3 0 003-3V5a3 3 0 00-6 0v6a3 3 0 003 3zm5-3a5 5 0 01-10 0H5a7 7 0 0014 0h-2z"/>
                  </svg>
                </button>

                {/* Video note button */}
                <button
                  onClick={handleVideoNote}
                  disabled={wsStatus !== "open" || voiceRecording || mediaUploading}
                  title={videoRecording ? "Stop video recording" : "Record video note"}
                  className={`flex items-center justify-center w-9 h-9 rounded-xl m-0.5 shrink-0 transition-all disabled:opacity-30 ${
                    videoRecording
                      ? "bg-violet-500 text-white animate-pulse shadow-md shadow-violet-300"
                      : "text-gray-400 dark:text-slate-500 hover:text-violet-500 hover:bg-violet-50 dark:hover:bg-violet-950/30"
                  }`}
                >
                  <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24" strokeWidth={2}>
                    <path strokeLinecap="round" strokeLinejoin="round" d="M15 10l4.553-2.276A1 1 0 0121 8.723v6.554a1 1 0 01-1.447.894L15 14M5 18h8a2 2 0 002-2V8a2 2 0 00-2-2H5a2 2 0 00-2 2v8a2 2 0 002 2z" />
                  </svg>
                </button>

                {/* Send button */}
                <button onClick={sendMessage}
                  disabled={!inputText.trim() || wsStatus !== "open" || voiceRecording || videoRecording}
                  title="Send (Enter)"
                  className={`flex items-center justify-center w-9 h-9 rounded-xl m-1 shrink-0 transition-all ${
                    inputText.trim() && wsStatus === "open" && !voiceRecording && !videoRecording
                      ? isAnnouncement
                        ? "bg-amber-500 hover:bg-amber-600 text-white shadow-sm hover:scale-105"
                        : "bg-indigo-600 hover:bg-indigo-700 text-white shadow-sm hover:scale-105"
                      : "bg-gray-200 dark:bg-slate-700 text-gray-400 dark:text-slate-500 cursor-not-allowed"
                  }`}>
                  <svg className="w-4 h-4 translate-x-px" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 19l9 2-9-18-9 18 9-2zm0 0v-8" />
                  </svg>
                </button>
              </div>

              <p className="text-[10px] text-gray-400 dark:text-slate-600 mt-1.5 text-center">
                Enter to send · Shift+Enter new line · 📎 attach · 🎙 voice · 📹 video
              </p>
            </div>
          </>
        )}

        {/* ═══════════════ POLLS TAB ═══════════════════════════════════════════ */}
        {activeTab === "polls" && (
          <div className="flex-1 overflow-y-auto px-4 py-4 space-y-4 bg-gray-50 dark:bg-slate-900">
            {canModerate && (
              !showPollForm ? (
                <button onClick={() => setShowPollForm(true)}
                  className="flex items-center gap-2 w-full px-4 py-3 bg-white dark:bg-slate-800 border-2 border-dashed border-indigo-300 dark:border-indigo-700 rounded-2xl text-indigo-600 dark:text-indigo-400 hover:bg-indigo-50 dark:hover:bg-indigo-950/30 hover:border-indigo-400 dark:hover:border-indigo-600 transition-all font-medium text-sm">
                  <span className="w-8 h-8 rounded-full bg-indigo-100 dark:bg-indigo-900/50 flex items-center justify-center text-lg">+</span>
                  Create a new poll
                </button>
              ) : (
                <div className="bg-white dark:bg-slate-800 rounded-2xl border border-indigo-200 dark:border-indigo-800 shadow-sm overflow-hidden">
                  <div className="bg-gradient-to-r from-indigo-50 to-violet-50 dark:from-indigo-950/60 dark:to-violet-950/60 px-4 py-3 border-b border-indigo-100 dark:border-indigo-800">
                    <h3 className="font-bold text-indigo-800 dark:text-indigo-300 text-sm flex items-center gap-2">📊 New Poll</h3>
                  </div>
                  <div className="p-4 space-y-3">
                    <div>
                      <label className="text-xs font-semibold text-gray-500 dark:text-slate-400 uppercase tracking-wide mb-1 block">Question</label>
                      <input type="text" placeholder="What do you want to ask?" value={newPollQ} onChange={e => setNewPollQ(e.target.value)}
                        className="w-full border-2 border-gray-200 dark:border-slate-600 focus:border-indigo-400 dark:focus:border-indigo-600 rounded-xl px-3 py-2.5 text-sm focus:outline-none bg-gray-50 dark:bg-slate-700 text-gray-800 dark:text-slate-100 placeholder:text-gray-400 dark:placeholder:text-slate-500 transition-all" />
                    </div>
                    <div>
                      <label className="text-xs font-semibold text-gray-500 dark:text-slate-400 uppercase tracking-wide mb-2 block">Options</label>
                      <div className="space-y-2">
                        {newPollOpts.map((opt, i) => (
                          <div key={i} className="flex gap-2 items-center">
                            <span className="w-6 h-6 rounded-full bg-indigo-100 dark:bg-indigo-900/50 text-indigo-600 dark:text-indigo-400 text-xs flex items-center justify-center font-bold shrink-0">
                              {String.fromCharCode(65 + i)}
                            </span>
                            <input type="text" placeholder={`Option ${i + 1}`} value={opt}
                              onChange={e => { const n = [...newPollOpts]; n[i] = e.target.value; setNewPollOpts(n); }}
                              className="flex-1 border-2 border-gray-200 dark:border-slate-600 focus:border-indigo-400 dark:focus:border-indigo-600 rounded-xl px-3 py-2 text-sm focus:outline-none bg-gray-50 dark:bg-slate-700 text-gray-800 dark:text-slate-100 placeholder:text-gray-400 dark:placeholder:text-slate-500 transition-all" />
                            {newPollOpts.length > 2 && (
                              <button onClick={() => setNewPollOpts(newPollOpts.filter((_, j) => j !== i))}
                                className="w-7 h-7 flex items-center justify-center rounded-full bg-red-100 dark:bg-red-900/40 hover:bg-red-200 dark:hover:bg-red-800/60 text-red-500 dark:text-red-400 text-sm transition-colors">✕</button>
                            )}
                          </div>
                        ))}
                      </div>
                      {newPollOpts.length < 6 && (
                        <button onClick={() => setNewPollOpts([...newPollOpts, ""])}
                          className="mt-2 text-xs text-indigo-500 dark:text-indigo-400 hover:text-indigo-700 dark:hover:text-indigo-300 flex items-center gap-1 font-medium">
                          <span className="w-5 h-5 rounded-full border-2 border-indigo-300 dark:border-indigo-600 flex items-center justify-center">+</span>
                          Add option
                        </button>
                      )}
                    </div>
                    <div className="flex gap-2 pt-1">
                      <button onClick={() => { setShowPollForm(false); setNewPollQ(""); setNewPollOpts(["", ""]); }}
                        className="flex-1 py-2.5 border-2 border-gray-200 dark:border-slate-600 text-gray-600 dark:text-slate-300 rounded-xl text-sm font-medium hover:bg-gray-50 dark:hover:bg-slate-700 transition-colors">
                        Cancel
                      </button>
                      <button onClick={handleCreatePoll}
                        disabled={!newPollQ.trim() || newPollOpts.filter(o => o.trim()).length < 2}
                        className="flex-1 py-2.5 bg-indigo-600 hover:bg-indigo-700 disabled:opacity-40 text-white rounded-xl text-sm font-semibold transition-colors">
                        Create Poll
                      </button>
                    </div>
                  </div>
                </div>
              )
            )}

            {polls.length === 0 && !showPollForm && (
              <div className="flex flex-col items-center justify-center h-52 gap-3">
                <div className="w-16 h-16 rounded-full bg-indigo-100 dark:bg-indigo-900/40 flex items-center justify-center text-3xl">📊</div>
                <div className="text-center">
                  <p className="font-semibold text-gray-700 dark:text-slate-300">No polls yet</p>
                  {canModerate && <p className="text-sm text-gray-400 dark:text-slate-500 mt-1">Create a poll to gather feedback</p>}
                </div>
              </div>
            )}

            {polls.map(poll => (
              <PollCard key={poll.id} poll={poll} currentUser={currentUser} onVote={handleVote} onClose={handleClosePoll} />
            ))}
          </div>
        )}

        {/* ═══════════════ PINNED TAB ══════════════════════════════════════════ */}
        {activeTab === "pinned" && (
          <div className="flex-1 overflow-y-auto py-4 bg-gray-50 dark:bg-slate-900">
            {pinnedMsgs.length === 0 ? (
              <div className="flex flex-col items-center justify-center h-52 gap-3">
                <div className="w-16 h-16 rounded-full bg-amber-100 dark:bg-amber-900/30 flex items-center justify-center text-3xl">📌</div>
                <div className="text-center">
                  <p className="font-semibold text-gray-700 dark:text-slate-300">No pinned messages</p>
                  <p className="text-sm text-gray-400 dark:text-slate-500 mt-1">Hover a message and click 📌 to pin it</p>
                </div>
              </div>
            ) : (
              <div className="space-y-0.5">
                {pinnedMsgs.map((msg, i) => (
                  <MessageBubble key={msg.id} msg={msg} prevMsg={pinnedMsgs[i - 1]} currentUser={currentUser}
                    onDelete={handleDelete} onDeleteForMe={handleDeleteForMe} onPin={handlePin}
                    onReply={(id, email) => { setReplyTo({ id, email }); setActiveTab("chat"); }} />
                ))}
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  );
}

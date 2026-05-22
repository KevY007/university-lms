"use client";

import { useState } from "react";
import {
  CommentResponse,
  ApiError,
  toggleCommentLike,
  toggleCommentPin,
  toggleCommentHighlight,
  deleteComment,
  editComment,
  reportComment,
  createComment,
} from "@/lib/api";
import CommentInput from "./CommentInput";

function timeAgo(dateStr: string): string {
  const diff = Date.now() - new Date(dateStr).getTime();
  const s = Math.floor(diff / 1000);
  if (s < 60) return `${s}s ago`;
  const m = Math.floor(s / 60);
  if (m < 60) return `${m}m ago`;
  const h = Math.floor(m / 60);
  if (h < 24) return `${h}h ago`;
  const d = Math.floor(h / 24);
  if (d < 30) return `${d}d ago`;
  return new Date(dateStr).toLocaleDateString();
}

function Avatar({ name, role }: { name: string; role: string }) {
  const initial = name?.charAt(0)?.toUpperCase() || "?";
  const colorMap: Record<string, string> = {
    Admin:   "bg-red-500",
    Faculty: "bg-purple-500",
    Student: "bg-blue-500",
  };
  const bg = colorMap[role] ?? "bg-gray-500";
  return (
    <div className={`${bg} text-white rounded-full w-8 h-8 flex items-center justify-center text-sm font-bold shrink-0 select-none`}>
      {initial}
    </div>
  );
}

function RoleBadge({ role }: { role: string }) {
  if (role === "Student") return null;
  const style = role === "Admin"
    ? "bg-red-100 text-red-700 dark:bg-red-900/40 dark:text-red-300"
    : "bg-purple-100 text-purple-700 dark:bg-purple-900/40 dark:text-purple-300";
  return (
    <span className={`text-[10px] font-semibold px-1.5 py-0.5 rounded ${style}`}>
      {role}
    </span>
  );
}

interface CommentItemProps {
  comment: CommentResponse;
  currentUserId: number;
  userRole: "Student" | "Faculty" | "Admin";
  uploadId: number;
  onUpdate: (updated: CommentResponse) => void;
  onDelete: (id: number) => void;
  depth?: number;
}

export default function CommentItem({
  comment,
  currentUserId,
  userRole,
  uploadId,
  onUpdate,
  onDelete,
  depth = 0,
}: CommentItemProps) {
  const [localComment, setLocal] = useState(comment);
  const [showReplies, setShowReplies] = useState(false);
  const [showReplyInput, setShowReplyInput] = useState(false);
  const [editing, setEditing] = useState(false);
  const [editText, setEditText] = useState(comment.content);
  const [editSubmitting, setEditSubmitting] = useState(false);
  const [likeAnimating, setLikeAnimating] = useState(false);
  const [showMenu, setShowMenu] = useState(false);
  const [replies, setReplies] = useState<CommentResponse[]>(comment.replies ?? []);
  const [replyCount, setReplyCount] = useState(comment.reply_count);
  const [err, setErr] = useState("");

  const isOwn = localComment.author_id === currentUserId;
  const canManage = userRole === "Faculty" || userRole === "Admin";

  const handleLike = async () => {
    setLikeAnimating(true);
    setTimeout(() => setLikeAnimating(false), 300);
    try {
      const res = await toggleCommentLike(localComment.id);
      setLocal((prev) => ({ ...prev, like_count: res.like_count, user_has_liked: res.liked }));
    } catch { /* silent */ }
  };

  const handleDelete = async () => {
    if (!confirm("Delete this comment?")) return;
    try {
      await deleteComment(localComment.id);
      onDelete(localComment.id);
    } catch (e) {
      setErr(e instanceof ApiError ? e.message : "Delete failed");
    }
  };

  const handleEditSubmit = async () => {
    const trimmed = editText.trim();
    if (!trimmed) return;
    setEditSubmitting(true);
    try {
      const updated = await editComment(localComment.id, trimmed);
      setLocal(updated);
      onUpdate(updated);
      setEditing(false);
    } catch (e) {
      setErr(e instanceof ApiError ? e.message : "Edit failed");
    } finally {
      setEditSubmitting(false);
    }
  };

  const handlePin = async () => {
    try {
      const res = await toggleCommentPin(localComment.id);
      setLocal((prev) => ({ ...prev, is_pinned: res.is_pinned }));
    } catch { /* silent */ }
    setShowMenu(false);
  };

  const handleHighlight = async () => {
    try {
      const res = await toggleCommentHighlight(localComment.id);
      setLocal((prev) => ({ ...prev, is_highlighted: res.is_highlighted }));
    } catch { /* silent */ }
    setShowMenu(false);
  };

  const handleReport = async () => {
    const reason = prompt("Reason for reporting (optional):");
    if (reason === null) return;
    try {
      await reportComment(localComment.id, reason || undefined);
      alert("Reported. Thank you.");
    } catch (e) {
      alert(e instanceof ApiError ? e.message : "Could not report");
    }
    setShowMenu(false);
  };

  const handleReplySubmit = async (content: string) => {
    const newReply = await createComment(uploadId, content, localComment.id);
    setReplies((prev) => [...prev, newReply]);
    setReplyCount((n) => n + 1);
    setShowReplies(true);
    setShowReplyInput(false);
  };

  return (
    <div className={`flex gap-2.5 ${depth > 0 ? "ml-10 mt-2" : ""}`}>
      <Avatar name={localComment.author_name} role={localComment.author_role} />

      <div className="flex-1 min-w-0">
        {/* Header */}
        <div className="flex items-center gap-1.5 flex-wrap mb-0.5">
          <span className="text-sm font-semibold dark:text-slate-200 truncate">
            {localComment.author_name}
          </span>
          <RoleBadge role={localComment.author_role} />
          {localComment.is_pinned && (
            <span className="text-[10px] bg-amber-100 text-amber-700 dark:bg-amber-900/40 dark:text-amber-300 px-1.5 py-0.5 rounded font-semibold">
              📌 Pinned
            </span>
          )}
          {localComment.is_highlighted && (
            <span className="text-[10px] bg-green-100 text-green-700 dark:bg-green-900/40 dark:text-green-300 px-1.5 py-0.5 rounded font-semibold">
              ✅ Answered
            </span>
          )}
          <span className="text-xs text-gray-400 dark:text-slate-500 ml-auto shrink-0">
            {timeAgo(localComment.created_at)}
          </span>
        </div>

        {/* Content */}
        {editing ? (
          <div className="mt-1 space-y-1.5">
            <textarea
              value={editText}
              onChange={(e) => setEditText(e.target.value)}
              rows={2}
              className="w-full resize-none rounded-lg border dark:border-slate-600 bg-white dark:bg-slate-800 text-sm p-2 focus:outline-none focus:ring-2 focus:ring-blue-500"
            />
            <div className="flex gap-2">
              <button
                onClick={handleEditSubmit}
                disabled={editSubmitting}
                className="px-2.5 py-1 text-xs bg-blue-600 text-white rounded hover:bg-blue-700 disabled:opacity-50"
              >
                {editSubmitting ? "Saving…" : "Save"}
              </button>
              <button onClick={() => { setEditing(false); setEditText(localComment.content); }} className="px-2.5 py-1 text-xs border dark:border-slate-600 rounded dark:text-slate-300 hover:bg-gray-100 dark:hover:bg-slate-700">
                Cancel
              </button>
            </div>
          </div>
        ) : (
          <p className={`text-sm leading-relaxed ${localComment.is_deleted ? "italic text-gray-400 dark:text-slate-500" : "text-gray-800 dark:text-slate-200"}`}>
            {localComment.is_deleted ? "[deleted]" : localComment.content}
          </p>
        )}

        {err && <p className="text-xs text-red-500 mt-1">{err}</p>}

        {/* Actions */}
        {!localComment.is_deleted && (
          <div className="flex items-center gap-3 mt-1.5 flex-wrap">
            {/* Like */}
            <button
              onClick={handleLike}
              className={`flex items-center gap-1 text-xs transition-transform ${likeAnimating ? "scale-125" : ""} ${
                localComment.user_has_liked
                  ? "text-blue-600 dark:text-blue-400 font-semibold"
                  : "text-gray-500 dark:text-slate-400 hover:text-blue-600 dark:hover:text-blue-400"
              }`}
            >
              <span>{localComment.user_has_liked ? "👍" : "👍"}</span>
              <span>{localComment.like_count > 0 ? localComment.like_count : ""}</span>
            </button>

            {/* Reply — only on top-level */}
            {depth === 0 && (
              <button
                onClick={() => setShowReplyInput((v) => !v)}
                className="text-xs text-gray-500 dark:text-slate-400 hover:text-blue-600 dark:hover:text-blue-400 transition"
              >
                Reply
              </button>
            )}

            {/* Show replies */}
            {depth === 0 && replyCount > 0 && (
              <button
                onClick={() => setShowReplies((v) => !v)}
                className="text-xs text-blue-600 dark:text-blue-400 hover:underline transition"
              >
                {showReplies ? "▲ Hide" : `▼ ${replyCount} repl${replyCount === 1 ? "y" : "ies"}`}
              </button>
            )}

            {/* ⋯ menu */}
            <div className="relative ml-auto">
              <button
                onClick={() => setShowMenu((v) => !v)}
                className="text-gray-400 dark:text-slate-500 hover:text-gray-700 dark:hover:text-slate-200 text-lg leading-none px-1"
              >
                ⋯
              </button>
              {showMenu && (
                <div className="absolute right-0 top-6 z-10 bg-white dark:bg-slate-800 border dark:border-slate-700 rounded-lg shadow-lg py-1 min-w-[140px]">
                  {(isOwn || userRole === "Admin") && (
                    <>
                      {isOwn && (
                        <button
                          onClick={() => { setEditing(true); setShowMenu(false); }}
                          className="w-full text-left px-3 py-1.5 text-xs hover:bg-gray-50 dark:hover:bg-slate-700 text-gray-700 dark:text-slate-200"
                        >
                          ✏️ Edit
                        </button>
                      )}
                      <button
                        onClick={handleDelete}
                        className="w-full text-left px-3 py-1.5 text-xs hover:bg-gray-50 dark:hover:bg-slate-700 text-red-600 dark:text-red-400"
                      >
                        🗑️ Delete
                      </button>
                    </>
                  )}
                  {canManage && (
                    <>
                      {depth === 0 && (
                        <button onClick={handlePin} className="w-full text-left px-3 py-1.5 text-xs hover:bg-gray-50 dark:hover:bg-slate-700 text-amber-600 dark:text-amber-400">
                          {localComment.is_pinned ? "📌 Unpin" : "📌 Pin"}
                        </button>
                      )}
                      <button onClick={handleHighlight} className="w-full text-left px-3 py-1.5 text-xs hover:bg-gray-50 dark:hover:bg-slate-700 text-green-600 dark:text-green-400">
                        {localComment.is_highlighted ? "✅ Un-answer" : "✅ Mark Answered"}
                      </button>
                    </>
                  )}
                  {!isOwn && (
                    <button onClick={handleReport} className="w-full text-left px-3 py-1.5 text-xs hover:bg-gray-50 dark:hover:bg-slate-700 text-gray-500 dark:text-slate-400">
                      🚩 Report
                    </button>
                  )}
                  <button onClick={() => setShowMenu(false)} className="w-full text-left px-3 py-1.5 text-xs hover:bg-gray-50 dark:hover:bg-slate-700 text-gray-400 dark:text-slate-500">
                    Close
                  </button>
                </div>
              )}
            </div>
          </div>
        )}

        {/* Reply input */}
        {showReplyInput && (
          <div className="mt-2">
            <CommentInput
              placeholder="Write a reply…"
              onSubmit={handleReplySubmit}
              onCancel={() => setShowReplyInput(false)}
              autoFocus
            />
          </div>
        )}

        {/* Nested replies */}
        {showReplies && replies.length > 0 && (
          <div className="mt-2 space-y-2 border-l-2 border-gray-200 dark:border-slate-700 pl-2">
            {replies.map((r) => (
              <CommentItem
                key={r.id}
                comment={r}
                currentUserId={currentUserId}
                userRole={userRole}
                uploadId={uploadId}
                depth={1}
                onUpdate={(updated) => setReplies((prev) => prev.map((x) => (x.id === updated.id ? updated : x)))}
                onDelete={(id) => { setReplies((prev) => prev.filter((x) => x.id !== id)); setReplyCount((n) => Math.max(0, n - 1)); }}
              />
            ))}
          </div>
        )}
      </div>
    </div>
  );
}

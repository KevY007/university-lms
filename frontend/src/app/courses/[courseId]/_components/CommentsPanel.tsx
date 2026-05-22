"use client";

import { useState, useEffect, useCallback } from "react";
import {
  CommentResponse,
  CommentsListResponse,
  AISummaryResponse,
  ApiError,
  fetchComments,
  createComment,
  fetchCommentAISummary,
} from "@/lib/api";
import CommentInput from "./CommentInput";
import CommentItem from "./CommentItem";

// ── Skeleton loader ────────────────────────────────────────────────────────────
function CommentSkeleton() {
  return (
    <div className="flex gap-2.5 animate-pulse">
      <div className="w-8 h-8 rounded-full bg-gray-200 dark:bg-slate-700 shrink-0" />
      <div className="flex-1 space-y-2">
        <div className="h-3 bg-gray-200 dark:bg-slate-700 rounded w-1/4" />
        <div className="h-3 bg-gray-200 dark:bg-slate-700 rounded w-3/4" />
        <div className="h-3 bg-gray-200 dark:bg-slate-700 rounded w-1/2" />
      </div>
    </div>
  );
}

interface CommentsPanelProps {
  uploadId: number;
  currentUserId: number;
  userRole: "Student" | "Faculty" | "Admin";
}

export default function CommentsPanel({ uploadId, currentUserId, userRole }: CommentsPanelProps) {
  const [comments, setComments] = useState<CommentResponse[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [sort, setSort] = useState<"newest" | "oldest" | "most_liked">("newest");
  const [loading, setLoading] = useState(true);
  const [loadingMore, setLoadingMore] = useState(false);
  const [err, setErr] = useState("");
  const [aiSummary, setAiSummary] = useState<AISummaryResponse | null>(null);
  const [summaryLoading, setSummaryLoading] = useState(false);
  const [showSummary, setShowSummary] = useState(false);

  const PER_PAGE = 20;

  const load = useCallback(async (p: number, s: typeof sort, replace: boolean) => {
    try {
      const data: CommentsListResponse = await fetchComments(uploadId, p, s);
      setTotal(data.total);
      setComments((prev) => replace ? data.comments : [...prev, ...data.comments]);
    } catch (e) {
      setErr(e instanceof ApiError ? e.message : "Failed to load comments");
    }
  }, [uploadId]);

  useEffect(() => {
    setLoading(true);
    setPage(1);
    setComments([]);
    load(1, sort, true).finally(() => setLoading(false));
  }, [uploadId, sort, load]);

  const handleLoadMore = async () => {
    const nextPage = page + 1;
    setLoadingMore(true);
    await load(nextPage, sort, false);
    setPage(nextPage);
    setLoadingMore(false);
  };

  const handleNewComment = async (content: string) => {
    const created = await createComment(uploadId, content);
    if (sort === "newest") {
      setComments((prev) => [created, ...prev]);
    } else {
      setComments((prev) => [...prev, created]);
    }
    setTotal((n) => n + 1);
  };

  const handleUpdate = (updated: CommentResponse) => {
    setComments((prev) => prev.map((c) => (c.id === updated.id ? updated : c)));
  };

  const handleDelete = (id: number) => {
    setComments((prev) => prev.filter((c) => c.id !== id));
    setTotal((n) => Math.max(0, n - 1));
  };

  const handleAISummary = async () => {
    setShowSummary(true);
    if (aiSummary) return;
    setSummaryLoading(true);
    try {
      const s = await fetchCommentAISummary(uploadId);
      setAiSummary(s);
    } catch { /* silent */ } finally {
      setSummaryLoading(false);
    }
  };

  const hasMore = comments.length < total;

  return (
    <div className="mt-4 border-t dark:border-slate-700 pt-4">
      {/* Header */}
      <div className="flex items-center justify-between mb-3 flex-wrap gap-2">
        <h3 className="text-sm font-semibold text-gray-700 dark:text-slate-200">
          💬 Comments {total > 0 && <span className="text-gray-400 dark:text-slate-400 font-normal">({total})</span>}
        </h3>
        <div className="flex items-center gap-2">
          {/* Sort */}
          <select
            value={sort}
            onChange={(e) => setSort(e.target.value as typeof sort)}
            className="text-xs border dark:border-slate-600 rounded px-2 py-1 bg-white dark:bg-slate-800 text-gray-700 dark:text-slate-200 focus:outline-none focus:ring-2 focus:ring-blue-500"
          >
            <option value="newest">Newest</option>
            <option value="oldest">Oldest</option>
            <option value="most_liked">Most Liked</option>
          </select>
          {/* AI Summary */}
          <button
            onClick={handleAISummary}
            className="text-xs px-2.5 py-1 rounded-lg bg-purple-100 dark:bg-purple-900/30 text-purple-700 dark:text-purple-300 hover:bg-purple-200 dark:hover:bg-purple-800/40 transition font-medium"
          >
            ✨ AI Summary
          </button>
        </div>
      </div>

      {/* AI Summary panel */}
      {showSummary && (
        <div className="mb-4 p-3 rounded-lg bg-purple-50 dark:bg-purple-900/20 border border-purple-200 dark:border-purple-800">
          <div className="flex items-center justify-between mb-1.5">
            <span className="text-xs font-semibold text-purple-700 dark:text-purple-300">✨ AI Discussion Summary</span>
            <button onClick={() => setShowSummary(false)} className="text-purple-400 hover:text-purple-600 text-xs">✕</button>
          </div>
          {summaryLoading ? (
            <div className="animate-pulse space-y-1.5">
              <div className="h-3 bg-purple-200 dark:bg-purple-800 rounded w-full" />
              <div className="h-3 bg-purple-200 dark:bg-purple-800 rounded w-3/4" />
            </div>
          ) : (
            <p className="text-xs text-purple-800 dark:text-purple-200 leading-relaxed">{aiSummary?.summary}</p>
          )}
        </div>
      )}

      {/* New comment input */}
      <div className="mb-4">
        <CommentInput
          placeholder="Share your thoughts or ask a question…"
          onSubmit={handleNewComment}
        />
      </div>

      {/* Error */}
      {err && <p className="text-xs text-red-500 mb-3">{err}</p>}

      {/* Comment list */}
      {loading ? (
        <div className="space-y-4">
          {[1, 2, 3].map((i) => <CommentSkeleton key={i} />)}
        </div>
      ) : comments.length === 0 ? (
        <div className="py-8 text-center text-gray-400 dark:text-slate-500 text-sm">
          <span className="block text-2xl mb-2">💬</span>
          No comments yet. Be the first to share your thoughts!
        </div>
      ) : (
        <div className="space-y-4">
          {comments.map((c) => (
            <CommentItem
              key={c.id}
              comment={c}
              currentUserId={currentUserId}
              userRole={userRole}
              uploadId={uploadId}
              onUpdate={handleUpdate}
              onDelete={handleDelete}
            />
          ))}

          {hasMore && (
            <div className="pt-2 text-center">
              <button
                onClick={handleLoadMore}
                disabled={loadingMore}
                className="text-xs text-blue-600 dark:text-blue-400 hover:underline disabled:opacity-50"
              >
                {loadingMore ? "Loading…" : `Load more (${total - comments.length} remaining)`}
              </button>
            </div>
          )}
        </div>
      )}
    </div>
  );
}

"use client";

import { useState, useEffect } from "react";
import {
  adminListReviews,
  moderateReview,
  adminListDisputes,
  resolveDispute,
  ReviewAdminView,
  DisputeAdminView,
  ApiError,
} from "@/lib/api";

function ModerationBadge({ status }: { status: string }) {
  const cls: Record<string, string> = {
    pending:  "bg-gray-100 text-gray-700 dark:bg-slate-700 dark:text-slate-300",
    approved: "bg-green-100 text-green-700 dark:bg-green-900/30 dark:text-green-400",
    rejected: "bg-red-100 text-red-700 dark:bg-red-900/30 dark:text-red-400",
    flagged:  "bg-orange-100 text-orange-700 dark:bg-orange-900/30 dark:text-orange-400",
  };
  return (
    <span className={`text-[10px] font-bold px-2 py-0.5 rounded uppercase ${cls[status] ?? cls.pending}`}>
      {status}
    </span>
  );
}

function DisputeStatusBadge({ status }: { status: string }) {
  const cls: Record<string, string> = {
    open:             "bg-blue-100 text-blue-700",
    under_review:     "bg-yellow-100 text-yellow-700",
    resolved_kept:    "bg-green-100 text-green-700",
    resolved_removed: "bg-red-100 text-red-700",
  };
  return (
    <span className={`text-[10px] font-bold px-2 py-0.5 rounded uppercase ${cls[status] ?? "bg-gray-100 text-gray-600"}`}>
      {status.replace(/_/g, " ")}
    </span>
  );
}

function ReviewRow({ review, onModerate }: { review: ReviewAdminView; onModerate: () => void }) {
  const [action, setAction] = useState("");
  const [notes, setNotes] = useState("");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [expanded, setExpanded] = useState(false);

  const save = async () => {
    if (!action) return;
    setSaving(true);
    setError(null);
    try {
      await moderateReview(review.id, action, notes || undefined);
      onModerate();
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Failed");
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="border dark:border-slate-700 rounded-lg p-3 bg-white dark:bg-slate-800 text-sm">
      <div className="flex flex-wrap items-start gap-2 mb-1">
        <div className="flex-1 min-w-0">
          <div className="font-semibold text-gray-800 dark:text-slate-200 truncate">
            {review.teacher_name}
          </div>
          <div className="text-xs text-gray-500 dark:text-slate-400">{review.course_name} · {review.semester} {review.year}</div>
        </div>
        <div className="flex flex-wrap gap-1 items-center shrink-0">
          <ModerationBadge status={review.moderation_status} />
          {review.is_spam && (
            <span className="text-[10px] font-bold px-2 py-0.5 rounded bg-red-200 text-red-800">SPAM</span>
          )}
          {review.ai_anomaly_score !== null && review.ai_anomaly_score >= 0.5 && (
            <span className="text-[10px] font-bold px-2 py-0.5 rounded bg-orange-200 text-orange-800">
              Anomaly {review.ai_anomaly_score.toFixed(1)}
            </span>
          )}
          <button
            onClick={() => setExpanded((v) => !v)}
            className="text-xs text-blue-600 dark:text-blue-400 hover:underline ml-1"
          >
            {expanded ? "▲ Less" : "▼ More"}
          </button>
        </div>
      </div>

      <div className="flex flex-wrap gap-2 text-xs text-gray-600 dark:text-slate-400 mb-1">
        <span>Overall: <strong>{review.rating_overall.toFixed(1)}</strong></span>
        <span>Clarity: {review.rating_clarity.toFixed(1)}</span>
        <span>Knowledge: {review.rating_knowledge.toFixed(1)}</span>
        <span>Engagement: {review.rating_engagement.toFixed(1)}</span>
        <span>Support: {review.rating_support.toFixed(1)}</span>
        <span>Comm: {review.rating_communication.toFixed(1)}</span>
        <span>Practical: {review.rating_practical.toFixed(1)}</span>
      </div>

      {expanded && (
        <div className="mt-2 space-y-1.5 text-xs text-gray-600 dark:text-slate-400">
          {review.review_text && (
            <p className="italic border-l-2 border-gray-300 dark:border-slate-600 pl-2">"{review.review_text}"</p>
          )}
          <div>Reviewer: {review.reviewer_email ?? "anonymous"} · Disputes: {review.dispute_count}</div>
          <div>Sessions at review: {review.sessions_at_review} · Verified student: {review.is_verified_student ? "Yes" : "No"}</div>
          {review.admin_notes && <div className="text-blue-600 dark:text-blue-400">Notes: {review.admin_notes}</div>}
          <div className="flex flex-wrap gap-2 mt-2 items-end">
            <select
              value={action}
              onChange={(e) => setAction(e.target.value)}
              className="border dark:border-slate-600 rounded px-2 py-1 text-xs bg-white dark:bg-slate-700 dark:text-slate-200"
            >
              <option value="">Select action…</option>
              <option value="approve">Approve</option>
              <option value="reject">Reject</option>
              <option value="flag">Flag</option>
              <option value="unflag">Unflag</option>
            </select>
            <input
              value={notes}
              onChange={(e) => setNotes(e.target.value)}
              placeholder="Admin notes (optional)"
              className="border dark:border-slate-600 rounded px-2 py-1 text-xs flex-1 min-w-24 bg-white dark:bg-slate-700 dark:text-slate-200"
            />
            <button
              onClick={save}
              disabled={!action || saving}
              className="px-3 py-1 text-xs font-semibold bg-blue-600 hover:bg-blue-700 disabled:bg-gray-300 text-white rounded"
            >
              {saving ? "Saving…" : "Apply"}
            </button>
          </div>
          {error && <div className="text-red-500">{error}</div>}
        </div>
      )}
    </div>
  );
}

function DisputeRow({ dispute, onResolve }: { dispute: DisputeAdminView; onResolve: () => void }) {
  const [action, setAction] = useState("");
  const [notes, setNotes] = useState("");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const resolved = dispute.status.startsWith("resolved");

  const save = async () => {
    if (!action) return;
    setSaving(true);
    setError(null);
    try {
      await resolveDispute(dispute.id, action, notes || undefined);
      onResolve();
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Failed");
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="border dark:border-slate-700 rounded-lg p-3 bg-white dark:bg-slate-800 text-sm">
      <div className="flex flex-wrap items-start gap-2 mb-1">
        <div className="flex-1 min-w-0">
          <div className="font-semibold text-gray-800 dark:text-slate-200">{dispute.teacher_name}</div>
          <div className="text-xs text-gray-500 dark:text-slate-400">{dispute.course_name}</div>
        </div>
        <DisputeStatusBadge status={dispute.status} />
      </div>

      <p className="text-xs text-gray-700 dark:text-slate-300 mb-1">
        <strong>Reason:</strong> {dispute.reason}
      </p>
      {dispute.defense_text && (
        <p className="text-xs italic text-gray-600 dark:text-slate-400 border-l-2 border-gray-300 dark:border-slate-600 pl-2 mb-1">
          {dispute.defense_text}
        </p>
      )}
      {dispute.admin_notes && (
        <p className="text-xs text-blue-600 dark:text-blue-400 mb-1">Notes: {dispute.admin_notes}</p>
      )}
      <div className="text-xs text-gray-400">{new Date(dispute.created_at).toLocaleDateString()}</div>

      {!resolved && (
        <div className="flex flex-wrap gap-2 mt-2 items-end">
          <select
            value={action}
            onChange={(e) => setAction(e.target.value)}
            className="border dark:border-slate-600 rounded px-2 py-1 text-xs bg-white dark:bg-slate-700 dark:text-slate-200"
          >
            <option value="">Resolve as…</option>
            <option value="kept">Keep review</option>
            <option value="removed">Remove review</option>
          </select>
          <input
            value={notes}
            onChange={(e) => setNotes(e.target.value)}
            placeholder="Admin notes (optional)"
            className="border dark:border-slate-600 rounded px-2 py-1 text-xs flex-1 min-w-24 bg-white dark:bg-slate-700 dark:text-slate-200"
          />
          <button
            onClick={save}
            disabled={!action || saving}
            className="px-3 py-1 text-xs font-semibold bg-orange-600 hover:bg-orange-700 disabled:bg-gray-300 text-white rounded"
          >
            {saving ? "Saving…" : "Resolve"}
          </button>
          {error && <div className="text-red-500 text-xs">{error}</div>}
        </div>
      )}
    </div>
  );
}

interface Props {
  courseId: number;
}

export default function AdminReviewPanel({ courseId }: Props) {
  const [reviews, setReviews] = useState<ReviewAdminView[]>([]);
  const [disputes, setDisputes] = useState<DisputeAdminView[]>([]);
  const [loading, setLoading] = useState(true);
  const [tab, setTab] = useState<"reviews" | "disputes">("reviews");
  const [filterStatus, setFilterStatus] = useState("");

  const load = async () => {
    setLoading(true);
    try {
      const [r, d] = await Promise.all([
        adminListReviews({ course_id: courseId }),
        adminListDisputes(),
      ]);
      setReviews(r);
      // filter disputes to those whose review is in this course
      const courseReviewIds = new Set(r.map((x) => x.id));
      setDisputes(d.filter((d) => courseReviewIds.has(d.review_id)));
    } catch {
      // silently fail — admin sees empty
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => { load(); }, [courseId]);

  const filteredReviews = filterStatus
    ? reviews.filter((r) => r.moderation_status === filterStatus)
    : reviews;

  if (loading) return <div className="text-sm text-gray-400 py-2">Loading...</div>;

  return (
    <div className="space-y-3">
      {/* Tabs */}
      <div className="flex gap-2 border-b dark:border-slate-700 pb-2">
        <button
          onClick={() => setTab("reviews")}
          className={`text-sm font-medium px-3 py-1 rounded-t ${tab === "reviews" ? "bg-blue-600 text-white" : "text-gray-600 dark:text-slate-400 hover:text-gray-800"}`}
        >
          Reviews ({reviews.length})
        </button>
        <button
          onClick={() => setTab("disputes")}
          className={`text-sm font-medium px-3 py-1 rounded-t ${tab === "disputes" ? "bg-orange-600 text-white" : "text-gray-600 dark:text-slate-400 hover:text-gray-800"}`}
        >
          Disputes ({disputes.length})
        </button>
      </div>

      {tab === "reviews" && (
        <>
          <div className="flex gap-2 flex-wrap items-center">
            <select
              value={filterStatus}
              onChange={(e) => setFilterStatus(e.target.value)}
              className="border dark:border-slate-600 rounded px-2 py-1 text-xs bg-white dark:bg-slate-700 dark:text-slate-200"
            >
              <option value="">All statuses</option>
              <option value="pending">Pending</option>
              <option value="approved">Approved</option>
              <option value="rejected">Rejected</option>
              <option value="flagged">Flagged</option>
            </select>
            <span className="text-xs text-gray-500 dark:text-slate-400">
              {filteredReviews.length} review{filteredReviews.length !== 1 ? "s" : ""}
            </span>
          </div>
          {filteredReviews.length === 0 ? (
            <div className="text-sm text-gray-400 text-center py-4">No reviews for this course.</div>
          ) : (
            <div className="space-y-2 max-h-[32rem] overflow-y-auto pr-1">
              {filteredReviews.map((r) => (
                <ReviewRow key={r.id} review={r} onModerate={load} />
              ))}
            </div>
          )}
        </>
      )}

      {tab === "disputes" && (
        <>
          {disputes.length === 0 ? (
            <div className="text-sm text-gray-400 text-center py-4">No disputes for this course.</div>
          ) : (
            <div className="space-y-2 max-h-[32rem] overflow-y-auto pr-1">
              {disputes.map((d) => (
                <DisputeRow key={d.id} dispute={d} onResolve={load} />
              ))}
            </div>
          )}
        </>
      )}
    </div>
  );
}

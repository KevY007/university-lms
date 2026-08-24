"use client";

import { useState, useEffect } from "react";
import {
  fetchMyCourseReviews,
  fileDispute,
  CourseRatingSummary,
  ReviewAnonymized,
  ApiError,
} from "@/lib/api";

const DIM_LABELS: Record<string, string> = {
  rating_overall:       "Overall",
  rating_clarity:       "Clarity",
  rating_knowledge:     "Knowledge",
  rating_engagement:    "Engagement",
  rating_support:       "Support",
  rating_communication: "Communication",
  rating_practical:     "Practical",
};

const AVG_KEYS: (keyof CourseRatingSummary)[] = [
  "avg_overall",
  "avg_clarity",
  "avg_knowledge",
  "avg_engagement",
  "avg_support",
  "avg_communication",
  "avg_practical",
];

const RATING_KEYS: (keyof ReviewAnonymized)[] = [
  "rating_overall",
  "rating_clarity",
  "rating_knowledge",
  "rating_engagement",
  "rating_support",
  "rating_communication",
  "rating_practical",
];

function RatingBar({ label, value }: { label: string; value: number }) {
  const pct = ((value - 1) / 4) * 100;
  const color =
    value >= 4 ? "bg-green-500" : value >= 3 ? "bg-yellow-400" : "bg-red-400";
  return (
    <div className="flex items-center gap-2 text-sm">
      <div className="w-28 shrink-0 text-gray-600 dark:text-slate-400">{label}</div>
      <div className="flex-1 bg-gray-200 dark:bg-slate-700 rounded-full h-2">
        <div className={`${color} h-2 rounded-full transition-all`} style={{ width: `${pct}%` }} />
      </div>
      <div className="w-8 text-right font-semibold text-gray-700 dark:text-slate-300 text-xs">
        {value.toFixed(1)}
      </div>
    </div>
  );
}

function SentimentBadge({ score }: { score: number | null }) {
  if (score === null) return <span className="text-xs text-gray-400">—</span>;
  const label = score > 0.2 ? "Positive" : score < -0.2 ? "Negative" : "Neutral";
  const cls =
    score > 0.2
      ? "bg-green-100 text-green-700 dark:bg-green-900/30 dark:text-green-400"
      : score < -0.2
      ? "bg-red-100 text-red-700 dark:bg-red-900/30 dark:text-red-400"
      : "bg-gray-100 text-gray-600 dark:bg-slate-700 dark:text-slate-400";
  return (
    <span className={`px-2 py-0.5 rounded text-[10px] font-semibold ${cls}`}>{label}</span>
  );
}

function DisputeModal({
  review,
  onClose,
  onSuccess,
}: {
  review: ReviewAnonymized;
  onClose: () => void;
  onSuccess: () => void;
}) {
  const [reason, setReason] = useState("");
  const [defense, setDefense] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const submit = async () => {
    if (reason.trim().length < 20) {
      setError("Reason must be at least 20 characters.");
      return;
    }
    setError(null);
    setSubmitting(true);
    try {
      await fileDispute(review.id, reason.trim(), defense.trim() || undefined);
      onSuccess();
      onClose();
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Failed to file dispute");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4">
      <div className="bg-white dark:bg-slate-900 rounded-xl shadow-xl w-full max-w-md p-6">
        <h3 className="font-bold text-lg mb-1 dark:text-slate-100">File a Dispute</h3>
        <p className="text-sm text-gray-500 dark:text-slate-400 mb-4">
          Admin will review your dispute and make a final decision.
        </p>
        <label className="block text-sm font-medium text-gray-700 dark:text-slate-300 mb-1">
          Reason <span className="text-red-500">*</span>
          <span className="text-gray-400 font-normal"> (min 20 chars)</span>
        </label>
        <textarea
          value={reason}
          onChange={(e) => setReason(e.target.value)}
          rows={3}
          maxLength={2000}
          placeholder="Explain why this review should be reconsidered..."
          className="w-full border dark:border-slate-600 rounded-lg p-2.5 text-sm bg-white dark:bg-slate-800 dark:text-slate-200 focus:outline-none focus:ring-2 focus:ring-blue-400 resize-none mb-3"
        />
        <label className="block text-sm font-medium text-gray-700 dark:text-slate-300 mb-1">
          Your Defense <span className="text-gray-400 font-normal">(optional)</span>
        </label>
        <textarea
          value={defense}
          onChange={(e) => setDefense(e.target.value)}
          rows={3}
          maxLength={3000}
          placeholder="Provide context or evidence..."
          className="w-full border dark:border-slate-600 rounded-lg p-2.5 text-sm bg-white dark:bg-slate-800 dark:text-slate-200 focus:outline-none focus:ring-2 focus:ring-blue-400 resize-none mb-3"
        />
        {error && (
          <div className="text-sm text-red-600 dark:text-red-400 mb-3 bg-red-50 dark:bg-red-900/20 px-3 py-2 rounded">
            {error}
          </div>
        )}
        <div className="flex gap-2 justify-end">
          <button onClick={onClose} className="px-4 py-2 text-sm text-gray-600 dark:text-slate-400">
            Cancel
          </button>
          <button
            onClick={submit}
            disabled={submitting}
            className="px-5 py-2 text-sm font-semibold bg-orange-500 hover:bg-orange-600 disabled:bg-gray-300 text-white rounded-lg"
          >
            {submitting ? "Submitting..." : "File Dispute"}
          </button>
        </div>
      </div>
    </div>
  );
}

interface Props {
  courseId: number;
}

export default function TeacherReviewDashboard({ courseId }: Props) {
  const [summary, setSummary] = useState<CourseRatingSummary | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [disputingReview, setDisputingReview] = useState<ReviewAnonymized | null>(null);
  const [expanded, setExpanded] = useState(false);

  const load = () => {
    setLoading(true);
    fetchMyCourseReviews(courseId)
      .then(setSummary)
      .catch((e) => setError(e instanceof ApiError ? e.message : "Failed to load reviews"))
      .finally(() => setLoading(false));
  };

  useEffect(() => { load(); }, [courseId]);

  if (loading) return <div className="text-sm text-gray-400 py-2">Loading reviews...</div>;
  if (error) return <div className="text-sm text-red-500 py-2">{error}</div>;
  if (!summary) return null;

  if (summary.review_count === 0) {
    return (
      <div className="p-4 bg-gray-50 dark:bg-slate-800 rounded-lg text-sm text-gray-500 dark:text-slate-400 text-center">
        No reviews yet for this course this semester.
      </div>
    );
  }

  const avgKeys = AVG_KEYS;
  const dimLabels = ["Overall", "Clarity", "Knowledge", "Engagement", "Support", "Communication", "Practical"];

  return (
    <div className="space-y-4">
      {/* Header stats */}
      <div className="flex flex-wrap items-center gap-4">
        <div className="text-center">
          <div className="text-4xl font-bold text-yellow-500">{summary.avg_overall.toFixed(1)}</div>
          <div className="flex justify-center my-1">
            {[1, 2, 3, 4, 5].map((s) => (
              <span key={s} className={s <= Math.round(summary.avg_overall) ? "text-yellow-400" : "text-gray-300"}>★</span>
            ))}
          </div>
          <div className="text-xs text-gray-500 dark:text-slate-400">{summary.review_count} review{summary.review_count !== 1 ? "s" : ""}</div>
        </div>

        <div className="flex-1 min-w-0 space-y-1.5">
          {avgKeys.map((k, i) => (
            <RatingBar
              key={k}
              label={dimLabels[i]}
              value={summary[k] as number}
            />
          ))}
        </div>
      </div>

      {/* Strengths / Weaknesses */}
      {(summary.strengths.length > 0 || summary.weaknesses.length > 0) && (
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
          {summary.strengths.length > 0 && (
            <div className="bg-green-50 dark:bg-green-900/20 rounded-lg p-3">
              <div className="text-xs font-bold text-green-700 dark:text-green-400 uppercase tracking-wide mb-1">
                💪 Strengths
              </div>
              {summary.strengths.map((s) => (
                <div key={s} className="text-sm text-green-800 dark:text-green-300">• {s}</div>
              ))}
            </div>
          )}
          {summary.weaknesses.length > 0 && (
            <div className="bg-red-50 dark:bg-red-900/20 rounded-lg p-3">
              <div className="text-xs font-bold text-red-600 dark:text-red-400 uppercase tracking-wide mb-1">
                📈 Areas to Improve
              </div>
              {summary.weaknesses.map((w) => (
                <div key={w} className="text-sm text-red-700 dark:text-red-300">• {w}</div>
              ))}
            </div>
          )}
        </div>
      )}

      {/* Individual reviews */}
      {summary.reviews.length > 0 && (
        <div>
          <button
            onClick={() => setExpanded((v) => !v)}
            className="text-sm text-blue-600 dark:text-blue-400 hover:underline font-medium"
          >
            {expanded ? "▲ Hide" : "▼ Show"} individual feedback ({summary.reviews.length})
          </button>

          {expanded && (
            <div className="mt-3 space-y-3 max-h-96 overflow-y-auto pr-1">
              {summary.reviews.map((r) => (
                <div
                  key={r.id}
                  className="border dark:border-slate-700 rounded-lg p-3 bg-white dark:bg-slate-800"
                >
                  <div className="flex flex-wrap items-center gap-2 mb-2">
                    <span className="text-xs font-semibold text-gray-500 dark:text-slate-400">Anonymous Student</span>
                    <SentimentBadge score={r.sentiment_score} />
                    <span className={`text-[10px] px-2 py-0.5 rounded font-medium ${
                      r.moderation_status === "approved"
                        ? "bg-green-100 text-green-700 dark:bg-green-900/30 dark:text-green-400"
                        : r.moderation_status === "rejected"
                        ? "bg-red-100 text-red-700"
                        : "bg-gray-100 text-gray-600 dark:bg-slate-700 dark:text-slate-400"
                    }`}>
                      {r.moderation_status}
                    </span>
                    <span className="ml-auto text-xs text-gray-400">
                      {new Date(r.created_at).toLocaleDateString()}
                    </span>
                  </div>

                  <div className="grid grid-cols-2 sm:grid-cols-4 gap-1 mb-2">
                    {RATING_KEYS.map((k) => (
                      <div key={k} className="text-[11px] text-gray-600 dark:text-slate-400">
                        <span className="font-medium">{DIM_LABELS[k]}:</span>{" "}
                        <span className="text-yellow-600 dark:text-yellow-400">{(r[k] as number).toFixed(1)}</span>
                      </div>
                    ))}
                  </div>

                  {r.review_text && (
                    <p className="text-sm text-gray-700 dark:text-slate-300 italic border-l-2 border-gray-300 dark:border-slate-600 pl-2 mb-2">
                      "{r.review_text}"
                    </p>
                  )}

                  {r.moderation_status !== "rejected" && (
                    <button
                      onClick={() => setDisputingReview(r)}
                      className="text-xs text-orange-600 dark:text-orange-400 hover:underline"
                    >
                      🚩 Dispute this review
                    </button>
                  )}
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {disputingReview && (
        <DisputeModal
          review={disputingReview}
          onClose={() => setDisputingReview(null)}
          onSuccess={load}
        />
      )}
    </div>
  );
}

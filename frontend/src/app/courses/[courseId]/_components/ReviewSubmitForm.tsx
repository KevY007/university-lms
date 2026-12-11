"use client";

import { useState, useEffect } from "react";
import {
  checkReviewEligibility,
  submitReview,
  ReviewEligibility,
  ReviewCreatePayload,
  ApiError,
} from "@/lib/api";

const DIMENSIONS: { key: keyof Omit<ReviewCreatePayload, "course_id" | "review_text">; label: string; desc: string }[] = [
  { key: "rating_overall",       label: "Overall",       desc: "General satisfaction with this instructor" },
  { key: "rating_clarity",       label: "Clarity",       desc: "Explains concepts clearly and understandably" },
  { key: "rating_knowledge",     label: "Knowledge",     desc: "Subject matter expertise and depth" },
  { key: "rating_engagement",    label: "Engagement",    desc: "Makes classes interesting and interactive" },
  { key: "rating_support",       label: "Support",       desc: "Provides help outside class / office hours" },
  { key: "rating_communication", label: "Communication", desc: "Responsiveness and feedback quality" },
  { key: "rating_practical",     label: "Practical",     desc: "Connects theory to real-world applications" },
];

function StarRow({
  label,
  desc,
  value,
  onChange,
}: {
  label: string;
  desc: string;
  value: number;
  onChange: (v: number) => void;
}) {
  const [hover, setHover] = useState(0);
  return (
    <div className="flex flex-col sm:flex-row sm:items-center gap-1 sm:gap-3 py-2 border-b  last:border-0">
      <div className="sm:w-36 shrink-0">
        <div className="font-medium text-sm text-gray-800 ">{label}</div>
        <div className="text-[11px] text-gray-500 ">{desc}</div>
      </div>
      <div className="flex items-center gap-1">
        {[1, 2, 3, 4, 5].map((star) => (
          <button
            key={star}
            type="button"
            onClick={() => onChange(star)}
            onMouseEnter={() => setHover(star)}
            onMouseLeave={() => setHover(0)}
            className="text-2xl transition-transform hover:scale-110 focus:outline-none"
            aria-label={`${star} star`}
          >
            <span className={(hover || value) >= star ? "text-yellow-400" : "text-gray-300 "}>
              ★
            </span>
          </button>
        ))}
        {value > 0 && (
          <span className="ml-2 text-sm font-semibold text-yellow-600 ">
            {value}/5
          </span>
        )}
      </div>
    </div>
  );
}

interface Props {
  courseId: number;
}

export default function ReviewSubmitForm({ courseId }: Props) {
  const [eligibility, setEligibility] = useState<ReviewEligibility | null>(null);
  const [loadingEligibility, setLoadingEligibility] = useState(true);
  const [showForm, setShowForm] = useState(false);
  const [submitted, setSubmitted] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [ratings, setRatings] = useState<Omit<ReviewCreatePayload, "course_id" | "review_text">>({
    rating_overall: 0,
    rating_clarity: 0,
    rating_knowledge: 0,
    rating_engagement: 0,
    rating_support: 0,
    rating_communication: 0,
    rating_practical: 0,
  });
  const [reviewText, setReviewText] = useState("");

  useEffect(() => {
    checkReviewEligibility(courseId)
      .then(setEligibility)
      .catch(() => setEligibility(null))
      .finally(() => setLoadingEligibility(false));
  }, [courseId]);

  if (loadingEligibility) return null;
  if (!eligibility) return null;

  const allRated = Object.values(ratings).every((v) => v > 0);

  const handleSubmit = async () => {
    if (!allRated) { setError("Please rate all dimensions."); return; }
    setError(null);
    setSubmitting(true);
    try {
      await submitReview({ course_id: courseId, ...ratings, review_text: reviewText.trim() || undefined });
      setSubmitted(true);
      setShowForm(false);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Failed to submit review");
    } finally {
      setSubmitting(false);
    }
  };

  if (submitted) {
    return (
      <div className="p-4 bg-green-50  border border-green-200  rounded-lg text-center">
        <div className="text-2xl mb-1">✅</div>
        <div className="font-semibold text-green-800 ">Review submitted!</div>
        <div className="text-sm text-green-700  mt-1">
          Your anonymous feedback helps improve teaching quality.
        </div>
      </div>
    );
  }

  if (eligibility.already_reviewed) {
    return (
      <div className="p-4 bg-blue-50  border border-blue-200  rounded-lg text-center text-sm text-blue-700 ">
        ✓ You have already reviewed this instructor for this semester.
      </div>
    );
  }

  if (!eligibility.can_review) {
    return (
      <div className="p-4 bg-gray-50  border  rounded-lg text-sm text-gray-600 ">
        <div className="font-medium text-gray-700  mb-1">📋 Review Eligibility</div>
        <div>{eligibility.reason}</div>
        <div className="mt-1 text-xs">
          Sessions attended: {eligibility.session_count} / {eligibility.min_sessions} required
        </div>
        <div className="mt-1 bg-gray-200  rounded-full h-1.5">
          <div
            className="bg-blue-500 h-1.5 rounded-full transition-all"
            style={{ width: `${Math.min(100, (eligibility.session_count / eligibility.min_sessions) * 100)}%` }}
          />
        </div>
      </div>
    );
  }

  return (
    <div className="border  rounded-lg overflow-hidden">
      {!showForm ? (
        <button
          onClick={() => setShowForm(true)}
          className="w-full py-3 px-4 flex items-center justify-center gap-2 bg-yellow-50  hover:bg-yellow-100  text-yellow-800  font-semibold text-sm transition-colors"
        >
          ⭐ Rate Your Instructor (Anonymous)
        </button>
      ) : (
        <div className="p-4">
          <div className="flex items-center justify-between mb-3">
            <div className="font-semibold text-gray-800 ">Rate Your Instructor</div>
            <button
              onClick={() => setShowForm(false)}
              className="text-gray-500 hover:text-gray-600  text-lg leading-none"
            >
              ×
            </button>
          </div>

          <p className="text-xs text-gray-500  mb-4 bg-gray-50  rounded p-2">
            🔒 Your identity is never revealed. The instructor sees only aggregated anonymous feedback.
          </p>

          <div className="space-y-0">
            {DIMENSIONS.map(({ key, label, desc }) => (
              <StarRow
                key={key}
                label={label}
                desc={desc}
                value={ratings[key]}
                onChange={(v) => setRatings((prev) => ({ ...prev, [key]: v }))}
              />
            ))}
          </div>

          <div className="mt-4">
            <label className="block text-sm font-medium text-gray-700  mb-1">
              Written Feedback <span className="text-gray-500 font-normal">(optional, 10-2000 chars)</span>
            </label>
            <textarea
              value={reviewText}
              onChange={(e) => setReviewText(e.target.value)}
              rows={3}
              maxLength={2000}
              placeholder="Share what made this course great or what could be improved..."
              className="w-full border  rounded-lg p-2.5 text-sm bg-white   focus:outline-none   resize-none"
            />
            <div className="text-right text-xs text-gray-500">{reviewText.length}/2000</div>
          </div>

          {error && (
            <div className="mt-2 text-sm text-red-600  bg-red-50  px-3 py-2 rounded">
              {error}
            </div>
          )}

          <div className="mt-4 flex gap-2 justify-end">
            <button
              onClick={() => setShowForm(false)}
              className="px-4 py-2 text-sm text-gray-600  hover:text-gray-800 "
            >
              Cancel
            </button>
            <button
              onClick={handleSubmit}
              disabled={!allRated || submitting}
              className="px-5 py-2 text-sm font-semibold bg-yellow-500 hover:bg-yellow-600 disabled:bg-gray-300  text-white rounded-lg transition-colors"
            >
              {submitting ? "Submitting..." : "Submit Review"}
            </button>
          </div>
        </div>
      )}
    </div>
  );
}

"use client";

import { useEffect, useState } from "react";
import {
  getWeeklyFeedbackStatus,
  submitWeeklyFeedback,
  WeeklyFeedbackPayload,
  ApiError,
} from "@/lib/api";

// ── helpers ───────────────────────────────────────────────────────────────────

/** Return "YYYY-MM-DD" for the Monday of the week containing d */
function toMonday(d: Date): string {
  const copy = new Date(d);
  const day = copy.getDay(); // 0=Sun … 6=Sat
  const diff = day === 0 ? -6 : 1 - day; // shift to Monday
  copy.setDate(copy.getDate() + diff);
  return copy.toISOString().split("T")[0];
}

// ── tiny star widget ──────────────────────────────────────────────────────────

function StarRow({
  label,
  hint,
  value,
  onChange,
}: {
  label: string;
  hint: string;
  value: number;
  onChange: (v: number) => void;
}) {
  const [hover, setHover] = useState(0);
  return (
    <div className="flex flex-col xs:flex-row xs:items-center gap-1 xs:gap-3">
      <div className="xs:w-28 shrink-0">
        <span className="text-xs font-semibold text-gray-700 ">{label}</span>
        <span className="block text-[10px] text-gray-500  leading-tight">{hint}</span>
      </div>
      <div className="flex items-center gap-0.5">
        {[1, 2, 3, 4, 5].map((s) => (
          <button
            key={s}
            type="button"
            onClick={() => onChange(s)}
            onMouseEnter={() => setHover(s)}
            onMouseLeave={() => setHover(0)}
            className="text-xl sm:text-2xl leading-none transition-transform hover:scale-110 focus:outline-none"
          >
            <span className={(hover || value) >= s ? "text-yellow-400" : "text-gray-300 "}>
              ★
            </span>
          </button>
        ))}
        {value > 0 && (
          <span className="ml-1.5 text-xs font-bold text-yellow-600  tabular-nums">
            {value}/5
          </span>
        )}
      </div>
    </div>
  );
}

// ── difficulty chip group ─────────────────────────────────────────────────────

const DIFFS = [
  { value: "too_easy",   label: "Too Easy",    emoji: "😴" },
  { value: "just_right", label: "Just Right",  emoji: "✅" },
  { value: "too_hard",   label: "Too Hard",    emoji: "😅" },
] as const;

// ── main component ────────────────────────────────────────────────────────────

interface Props {
  courseId: number;
  weekStart: Date; // any date in the week — Monday computed internally
}

type Stage = "checking" | "idle" | "open" | "done" | "dismissed";

export default function WeeklyFeedbackButton({ courseId, weekStart }: Props) {
  const monday = toMonday(weekStart);

  const [stage, setStage] = useState<Stage>("checking");
  const [ratings, setRatings] = useState({
    rating_overall:    0,
    rating_clarity:    0,
    rating_engagement: 0,
    rating_pace:       0,
  });
  const [difficulty, setDifficulty] = useState<string | null>(null);
  const [text, setText] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    getWeeklyFeedbackStatus(courseId, monday)
      .then((s) => setStage(s.already_submitted ? "done" : "idle"))
      .catch(() => setStage("dismissed")); // not enrolled → hide silently
  }, [courseId, monday]);

  const allRated = Object.values(ratings).every((v) => v > 0);

  const handleSubmit = async () => {
    if (!allRated) { setError("Please rate all 4 dimensions."); return; }
    setError(null);
    setSubmitting(true);
    try {
      const payload: WeeklyFeedbackPayload = {
        course_id: courseId,
        week_start: monday,
        ...ratings,
        difficulty_level: difficulty as WeeklyFeedbackPayload["difficulty_level"] ?? undefined,
        feedback_text: text.trim() || undefined,
      };
      await submitWeeklyFeedback(payload);
      setStage("done");
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Failed to submit");
    } finally {
      setSubmitting(false);
    }
  };

  const setRating = (key: keyof typeof ratings, v: number) =>
    setRatings((prev) => ({ ...prev, [key]: v }));

  // ── render ────────────────────────────────────────────────────────────────

  if (stage === "checking" || stage === "dismissed") return null;

  if (stage === "done") {
    return (
      <div className="mt-2 flex items-center gap-1.5 text-xs text-green-700 ">
        <span>✓</span>
        <span>Feedback submitted for this week — thank you!</span>
      </div>
    );
  }

  // idle → compact button
  if (stage === "idle") {
    return (
      <div className="mt-2">
        <button
          onClick={() => setStage("open")}
          className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium text-blue-700  bg-blue-50  hover:bg-blue-100  border border-blue-200  rounded-lg transition-colors"
        >
          📝 Give Feedback <span className="text-blue-400  font-normal">(optional)</span>
        </button>
      </div>
    );
  }

  // open → full responsive form
  return (
    <div className="mt-3 rounded-xl border border-blue-200  bg-blue-50   p-3 sm:p-4 space-y-4">

      {/* Header row */}
      <div className="flex items-center justify-between gap-2 flex-wrap">
        <div>
          <span className="text-sm font-bold text-gray-800 ">
            📝 Weekly Class Feedback
          </span>
          <span className="ml-2 text-xs text-gray-500 ">optional · anonymous</span>
        </div>
        <button
          onClick={() => setStage("dismissed")}
          className="text-xs text-gray-500 hover:text-gray-600  px-2 py-0.5 rounded hover:bg-gray-100  transition-colors shrink-0"
        >
          Skip ✕
        </button>
      </div>

      {/* Privacy note */}
      <p className="text-[11px] text-blue-600  bg-blue-100  rounded-lg px-2.5 py-1.5">
        🔒 Your identity is never revealed. Instructor sees only aggregated trends.
      </p>

      {/* Ratings grid — 2-col on sm+, stacked on mobile */}
      <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 sm:gap-4">
        <StarRow
          label="Overall"
          hint="General session quality"
          value={ratings.rating_overall}
          onChange={(v) => setRating("rating_overall", v)}
        />
        <StarRow
          label="Clarity"
          hint="How clearly topics explained"
          value={ratings.rating_clarity}
          onChange={(v) => setRating("rating_clarity", v)}
        />
        <StarRow
          label="Engagement"
          hint="Interaction & student involvement"
          value={ratings.rating_engagement}
          onChange={(v) => setRating("rating_engagement", v)}
        />
        <StarRow
          label="Pace"
          hint="Speed of delivery"
          value={ratings.rating_pace}
          onChange={(v) => setRating("rating_pace", v)}
        />
      </div>

      {/* Difficulty selector */}
      <div>
        <div className="text-xs font-semibold text-gray-600  mb-1.5">
          Difficulty level <span className="font-normal text-gray-500">(optional)</span>
        </div>
        <div className="flex flex-wrap gap-2">
          {DIFFS.map(({ value, label, emoji }) => (
            <button
              key={value}
              type="button"
              onClick={() => setDifficulty(difficulty === value ? null : value)}
              className={`flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium border transition-colors ${
                difficulty === value
                  ? "bg-blue-600 text-white border-blue-600"
                  : "border-gray-300  text-gray-600  hover:border-blue-400  bg-white "
              }`}
            >
              <span>{emoji}</span>
              <span>{label}</span>
            </button>
          ))}
        </div>
      </div>

      {/* Optional text */}
      <div>
        <label className="block text-xs font-semibold text-gray-600  mb-1">
          Additional thoughts <span className="font-normal text-gray-500">(optional)</span>
        </label>
        <textarea
          value={text}
          onChange={(e) => setText(e.target.value)}
          rows={2}
          maxLength={1000}
          placeholder="What worked well? What could be improved?"
          className="w-full border  rounded-lg px-3 py-2 text-xs sm:text-sm bg-white   focus:outline-none   resize-none"
        />
        <div className="text-right text-[10px] text-gray-500 mt-0.5">{text.length}/1000</div>
      </div>

      {error && (
        <div className="text-xs text-red-600  bg-red-50  rounded px-2.5 py-1.5">
          {error}
        </div>
      )}

      {/* Action row */}
      <div className="flex items-center justify-between gap-2 pt-1 flex-wrap">
        <button
          onClick={() => setStage("dismissed")}
          className="text-xs text-gray-500  hover:text-gray-700  px-3 py-1.5"
        >
          Skip for now
        </button>
        <button
          onClick={handleSubmit}
          disabled={!allRated || submitting}
          className="px-5 py-2 text-xs sm:text-sm font-semibold bg-blue-600 hover:bg-blue-700 disabled:bg-gray-300  text-white rounded-lg transition-colors min-w-[120px] text-center"
        >
          {submitting ? "Submitting…" : "Submit Feedback"}
        </button>
      </div>
    </div>
  );
}

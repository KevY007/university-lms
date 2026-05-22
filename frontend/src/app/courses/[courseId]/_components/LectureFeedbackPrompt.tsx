"use client";

import { useEffect, useState } from "react";
import {
  checkFeedbackStatus,
  submitLectureFeedback,
  FeedbackCreatePayload,
  ApiError,
} from "@/lib/api";

const DIMS: { key: keyof Omit<FeedbackCreatePayload, "upload_id" | "difficulty_level" | "feedback_text">; label: string }[] = [
  { key: "rating_overall",    label: "Overall" },
  { key: "rating_clarity",    label: "Clarity" },
  { key: "rating_pace",       label: "Pace" },
  { key: "rating_usefulness", label: "Usefulness" },
];

const DIFFICULTIES = [
  { value: "too_easy",   label: "Too Easy",    emoji: "😴" },
  { value: "just_right", label: "Just Right",  emoji: "✅" },
  { value: "too_hard",   label: "Too Hard",    emoji: "😅" },
] as const;

function MiniStars({ value, onChange }: { value: number; onChange: (v: number) => void }) {
  const [hover, setHover] = useState(0);
  return (
    <div className="flex gap-0.5">
      {[1, 2, 3, 4, 5].map((s) => (
        <button
          key={s}
          type="button"
          onClick={() => onChange(s)}
          onMouseEnter={() => setHover(s)}
          onMouseLeave={() => setHover(0)}
          className="text-lg leading-none transition-transform hover:scale-110 focus:outline-none"
        >
          <span className={(hover || value) >= s ? "text-yellow-400" : "text-gray-300 dark:text-slate-600"}>★</span>
        </button>
      ))}
    </div>
  );
}

interface Props {
  uploadId: number;
  uploadName: string;
}

type Stage = "prompt" | "form" | "done" | "skipped" | "loading";

export default function LectureFeedbackPrompt({ uploadId, uploadName }: Props) {
  const [stage, setStage] = useState<Stage>("loading");
  const [ratings, setRatings] = useState({ rating_overall: 0, rating_clarity: 0, rating_pace: 0, rating_usefulness: 0 });
  const [difficulty, setDifficulty] = useState<string | null>(null);
  const [text, setText] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    checkFeedbackStatus(uploadId)
      .then((s) => setStage(s.already_submitted ? "done" : "prompt"))
      .catch(() => setStage("skipped")); // non-enrolled / error → hide silently
  }, [uploadId]);

  const allRated = Object.values(ratings).every((v) => v > 0);

  const handleSubmit = async () => {
    if (!allRated) { setError("Please rate all 4 dimensions."); return; }
    setError(null);
    setSubmitting(true);
    try {
      const payload: FeedbackCreatePayload = {
        upload_id: uploadId,
        ...ratings,
        difficulty_level: difficulty as FeedbackCreatePayload["difficulty_level"] ?? undefined,
        feedback_text: text.trim() || undefined,
      };
      await submitLectureFeedback(payload);
      setStage("done");
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Failed to submit");
    } finally {
      setSubmitting(false);
    }
  };

  // loading → invisible
  if (stage === "loading") return null;

  // skipped or already submitted → tiny acknowledgement, no obstruction
  if (stage === "skipped") return null;

  if (stage === "done") {
    return (
      <div className="mt-2 flex items-center gap-2 text-xs text-green-600 dark:text-green-400 bg-green-50 dark:bg-green-900/20 px-3 py-1.5 rounded-lg">
        <span>✓</span>
        <span>Feedback submitted — thank you!</span>
      </div>
    );
  }

  // Soft prompt (not a form yet)
  if (stage === "prompt") {
    return (
      <div className="mt-2 flex flex-wrap items-center gap-2 px-3 py-2 bg-blue-50 dark:bg-blue-900/10 border border-blue-100 dark:border-blue-900/30 rounded-lg text-sm">
        <span className="text-blue-700 dark:text-blue-300 flex-1 min-w-0">
          💬 Found this lecture helpful? Leave optional feedback.
        </span>
        <div className="flex gap-2 shrink-0">
          <button
            onClick={() => setStage("skipped")}
            className="text-xs text-gray-500 dark:text-slate-400 hover:text-gray-700 dark:hover:text-slate-200 px-2 py-1 rounded"
          >
            Skip
          </button>
          <button
            onClick={() => setStage("form")}
            className="text-xs font-medium px-3 py-1 bg-blue-600 hover:bg-blue-700 text-white rounded-lg"
          >
            Give Feedback
          </button>
        </div>
      </div>
    );
  }

  // Full form (still skippable)
  return (
    <div className="mt-2 border border-blue-100 dark:border-blue-900/30 rounded-xl bg-blue-50/50 dark:bg-blue-900/10 p-3 space-y-3">
      <div className="flex items-center justify-between">
        <span className="text-sm font-semibold text-gray-700 dark:text-slate-200">
          📝 Lecture Feedback <span className="text-xs font-normal text-gray-400">(optional · anonymous)</span>
        </span>
        <button
          onClick={() => setStage("skipped")}
          className="text-xs text-gray-400 hover:text-gray-600 dark:hover:text-slate-300 px-2 py-0.5 rounded hover:bg-gray-100 dark:hover:bg-slate-700"
        >
          Skip →
        </button>
      </div>

      {/* 4-dimension star ratings */}
      <div className="grid grid-cols-2 gap-x-4 gap-y-2">
        {DIMS.map(({ key, label }) => (
          <div key={key} className="flex items-center gap-2">
            <span className="text-xs text-gray-600 dark:text-slate-400 w-16 shrink-0">{label}</span>
            <MiniStars
              value={ratings[key]}
              onChange={(v) => setRatings((prev) => ({ ...prev, [key]: v }))}
            />
          </div>
        ))}
      </div>

      {/* Difficulty selector */}
      <div>
        <div className="text-xs text-gray-500 dark:text-slate-400 mb-1">Difficulty level (optional)</div>
        <div className="flex gap-2">
          {DIFFICULTIES.map(({ value, label, emoji }) => (
            <button
              key={value}
              type="button"
              onClick={() => setDifficulty(difficulty === value ? null : value)}
              className={`flex items-center gap-1 px-2 py-1 rounded-lg text-xs border transition-colors ${
                difficulty === value
                  ? "bg-blue-600 text-white border-blue-600"
                  : "border-gray-300 dark:border-slate-600 text-gray-600 dark:text-slate-400 hover:border-blue-400"
              }`}
            >
              {emoji} {label}
            </button>
          ))}
        </div>
      </div>

      {/* Optional text */}
      <textarea
        value={text}
        onChange={(e) => setText(e.target.value)}
        rows={2}
        maxLength={1000}
        placeholder="Any additional thoughts? (optional)"
        className="w-full border dark:border-slate-600 rounded-lg px-2.5 py-1.5 text-xs bg-white dark:bg-slate-800 dark:text-slate-200 focus:outline-none focus:ring-1 focus:ring-blue-400 resize-none"
      />

      {error && (
        <div className="text-xs text-red-500 dark:text-red-400">{error}</div>
      )}

      <div className="flex gap-2 justify-end">
        <button
          onClick={() => setStage("skipped")}
          className="text-xs text-gray-500 dark:text-slate-400 px-3 py-1.5 hover:text-gray-700"
        >
          Skip
        </button>
        <button
          onClick={handleSubmit}
          disabled={!allRated || submitting}
          className="text-xs font-semibold px-4 py-1.5 bg-blue-600 hover:bg-blue-700 disabled:bg-gray-300 dark:disabled:bg-slate-600 text-white rounded-lg transition-colors"
        >
          {submitting ? "Submitting…" : "Submit Feedback"}
        </button>
      </div>
    </div>
  );
}

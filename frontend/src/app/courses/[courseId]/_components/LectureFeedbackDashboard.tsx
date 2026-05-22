"use client";

import { useEffect, useState } from "react";
import {
  fetchCourseFeedbackSummary,
  adminFetchCourseFeedback,
  CourseFeedbackSummary,
  LectureFeedbackSummary,
  ApiError,
} from "@/lib/api";

const CONFIDENCE_STYLES: Record<string, { bar: string; text: string; label: string }> = {
  none:      { bar: "bg-gray-200",  text: "text-gray-400",  label: "No data" },
  very_low:  { bar: "bg-red-300",   text: "text-red-500",   label: "Very Low" },
  low:       { bar: "bg-orange-400",text: "text-orange-500",label: "Low" },
  medium:    { bar: "bg-yellow-400",text: "text-yellow-600",label: "Medium" },
  high:      { bar: "bg-green-400", text: "text-green-600", label: "High" },
  very_high: { bar: "bg-green-600", text: "text-green-700", label: "Very High" },
};

function ConfidencePill({ label, score }: { label: string; score: number }) {
  const style = CONFIDENCE_STYLES[label] ?? CONFIDENCE_STYLES.none;
  return (
    <span className={`text-[10px] font-bold px-2 py-0.5 rounded-full border ${style.text} border-current`}>
      Confidence: {style.label} ({Math.round(score * 100)}%)
    </span>
  );
}

function RatingMini({ label, value }: { label: string; value: number }) {
  if (value === 0) return null;
  const pct = ((value - 1) / 4) * 100;
  const color = value >= 4 ? "bg-green-500" : value >= 3 ? "bg-yellow-400" : "bg-red-400";
  return (
    <div className="flex items-center gap-2 text-xs">
      <span className="w-16 text-gray-500 dark:text-slate-400 shrink-0">{label}</span>
      <div className="flex-1 bg-gray-200 dark:bg-slate-700 rounded-full h-1.5">
        <div className={`${color} h-1.5 rounded-full`} style={{ width: `${pct}%` }} />
      </div>
      <span className="font-semibold text-gray-700 dark:text-slate-300 w-7 text-right">{value.toFixed(1)}</span>
    </div>
  );
}

function DifficultyBar({ dist }: { dist: Record<string, number> }) {
  const total = Object.values(dist).reduce((a, b) => a + b, 0);
  if (total === 0) return null;
  const items = [
    { key: "too_easy",   label: "Too Easy",   color: "bg-blue-400"  },
    { key: "just_right", label: "Just Right", color: "bg-green-500" },
    { key: "too_hard",   label: "Too Hard",   color: "bg-red-400"   },
  ];
  return (
    <div className="mt-2">
      <div className="text-xs text-gray-500 dark:text-slate-400 mb-1">Difficulty responses</div>
      <div className="flex gap-1 h-3 rounded-full overflow-hidden">
        {items.map(({ key, color }) => {
          const pct = total > 0 ? (dist[key] / total) * 100 : 0;
          if (pct === 0) return null;
          return <div key={key} className={`${color} h-full`} style={{ width: `${pct}%` }} title={`${key}: ${dist[key]}`} />;
        })}
      </div>
      <div className="flex gap-3 mt-1">
        {items.map(({ key, label, color }) => (
          dist[key] > 0 && (
            <div key={key} className="flex items-center gap-1 text-[10px] text-gray-500 dark:text-slate-400">
              <div className={`w-2 h-2 rounded-full ${color}`} />
              {label}: {dist[key]}
            </div>
          )
        ))}
      </div>
    </div>
  );
}

function LectureCard({ lec }: { lec: LectureFeedbackSummary }) {
  const [expanded, setExpanded] = useState(false);
  const hasData = lec.response_count > 0;

  return (
    <div className="border dark:border-slate-700 rounded-xl overflow-hidden bg-white dark:bg-slate-800">
      <button
        onClick={() => setExpanded((v) => !v)}
        className="w-full flex flex-wrap items-center gap-3 p-3 text-left hover:bg-gray-50 dark:hover:bg-slate-700"
      >
        <div className="flex-1 min-w-0">
          <div className="font-medium text-sm text-gray-800 dark:text-slate-200 truncate">{lec.upload_name}</div>
          {!hasData && (
            <div className="text-xs text-gray-400 dark:text-slate-500">No feedback yet</div>
          )}
        </div>
        <div className="flex items-center gap-2 shrink-0">
          {hasData && (
            <>
              <span className="text-sm font-bold text-yellow-500">{lec.avg_overall.toFixed(1)}★</span>
              <span className="text-xs text-gray-500 dark:text-slate-400">{lec.response_count} response{lec.response_count !== 1 ? "s" : ""}</span>
              <ConfidencePill label={lec.confidence_label} score={lec.confidence_score} />
            </>
          )}
          {!hasData && (
            <span className="text-xs text-gray-400">—</span>
          )}
          <span className="text-gray-400 text-sm">{expanded ? "▲" : "▼"}</span>
        </div>
      </button>

      {expanded && hasData && (
        <div className="px-3 pb-3 border-t dark:border-slate-700 pt-3 space-y-3">
          {/* Rating bars */}
          <div className="space-y-1.5">
            <RatingMini label="Overall"    value={lec.avg_overall} />
            <RatingMini label="Clarity"    value={lec.avg_clarity} />
            <RatingMini label="Pace"       value={lec.avg_pace} />
            <RatingMini label="Usefulness" value={lec.avg_usefulness} />
          </div>

          {/* Difficulty distribution */}
          <DifficultyBar dist={lec.difficulty_dist} />

          {/* Sentiment */}
          {lec.sentiment_avg !== null && (
            <div className="text-xs text-gray-500 dark:text-slate-400">
              Avg sentiment:{" "}
              <span className={lec.sentiment_avg > 0.2 ? "text-green-600" : lec.sentiment_avg < -0.2 ? "text-red-500" : "text-gray-600"}>
                {lec.sentiment_avg > 0.2 ? "Positive" : lec.sentiment_avg < -0.2 ? "Negative" : "Neutral"}
                {" "}({lec.sentiment_avg.toFixed(2)})
              </span>
            </div>
          )}

          {/* Positive themes / improvement areas */}
          {(lec.positive_themes.length > 0 || lec.improvement_areas.length > 0) && (
            <div className="flex flex-wrap gap-1.5">
              {lec.positive_themes.map((t) => (
                <span key={t} className="text-[10px] bg-green-100 text-green-700 dark:bg-green-900/30 dark:text-green-400 px-2 py-0.5 rounded-full">
                  ✓ {t}
                </span>
              ))}
              {lec.improvement_areas.map((a) => (
                <span key={a} className="text-[10px] bg-orange-100 text-orange-700 dark:bg-orange-900/30 dark:text-orange-400 px-2 py-0.5 rounded-full">
                  ↑ {a}
                </span>
              ))}
            </div>
          )}

          {/* AI summary */}
          {lec.ai_summary && (
            <div className="bg-purple-50 dark:bg-purple-900/20 border border-purple-100 dark:border-purple-900/40 rounded-lg p-2.5">
              <div className="text-[10px] font-bold text-purple-600 dark:text-purple-400 uppercase tracking-wide mb-1">
                🤖 AI Summary
              </div>
              <p className="text-xs text-purple-800 dark:text-purple-300">{lec.ai_summary}</p>
            </div>
          )}
        </div>
      )}

      {expanded && !hasData && (
        <div className="px-3 pb-3 border-t dark:border-slate-700 pt-3 text-xs text-gray-400 text-center">
          No feedback has been submitted for this lecture yet.
        </div>
      )}
    </div>
  );
}

interface Props {
  courseId: number;
  userRole: string;
}

export default function LectureFeedbackDashboard({ courseId, userRole }: Props) {
  const [summary, setSummary] = useState<CourseFeedbackSummary | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = () => {
    setLoading(true);
    const fetcher = userRole === "Admin" ? adminFetchCourseFeedback : fetchCourseFeedbackSummary;
    fetcher(courseId)
      .then(setSummary)
      .catch((e) => setError(e instanceof ApiError ? e.message : "Failed to load feedback"))
      .finally(() => setLoading(false));
  };

  useEffect(() => { load(); }, [courseId]);

  if (loading) return <div className="text-sm text-gray-400 py-2">Loading feedback data…</div>;
  if (error)   return <div className="text-sm text-red-500 py-2">{error}</div>;
  if (!summary) return null;

  const lecturesWithData = summary.lectures.filter((l) => l.response_count > 0);

  return (
    <div className="space-y-3">
      {/* Top summary strip */}
      <div className="flex flex-wrap gap-3 text-sm">
        <div className="bg-gray-50 dark:bg-slate-800 rounded-lg px-3 py-2 text-center border dark:border-slate-700">
          <div className="text-xl font-bold text-blue-600">{summary.lectures.length}</div>
          <div className="text-xs text-gray-500 dark:text-slate-400">Lectures</div>
        </div>
        <div className="bg-gray-50 dark:bg-slate-800 rounded-lg px-3 py-2 text-center border dark:border-slate-700">
          <div className="text-xl font-bold text-yellow-500">{summary.total_responses}</div>
          <div className="text-xs text-gray-500 dark:text-slate-400">Total Responses</div>
        </div>
        <div className="bg-gray-50 dark:bg-slate-800 rounded-lg px-3 py-2 text-center border dark:border-slate-700">
          <div className="text-xl font-bold text-green-600">{lecturesWithData.length}</div>
          <div className="text-xs text-gray-500 dark:text-slate-400">Lectures with Feedback</div>
        </div>
        {lecturesWithData.length > 0 && (
          <div className="bg-gray-50 dark:bg-slate-800 rounded-lg px-3 py-2 text-center border dark:border-slate-700">
            <div className="text-xl font-bold text-purple-600">
              {(lecturesWithData.reduce((a, l) => a + l.avg_overall, 0) / lecturesWithData.length).toFixed(1)}★
            </div>
            <div className="text-xs text-gray-500 dark:text-slate-400">Avg Rating</div>
          </div>
        )}
      </div>

      <p className="text-xs text-gray-400 dark:text-slate-500">
        Feedback is voluntary and anonymous. Confidence scores reflect response volume. Low confidence = interpret with caution.
      </p>

      {summary.lectures.length === 0 ? (
        <div className="text-sm text-gray-400 text-center py-6">No lectures uploaded yet.</div>
      ) : (
        <div className="space-y-2">
          {summary.lectures.map((lec) => (
            <LectureCard key={lec.upload_id} lec={lec} />
          ))}
        </div>
      )}
    </div>
  );
}

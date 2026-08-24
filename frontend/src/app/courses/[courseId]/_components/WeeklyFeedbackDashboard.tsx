"use client";

import { useEffect, useState } from "react";
import {
  fetchCourseWeeklyFeedback,
  adminFetchCourseWeeklyFeedback,
  CourseWeeklyFeedbackView,
  WeekSummary,
  ApiError,
} from "@/lib/api";

// ── visual helpers ─────────────────────────────────────────────────────────────

const CONFIDENCE_CONFIG: Record<string, { pill: string; bar: string; label: string }> = {
  none:      { pill: "bg-gray-100 text-gray-500 dark:bg-slate-700 dark:text-slate-400",     bar: "bg-gray-300",   label: "No data" },
  very_low:  { pill: "bg-red-100 text-red-600 dark:bg-red-900/30 dark:text-red-400",        bar: "bg-red-400",    label: "Very low" },
  low:       { pill: "bg-orange-100 text-orange-600 dark:bg-orange-900/30 dark:text-orange-400", bar: "bg-orange-400", label: "Low" },
  medium:    { pill: "bg-yellow-100 text-yellow-700 dark:bg-yellow-900/30 dark:text-yellow-400", bar: "bg-yellow-400", label: "Medium" },
  high:      { pill: "bg-green-100 text-green-700 dark:bg-green-900/30 dark:text-green-400",     bar: "bg-green-500",  label: "High" },
  very_high: { pill: "bg-emerald-100 text-emerald-700 dark:bg-emerald-900/30 dark:text-emerald-400", bar: "bg-emerald-600", label: "Very high" },
};

function ConfidencePill({ label, score, count }: { label: string; score: number; count: number }) {
  const cfg = CONFIDENCE_CONFIG[label] ?? CONFIDENCE_CONFIG.none;
  return (
    <span className={`text-[10px] font-semibold px-2 py-0.5 rounded-full ${cfg.pill}`}>
      {cfg.label} confidence · {count} response{count !== 1 ? "s" : ""}
    </span>
  );
}

function RatingBar({ label, value }: { label: string; value: number }) {
  if (value === 0) return null;
  const pct = ((value - 1) / 4) * 100;
  const color = value >= 4 ? "bg-green-500" : value >= 3 ? "bg-yellow-400" : "bg-red-400";
  return (
    <div className="flex items-center gap-2 text-xs">
      <span className="w-20 shrink-0 text-gray-500 dark:text-slate-400">{label}</span>
      <div className="flex-1 bg-gray-200 dark:bg-slate-700 rounded-full h-2">
        <div className={`${color} h-2 rounded-full transition-all`} style={{ width: `${pct}%` }} />
      </div>
      <span className="w-8 text-right font-bold text-gray-700 dark:text-slate-300 tabular-nums text-xs">
        {value.toFixed(1)}
      </span>
    </div>
  );
}

function DifficultyBar({ dist, total }: { dist: Record<string, number>; total: number }) {
  if (total === 0) return null;
  const items = [
    { key: "too_easy",   label: "Easy",   color: "bg-blue-400"  },
    { key: "just_right", label: "Right",  color: "bg-green-500" },
    { key: "too_hard",   label: "Hard",   color: "bg-red-400"   },
  ];
  return (
    <div className="space-y-1">
      <div className="text-[10px] font-semibold text-gray-500 dark:text-slate-400 uppercase tracking-wide">
        Difficulty
      </div>
      <div className="flex h-2.5 rounded-full overflow-hidden gap-px">
        {items.map(({ key, color }) => {
          const pct = (dist[key] / total) * 100;
          return pct > 0 ? (
            <div
              key={key}
              className={`${color} h-full`}
              style={{ width: `${pct}%` }}
              title={`${key}: ${dist[key]}`}
            />
          ) : null;
        })}
      </div>
      <div className="flex flex-wrap gap-x-3 gap-y-0.5">
        {items.map(({ key, label, color }) =>
          dist[key] > 0 ? (
            <div key={key} className="flex items-center gap-1 text-[10px] text-gray-500 dark:text-slate-400">
              <div className={`w-2 h-2 rounded-full ${color} shrink-0`} />
              {label}: {dist[key]}
            </div>
          ) : null
        )}
      </div>
    </div>
  );
}

function TrendDot({ value }: { value: number }) {
  const color = value >= 4 ? "bg-green-500" : value >= 3 ? "bg-yellow-400" : value > 0 ? "bg-red-400" : "bg-gray-300";
  return (
    <div
      className={`w-3 h-3 rounded-full ${color} border-2 border-white dark:border-slate-800 shrink-0`}
      title={value > 0 ? `${value.toFixed(1)}★` : "No data"}
    />
  );
}

// ── week card ──────────────────────────────────────────────────────────────────

function WeekCard({ week }: { week: WeekSummary }) {
  const [expanded, setExpanded] = useState(false);
  const hasData = week.response_count > 0;

  return (
    <div className={`rounded-xl border transition-colors ${
      hasData
        ? "border-blue-200 dark:border-blue-800 bg-white dark:bg-slate-800"
        : "border-gray-100 dark:border-slate-700 bg-gray-50 dark:bg-slate-800/40"
    }`}>
      <button
        onClick={() => hasData && setExpanded((v) => !v)}
        className={`w-full flex flex-wrap items-center gap-2 p-3 text-left ${hasData ? "hover:bg-gray-50 dark:hover:bg-slate-700" : ""} rounded-xl`}
      >
        {/* Trend dot */}
        <TrendDot value={week.avg_overall} />

        {/* Week label */}
        <div className="flex-1 min-w-0">
          <span className="text-sm font-semibold text-gray-800 dark:text-slate-200">{week.week_label}</span>
        </div>

        {/* Right side */}
        <div className="flex flex-wrap items-center gap-2 shrink-0">
          {hasData ? (
            <>
              <span className="text-sm font-bold text-yellow-500 tabular-nums">
                {week.avg_overall.toFixed(1)}★
              </span>
              <ConfidencePill label={week.confidence_label} score={week.confidence_score} count={week.response_count} />
              <span className="text-gray-300 dark:text-slate-600 text-sm">{expanded ? "▲" : "▼"}</span>
            </>
          ) : (
            <span className="text-[10px] text-gray-400 dark:text-slate-500 italic">No feedback</span>
          )}
        </div>
      </button>

      {expanded && hasData && (
        <div className="px-3 pb-4 border-t dark:border-slate-700 pt-3 space-y-3">
          {/* Rating bars */}
          <div className="space-y-2">
            <RatingBar label="Overall"    value={week.avg_overall} />
            <RatingBar label="Clarity"    value={week.avg_clarity} />
            <RatingBar label="Engagement" value={week.avg_engagement} />
            <RatingBar label="Pace"       value={week.avg_pace} />
          </div>

          {/* Difficulty */}
          <DifficultyBar
            dist={week.difficulty_dist}
            total={Object.values(week.difficulty_dist).reduce((a, b) => a + b, 0)}
          />

          {/* Strengths / areas */}
          {(week.strengths.length > 0 || week.improvement_areas.length > 0) && (
            <div className="flex flex-wrap gap-1.5">
              {week.strengths.map((s) => (
                <span key={s} className="text-[10px] bg-green-100 dark:bg-green-900/30 text-green-700 dark:text-green-400 px-2 py-0.5 rounded-full">
                  ✓ {s}
                </span>
              ))}
              {week.improvement_areas.map((a) => (
                <span key={a} className="text-[10px] bg-orange-100 dark:bg-orange-900/30 text-orange-700 dark:text-orange-400 px-2 py-0.5 rounded-full">
                  ↑ {a}
                </span>
              ))}
            </div>
          )}

          {/* Sentiment */}
          {week.sentiment_avg !== null && (
            <div className="text-xs text-gray-500 dark:text-slate-400">
              Avg sentiment:{" "}
              <span className={
                week.sentiment_avg > 0.2 ? "text-green-600 dark:text-green-400"
                : week.sentiment_avg < -0.2 ? "text-red-500 dark:text-red-400"
                : "text-gray-600 dark:text-slate-400"
              }>
                {week.sentiment_avg > 0.2 ? "Positive" : week.sentiment_avg < -0.2 ? "Negative" : "Neutral"}
                {" "}({week.sentiment_avg.toFixed(2)})
              </span>
            </div>
          )}

          {/* AI summary */}
          {week.ai_summary && (
            <div className="bg-purple-50 dark:bg-purple-900/20 border border-purple-100 dark:border-purple-900/40 rounded-lg p-2.5">
              <div className="text-[10px] font-bold text-purple-600 dark:text-purple-400 uppercase tracking-wide mb-1">
                🤖 AI Teaching Insight
              </div>
              <p className="text-xs text-purple-800 dark:text-purple-300 leading-relaxed">{week.ai_summary}</p>
            </div>
          )}
        </div>
      )}
    </div>
  );
}

// ── main dashboard ─────────────────────────────────────────────────────────────

interface Props {
  courseId: number;
  userRole: string;
}

export default function WeeklyFeedbackDashboard({ courseId, userRole }: Props) {
  const [data, setData] = useState<CourseWeeklyFeedbackView | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const fetcher = userRole === "Admin" ? adminFetchCourseWeeklyFeedback : fetchCourseWeeklyFeedback;
    fetcher(courseId)
      .then(setData)
      .catch((e) => setError(e instanceof ApiError ? e.message : "Failed to load"))
      .finally(() => setLoading(false));
  }, [courseId, userRole]);

  if (loading) return <div className="text-sm text-gray-400 py-3">Loading feedback data…</div>;
  if (error)   return <div className="text-sm text-red-500 py-3">{error}</div>;
  if (!data)   return null;

  const weeksWithData = data.weeks.filter((w) => w.response_count > 0);

  return (
    <div className="space-y-4">
      {/* Summary stats strip */}
      <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 sm:gap-3">
        {[
          { label: "Weeks Tracked", value: data.weeks.length,       color: "text-blue-600" },
          { label: "Total Responses", value: data.total_responses,  color: "text-yellow-500" },
          { label: "Weeks with Data", value: data.weeks_with_data,  color: "text-green-600" },
          { label: "Avg Rating",
            value: data.overall_avg > 0 ? `${data.overall_avg.toFixed(1)}★` : "—",
            color: "text-purple-600" },
        ].map(({ label, value, color }) => (
          <div key={label} className="bg-gray-50 dark:bg-slate-800 border dark:border-slate-700 rounded-lg p-2.5 text-center">
            <div className={`text-xl sm:text-2xl font-bold ${color} tabular-nums`}>{value}</div>
            <div className="text-[10px] sm:text-xs text-gray-500 dark:text-slate-400 mt-0.5">{label}</div>
          </div>
        ))}
      </div>

      {/* Trend mini-map */}
      {weeksWithData.length > 1 && (
        <div>
          <div className="text-xs font-semibold text-gray-500 dark:text-slate-400 mb-2">Overall rating trend →</div>
          <div className="flex items-end gap-1.5 h-12">
            {data.weeks.map((w) => {
              const pct = w.avg_overall > 0 ? ((w.avg_overall - 1) / 4) * 100 : 0;
              const color = w.avg_overall >= 4 ? "bg-green-500" : w.avg_overall >= 3 ? "bg-yellow-400" : w.avg_overall > 0 ? "bg-red-400" : "bg-gray-200 dark:bg-slate-700";
              return (
                <div
                  key={w.week_start}
                  className="flex-1 flex items-end"
                  title={`${w.week_label}: ${w.avg_overall > 0 ? `${w.avg_overall.toFixed(1)}★` : "No data"}`}
                >
                  <div
                    className={`w-full rounded-t ${color} min-h-[4px] transition-all`}
                    style={{ height: w.avg_overall > 0 ? `${Math.max(8, pct * 0.44)}px` : "4px" }}
                  />
                </div>
              );
            })}
          </div>
        </div>
      )}

      {/* Disclaimer */}
      <p className="text-[11px] text-gray-400 dark:text-slate-500">
        Feedback is voluntary and anonymous. Confidence score reflects response volume — interpret low-confidence weeks with caution.
      </p>

      {/* Week cards */}
      {data.weeks.length === 0 ? (
        <div className="text-sm text-gray-400 text-center py-6">No weekly feedback data yet.</div>
      ) : (
        <div className="space-y-2">
          {[...data.weeks].reverse().map((w) => (
            <WeekCard key={w.week_start} week={w} />
          ))}
        </div>
      )}
    </div>
  );
}

"use client";

import { useEffect, useState } from "react";
import {
  Chart as ChartJS,
  CategoryScale,
  LinearScale,
  PointElement,
  LineElement,
  BarElement,
  Tooltip,
  Legend,
} from "chart.js";
import { Line, Bar } from "react-chartjs-2";
import { AnalyticsTrendItem, ApiError, CourseAnalytics, fetchCourseAnalytics } from "@/lib/api";
import EmptyState from "../../../_components/EmptyState";
import StatStrip from "../../../_components/StatStrip";
import { SkeletonRows } from "../../../_components/Skeleton";
import { plural } from "../../../_lib/schedule";

ChartJS.register(CategoryScale, LinearScale, PointElement, LineElement, BarElement, Tooltip, Legend);

// Canvas can't read CSS variables, so the palette values from DESIGN.md are repeated here.
const C = { ink: "#483c2d", grid: "#dfd1b6", accent: "#2f5d4a", moss: "#738528", ochre: "#b4851a", brick: "#9a432e", paper: "#fcf9f2" };

const tooltip = { backgroundColor: C.paper, titleColor: "#231b13", bodyColor: "#231b13", borderColor: "#cdbb99", borderWidth: 1, padding: 10, displayColors: true };
const axis = { ticks: { color: C.ink, font: { family: "inherit" } }, grid: { color: C.grid }, border: { color: C.grid } };
const pct = { ...axis, min: 0, max: 100, ticks: { ...axis.ticks, callback: (v: string | number) => `${v}%` } };

function shortLabel(t: AnalyticsTrendItem): string {
  const d = new Date(t.deadline).toLocaleDateString("en-GB", { day: "numeric", month: "short" });
  const title = t.title.length > 16 ? `${t.title.slice(0, 15)}…` : t.title;
  return `${title} (${d})`;
}

function tone(pctValue: number | null): string {
  if (pctValue === null) return "text-gray-700";
  return pctValue >= 70 ? "text-green-700" : pctValue >= 50 ? "text-yellow-800" : "text-red-700";
}

export default function CourseAnalyticsView({ courseId }: { courseId: number }) {
  const [data, setData] = useState<CourseAnalytics | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [filter, setFilter] = useState<"all" | "assignment" | "quiz">("all");

  useEffect(() => {
    let live = true;
    fetchCourseAnalytics(courseId)
      .then((d) => live && setData(d))
      .catch((e) => live && setError(e instanceof ApiError ? e.message : "Couldn't load analytics."));
    return () => { live = false; };
  }, [courseId]);

  if (error) return <p role="alert" className="rounded border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-900">{error}</p>;
  if (!data) return <SkeletonRows rows={5} />;

  const items = filter === "all" ? data.trend : data.trend.filter((t) => t.type === filter);
  const labels = items.map(shortLabel);
  const submitted = items.map((t) => (data.enrolled_students > 0 ? Math.round((t.submissions / data.enrolled_students) * 100) : 0));
  const gradedItems = data.trend.filter((t) => t.graded > 0).length;

  return (
    <div className="flex flex-col gap-8">
      <StatStrip
        className="mb-0"
        stats={[
          { label: "Students enrolled", value: data.enrolled_students },
          { label: "Assessments", value: data.total_assessments, hint: `${plural(data.total_assignments, "assignment")}, ${plural(data.total_quizzes, "quiz", "quizzes")}` },
          { label: "Completion", value: `${data.completion_rate_pct}%`, hint: "submissions received / expected" },
          { label: "Marked so far", value: gradedItems, hint: `of ${data.total_assessments}` },
        ]}
      />

      <div className="flex flex-wrap items-center gap-2" role="group" aria-label="Filter by type">
        {(["all", "assignment", "quiz"] as const).map((f) => (
          <button
            key={f}
            type="button"
            aria-pressed={filter === f}
            onClick={() => setFilter(f)}
            className={`min-h-11 rounded-md border px-3 text-sm font-medium ${filter === f ? "border-blue-600 bg-blue-600 text-white" : "border-gray-300 bg-white text-gray-800 hover:bg-gray-100"}`}
          >
            {f === "all" ? "All" : f === "assignment" ? "Assignments" : "Quizzes"}
          </button>
        ))}
      </div>

      {items.length === 0 ? (
        <EmptyState title="No results to chart yet">Once students submit and work is marked, scores and submission rates show up here.</EmptyState>
      ) : (
        <>
          <section aria-labelledby="trend-h">
            <h3 id="trend-h" className="mb-1 font-serif text-lg font-semibold">How scores are moving</h3>
            <p className="mb-3 text-sm text-gray-700">Class average with the highest and lowest score for each assessment, oldest on the left.</p>
            <div className="rounded-lg border border-gray-200 bg-white p-4" style={{ height: 300 }}>
              <Line
                data={{
                  labels,
                  datasets: [
                    { label: "Class average", data: items.map((t) => t.avg_score_pct), borderColor: C.accent, backgroundColor: C.accent, pointRadius: 4, tension: 0.25, spanGaps: true },
                    { label: "Highest", data: items.map((t) => t.max_score_pct), borderColor: C.moss, backgroundColor: C.moss, borderDash: [5, 4], pointRadius: 2, tension: 0.25, spanGaps: true },
                    { label: "Lowest", data: items.map((t) => t.min_score_pct), borderColor: C.brick, backgroundColor: C.brick, borderDash: [2, 3], pointRadius: 2, tension: 0.25, spanGaps: true },
                  ],
                }}
                options={{ responsive: true, maintainAspectRatio: false, plugins: { legend: { position: "top", labels: { color: C.ink, boxWidth: 10, usePointStyle: true } }, tooltip }, scales: { x: axis, y: pct } }}
              />
            </div>
          </section>

          <section aria-labelledby="rate-h">
            <h3 id="rate-h" className="mb-1 font-serif text-lg font-semibold">Who has handed in</h3>
            <p className="mb-3 text-sm text-gray-700">Share of enrolled students who submitted each assessment. Green is an assignment, ochre is a quiz.</p>
            <div className="rounded-lg border border-gray-200 bg-white p-4" style={{ height: 260 }}>
              <Bar
                data={{ labels, datasets: [{ label: "Submitted", data: submitted, backgroundColor: items.map((t) => (t.type === "assignment" ? C.accent : C.ochre)), borderRadius: 2 }] }}
                options={{ responsive: true, maintainAspectRatio: false, plugins: { legend: { display: false }, tooltip }, scales: { x: axis, y: pct } }}
              />
            </div>
          </section>

          <section aria-labelledby="break-h">
            <h3 id="break-h" className="mb-2 font-serif text-lg font-semibold">Assessment by assessment</h3>
            <div className="overflow-x-auto rounded-lg border border-gray-200 bg-white">
              <table className="w-full text-sm">
                <thead>
                  <tr>
                    <th className="px-4 py-2 text-left">Title</th>
                    <th className="px-4 py-2 text-left">Type</th>
                    <th className="px-4 py-2 text-left">Difficulty</th>
                    <th className="px-4 py-2 text-right">Submitted</th>
                    <th className="px-4 py-2 text-right">Marked</th>
                    <th className="px-4 py-2 text-right">Average</th>
                    <th className="px-4 py-2 text-right">Highest</th>
                    <th className="px-4 py-2 text-right">Lowest</th>
                  </tr>
                </thead>
                <tbody>
                  {items.map((t) => (
                    <tr key={`${t.type}_${t.id}`}>
                      <td data-label="Title" className="px-4 py-2 font-medium">{t.title}</td>
                      <td data-label="Type" className="px-4 py-2 capitalize">{t.type}</td>
                      <td data-label="Difficulty" className="px-4 py-2">{t.difficulty ?? "—"}</td>
                      <td data-label="Submitted" className="px-4 py-2 text-right tabular-nums">{t.submissions}</td>
                      <td data-label="Marked" className="px-4 py-2 text-right tabular-nums">{t.graded}</td>
                      <td data-label="Average" className={`px-4 py-2 text-right font-semibold tabular-nums ${tone(t.avg_score_pct)}`}>{t.avg_score_pct !== null ? `${t.avg_score_pct}%` : "—"}</td>
                      <td data-label="Highest" className="px-4 py-2 text-right tabular-nums">{t.max_score_pct !== null ? `${t.max_score_pct}%` : "—"}</td>
                      <td data-label="Lowest" className="px-4 py-2 text-right tabular-nums">{t.min_score_pct !== null ? `${t.min_score_pct}%` : "—"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>
        </>
      )}
    </div>
  );
}

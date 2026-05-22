"use client";

import { useEffect, useState } from "react";
import { useParams, useRouter } from "next/navigation";
import {
  Chart as ChartJS,
  CategoryScale,
  LinearScale,
  PointElement,
  LineElement,
  BarElement,
  Title,
  Tooltip,
  Legend,
  Filler,
} from "chart.js";
import { Line, Bar } from "react-chartjs-2";
import { fetchCourseAnalytics, CourseAnalytics, AnalyticsTrendItem } from "@/lib/api";

ChartJS.register(CategoryScale, LinearScale, PointElement, LineElement, BarElement, Title, Tooltip, Legend, Filler);

const DIFFICULTY_COLOR: Record<string, string> = {
  Easy: "#22c55e",
  Medium: "#f59e0b",
  Hard: "#ef4444",
};

function StatCard({ label, value, sub }: { label: string; value: string | number; sub?: string }) {
  return (
    <div className="bg-white dark:bg-slate-800 border border-gray-200 dark:border-slate-700 rounded-lg p-4 text-center">
      <div className="text-3xl font-bold text-blue-600 dark:text-blue-400">{value}</div>
      <div className="text-sm font-medium text-gray-700 dark:text-slate-300 mt-1">{label}</div>
      {sub && <div className="text-xs text-gray-400 dark:text-slate-500 mt-0.5">{sub}</div>}
    </div>
  );
}

export default function AnalyticsPage() {
  const params = useParams();
  const router = useRouter();
  const courseId = parseInt(params.courseId as string);

  const [analytics, setAnalytics] = useState<CourseAnalytics | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [filter, setFilter] = useState<"all" | "assignment" | "quiz">("all");

  useEffect(() => {
    (async () => {
      try {
        setLoading(true);
        const data = await fetchCourseAnalytics(courseId);
        setAnalytics(data);
      } catch (e: any) {
        setError(e.message || "Failed to load analytics");
      } finally {
        setLoading(false);
      }
    })();
  }, [courseId]);

  if (loading) {
    return (
      <div className="flex items-center justify-center h-64">
        <div className="text-gray-500 dark:text-slate-400">Loading analytics…</div>
      </div>
    );
  }

  if (error) return <div className="p-6 text-red-600 dark:text-red-400">{error}</div>;
  if (!analytics) return null;

  const filtered: AnalyticsTrendItem[] =
    filter === "all" ? analytics.trend : analytics.trend.filter((t) => t.type === filter);

  const labels = filtered.map((t) => {
    const d = new Date(t.deadline);
    return `${t.title.slice(0, 14)}… (${d.toLocaleDateString("en-US", { month: "short", day: "numeric" })})`;
  });

  const avgScores = filtered.map((t) => t.avg_score_pct ?? null);
  const maxScores = filtered.map((t) => t.max_score_pct ?? null);
  const minScores = filtered.map((t) => t.min_score_pct ?? null);
  const completionPcts = filtered.map((t) =>
    analytics.enrolled_students > 0 ? Math.round((t.submissions / analytics.enrolled_students) * 100) : 0
  );

  const lineData = {
    labels,
    datasets: [
      {
        label: "Class Average %",
        data: avgScores,
        borderColor: "#3b82f6",
        backgroundColor: "rgba(59, 130, 246, 0.1)",
        fill: true,
        tension: 0.4,
        pointRadius: 5,
        pointBackgroundColor: filtered.map((t) => DIFFICULTY_COLOR[t.difficulty ?? "Medium"] ?? "#f59e0b"),
        spanGaps: true,
      },
      {
        label: "Max %",
        data: maxScores,
        borderColor: "#22c55e",
        backgroundColor: "transparent",
        borderDash: [4, 4],
        tension: 0.4,
        pointRadius: 3,
        spanGaps: true,
      },
      {
        label: "Min %",
        data: minScores,
        borderColor: "#ef4444",
        backgroundColor: "transparent",
        borderDash: [4, 4],
        tension: 0.4,
        pointRadius: 3,
        spanGaps: true,
      },
    ],
  };

  const barData = {
    labels,
    datasets: [
      {
        label: "Submission Rate %",
        data: completionPcts,
        backgroundColor: filtered.map((t) =>
          t.type === "assignment"
            ? "rgba(139, 92, 246, 0.7)"
            : "rgba(249, 115, 22, 0.7)"
        ),
        borderRadius: 4,
      },
    ],
  };

  const chartOptions = {
    responsive: true,
    maintainAspectRatio: false,
    plugins: { legend: { position: "top" as const } },
    scales: {
      y: { min: 0, max: 100, ticks: { callback: (v: any) => `${v}%` } },
    },
  };

  return (
    <div className="p-4 md:p-6 space-y-6">
      {/* Header */}
      <div>
        <button
          onClick={() => router.back()}
          className="text-sm text-blue-600 dark:text-blue-400 hover:underline mb-1 block"
        >
          ← Back to Course
        </button>
        <h1 className="text-2xl font-bold text-gray-800 dark:text-slate-200">Course Analytics</h1>
      </div>

      {/* Summary cards */}
      <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3">
        <StatCard label="Students" value={analytics.enrolled_students} />
        <StatCard label="Assignments" value={analytics.total_assignments} />
        <StatCard label="Quizzes" value={analytics.total_quizzes} />
        <StatCard label="Materials" value={analytics.course_materials_uploaded} />
        <StatCard label="Completion Rate" value={`${analytics.completion_rate_pct}%`} sub="submissions / expected" />
        <StatCard
          label="Graded Items"
          value={analytics.trend.filter((t) => t.graded > 0).length}
          sub={`of ${analytics.total_assessments}`}
        />
      </div>

      {/* Legend for dot colours */}
      <div className="flex gap-4 text-xs text-gray-500 dark:text-slate-400">
        <span className="flex items-center gap-1"><span className="w-3 h-3 rounded-full bg-green-500 inline-block" /> Easy</span>
        <span className="flex items-center gap-1"><span className="w-3 h-3 rounded-full bg-yellow-500 inline-block" /> Medium</span>
        <span className="flex items-center gap-1"><span className="w-3 h-3 rounded-full bg-red-500 inline-block" /> Hard</span>
        <span className="flex items-center gap-1"><span className="w-3 h-3 rounded bg-purple-500 inline-block" /> Assignment</span>
        <span className="flex items-center gap-1"><span className="w-3 h-3 rounded bg-orange-500 inline-block" /> Quiz</span>
      </div>

      {/* Filter */}
      <div className="flex gap-2">
        {(["all", "assignment", "quiz"] as const).map((f) => (
          <button
            key={f}
            onClick={() => setFilter(f)}
            className={`text-sm px-3 py-1 rounded-full border ${
              filter === f
                ? "bg-blue-600 text-white border-blue-600"
                : "border-gray-300 dark:border-slate-600 text-gray-600 dark:text-slate-400 hover:bg-gray-50 dark:hover:bg-slate-800"
            }`}
          >
            {f === "all" ? "All" : f.charAt(0).toUpperCase() + f.slice(1) + "s"}
          </button>
        ))}
      </div>

      {filtered.length === 0 ? (
        <div className="text-center py-12 text-gray-400 dark:text-slate-500">No assessment data yet.</div>
      ) : (
        <>
          {/* Performance trend line chart */}
          <div className="bg-white dark:bg-slate-800 border border-gray-200 dark:border-slate-700 rounded-lg p-4">
            <h2 className="text-base font-semibold text-gray-800 dark:text-slate-200 mb-3">
              Score Trend (Class Average / Max / Min)
            </h2>
            <div style={{ height: 280 }}>
              <Line data={lineData} options={chartOptions} />
            </div>
          </div>

          {/* Submission rate bar chart */}
          <div className="bg-white dark:bg-slate-800 border border-gray-200 dark:border-slate-700 rounded-lg p-4">
            <h2 className="text-base font-semibold text-gray-800 dark:text-slate-200 mb-3">
              Submission Rate per Assessment
            </h2>
            <div style={{ height: 240 }}>
              <Bar
                data={barData}
                options={{
                  responsive: true,
                  maintainAspectRatio: false,
                  plugins: { legend: { display: false } },
                  scales: { y: { min: 0, max: 100, ticks: { callback: (v: any) => `${v}%` } } },
                }}
              />
            </div>
          </div>

          {/* Assessment detail table */}
          <div className="bg-white dark:bg-slate-800 border border-gray-200 dark:border-slate-700 rounded-lg overflow-hidden">
            <div className="px-4 py-3 border-b border-gray-200 dark:border-slate-700">
              <h2 className="font-semibold text-gray-800 dark:text-slate-200">Assessment Breakdown</h2>
            </div>
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead className="bg-gray-50 dark:bg-slate-900">
                  <tr>
                    <th className="px-4 py-2 text-left font-medium text-gray-600 dark:text-slate-400">Title</th>
                    <th className="px-4 py-2 text-center font-medium text-gray-600 dark:text-slate-400">Type</th>
                    <th className="px-4 py-2 text-center font-medium text-gray-600 dark:text-slate-400">Difficulty</th>
                    <th className="px-4 py-2 text-right font-medium text-gray-600 dark:text-slate-400">Submissions</th>
                    <th className="px-4 py-2 text-right font-medium text-gray-600 dark:text-slate-400">Graded</th>
                    <th className="px-4 py-2 text-right font-medium text-gray-600 dark:text-slate-400">Avg %</th>
                    <th className="px-4 py-2 text-right font-medium text-gray-600 dark:text-slate-400">Max %</th>
                    <th className="px-4 py-2 text-right font-medium text-gray-600 dark:text-slate-400">Min %</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-gray-100 dark:divide-slate-700">
                  {filtered.map((t) => (
                    <tr key={`${t.type}_${t.id}`} className="hover:bg-gray-50 dark:hover:bg-slate-900/50">
                      <td className="px-4 py-2 font-medium text-gray-800 dark:text-slate-200">{t.title}</td>
                      <td className="px-4 py-2 text-center">
                        <span className={`text-xs px-2 py-0.5 rounded-full font-semibold ${
                          t.type === "assignment"
                            ? "bg-purple-100 text-purple-700 dark:bg-purple-900/30 dark:text-purple-400"
                            : "bg-orange-100 text-orange-700 dark:bg-orange-900/30 dark:text-orange-400"
                        }`}>
                          {t.type}
                        </span>
                      </td>
                      <td className="px-4 py-2 text-center">
                        <span style={{ color: DIFFICULTY_COLOR[t.difficulty ?? "Medium"] }} className="font-medium text-xs">
                          {t.difficulty ?? "—"}
                        </span>
                      </td>
                      <td className="px-4 py-2 text-right text-gray-600 dark:text-slate-400">{t.submissions}</td>
                      <td className="px-4 py-2 text-right text-gray-600 dark:text-slate-400">{t.graded}</td>
                      <td className="px-4 py-2 text-right font-semibold">
                        {t.avg_score_pct !== null ? (
                          <span className={t.avg_score_pct >= 70 ? "text-green-600" : t.avg_score_pct >= 50 ? "text-yellow-600" : "text-red-600"}>
                            {t.avg_score_pct}%
                          </span>
                        ) : <span className="text-gray-400">—</span>}
                      </td>
                      <td className="px-4 py-2 text-right text-green-600 dark:text-green-400">
                        {t.max_score_pct !== null ? `${t.max_score_pct}%` : "—"}
                      </td>
                      <td className="px-4 py-2 text-right text-red-600 dark:text-red-400">
                        {t.min_score_pct !== null ? `${t.min_score_pct}%` : "—"}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </>
      )}
    </div>
  );
}

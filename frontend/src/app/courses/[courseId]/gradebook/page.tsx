"use client";

import { useEffect, useState, useRef } from "react";
import { useParams, useRouter } from "next/navigation";
import { fetchGradebook, GradebookData, GradebookColumn, fetchQuizPlagiarismReport, QuizPlagiarismReport } from "@/lib/api";

function cellColor(pct: number | null): string {
  if (pct === null) return "bg-gray-50  text-gray-500";
  if (pct >= 80) return "bg-green-50  text-green-700 ";
  if (pct >= 60) return "bg-yellow-50  text-yellow-700 ";
  return "bg-red-50  text-red-700 ";
}

export default function GradebookPage() {
  const params = useParams();
  const router = useRouter();
  const courseId = parseInt(params.courseId as string);

  const [data, setData] = useState<GradebookData | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [plagReport, setPlagReport] = useState<QuizPlagiarismReport | null>(null);
  const [plagLoading, setPlagLoading] = useState(false);
  const [selectedQuizCol, setSelectedQuizCol] = useState<GradebookColumn | null>(null);

  useEffect(() => {
    (async () => {
      try {
        setLoading(true);
        const gb = await fetchGradebook(courseId);
        setData(gb);
      } catch (e: any) {
        setError(e.message || "Failed to load gradebook");
      } finally {
        setLoading(false);
      }
    })();
  }, [courseId]);

  const exportCSV = () => {
    if (!data) return;
    const headers = ["Student", "Email", ...data.columns.map((c) => `${c.title} (/${c.total_marks})`), "Overall %"];
    const rows = data.rows.map((r) => [
      r.student.name,
      r.student.email,
      ...data.columns.map((c) => {
        const g = r.grades[c.id];
        return g?.score !== null && g?.score !== undefined ? g.score.toString() : "—";
      }),
      r.overall_pct !== null ? `${r.overall_pct}%` : "—",
    ]);
    const csv = [headers, ...rows].map((row) => row.map((v) => `"${v}"`).join(",")).join("\n");
    const blob = new Blob([csv], { type: "text/csv" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `gradebook_course_${courseId}.csv`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const runPlagiarismCheck = async (col: GradebookColumn) => {
    if (col.type !== "quiz") return;
    const quizId = parseInt(col.id.replace("q_", ""));
    setPlagLoading(true);
    setSelectedQuizCol(col);
    setPlagReport(null);
    try {
      const report = await fetchQuizPlagiarismReport(quizId, 0.75);
      setPlagReport(report);
    } catch (e: any) {
      alert(e.message || "Plagiarism check failed");
    } finally {
      setPlagLoading(false);
    }
  };

  if (loading) {
    return (
      <div className="flex items-center justify-center h-64">
        <div className="text-gray-500 ">Loading gradebook…</div>
      </div>
    );
  }

  if (error) {
    return (
      <div className="p-6 text-red-600 ">{error}</div>
    );
  }

  if (!data) return null;

  const assignmentCols = data.columns.filter((c) => c.type === "assignment");
  const quizCols = data.columns.filter((c) => c.type === "quiz");

  return (
    <div className="p-4 md:p-6 space-y-6">
      {/* Header */}
      <div className="flex items-center justify-between flex-wrap gap-3">
        <div>
          <button
            onClick={() => router.back()}
            className="text-sm text-blue-600  hover:underline mb-1 block"
          >
            ← Back to Course
          </button>
          <h1 className="text-2xl font-bold text-gray-800 ">Gradebook</h1>
          <p className="text-sm text-gray-500 ">
            {data.rows.length} students · {data.columns.length} assessments
          </p>
        </div>
        <button
          onClick={exportCSV}
          className="bg-green-600 hover:bg-green-700 text-white text-sm px-4 py-2 rounded shadow"
        >
          Export CSV
        </button>
      </div>

      {/* Summary cards */}
      <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
        <div className="bg-white  rounded-lg border border-gray-200  p-3 text-center">
          <div className="text-2xl font-bold text-blue-600">{data.rows.length}</div>
          <div className="text-xs text-gray-500 ">Students</div>
        </div>
        <div className="bg-white  rounded-lg border border-gray-200  p-3 text-center">
          <div className="text-2xl font-bold text-purple-600">{assignmentCols.length}</div>
          <div className="text-xs text-gray-500 ">Assignments</div>
        </div>
        <div className="bg-white  rounded-lg border border-gray-200  p-3 text-center">
          <div className="text-2xl font-bold text-orange-600">{quizCols.length}</div>
          <div className="text-xs text-gray-500 ">Quizzes</div>
        </div>
        <div className="bg-white  rounded-lg border border-gray-200  p-3 text-center">
          <div className="text-2xl font-bold text-green-600">
            {data.rows.length > 0
              ? Math.round(data.rows.filter((r) => r.overall_pct !== null).reduce((s, r) => s + (r.overall_pct ?? 0), 0) / Math.max(data.rows.filter((r) => r.overall_pct !== null).length, 1))
              : 0}%
          </div>
          <div className="text-xs text-gray-500 ">Class Avg</div>
        </div>
      </div>

      {/* Grade Table */}
      <div className="bg-white  rounded-lg border border-gray-200  overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead className="bg-gray-50 ">
              <tr>
                <th className="px-4 py-3 text-left font-semibold text-gray-700  sticky left-0 bg-gray-50  z-10 min-w-[180px]">
                  Student
                </th>
                {data.columns.map((col) => (
                  <th key={col.id} className="px-3 py-3 text-center font-medium text-gray-600  min-w-[110px]">
                    <div className="flex flex-col items-center gap-1">
                      <span className={`text-xs px-1.5 py-0.5 rounded font-semibold ${col.type === "assignment" ? "bg-purple-100 text-purple-700  " : "bg-orange-100 text-orange-700  "}`}>
                        {col.type === "assignment" ? "A" : "Q"}
                      </span>
                      <span className="text-xs leading-tight text-center max-w-[100px]">{col.title}</span>
                      {col.difficulty && (
                        <span className="text-xs text-gray-500 ">{col.difficulty}</span>
                      )}
                      <span className="text-xs text-gray-500">/{col.total_marks}</span>
                      {col.type === "quiz" && (
                        <button
                          onClick={() => runPlagiarismCheck(col)}
                          className="text-xs text-blue-600  hover:underline"
                        >
                          Collusion check
                        </button>
                      )}
                    </div>
                  </th>
                ))}
                <th className="px-4 py-3 text-center font-semibold text-gray-700  min-w-[80px]">Overall</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-gray-100 ">
              {data.rows.length === 0 ? (
                <tr>
                  <td colSpan={data.columns.length + 2} className="px-4 py-8 text-center text-gray-500 ">
                    No students enrolled.
                  </td>
                </tr>
              ) : (
                data.rows.map((row) => (
                  <tr key={row.student.id} className="hover:bg-gray-50 ">
                    <td className="px-4 py-2 sticky left-0 bg-white  hover:bg-gray-50  z-10">
                      <div className="font-medium text-gray-800 ">{row.student.name}</div>
                      <div className="text-xs text-gray-500 ">{row.student.email}</div>
                    </td>
                    {data.columns.map((col) => {
                      const g = row.grades[col.id];
                      return (
                        <td key={col.id} className={`px-3 py-2 text-center ${cellColor(g?.pct ?? null)}`}>
                          {g?.submitted ? (
                            g.score !== null && g.score !== undefined ? (
                              <div>
                                <div className="font-semibold">{g.score}</div>
                                <div className="text-xs opacity-75">{g.pct}%</div>
                              </div>
                            ) : (
                              <span className="text-xs italic">Submitted</span>
                            )
                          ) : (
                            <span className="text-gray-300 ">—</span>
                          )}
                        </td>
                      );
                    })}
                    <td className={`px-4 py-2 text-center font-bold ${cellColor(row.overall_pct)}`}>
                      {row.overall_pct !== null ? `${row.overall_pct}%` : "—"}
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* Plagiarism Report Panel */}
      {(plagLoading || plagReport) && (
        <div className="bg-white  border border-gray-200  rounded-lg p-4">
          <h2 className="text-lg font-semibold text-gray-800  mb-2">
            Collusion Report — {selectedQuizCol?.title}
          </h2>
          {plagLoading && <p className="text-gray-500 ">Analysing answer patterns…</p>}
          {plagReport && (
            <>
              <p className="text-sm text-gray-500  mb-3">
                {plagReport.total_submissions} submissions · {plagReport.total_questions} questions · threshold {plagReport.threshold_pct}%
              </p>
              {plagReport.flagged_pairs.length === 0 ? (
                <div className="text-green-600  font-medium">No suspicious pairs found.</div>
              ) : (
                <table className="w-full text-sm">
                  <thead className="bg-gray-50 ">
                    <tr>
                      <th className="px-3 py-2 text-left text-gray-600 ">Student A (ID)</th>
                      <th className="px-3 py-2 text-left text-gray-600 ">Student B (ID)</th>
                      <th className="px-3 py-2 text-right text-gray-600 ">Similarity</th>
                      <th className="px-3 py-2 text-right text-gray-600 ">Matching / Compared</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-gray-100 ">
                    {plagReport.flagged_pairs.map((pair, i) => (
                      <tr key={i} className={pair.similarity >= 90 ? "bg-red-50 " : "bg-yellow-50 "}>
                        <td className="px-3 py-2 text-gray-700 ">#{pair.student_a}</td>
                        <td className="px-3 py-2 text-gray-700 ">#{pair.student_b}</td>
                        <td className="px-3 py-2 text-right font-bold text-red-600 ">{pair.similarity}%</td>
                        <td className="px-3 py-2 text-right text-gray-500 ">{pair.matching_answers}/{pair.total_compared}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
            </>
          )}
        </div>
      )}
    </div>
  );
}

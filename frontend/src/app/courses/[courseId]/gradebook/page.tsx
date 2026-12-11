"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { useParams } from "next/navigation";
import SectionMain from "../../../_components/Section/Main";
import Button from "../../../_components/Button";
import EmptyState from "../../../_components/EmptyState";
import StatStrip from "../../../_components/StatStrip";
import { SkeletonRows } from "../../../_components/Skeleton";
import StatusChip from "../_components/StatusChip";
import {
  ApiError,
  GradebookColumn,
  GradebookData,
  QuizPlagiarismReport,
  fetchGradebook,
  fetchQuizPlagiarismReport,
} from "@/lib/api";

function cellTone(pct: number | null): string {
  if (pct === null) return "";
  if (pct >= 80) return "bg-green-50 text-green-900";
  if (pct >= 60) return "bg-yellow-50 text-yellow-900";
  return "bg-red-50 text-red-900";
}

/** Column titles usually start with the course name ("Matric Physics: Quiz 1"); drop a prefix every column shares. */
function sharedPrefix(titles: string[]): string {
  if (titles.length < 2) return "";
  const first = titles[0].split(": ")[0];
  return first && titles.every((t) => t.startsWith(`${first}: `)) ? `${first}: ` : "";
}

export default function GradebookPage() {
  const params = useParams();
  const courseId = parseInt(params.courseId as string);

  const [data, setData] = useState<GradebookData | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [report, setReport] = useState<QuizPlagiarismReport | null>(null);
  const [checking, setChecking] = useState<GradebookColumn | null>(null);
  const [checkError, setCheckError] = useState<string | null>(null);
  const [reportFor, setReportFor] = useState<GradebookColumn | null>(null);

  useEffect(() => {
    fetchGradebook(courseId)
      .then(setData)
      .catch((e) => setError(e instanceof ApiError ? e.message : "Couldn't load the gradebook."));
  }, [courseId]);

  function exportCSV() {
    if (!data) return;
    const q = (v: string | number) => `"${String(v).replace(/"/g, '""')}"`;
    const headers = ["Student", "Email", ...data.columns.map((c) => `${c.title} (/${c.total_marks})`), "Overall %"];
    const rows = data.rows.map((r) => [
      r.student.name,
      r.student.email,
      ...data.columns.map((c) => {
        const g = r.grades[c.id];
        return g?.score !== null && g?.score !== undefined ? g.score : "";
      }),
      r.overall_pct !== null ? r.overall_pct : "",
    ]);
    const csv = [headers, ...rows].map((row) => row.map(q).join(",")).join("\n");
    const url = URL.createObjectURL(new Blob([csv], { type: "text/csv" }));
    const a = document.createElement("a");
    a.href = url;
    a.download = `gradebook_course_${courseId}.csv`;
    a.click();
    URL.revokeObjectURL(url);
  }

  async function runCollusionCheck(col: GradebookColumn) {
    if (col.type !== "quiz") return;
    setChecking(col);
    setReportFor(col);
    setReport(null);
    setCheckError(null);
    try {
      setReport(await fetchQuizPlagiarismReport(parseInt(col.id.replace("q_", "")), 0.75));
    } catch (e) {
      setCheckError(e instanceof ApiError ? e.message : "The collusion check failed.");
    } finally {
      setChecking(null);
    }
  }

  const header = (
    <div className="mb-6">
      <Link href={`/courses/${courseId}?tab=insights`} className="text-sm font-semibold text-blue-700 underline">← Back to the course</Link>
      <div className="mt-2 flex flex-wrap items-end justify-between gap-3">
        <h1 className="text-3xl font-semibold">Gradebook</h1>
        {data && data.rows.length > 0 && <Button label="Export CSV" color="white" small onClick={exportCSV} />}
      </div>
    </div>
  );

  if (error) return <SectionMain>{header}<p role="alert" className="rounded border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-900">{error}</p></SectionMain>;
  if (!data) return <SectionMain>{header}<SkeletonRows rows={6} /></SectionMain>;

  const prefix = sharedPrefix(data.columns.map((c) => c.title));
  const shortTitle = (t: string) => (prefix && t.startsWith(prefix) ? t.slice(prefix.length) : t);
  const withScore = data.rows.filter((r) => r.overall_pct !== null);
  const classAvg = withScore.length ? Math.round(withScore.reduce((s, r) => s + (r.overall_pct ?? 0), 0) / withScore.length) : null;

  return (
    <SectionMain>
      {header}
      <StatStrip
        stats={[
          { label: "Students", value: data.rows.length },
          { label: "Assignments", value: data.columns.filter((c) => c.type === "assignment").length },
          { label: "Quizzes", value: data.columns.filter((c) => c.type === "quiz").length },
          { label: "Class average", value: classAvg !== null ? `${classAvg}%` : "—", hint: classAvg === null ? "Nothing marked yet" : undefined },
        ]}
      />

      {data.rows.length === 0 || data.columns.length === 0 ? (
        <EmptyState title={data.rows.length === 0 ? "No students enrolled yet" : "Nothing to grade yet"}>
          {data.rows.length === 0 ? "Grades appear here once students are enrolled and have work." : "Publish an assignment or quiz and marks will build up here."}
        </EmptyState>
      ) : (
        <div className="overflow-x-auto rounded-lg border border-gray-200 bg-white">
          <table className="w-full text-sm [&_tr]:table-row! [&_td]:table-cell! [&_thead]:table-header-group! [&_tr]:border-0!">
            <thead>
              <tr>
                <th scope="col" className="sticky left-0 z-10 min-w-48 bg-white px-4 py-3 text-left">Student</th>
                {data.columns.map((col) => (
                  <th key={col.id} scope="col" className="min-w-28 px-3 py-3 text-center align-bottom">
                    <span className="block text-xs font-normal normal-case text-gray-700">{col.type === "assignment" ? "Assignment" : "Quiz"}{col.difficulty ? ` · ${col.difficulty}` : ""}</span>
                    <span className="block max-w-32 text-sm normal-case leading-tight text-ink" title={col.title}>{shortTitle(col.title)}</span>
                    <span className="block text-xs font-normal normal-case text-gray-700">out of {col.total_marks}</span>
                    {col.type === "quiz" && (
                      <button type="button" onClick={() => runCollusionCheck(col)} disabled={checking?.id === col.id} className="mt-1 min-h-8 text-xs font-semibold normal-case text-blue-700 underline">
                        {checking?.id === col.id ? "Checking…" : "Check for collusion"}
                      </button>
                    )}
                  </th>
                ))}
                <th scope="col" className="min-w-24 px-4 py-3 text-center">Overall</th>
              </tr>
            </thead>
            <tbody>
              {data.rows.map((row) => (
                <tr key={row.student.id}>
                  <th scope="row" className="sticky left-0 z-10 bg-white px-4 py-2 text-left font-normal">
                    <span className="block font-medium">{row.student.name}</span>
                    <span className="block text-xs text-gray-700">{row.student.email}</span>
                  </th>
                  {data.columns.map((col) => {
                    const g = row.grades[col.id];
                    return (
                      <td key={col.id} className={`px-3 py-2 text-center tabular-nums ${cellTone(g?.pct ?? null)}`}>
                        {g?.submitted ? (
                          g.score !== null && g.score !== undefined ? (
                            <><span className="font-semibold">{g.score}</span><span className="block text-xs">{g.pct}%</span></>
                          ) : (
                            <span className="text-xs">Awaiting mark</span>
                          )
                        ) : (
                          <span className="text-gray-700" aria-label="Not submitted">—</span>
                        )}
                      </td>
                    );
                  })}
                  <td className={`px-4 py-2 text-center font-semibold tabular-nums ${cellTone(row.overall_pct)}`}>{row.overall_pct !== null ? `${row.overall_pct}%` : "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {reportFor && (
        <section className="mt-8" aria-labelledby="collusion-h" aria-live="polite">
          <h2 id="collusion-h" className="text-xl font-semibold">Collusion check: {reportFor.title}</h2>
          {checking && <p className="mt-2 text-sm text-gray-700">Comparing answer patterns…</p>}
          {checkError && <p role="alert" className="mt-2 rounded border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-900">{checkError}</p>}
          {report && (
            <>
              <p className="mt-1 text-sm text-gray-700">
                {report.total_submissions} submissions, {report.total_questions} questions. Pairs of students whose answers match at least {report.threshold_pct}% are listed. A match is a reason to look, not proof.
              </p>
              {report.flagged_pairs.length === 0 ? (
                <p className="mt-3"><StatusChip tone="success">No suspicious pairs found</StatusChip></p>
              ) : (
                <div className="mt-3 overflow-x-auto rounded-lg border border-gray-200 bg-white">
                  <table className="w-full text-sm">
                    <thead>
                      <tr>
                        <th className="px-3 py-2 text-left">Student A</th>
                        <th className="px-3 py-2 text-left">Student B</th>
                        <th className="px-3 py-2 text-right">Answers matching</th>
                        <th className="px-3 py-2 text-right">Similarity</th>
                      </tr>
                    </thead>
                    <tbody>
                      {report.flagged_pairs.map((pair, i) => (
                        <tr key={i}>
                          <td data-label="Student A" className="px-3 py-2">#{pair.student_a}</td>
                          <td data-label="Student B" className="px-3 py-2">#{pair.student_b}</td>
                          <td data-label="Answers matching" className="px-3 py-2 text-right tabular-nums">{pair.matching_answers} of {pair.total_compared}</td>
                          <td data-label="Similarity" className={`px-3 py-2 text-right font-semibold tabular-nums ${pair.similarity >= 90 ? "text-red-800" : "text-yellow-900"}`}>{pair.similarity}%</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </>
          )}
        </section>
      )}
    </SectionMain>
  );
}

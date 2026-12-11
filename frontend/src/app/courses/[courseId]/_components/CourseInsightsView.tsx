"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { ApiError, fetchCourseInsights, type CourseInsights, type InsightRange } from "@/lib/api";
import EmptyState from "../../../_components/EmptyState";
import Meter from "../../../_components/Meter";
import RangeTabs from "../../../_components/RangeTabs";
import StatStrip from "../../../_components/StatStrip";
import { SkeletonRows } from "../../../_components/Skeleton";
import { FlatBar, FlatLine, PALETTE, shortDate } from "../../../_components/charts";
import { plural } from "../../../_lib/schedule";
import { formatDate, relativeTime } from "../../../_lib/dates";

const REASON_LABEL: Record<string, string> = {
  LOW_AVERAGE: "Low marks",
  MISSING_WORK: "Missing work",
  INACTIVE: "Not active lately",
};

function pct(v: number | null | undefined) {
  return v === null || v === undefined ? "—" : `${Math.round(v * 10) / 10}%`;
}

function H3({ id, children }: { id: string; children: React.ReactNode }) {
  return <h3 id={id} className="mb-1 font-serif text-lg font-semibold text-ink">{children}</h3>;
}

/** Teacher/admin view of one course: how the class is doing, who needs a check-in, what the tutor is asked. */
export default function CourseInsightsView({ courseId }: { courseId: number }) {
  const [range, setRange] = useState<InsightRange>("30d");
  const [data, setData] = useState<CourseInsights | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  const load = useCallback(() => {
    setLoading(true);
    setError(null);
    fetchCourseInsights(courseId, range)
      .then(setData)
      .catch((e) => setError(e instanceof ApiError ? e.message : "Couldn't load the insights."))
      .finally(() => setLoading(false));
  }, [courseId, range]);

  useEffect(load, [load]);

  if (error)
    return (
      <div role="alert" className="rounded-lg border border-red-200 bg-red-50 p-4 text-sm text-red-900">
        <p>{error}</p>
        <button type="button" onClick={load} className="mt-2 min-h-11 rounded-md border border-red-300 bg-white px-3 font-medium hover:bg-red-100 sm:min-h-9">Try again</button>
      </div>
    );
  if (!data) return <SkeletonRows rows={6} />;

  const g = data.grade_distribution;
  const hasMarks = g.graded_students > 0;
  const submittedTotal = data.assignments.reduce((a, x) => a + x.submitted, 0);
  const tutor = data.tutor;

  return (
    <div className={`flex flex-col gap-10 ${loading ? "opacity-60" : ""}`} aria-busy={loading}>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="text-sm text-gray-700">
          Updated {relativeTime(data.generated_at)}.
          {data.drafts_hidden > 0 && <> {plural(data.drafts_hidden, "unpublished draft")} not counted.</>}
        </p>
        <RangeTabs value={range} onChange={setRange} />
      </div>

      <StatStrip
        className="mb-0"
        stats={[
          { label: "Students", value: data.course.enrolled },
          { label: "Class average", value: pct(g.average_pct), hint: g.median_pct !== null ? `median ${pct(g.median_pct)}` : "no marks yet" },
          { label: "Students to check in on", value: data.at_risk.length },
          { label: "Similarity flags", value: data.plagiarism.flagged_submissions, hint: data.plagiarism.assignments_checked ? `${plural(data.plagiarism.assignments_checked, "assignment")} checked` : "no assignment checks on" },
        ]}
      />

      <section aria-labelledby="dist-h">
        <H3 id="dist-h">How marks are spread</H3>
        {hasMarks ? (
          <>
            <p className="mb-3 text-sm text-gray-700">Each student&rsquo;s average across marked work. {plural(g.graded_students, "student")} so far.</p>
            <FlatBar
              label={`Number of students in each average band. Class average ${pct(g.average_pct)}.`}
              height={220}
              step={undefined}
              data={{ labels: g.buckets.map((b) => b.label), datasets: [{ label: "Students", data: g.buckets.map((b) => b.count), backgroundColor: g.buckets.map((b) => (b.max_pct <= 50 ? PALETTE.brick : b.max_pct <= 60 ? PALETTE.ochre : PALETTE.accent)), borderRadius: 1 }] }}
              options={{ scales: { y: { min: 0, ticks: { precision: 0 } } } } as never}
            />
          </>
        ) : (
          <EmptyState title="No marks yet">Once work is marked, the spread of students&rsquo; averages shows up here.</EmptyState>
        )}
      </section>

      <section aria-labelledby="risk-h">
        <H3 id="risk-h">Students to check in on</H3>
        <p className="mb-3 text-sm text-gray-700">A prompt, not a verdict: low marks (under 50% over at least two marked items), two or more missed deadlines, or nothing recorded in two weeks.</p>
        {data.at_risk.length === 0 ? (
          <EmptyState title="No one stands out">No student currently meets these checks.</EmptyState>
        ) : (
          <div className="overflow-x-auto">
            <table>
              <thead>
                <tr><th>Student</th><th className="lg:text-right">Average</th><th className="lg:text-right">Missed</th><th>Last active</th><th>Why</th></tr>
              </thead>
              <tbody>
                {data.at_risk.map((s) => (
                  <tr key={s.student_id}>
                    <td data-label="Student"><span className="font-medium text-ink">{s.name}</span><span className="block text-xs text-gray-700">{s.email}</span></td>
                    <td data-label="Average" className="tabular-nums lg:text-right">{pct(s.average_pct)}</td>
                    <td data-label="Missed" className="tabular-nums lg:text-right">{s.missing_items}</td>
                    <td data-label="Last active">{s.last_active ? relativeTime(s.last_active) : "Never"}</td>
                    <td data-label="Why">
                      <ul className="space-y-0.5 text-sm">
                        {s.reasons.map((r) => <li key={r.code}><span className="font-semibold">{REASON_LABEL[r.code] ?? r.code}.</span> {r.detail}</li>)}
                      </ul>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      <section aria-labelledby="asg-h">
        <H3 id="asg-h">Assignments</H3>
        {data.assignments.length === 0 ? (
          <EmptyState title="No published assignments">Published assignments appear here with how many students have handed in.</EmptyState>
        ) : (
          <div className="overflow-x-auto">
            <table>
              <thead>
                <tr><th>Assignment</th><th>Due</th><th className="lg:text-right">Handed in</th><th className="lg:text-right">Late</th><th className="lg:text-right">Marked</th><th className="lg:text-right">Average</th><th className="lg:text-right">Similarity</th></tr>
              </thead>
              <tbody>
                {data.assignments.map((a) => (
                  <tr key={a.id}>
                    <td data-label="Assignment"><Link href={`/courses/${courseId}/assignments/${a.id}`} className="font-medium text-ink hover:underline">{a.title}</Link></td>
                    <td data-label="Due" className="whitespace-nowrap">{formatDate(a.deadline)}</td>
                    <td data-label="Handed in" className="lg:text-right">
                      <span className="tabular-nums">{a.submitted} of {a.expected}</span>
                      <Meter value={a.submission_rate_pct} label={`${a.title}: ${Math.round(a.submission_rate_pct)}% handed in`} tone={a.submission_rate_pct < 50 ? "ochre" : "accent"} className="mt-1 hidden lg:block" />
                    </td>
                    <td data-label="Late" className="tabular-nums lg:text-right">{a.late}</td>
                    <td data-label="Marked" className="tabular-nums lg:text-right">{a.graded}</td>
                    <td data-label="Average" className="tabular-nums lg:text-right">{pct(a.average_pct)}</td>
                    <td data-label="Similarity" className="lg:text-right">
                      {!a.plagiarism_checked ? <span className="text-gray-700">Not checked</span> : a.plagiarism_flagged > 0 ? <span className="font-semibold text-red-700">{plural(a.plagiarism_flagged, "flag")}</span> : <span className="text-gray-700">None</span>}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        {submittedTotal > 0 && <p className="mt-2 text-xs text-gray-600">Similarity flags are a reason to read two submissions side by side, not proof of copying.</p>}
      </section>

      <section aria-labelledby="quiz-h">
        <H3 id="quiz-h">Quizzes and the hardest questions</H3>
        {data.quizzes.length === 0 ? (
          <EmptyState title="No published quizzes">Published quizzes appear here with average marks and the questions students find hardest.</EmptyState>
        ) : (
          <>
            <div className="overflow-x-auto">
              <table>
                <thead>
                  <tr><th>Quiz</th><th>Due</th><th className="lg:text-right">Attempted</th><th className="lg:text-right">Average</th></tr>
                </thead>
                <tbody>
                  {data.quizzes.map((q) => (
                    <tr key={q.id}>
                      <td data-label="Quiz"><Link href={`/courses/${courseId}/quizzes/${q.id}`} className="font-medium text-ink hover:underline">{q.title}</Link></td>
                      <td data-label="Due" className="whitespace-nowrap">{formatDate(q.deadline)}</td>
                      <td data-label="Attempted" className="tabular-nums lg:text-right">{q.attempts} of {q.expected}</td>
                      <td data-label="Average" className="tabular-nums lg:text-right">{pct(q.average_pct)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {data.hardest_questions.length > 0 && (
              <div className="mt-5">
                <h4 className="mb-2 text-base font-semibold">Questions students get wrong most</h4>
                <ol className="divide-y divide-gray-200 border-y border-gray-200">
                  {data.hardest_questions.map((q) => (
                    <li key={q.question_id} className="py-3">
                      <p className="text-sm font-medium text-ink">{q.text}</p>
                      <p className="mt-0.5 text-sm text-gray-700">{q.quiz_title} · <strong className="tabular-nums">{pct(q.correct_pct)}</strong> answered correctly by {plural(q.answered, "student")}</p>
                    </li>
                  ))}
                </ol>
              </div>
            )}
          </>
        )}
      </section>

      <section aria-labelledby="eng-h">
        <H3 id="eng-h">Activity over time</H3>
        {data.engagement.length === 0 ? (
          <EmptyState title="No activity recorded in this period" />
        ) : (
          <>
            <p className="mb-3 text-sm text-gray-700">Students active each day, work handed in, and questions asked of the tutor.</p>
            <FlatLine
              label="Daily active students, submissions and tutor questions"
              height={240}
              legend
              data={{
                labels: data.engagement.map((e) => shortDate(e.date)),
                datasets: [
                  { label: "Students active", data: data.engagement.map((e) => e.active_students), borderColor: PALETTE.accent, backgroundColor: PALETTE.accent, borderWidth: 2, pointRadius: 0, pointHoverRadius: 4, tension: 0 },
                  { label: "Work handed in", data: data.engagement.map((e) => e.submissions), borderColor: PALETTE.ochre, backgroundColor: PALETTE.ochre, borderWidth: 2, pointRadius: 0, pointHoverRadius: 4, tension: 0 },
                  { label: "Tutor questions", data: data.engagement.map((e) => e.tutor_questions), borderColor: PALETTE.sienna, backgroundColor: PALETTE.sienna, borderWidth: 2, borderDash: [5, 4], pointRadius: 0, pointHoverRadius: 4, tension: 0 },
                ],
              }}
            />
          </>
        )}
      </section>

      <section aria-labelledby="tutor-h">
        <H3 id="tutor-h">What students ask the tutor</H3>
        {tutor.questions_asked === 0 ? (
          <EmptyState title="No tutor questions in this period">When students ask the AI tutor about this course, you will see how often it could answer from your material.</EmptyState>
        ) : (
          <>
            <StatStrip
              className="mb-3"
              stats={[
                { label: "Questions asked", value: tutor.questions_asked },
                { label: "Answered from your material", value: tutor.answered_from_material },
                { label: "Not in the material", value: tutor.without_material_sources, hint: "includes off-topic questions" },
              ]}
            />
            {tutor.answered_from_material_pct !== null && (
              <div className="mb-4 flex items-center gap-3">
                <Meter value={tutor.answered_from_material_pct} label={`${Math.round(tutor.answered_from_material_pct)}% of questions answered from course material`} tone={tutor.answered_from_material_pct < 50 ? "ochre" : "accent"} />
                <span className="w-36 shrink-0 whitespace-nowrap text-right text-sm text-gray-800">{Math.round(tutor.answered_from_material_pct)}% from material</span>
              </div>
            )}
            {tutor.top_unanswered.length > 0 ? (
              <>
                <h4 className="mb-1 text-base font-semibold">Topics to add material for</h4>
                <p className="mb-2 text-sm text-gray-700">Questions the tutor couldn&rsquo;t answer from your uploads, most asked first. Names are never shown. Upload a PDF that covers these and the tutor will use it.</p>
                <ol className="divide-y divide-gray-200 border-y border-gray-200">
                  {tutor.top_unanswered.map((q) => (
                    <li key={q.question} className="flex items-baseline justify-between gap-4 py-2.5 text-sm">
                      <span className="text-ink">{q.question}</span>
                      <span className="shrink-0 tabular-nums text-gray-700">asked {q.times_asked}×</span>
                    </li>
                  ))}
                </ol>
              </>
            ) : (
              <p className="text-sm text-gray-700">Every question in this period was answered from your material.</p>
            )}
            {tutor.note && <p className="mt-3 text-xs text-gray-600">{tutor.note}</p>}
          </>
        )}
      </section>
    </div>
  );
}

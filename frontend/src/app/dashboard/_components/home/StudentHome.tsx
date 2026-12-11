"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import SectionMain from "../../../_components/Section/Main";
import SectionTitleLineWithButton from "../../../_components/Section/TitleLineWithButton";
import StatStrip from "../../../_components/StatStrip";
import EmptyState from "../../../_components/EmptyState";
import Meter from "../../../_components/Meter";
import DayLoad from "../../../_components/DayLoad";
import Button from "../../../_components/Button";
import { FlatLine, PALETTE, shortDate } from "../../../_components/charts";
import { PageSkeleton } from "../../../_components/Skeleton";
import { ApiError, fetchMyCourses, fetchMyInsights, type Course, type MyInsights, type User } from "@/lib/api";
import { plural, todayAbbrev, weekdayCounts } from "../../../_lib/schedule";
import { formatDate } from "../../../_lib/dates";
import { HomeSection, LoadError, TextLink, daysPhrase, pctText } from "./parts";

const STANDING_TEXT: Record<string, string> = {
  above: "You are above the class average.",
  near: "You are close to the class average.",
  below: "A little below the class average right now. The tutor can help with topics you find hard.",
};

function itemHref(kind: string, courseId: number, id: number) {
  return kind === "quiz" ? `/courses/${courseId}/quizzes/${id}` : `/courses/${courseId}/assignments/${id}`;
}

export default function StudentHome({ user }: { user: User }) {
  const [data, setData] = useState<MyInsights | null>(null);
  const [courses, setCourses] = useState<Course[]>([]);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(() => {
    setError(null);
    fetchMyInsights()
      .then(setData)
      .catch((e) => setError(e instanceof ApiError ? e.message : "Couldn't load your progress."));
    fetchMyCourses(1, 50)
      .then((rcs) => setCourses(rcs.filter((rc) => rc.course?.is_active).map((rc) => rc.course as Course)))
      .catch(() => undefined);
  }, []);

  useEffect(load, [load]);

  if (!data && !error) return <PageSkeleton />;

  const s = data?.summary;
  return (
    <SectionMain>
      <SectionTitleLineWithButton title="Home" description={`Welcome back, ${user.first_name || user.email}.`} main />
      {error && <LoadError message={error} onRetry={load} />}

      {data && s && (
        <div className="flex flex-col gap-8">
          <StatStrip
            className="mb-0"
            stats={[
              { label: "Overall average", value: pctText(s.overall_average_pct), hint: s.graded ? `from ${plural(s.graded, "marked item")}` : "no marks yet" },
              { label: "Handed in", value: s.submitted },
              { label: "Overdue", value: s.overdue, hint: s.overdue ? "needs your attention" : "all caught up" },
              { label: "Courses", value: s.courses },
            ]}
          />

          <div className="grid gap-x-10 gap-y-8 lg:grid-cols-2">
            <HomeSection id="attn-h" title="Needs attention">
              {data.needs_attention.length === 0 ? (
                <p className="py-4 text-sm text-gray-700">Nothing overdue and no low marks. Nice work.</p>
              ) : (
                <ul className="divide-y divide-gray-200">
                  {data.needs_attention.map((n) => (
                    <li key={`${n.kind}-${n.id}-${n.reason}`}>
                      <Link href={itemHref(n.kind, n.course_id, n.id)} className="block min-h-11 py-2.5 hover:bg-gray-100">
                        <span className="flex items-baseline justify-between gap-3">
                          <span className="font-medium text-ink">{n.title}</span>
                          <span className={`shrink-0 text-xs font-semibold ${n.reason === "overdue" ? "text-red-700" : "text-yellow-800"}`}>{n.reason === "overdue" ? "Overdue" : "Low mark"}</span>
                        </span>
                        <span className="block text-sm text-gray-700">{n.course} · {n.detail}</span>
                      </Link>
                    </li>
                  ))}
                </ul>
              )}
            </HomeSection>

            <HomeSection id="soon-h" title="Coming up">
              {data.upcoming.length === 0 ? (
                <p className="py-4 text-sm text-gray-700">Nothing due soon.</p>
              ) : (
                <ul className="divide-y divide-gray-200">
                  {data.upcoming.map((u) => (
                    <li key={`${u.kind}-${u.id}`}>
                      <Link href={itemHref(u.kind, u.course_id, u.id)} className="flex min-h-11 items-baseline justify-between gap-3 py-2.5 hover:bg-gray-100">
                        <span className="min-w-0">
                          <span className="block truncate font-medium text-ink">{u.title}</span>
                          <span className="block truncate text-xs text-gray-700">{u.kind === "quiz" ? "Quiz" : "Assignment"} · {u.course}</span>
                        </span>
                        <span className={`shrink-0 text-sm ${u.days_left <= 1 ? "font-semibold text-yellow-800" : "text-gray-800"}`}>{daysPhrase(Math.floor(u.days_left))}<span className="block text-xs font-normal text-gray-700">{formatDate(u.deadline)}</span></span>
                      </Link>
                    </li>
                  ))}
                </ul>
              )}
            </HomeSection>
          </div>

          <HomeSection id="progress-h" title="Your courses" action={<TextLink href="/courses">All courses</TextLink>}>
            {data.courses.length === 0 ? (
              <EmptyState title="You are not enrolled in any course yet" action={<Button href="/dashboard/student/registration" label="Join a course" color="info" />}>
                Courses you join show up here with your marks and what is due.
              </EmptyState>
            ) : (
              <ul className="divide-y divide-gray-200">
                {data.courses.map((c) => (
                  <li key={c.course_id} className="py-3">
                    <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
                      <Link href={`/courses/${c.course_id}`} className="font-medium text-ink hover:underline">{c.name}</Link>
                      <span className="text-sm tabular-nums text-gray-800">
                        {c.average_pct === null ? "No marks yet" : <>Your average <strong>{pctText(c.average_pct)}</strong></>}
                      </span>
                    </div>
                    <div className="mt-1.5 flex items-center gap-3">
                      <Meter value={c.average_pct ?? 0} label={c.average_pct === null ? `${c.name}: no marks yet` : `${c.name}: your average is ${pctText(c.average_pct)}`} tone={c.average_pct === null ? "umber" : c.average_pct >= 60 ? "accent" : "ochre"} />
                    </div>
                    <p className="mt-1 text-sm text-gray-700">
                      {c.teacher_name ? `${c.teacher_name} · ` : ""}{c.submitted} of {c.due_so_far} due so far handed in
                      {c.course_average_pct !== null && c.standing ? <> · Class average {pctText(c.course_average_pct)}. {STANDING_TEXT[c.standing]}</> : c.average_pct !== null ? " · The class average appears once enough marks are in." : ""}
                    </p>
                  </li>
                ))}
              </ul>
            )}
          </HomeSection>

          <div className="grid gap-x-10 gap-y-8 lg:grid-cols-2">
            <HomeSection id="trend-h" title="How your marks are moving">
              {data.trend.length < 2 ? (
                <p className="py-4 text-sm text-gray-700">Your trend shows up after two marked items.</p>
              ) : (
                <FlatLine
                  label="Your mark for each assignment and quiz, oldest to newest"
                  height={240}
                  max={100}
                  formatValue={(v) => `${v}%`}
                  step={25}
                  data={{
                    labels: data.trend.map((t) => shortDate(t.date)),
                    datasets: [{
                      label: "Mark",
                      data: data.trend.map((t) => t.score_pct),
                      borderColor: PALETTE.accent,
                      backgroundColor: PALETTE.accent,
                      pointBackgroundColor: data.trend.map((t) => (t.type === "quiz" ? PALETTE.accent : PALETTE.ochre)),
                      pointBorderColor: PALETTE.paper,
                      pointBorderWidth: 2,
                      pointRadius: 5,
                      borderWidth: 2,
                      tension: 0,
                    }],
                  }}
                  options={{ plugins: { legend: { display: false }, tooltip: { callbacks: { afterLabel: (ctx: { dataIndex: number }) => `${data.trend[ctx.dataIndex].type === "quiz" ? "Quiz" : "Assignment"}: ${data.trend[ctx.dataIndex].title} (${data.trend[ctx.dataIndex].course})` } } } } as never}
                />
              )}
              {data.trend.length >= 2 && (
                <p className="mt-2 flex gap-5 text-sm text-gray-700">
                  <span className="flex items-center gap-2"><span aria-hidden="true" className="inline-block h-2.5 w-2.5 rounded-full bg-blue-600" /> Quiz</span>
                  <span className="flex items-center gap-2"><span aria-hidden="true" className="inline-block h-2.5 w-2.5 rounded-full bg-yellow-600" /> Assignment</span>
                </p>
              )}
            </HomeSection>

            <HomeSection id="week-h" title="This week" action={<TextLink href="/schedule">Full timetable</TextLink>}>
              <DayLoad data={weekdayCounts(courses)} today={todayAbbrev()} />
            </HomeSection>
          </div>
        </div>
      )}
    </SectionMain>
  );
}

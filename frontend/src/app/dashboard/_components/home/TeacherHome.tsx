"use client";

import Link from "next/link";
import { useCallback, useEffect, useMemo, useState } from "react";
import SectionMain from "../../../_components/Section/Main";
import SectionTitleLineWithButton from "../../../_components/Section/TitleLineWithButton";
import StatStrip from "../../../_components/StatStrip";
import EmptyState from "../../../_components/EmptyState";
import { PageSkeleton } from "../../../_components/Skeleton";
import {
  ApiError, fetchCourseInsights, fetchCourses, fetchNotifications,
  type Course, type CourseInsights, type NotificationItem, type User,
} from "@/lib/api";
import { plural, todayAbbrev } from "../../../_lib/schedule";
import { HomeSection, LoadError, TextLink, pctText } from "./parts";

type Row = { course: Course; insights: CourseInsights | null };

const ATTENTION_KINDS = new Set(["needs_grading", "drafts_waiting", "plagiarism_flag"]);

function toGrade(i: CourseInsights | null): number {
  return i ? i.assignments.reduce((a, x) => a + Math.max(0, x.submitted - x.graded), 0) : 0;
}

function averageRate(i: CourseInsights | null): number | null {
  if (!i || i.assignments.length === 0) return null;
  const rates = i.assignments.filter((a) => a.expected > 0).map((a) => a.submission_rate_pct);
  return rates.length ? rates.reduce((a, b) => a + b, 0) / rates.length : null;
}

export default function TeacherHome({ user }: { user: User }) {
  const [rows, setRows] = useState<Row[] | null>(null);
  const [alerts, setAlerts] = useState<NotificationItem[]>([]);
  const [error, setError] = useState<string | null>(null);
  const today = todayAbbrev();

  const load = useCallback(async () => {
    setError(null);
    try {
      const all = await fetchCourses(1, 100);
      const mine = all.items.filter((c) => c.instructor_id === user.id && c.is_active);
      const insights = await Promise.allSettled(mine.map((c) => fetchCourseInsights(c.id, "30d")));
      setRows(mine.map((course, i) => ({ course, insights: insights[i].status === "fulfilled" ? (insights[i] as PromiseFulfilledResult<CourseInsights>).value : null })));
      fetchNotifications(50).then((n) => setAlerts(n.items.filter((x) => ATTENTION_KINDS.has(x.kind)))).catch(() => undefined);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Couldn't load your courses.");
    }
  }, [user.id]);

  useEffect(() => { load(); }, [load]);

  const classesToday = useMemo(
    () =>
      (rows ?? [])
        .flatMap(({ course }) => {
          const slots = course.schedules?.length ? course.schedules : [];
          return slots.filter((s) => s.day === today).map((s) => ({ course, time: s.schedule_time.replace("-", "–"), room: s.room_number }));
        })
        .sort((a, b) => a.time.localeCompare(b.time)),
    [rows, today],
  );

  if (!rows && !error) return <PageSkeleton />;

  const totalStudents = (rows ?? []).reduce((a, r) => a + (r.insights?.course.enrolled ?? r.course.enrolled_count ?? 0), 0);
  const totalToGrade = (rows ?? []).reduce((a, r) => a + toGrade(r.insights), 0);
  const totalAtRisk = (rows ?? []).reduce((a, r) => a + (r.insights?.at_risk.length ?? 0), 0);

  return (
    <SectionMain>
      <SectionTitleLineWithButton title="Home" description={`Welcome back, ${user.first_name || user.email}.`} main />
      {error && <LoadError message={error} onRetry={load} />}

      {rows && (
        <div className="flex flex-col gap-8">
          <StatStrip
            className="mb-0"
            stats={[
              { label: "Courses you teach", value: rows.length },
              { label: "Students", value: totalStudents },
              { label: "To mark", value: totalToGrade, hint: totalToGrade ? "submissions waiting" : undefined },
              { label: "Students to check in on", value: totalAtRisk, hint: "see each course's Insights" },
            ]}
          />

          <div className="grid gap-x-10 gap-y-8 lg:grid-cols-2">
            <HomeSection id="today-h" title={`Today, ${new Date().toLocaleDateString("en-GB", { weekday: "long" })}`} action={<TextLink href="/schedule">Full timetable</TextLink>}>
              {classesToday.length === 0 ? (
                <p className="py-4 text-sm text-gray-700">No classes today.</p>
              ) : (
                <ul className="divide-y divide-gray-200">
                  {classesToday.map((c, i) => (
                    <li key={`${c.course.id}-${i}`}>
                      <Link href={`/courses/${c.course.id}`} className="flex min-h-11 items-baseline justify-between gap-3 py-2.5 hover:bg-gray-100">
                        <span className="font-medium text-ink">{c.course.name}</span>
                        <span className="shrink-0 text-sm tabular-nums text-gray-800">{c.time}{c.room ? ` · ${c.room}` : ""}</span>
                      </Link>
                    </li>
                  ))}
                </ul>
              )}
            </HomeSection>

            <HomeSection id="attn-h" title="Needs your attention">
              {alerts.length === 0 ? (
                <p className="py-4 text-sm text-gray-700">Nothing is waiting: no submissions to mark, no unpublished AI drafts, no similarity flags.</p>
              ) : (
                <ul className="divide-y divide-gray-200">
                  {alerts.slice(0, 7).map((n) => (
                    <li key={n.id}>
                      <Link href={n.href_hint ?? (n.course_id ? `/courses/${n.course_id}` : "/courses")} className="block min-h-11 py-2.5 hover:bg-gray-100">
                        <span className="block text-sm font-medium text-ink">{n.title}</span>
                        {n.body && <span className="block text-sm text-gray-700">{n.body}</span>}
                      </Link>
                    </li>
                  ))}
                </ul>
              )}
            </HomeSection>
          </div>

          <HomeSection id="courses-h" title="Your courses at a glance" action={<TextLink href="/courses">All courses</TextLink>}>
            {rows.length === 0 ? (
              <EmptyState title="No courses assigned to you yet">An administrator assigns you to a course; it will appear here with its results.</EmptyState>
            ) : (
              <div className="overflow-x-auto">
                <table>
                  <thead>
                    <tr>
                      <th>Course</th>
                      <th className="lg:text-right">Students</th>
                      <th className="lg:text-right">Class average</th>
                      <th className="lg:text-right">Work handed in</th>
                      <th className="lg:text-right">To mark</th>
                      <th className="lg:text-right">Check in on</th>
                    </tr>
                  </thead>
                  <tbody>
                    {rows.map(({ course, insights }) => {
                      const rate = averageRate(insights);
                      const atRisk = insights?.at_risk.length ?? 0;
                      const mark = toGrade(insights);
                      return (
                        <tr key={course.id}>
                          <td data-label="Course">
                            <Link href={`/courses/${course.id}`} className="font-medium text-ink hover:underline">{course.name}</Link>
                          </td>
                          <td data-label="Students" className="lg:text-right tabular-nums">{insights?.course.enrolled ?? course.enrolled_count ?? "—"}</td>
                          <td data-label="Class average" className="lg:text-right tabular-nums">{pctText(insights?.grade_distribution.average_pct)}</td>
                          <td data-label="Work handed in" className="lg:text-right tabular-nums">{rate === null ? "—" : `${Math.round(rate)}%`}</td>
                          <td data-label="To mark" className="lg:text-right tabular-nums">{mark}</td>
                          <td data-label="Check in on" className="lg:text-right">
                            {atRisk > 0 ? (
                              <Link href={`/courses/${course.id}?tab=insights`} className="font-semibold text-blue-700 underline">{plural(atRisk, "student")}</Link>
                            ) : (
                              <span className="text-gray-700">{insights ? "No one" : "—"}</span>
                            )}
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            )}
            <p className="mt-2 text-xs text-gray-600">Based on the last 30 days. Open a course&rsquo;s Insights tab for grade spread, hardest questions and what students ask the tutor.</p>
          </HomeSection>
        </div>
      )}
    </SectionMain>
  );
}

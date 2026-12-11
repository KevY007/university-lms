"use client";

import Link from "next/link";
import { useCallback, useEffect, useMemo, useState } from "react";
import SectionMain from "../../../_components/Section/Main";
import SectionTitleLineWithButton from "../../../_components/Section/TitleLineWithButton";
import StatStrip from "../../../_components/StatStrip";
import EmptyState from "../../../_components/EmptyState";
import Meter from "../../../_components/Meter";
import RangeTabs from "../../../_components/RangeTabs";
import { FlatBar, FlatLine, PALETTE, shortDate } from "../../../_components/charts";
import { PageSkeleton, SkeletonRows } from "../../../_components/Skeleton";
import { ApiError, fetchInstitutionInsights, type InsightRange, type InstitutionInsights, type User } from "@/lib/api";
import { plural } from "../../../_lib/schedule";
import { relativeTime } from "../../../_lib/dates";
import SetupChecklist from "../SetupChecklist";
import { HomeSection, LoadError, TextLink } from "./parts";

const TASK_LABELS: Record<string, string> = {
  chat: "Tutor and coach chat",
  quiz: "Quiz drafts",
  assignment: "Assignment drafts",
  exam: "Exam papers",
  practice: "Student practice quizzes",
  fast: "Summaries and quick tasks",
  transcribe: "Voice input",
};

const RANGE_WORDS: Record<InsightRange, string> = { "30d": "the last 30 days", "90d": "the last 90 days", term: "this term" };

export default function AdminHome({ user }: { user: User }) {
  const [range, setRange] = useState<InsightRange>("30d");
  const [data, setData] = useState<InstitutionInsights | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  const load = useCallback(() => {
    setLoading(true);
    setError(null);
    fetchInstitutionInsights(range)
      .then(setData)
      .catch((e) => setError(e instanceof ApiError ? e.message : "Couldn't load the overview."))
      .finally(() => setLoading(false));
  }, [range]);

  useEffect(load, [load]);

  const byCourse = useMemo(() => [...(data?.enrolment_by_course ?? [])].sort((a, b) => b.enrolled - a.enrolled), [data]);
  const rooms = useMemo(() => [...(data?.room_utilisation.rooms ?? [])].sort((a, b) => b.utilisation_pct - a.utilisation_pct), [data]);

  if (loading && !data) return <PageSkeleton />;

  const h = data?.headline;
  return (
    <SectionMain>
      <SectionTitleLineWithButton title="Home" description={user.institution ? `${user.institution.name} overview` : "Institution overview"} main>
        <RangeTabs value={range} onChange={setRange} />
      </SectionTitleLineWithButton>

      <SetupChecklist institutionId={user.institution_id} institutionName={user.institution?.name ?? "your institution"} />

      {error && <LoadError message={error} onRetry={load} />}

      {data && h && (
        <div className={`flex flex-col gap-8 ${loading ? "opacity-60" : ""}`} aria-busy={loading}>
          <StatStrip
            className="mb-0"
            stats={[
              { label: "Students", value: h.students, hint: h.inactive_members ? `${h.inactive_members} inactive member${h.inactive_members === 1 ? "" : "s"}` : undefined },
              { label: "Teachers", value: h.teachers },
              { label: "Active courses", value: h.active_courses },
              { label: "Enrolments", value: h.enrolments },
              { label: "Work handed in", value: h.submissions_in_range, hint: RANGE_WORDS[range] },
            ]}
          />

          <div className="grid gap-x-10 gap-y-8 lg:grid-cols-2">
            <HomeSection id="enrol-h" title="Courses and seats" action={<TextLink href="/courses">All courses</TextLink>}>
              {byCourse.length === 0 ? (
                <EmptyState title="No active courses yet" action={<Link href="/courses" className="font-semibold text-blue-700 underline">Create a course</Link>}>
                  Courses appear here with how full they are.
                </EmptyState>
              ) : (
                <ul className="divide-y divide-gray-200">
                  {byCourse.slice(0, 8).map((c) => (
                    <li key={c.course_id} className="py-3">
                      <div className="flex items-baseline justify-between gap-3">
                        <Link href={`/courses/${c.course_id}`} className="min-w-0 truncate font-medium text-ink hover:underline">{c.name}</Link>
                        <span className="shrink-0 text-sm tabular-nums text-gray-700">{c.enrolled} of {c.seats} seats</span>
                      </div>
                      <div className="mt-1 flex items-center gap-3">
                        <Meter value={c.fill_pct} label={`${c.name} is ${Math.round(c.fill_pct)}% full`} tone={c.fill_pct >= 100 ? "ochre" : c.fill_pct < 25 ? "umber" : "accent"} />
                        <span className="w-16 shrink-0 text-right text-xs text-gray-700">{c.fill_pct >= 100 ? "Full" : `${Math.round(c.fill_pct)}% full`}</span>
                      </div>
                      {c.instructor_name && <p className="mt-0.5 text-xs text-gray-700">{c.instructor_name}</p>}
                    </li>
                  ))}
                </ul>
              )}
              {byCourse.length > 8 && <p className="mt-2 text-sm text-gray-700">Showing the 8 largest of {byCourse.length} courses.</p>}
            </HomeSection>

            <HomeSection id="work-h" title="Marking backlog">
              <StatStrip
                className="mb-3"
                stats={[
                  { label: "Waiting to be marked", value: data.work.ungraded_submissions },
                  { label: "Marked in this period", value: data.work.graded_in_range },
                  {
                    label: "Typical wait",
                    value: data.work.average_grading_turnaround_hours === null ? "—" : data.work.average_grading_turnaround_hours >= 48 ? `${Math.round(data.work.average_grading_turnaround_hours / 24)} days` : `${Math.round(data.work.average_grading_turnaround_hours)} h`,
                  },
                ]}
              />
              {data.work.oldest_ungraded.length === 0 ? (
                <p className="py-4 text-sm text-gray-700">Nothing is waiting for a mark.</p>
              ) : (
                <ul className="divide-y divide-gray-200">
                  {data.work.oldest_ungraded.slice(0, 5).map((w) => (
                    <li key={w.assignment_id}>
                      <Link href={`/courses/${w.course_id}/assignments/${w.assignment_id}`} className="flex min-h-11 items-baseline justify-between gap-3 py-2 hover:bg-gray-100">
                        <span className="min-w-0">
                          <span className="block truncate font-medium text-ink">{w.title}</span>
                          <span className="block truncate text-xs text-gray-700">{w.course_name}</span>
                        </span>
                        <span className="shrink-0 text-right text-sm text-gray-800">
                          {plural(w.waiting, "submission")}
                          <span className="block text-xs text-gray-700">oldest {w.waiting_days} {w.waiting_days === 1 ? "day" : "days"}</span>
                        </span>
                      </Link>
                    </li>
                  ))}
                </ul>
              )}
            </HomeSection>
          </div>

          <div className="grid gap-x-10 gap-y-8 lg:grid-cols-2">
            <HomeSection id="active-h" title="People using the app">
              <p className="mb-3 text-sm text-gray-800">
                About <strong className="tabular-nums">{Math.round(data.active_users.daily_average)}</strong> people a day, <strong className="tabular-nums">{data.active_users.distinct_in_range}</strong> different people in {RANGE_WORDS[range]}.
              </p>
              {data.active_users.daily.length === 0 ? (
                <p className="py-4 text-sm text-gray-700">No sign-ins recorded in this period.</p>
              ) : (
                <FlatLine
                  label={`People active per day over ${RANGE_WORDS[range]}`}
                  height={220}
                  data={{
                    labels: data.active_users.daily.map((d) => shortDate(d.date)),
                    datasets: [{ label: "People active", data: data.active_users.daily.map((d) => d.users), borderColor: PALETTE.accent, backgroundColor: PALETTE.accent, borderWidth: 2, pointRadius: 0, pointHoverRadius: 4, tension: 0 }],
                  }}
                />
              )}
            </HomeSection>

            <HomeSection id="growth-h" title="Enrolments over time">
              {data.enrolment_trend.length === 0 || data.enrolment_trend.every((t) => t.new === 0) ? (
                <p className="py-4 text-sm text-gray-800">
                  No new enrolments in {RANGE_WORDS[range]}.{" "}
                  {data.enrolment_trend.length > 0 && <>Total enrolments stay at <strong className="tabular-nums">{data.enrolment_trend[data.enrolment_trend.length - 1].cumulative}</strong>.</>}
                </p>
              ) : (
                <>
                  <p className="mb-3 text-sm text-gray-800">
                    <strong className="tabular-nums">{data.enrolment_trend.reduce((a, t) => a + t.new, 0)}</strong> new in {RANGE_WORDS[range]}; <strong className="tabular-nums">{data.enrolment_trend[data.enrolment_trend.length - 1].cumulative}</strong> in total.
                  </p>
                  <FlatLine
                    label={`Total enrolments over ${RANGE_WORDS[range]}`}
                    height={220}
                    data={{
                      labels: data.enrolment_trend.map((d) => shortDate(d.date)),
                      datasets: [{ label: "Total enrolments", data: data.enrolment_trend.map((d) => d.cumulative), borderColor: PALETTE.moss, backgroundColor: PALETTE.moss, borderWidth: 2, pointRadius: 0, pointHoverRadius: 4, stepped: true }],
                    }}
                  />
                </>
              )}
            </HomeSection>
          </div>

          <div className="grid gap-x-10 gap-y-8 lg:grid-cols-2">
            <HomeSection id="rooms-h" title="Room use" action={<TextLink href="/dashboard/admin/rooms">Rooms</TextLink>}>
              {rooms.length === 0 ? (
                <EmptyState title="No rooms yet">Add rooms and schedule courses into them to see how well they are used.</EmptyState>
              ) : (
                <>
                  <p className="mb-2 text-sm text-gray-800">
                    Overall <strong className="tabular-nums">{Math.round(data.room_utilisation.overall_pct)}%</strong> of the weekly teaching hours ({data.room_utilisation.day_window}) are booked.
                  </p>
                  <ul className="divide-y divide-gray-200">
                    {rooms.slice(0, 8).map((r) => (
                      <li key={r.room_id} className="py-2.5">
                        <div className="flex items-baseline justify-between gap-3">
                          <span className="font-medium text-ink">{r.name}{r.capacity ? <span className="ml-2 text-xs font-normal text-gray-700">seats {r.capacity}</span> : null}</span>
                          <span className="text-sm tabular-nums text-gray-700">{r.booked_hours_per_week} of {r.available_hours_per_week} h a week</span>
                        </div>
                        <div className="mt-1 flex items-center gap-3">
                          <Meter value={r.utilisation_pct} label={`${r.name} is booked ${Math.round(r.utilisation_pct)}% of the week`} tone={r.utilisation_pct >= 85 ? "ochre" : "accent"} />
                          <span className="w-12 shrink-0 text-right text-xs text-gray-700">{Math.round(r.utilisation_pct)}%</span>
                        </div>
                      </li>
                    ))}
                  </ul>
                </>
              )}
            </HomeSection>

            <HomeSection id="ai-h" title="AI use" action={<TextLink href="/dashboard/admin/settings">Settings</TextLink>}>
              {!data.ai_usage.enabled ? (
                <p className="py-4 text-sm text-gray-700">AI features are switched off for this institution. You can turn them on in Settings.</p>
              ) : (
                <>
                  <p className="mb-2 text-sm text-gray-800">
                    <strong className="tabular-nums">{data.ai_usage.used_today}</strong> AI calls today
                    {data.ai_usage.daily_quota ? <> of a daily allowance of <strong className="tabular-nums">{data.ai_usage.daily_quota}</strong></> : <> (no daily limit)</>}; <strong className="tabular-nums">{data.ai_usage.in_range}</strong> in {RANGE_WORDS[range]}.
                  </p>
                  {data.ai_usage.daily_quota ? (
                    <Meter value={data.ai_usage.quota_used_pct ?? 0} label={`${Math.round(data.ai_usage.quota_used_pct ?? 0)}% of today's AI allowance used`} tone={(data.ai_usage.quota_used_pct ?? 0) >= 80 ? "brick" : "accent"} className="mb-3" />
                  ) : null}
                  {data.ai_usage.by_day.length > 0 && (
                    <FlatBar
                      label={`AI calls per day over ${RANGE_WORDS[range]}`}
                      height={150}
                      data={{ labels: data.ai_usage.by_day.map((d) => shortDate(d.date)), datasets: [{ label: "AI calls", data: data.ai_usage.by_day.map((d) => d.count), backgroundColor: PALETTE.ochre, borderRadius: 1 }] }}
                    />
                  )}
                  {data.ai_usage.by_task.length > 0 && (
                    <ul className="mt-3 divide-y divide-gray-200 text-sm">
                      {data.ai_usage.by_task.map((t) => (
                        <li key={t.label} className="flex justify-between py-1.5"><span>{TASK_LABELS[t.label] ?? t.label}</span><span className="tabular-nums text-gray-700">{t.count}</span></li>
                      ))}
                    </ul>
                  )}
                </>
              )}
            </HomeSection>
          </div>

          {data.quiet_courses.length > 0 && (
            <HomeSection id="quiet-h" title="Courses with no recent activity">
              <p className="mb-2 text-sm text-gray-800">No sign-ins, submissions, announcements or uploads in {RANGE_WORDS[range]}. Worth a word with the teacher.</p>
              <ul className="divide-y divide-gray-200">
                {data.quiet_courses.map((q) => (
                  <li key={q.course_id}>
                    <Link href={`/courses/${q.course_id}`} className="flex min-h-11 items-baseline justify-between gap-3 py-2 hover:bg-gray-100">
                      <span className="min-w-0"><span className="block truncate font-medium text-ink">{q.name}</span>{q.instructor_name && <span className="block truncate text-xs text-gray-700">{q.instructor_name}</span>}</span>
                      <span className="shrink-0 text-sm text-gray-700">{q.enrolled} enrolled · last activity {q.last_activity ? relativeTime(q.last_activity) : "never"}</span>
                    </Link>
                  </li>
                ))}
              </ul>
            </HomeSection>
          )}

          <p className="text-xs text-gray-600">Figures updated {relativeTime(data.generated_at).toLowerCase()}. Drafts are never counted.</p>
        </div>
      )}
      {loading && data && <SkeletonRows rows={1} className="mt-2" />}
    </SectionMain>
  );
}

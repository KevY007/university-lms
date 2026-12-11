"use client";

import Link from "next/link";
import Button from "../../../_components/Button";
import StatStrip from "../../../_components/StatStrip";
import EmptyState from "../../../_components/EmptyState";
import { Assignment, Course, Quiz, RegisteredCourse, User } from "@/lib/api";
import AnnouncementsPanel from "./AnnouncementsPanel";
import CLOPanel from "./CLOPanel";
import WeeklyFeedbackButton from "./WeeklyFeedbackButton";
import StatusChip from "./StatusChip";
import { personName, relativeTime, formatDateTime } from "../_lib/format";

export type CourseStats = {
  totalAssignments: number;
  totalQuizzes: number;
  totalStudents: number;
  assignmentsSubmitted: number;
  quizzesSubmitted: number;
  assignmentsRemaining: number;
  quizzesRemaining: number;
};

type Props = {
  courseId: number;
  course: Course;
  user: User;
  isEnrolled: boolean;
  assignments: Assignment[];
  quizzes: Quiz[];
  stats: CourseStats;
  students: RegisteredCourse[];
  goTab: (tab: string) => void;
  onNewAssignment: () => void;
  onOpenAI: () => void;
  onUpload: () => void;
};

function startOfWeek(d = new Date()): Date {
  const s = new Date(d);
  s.setDate(s.getDate() - s.getDay());
  s.setHours(0, 0, 0, 0);
  return s;
}

export default function OverviewTab({ courseId, user, isEnrolled, assignments, quizzes, stats, students, goTab, onNewAssignment, onOpenAI, onUpload }: Props) {
  const isTeacher = user.role === "Faculty" || user.role === "Admin";
  const canPost = isTeacher;
  const now = Date.now();

  const upcoming = [
    ...assignments.map((a) => ({ kind: "Assignment", id: a.id, title: a.title, deadline: a.deadline, href: `/courses/${courseId}/assignments/${a.id}`, draft: a.status === "draft" })),
    ...quizzes.map((q) => ({ kind: "Quiz", id: q.id, title: q.title, deadline: q.deadline, href: `/courses/${courseId}/quizzes/${q.id}`, draft: q.status === "draft" })),
  ]
    .filter((i) => !i.draft && new Date(i.deadline).getTime() >= now)
    .sort((a, b) => new Date(a.deadline).getTime() - new Date(b.deadline).getTime())
    .slice(0, 4);

  const drafts = assignments.filter((a) => a.status === "draft").length + quizzes.filter((q) => q.status === "draft").length;
  const submissions = stats.assignmentsSubmitted + stats.quizzesSubmitted;

  return (
    <div className="flex flex-col gap-10">
      {isTeacher && drafts > 0 && (
        <p className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-yellow-200 bg-yellow-50 px-4 py-3 text-sm text-yellow-900">
          <span><strong>{drafts} draft{drafts === 1 ? "" : "s"}</strong> waiting for your review. Students can&rsquo;t see them until you publish.</span>
          <Button label="Review drafts" color="white" small onClick={() => goTab("work")} />
        </p>
      )}

      <StatStrip
        className="mb-0"
        stats={
          isTeacher
            ? [
                { label: "Students", value: stats.totalStudents },
                { label: "Assignments", value: stats.totalAssignments },
                { label: "Quizzes", value: stats.totalQuizzes },
                { label: "Submissions received", value: submissions },
              ]
            : [
                { label: "Assignments", value: stats.totalAssignments },
                { label: "Quizzes", value: stats.totalQuizzes },
                { label: "Handed in", value: submissions },
                { label: "Still to do", value: stats.assignmentsRemaining + stats.quizzesRemaining },
              ]
        }
      />

      <div className="grid gap-10 lg:grid-cols-[3fr_2fr]">
        <AnnouncementsPanel courseId={courseId} canPost={canPost} limit={5} />

        <div className="flex flex-col gap-10">
          <section aria-labelledby="due-h">
            <div className="mb-3 flex items-center justify-between gap-2">
              <h2 id="due-h" className="text-xl font-semibold">Due next</h2>
              <Button label="All work" color="white" small onClick={() => goTab("work")} />
            </div>
            {upcoming.length === 0 ? (
              <EmptyState title="Nothing due">No open assignments or quizzes with a deadline ahead.</EmptyState>
            ) : (
              <ul className="divide-y divide-gray-200 rounded-lg border border-gray-200 bg-white">
                {upcoming.map((i) => (
                  <li key={`${i.kind}-${i.id}`} className="px-4 py-3">
                    <Link href={i.href} className="font-semibold underline decoration-gray-300 underline-offset-2 hover:text-blue-700">{i.title}</Link>
                    <p className="mt-0.5 flex flex-wrap items-center gap-2 text-xs text-gray-700">
                      <StatusChip>{i.kind}</StatusChip>
                      <span title={formatDateTime(i.deadline)}>Due {relativeTime(i.deadline)}</span>
                    </p>
                  </li>
                ))}
              </ul>
            )}
          </section>

          {isTeacher ? (
            <section aria-labelledby="quick-h">
              <h2 id="quick-h" className="mb-3 text-xl font-semibold">Set up</h2>
              <div className="flex flex-wrap gap-2">
                <Button label="New assignment" color="info" small onClick={onNewAssignment} />
                <Button label="AI assistant" color="white" small onClick={onOpenAI} />
                <Button label="Upload material" color="white" small onClick={onUpload} />
              </div>
            </section>
          ) : (
            isEnrolled && (
              <section aria-labelledby="checkin-h">
                <h2 id="checkin-h" className="mb-1 text-xl font-semibold">This week&rsquo;s check-in</h2>
                <p className="mb-3 text-sm text-gray-700">A minute to tell your teacher how the week went.</p>
                <WeeklyFeedbackButton courseId={courseId} weekStart={startOfWeek()} />
              </section>
            )
          )}
        </div>
      </div>

      <section aria-labelledby="clo-h">
        <h2 id="clo-h" className="mb-3 text-xl font-semibold">Learning objectives</h2>
        <CLOPanel courseId={courseId} isFaculty={isTeacher} />
      </section>

      {isTeacher && (
        <section aria-labelledby="roster-h">
          <details className="rounded-lg border border-gray-200 bg-white">
            <summary id="roster-h" className="min-h-11 cursor-pointer px-4 py-3 text-base font-semibold">Enrolled students ({students.length})</summary>
            {students.length === 0 ? (
              <p className="px-4 pb-4 text-sm text-gray-700">No students are enrolled yet. Admins can enrol students from the course list.</p>
            ) : (
              <ul className="grid divide-y divide-gray-200 border-t border-gray-200 sm:grid-cols-2 sm:divide-y-0">
                {students.map((r) => (
                  <li key={r.id} className="px-4 py-2 text-sm sm:border-b sm:border-gray-200">
                    <span className="block font-medium">{personName(r.user)}</span>
                    <span className="block truncate text-xs text-gray-700">{r.user?.email}</span>
                  </li>
                ))}
              </ul>
            )}
          </details>
        </section>
      )}
    </div>
  );
}

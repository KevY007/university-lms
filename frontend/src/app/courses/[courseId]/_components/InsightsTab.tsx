"use client";

import Link from "next/link";
import Button from "../../../_components/Button";
import { Course, User } from "@/lib/api";
import CourseInsightsView from "./CourseInsightsView";
import CourseProgress from "./CourseProgress";
import CourseAuditPanel from "./CourseAuditPanel";
import WeeklyFeedbackDashboard from "./WeeklyFeedbackDashboard";
import TeacherReviewDashboard from "./TeacherReviewDashboard";
import AdminReviewPanel from "./AdminReviewPanel";
import ReviewSubmitForm from "./ReviewSubmitForm";
import type { CourseStats } from "./OverviewTab";

type Props = {
  courseId: number;
  course: Course;
  user: User;
  isEnrolled: boolean;
  stats: CourseStats;
};

function Disclosure({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <details className="rounded-lg border border-gray-200 bg-white">
      <summary className="min-h-11 cursor-pointer px-4 py-3 text-base font-semibold">{title}</summary>
      <div className="border-t border-gray-200 p-4">{children}</div>
    </details>
  );
}

export default function InsightsTab({ courseId, course, user, isEnrolled, stats }: Props) {
  const isTeacher = user.role === "Faculty" || user.role === "Admin";

  if (!isTeacher) {
    return (
      <div className="flex flex-col gap-10">
        <section aria-labelledby="mine-h">
          <h2 id="mine-h" className="mb-3 text-xl font-semibold">Your progress in this course</h2>
          <CourseProgress courseId={courseId} />
          <p className="text-sm text-gray-700">Marks for each item appear on the Work tab. Your overall results across courses are on your dashboard.</p>
        </section>
        {isEnrolled && (
          <section aria-labelledby="rate-h">
            <h2 id="rate-h" className="mb-3 text-xl font-semibold">Rate your instructor</h2>
            <p className="mb-3 text-sm text-gray-700">Reviews are anonymous. Your teacher only sees them grouped, never with your name.</p>
            <ReviewSubmitForm courseId={courseId} />
          </section>
        )}
      </div>
    );
  }

  return (
    <div className="flex flex-col gap-10">
      <section aria-labelledby="results-h">
        <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
          <h2 id="results-h" className="text-xl font-semibold">Class insights</h2>
          <Link href={`/courses/${courseId}/gradebook`}>
            <Button label="Open gradebook" color="info" small />
          </Link>
        </div>
        <CourseInsightsView courseId={courseId} />
      </section>

      <section aria-labelledby="more-h" className="space-y-3">
        <h2 id="more-h" className="text-xl font-semibold">Feedback and activity</h2>
        <Disclosure title="Weekly feedback from students">
          <WeeklyFeedbackDashboard courseId={courseId} userRole={user.role} />
        </Disclosure>
        {user.role === "Faculty" && course.instructor_id === user.id && (
          <Disclosure title="Course reviews (anonymous)"><TeacherReviewDashboard courseId={courseId} /></Disclosure>
        )}
        {user.role === "Admin" && (
          <Disclosure title="Review moderation"><AdminReviewPanel courseId={courseId} /></Disclosure>
        )}
        <Disclosure title="Activity log"><CourseAuditPanel courseId={courseId} /></Disclosure>
      </section>
    </div>
  );
}

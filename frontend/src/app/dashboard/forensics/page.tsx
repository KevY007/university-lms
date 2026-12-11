"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import SectionMain from "../../_components/Section/Main";
import AddonGate from "../../_components/AddonGate";
import Button from "../../_components/Button";
import EmptyState from "../../_components/EmptyState";
import StatStrip from "../../_components/StatStrip";
import { SelectField } from "../../_components/Fields";
import { PageSkeleton, SkeletonRows } from "../../_components/Skeleton";
import StatusChip from "../../courses/[courseId]/_components/StatusChip";
import { formatDateTime } from "../../courses/[courseId]/_lib/format";
import { HANDWRITING } from "../../_lib/addons";
import { ApiError, Course, User, fetchCourses } from "@/lib/api";
import { CourseForensicsStatistics, FlaggedSubmissionsResponse, getCourseForensicsStatistics, getFlaggedSubmissions } from "@/lib/forensics";

function Review({ user }: { user: User }) {
  const [courses, setCourses] = useState<Course[]>([]);
  const [courseId, setCourseId] = useState<number | null>(null);
  const [stats, setStats] = useState<CourseForensicsStatistics | null>(null);
  const [flagged, setFlagged] = useState<FlaggedSubmissionsResponse | null>(null);
  const [loadingCourses, setLoadingCourses] = useState(true);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    (async () => {
      try {
        const res = await fetchCourses(1, 100);
        const all = res?.items ?? [];
        const mine = user.role === "Admin" ? all : all.filter((c) => c.instructor_id === user.id);
        setCourses(mine);
        if (mine.length) setCourseId(mine[0].id);
      } catch (e) {
        setError(e instanceof ApiError ? e.message : "Couldn't load your courses.");
      } finally {
        setLoadingCourses(false);
      }
    })();
  }, [user]);

  const load = useCallback(async (id: number) => {
    setLoading(true);
    setError(null);
    try {
      const [s, f] = await Promise.all([getCourseForensicsStatistics(id), getFlaggedSubmissions(id)]);
      setStats(s);
      setFlagged(f);
    } catch (e) {
      setStats(null);
      setFlagged(null);
      setError(e instanceof ApiError ? e.message : "Couldn't load the review data.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    if (courseId) load(courseId);
  }, [courseId, load]);

  if (loadingCourses) return <SectionMain><PageSkeleton /></SectionMain>;

  return (
    <SectionMain>
      <h1 className="text-3xl font-semibold">Handwriting review</h1>
      <p className="mt-1 mb-6 text-gray-800">Work that was flagged for similarity or because the handwriting didn&rsquo;t match, for you to read and decide.</p>

      {courses.length === 0 ? (
        <EmptyState title={user.role === "Faculty" ? "You don't teach any courses yet" : "There are no courses yet"}>
          {user.role === "Faculty" ? "An administrator assigns teachers to courses." : "Create a course first; submissions are reviewed per course."}
        </EmptyState>
      ) : (
        <>
          <div className="max-w-xl">
            <SelectField
              label="Course"
              value={String(courseId ?? "")}
              onChange={(v) => setCourseId(Number(v))}
              options={courses.map((c) => ({ value: String(c.id), label: c.name }))}
            />
          </div>

          {error && (
            <p role="alert" className="mb-4 flex flex-wrap items-center gap-3 rounded border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-900">
              {error}
              {courseId && <Button label="Try again" color="white" small onClick={() => load(courseId)} />}
            </p>
          )}

          {loading ? (
            <SkeletonRows rows={4} />
          ) : (
            stats && (
              <>
                <StatStrip
                  stats={[
                    { label: "Integrity score", value: `${Number(stats.overall_integrity_score).toFixed(0)}%`, hint: "Share of all submissions with no flag" },
                    { label: "Analysed", value: `${stats.analyzed_submissions} of ${stats.total_submissions}`, hint: stats.pending_analysis ? `${stats.pending_analysis} waiting` : undefined },
                    { label: "Similarity flags", value: stats.plagiarism_flagged },
                    { label: "Handwriting flags", value: stats.authenticity_flagged },
                  ]}
                />

                <section aria-labelledby="flagged-h">
                  <h2 id="flagged-h" className="text-xl font-semibold">Flagged work</h2>
                  <p className="mb-3 text-sm text-gray-700">{flagged?.total_flagged ?? 0} {flagged?.total_flagged === 1 ? "submission needs" : "submissions need"} a human look.</p>
                  {flagged && flagged.submissions.length > 0 ? (
                    <div className="overflow-x-auto rounded-lg border border-gray-200 bg-white">
                      <table>
                        <thead>
                          <tr><th>Student</th><th>Assignment</th><th>Flagged for</th><th>Submitted</th><th><span className="sr-only">Open</span></th></tr>
                        </thead>
                        <tbody>
                          {flagged.submissions.map((s) => (
                            <tr key={s.submission_id}>
                              <td data-label="Student" className="font-medium">{s.student_name || `Student #${s.student_id}`}</td>
                              <td data-label="Assignment">{s.assignment_title || `Assignment #${s.assignment_id}`}</td>
                              <td data-label="Flagged for">
                                <span className="flex flex-wrap gap-1.5">
                                  {s.flagged_for.plagiarism && <StatusChip tone="warning">Similarity</StatusChip>}
                                  {s.flagged_for.authenticity && <StatusChip tone="danger">Handwriting</StatusChip>}
                                </span>
                              </td>
                              <td data-label="Submitted">{formatDateTime(s.submitted_at)}</td>
                              <td data-label=""><Link className="font-semibold text-blue-700 underline" href={`/dashboard/forensics/review/${s.submission_id}`}>Review</Link></td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  ) : (
                    <EmptyState title="Nothing is flagged in this course">
                      {stats.analyzed_submissions === 0
                        ? "No submissions have been analysed yet. Analysis runs when students submit work for assignments that use handwriting verification, or from the assignment page."
                        : "Every analysed submission passed."}
                    </EmptyState>
                  )}
                </section>
              </>
            )
          )}
        </>
      )}
    </SectionMain>
  );
}

export default function ForensicsPage() {
  return <AddonGate addon={HANDWRITING} roles={["Faculty", "Admin"]}>{(user) => <Review user={user} />}</AddonGate>;
}

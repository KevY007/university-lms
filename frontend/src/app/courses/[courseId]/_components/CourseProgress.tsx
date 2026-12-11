"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { ApiError, fetchMyInsights, type MyInsights } from "@/lib/api";
import Meter from "../../../_components/Meter";
import StatStrip from "../../../_components/StatStrip";
import { SkeletonRows } from "../../../_components/Skeleton";
import { FlatLine, PALETTE, shortDate } from "../../../_components/charts";
import { formatDate } from "../../../_lib/dates";

const STANDING: Record<string, string> = {
  above: "You are above the class average.",
  near: "You are close to the class average.",
  below: "A little below the class average right now. The tutor can help with topics you find hard.",
};

/** A student's own marks, trend and what is due for ONE course, from /insights/me. */
export default function CourseProgress({ courseId }: { courseId: number }) {
  const [data, setData] = useState<MyInsights | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let live = true;
    fetchMyInsights()
      .then((d) => live && setData(d))
      .catch((e) => live && setError(e instanceof ApiError ? e.message : "Couldn't load your progress."));
    return () => { live = false; };
  }, []);

  if (error) return <p role="alert" className="mb-4 text-sm text-red-800">{error}</p>;
  if (!data) return <SkeletonRows rows={3} className="mb-4" />;

  const row = data.courses.find((c) => c.course_id === courseId);
  const trend = data.trend.filter((t) => t.course_id === courseId);
  const upcoming = data.upcoming.filter((u) => u.course_id === courseId);
  const attention = data.needs_attention.filter((n) => n.course_id === courseId);
  if (!row) return null;

  return (
    <div className="mb-6 flex flex-col gap-6">
      <StatStrip
        className="mb-0"
        stats={[
          { label: "Your average", value: row.average_pct === null ? "—" : `${Math.round(row.average_pct * 10) / 10}%`, hint: row.graded_items ? `${row.graded_items} marked` : "nothing marked yet" },
          { label: "Class average", value: row.course_average_pct === null ? "—" : `${Math.round(row.course_average_pct * 10) / 10}%`, hint: row.course_average_pct === null ? "shown once enough marks are in" : "anonymous" },
          { label: "Handed in", value: `${row.submitted} of ${row.due_so_far}`, hint: "due so far" },
        ]}
      />
      {row.average_pct !== null && <Meter value={row.average_pct} label={`Your average in this course is ${Math.round(row.average_pct)}%`} tone={row.average_pct >= 60 ? "accent" : "ochre"} />}
      {row.standing && row.course_average_pct !== null && <p className="-mt-3 text-sm text-gray-800">{STANDING[row.standing]}</p>}

      {trend.length >= 2 && (
        <FlatLine
          label="Your mark for each item in this course, oldest to newest"
          height={200}
          max={100}
          step={25}
          formatValue={(v) => `${v}%`}
          data={{
            labels: trend.map((t) => shortDate(t.date)),
            datasets: [{ label: "Mark", data: trend.map((t) => t.score_pct), borderColor: PALETTE.accent, backgroundColor: PALETTE.accent, pointBackgroundColor: trend.map((t) => (t.type === "quiz" ? PALETTE.accent : PALETTE.ochre)), pointBorderColor: PALETTE.paper, pointBorderWidth: 2, pointRadius: 5, borderWidth: 2, tension: 0 }],
          }}
          options={{ plugins: { legend: { display: false } } } as never}
        />
      )}

      {(attention.length > 0 || upcoming.length > 0) && (
        <div className="grid gap-6 sm:grid-cols-2">
          {attention.length > 0 && (
            <div>
              <h3 className="mb-1 font-serif text-lg font-semibold">Needs attention</h3>
              <ul className="divide-y divide-gray-200">
                {attention.map((n) => (
                  <li key={`${n.kind}-${n.id}-${n.reason}`}>
                    <Link href={n.kind === "quiz" ? `/courses/${courseId}/quizzes/${n.id}` : `/courses/${courseId}/assignments/${n.id}`} className="block min-h-11 py-2 hover:bg-gray-100">
                      <span className="block text-sm font-medium text-ink">{n.title}</span>
                      <span className="block text-sm text-gray-700">{n.detail}</span>
                    </Link>
                  </li>
                ))}
              </ul>
            </div>
          )}
          {upcoming.length > 0 && (
            <div>
              <h3 className="mb-1 font-serif text-lg font-semibold">Coming up</h3>
              <ul className="divide-y divide-gray-200">
                {upcoming.map((u) => (
                  <li key={`${u.kind}-${u.id}`}>
                    <Link href={u.kind === "quiz" ? `/courses/${courseId}/quizzes/${u.id}` : `/courses/${courseId}/assignments/${u.id}`} className="block min-h-11 py-2 hover:bg-gray-100">
                      <span className="block text-sm font-medium text-ink">{u.title}</span>
                      <span className="block text-sm text-gray-700">{u.kind === "quiz" ? "Quiz" : "Assignment"} · due {formatDate(u.deadline)}</span>
                    </Link>
                  </li>
                ))}
              </ul>
            </div>
          )}
        </div>
      )}
    </div>
  );
}

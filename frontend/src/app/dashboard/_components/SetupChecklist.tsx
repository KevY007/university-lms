"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { fetchCourses, fetchRooms } from "@/lib/api";
import { members } from "@/lib/tenancy";

type Step = { id: string; label: string; help: string; href: string; cta: string; done: boolean };

/** A short first-run checklist for a new institution's administrator. Hides itself when finished or dismissed. */
export default function SetupChecklist({ institutionId, institutionName }: { institutionId: number | null | undefined; institutionName: string }) {
  const key = `unilms_setup_dismissed_${institutionId ?? "x"}`;
  const [steps, setSteps] = useState<Step[] | null>(null);
  const [dismissed, setDismissed] = useState(true);

  useEffect(() => {
    setDismissed(typeof window !== "undefined" && localStorage.getItem(key) === "1");
  }, [key]);

  useEffect(() => {
    let cancelled = false;
    Promise.allSettled([
      fetchRooms(),
      members.list({ role: "teacher", status: "active", size: 1 }),
      fetchCourses(1, 1),
      members.list({ role: "student", status: "active", size: 1 }),
    ]).then(([rooms, teachers, courses, students]) => {
      if (cancelled) return;
      const count = (r: PromiseSettledResult<unknown>, pick: (v: any) => number | undefined) =>
        r.status === "fulfilled" ? (pick(r.value) ?? 0) : 0;
      const nRooms = count(rooms, (v) => v?.total ?? v?.items?.length ?? (Array.isArray(v) ? v.length : 0));
      const nTeachers = count(teachers, (v) => v?.total);
      const nCourses = count(courses, (v) => v?.total ?? v?.items?.length ?? (Array.isArray(v) ? v.length : 0));
      const nStudents = count(students, (v) => v?.total);
      setSteps([
        { id: "rooms", label: "Add your rooms", help: "Classrooms and labs, so courses can be scheduled without clashes.", href: "/dashboard/admin/rooms", cta: "Add rooms", done: nRooms > 0 },
        { id: "teachers", label: "Add your teachers", help: "Create accounts or send invitation links.", href: "/users", cta: "Add teachers", done: nTeachers > 0 },
        { id: "courses", label: "Create your first course", help: "Pick a teacher, a room and the weekly times.", href: "/courses", cta: "Create a course", done: nCourses > 0 },
        { id: "students", label: "Add your students", help: "One by one, by invitation, or in bulk from a CSV file.", href: "/users", cta: "Add students", done: nStudents > 0 },
      ]);
    });
    return () => {
      cancelled = true;
    };
  }, []);

  if (dismissed || !steps) return null;
  const done = steps.filter((s) => s.done).length;
  if (done === steps.length) return null;

  const dismiss = () => {
    localStorage.setItem(key, "1");
    setDismissed(true);
  };

  return (
    <section aria-labelledby="setup-h" className="mb-6 rounded-xl border border-gray-200 bg-white p-5">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 id="setup-h" className="text-xl font-semibold">Set up {institutionName}</h2>
          <p className="mt-0.5 text-sm text-gray-700">{done} of {steps.length} done. Four steps and your institution is ready to teach.</p>
        </div>
        <button type="button" onClick={dismiss} className="min-h-11 rounded-md px-3 text-sm font-medium text-gray-700 underline hover:text-ink">
          Dismiss
        </button>
      </div>
      <ol className="mt-3 divide-y divide-gray-200">
        {steps.map((s, i) => (
          <li key={s.id} className="flex flex-wrap items-center justify-between gap-3 py-3">
            <div className="flex items-start gap-3">
              <span
                aria-hidden="true"
                className={`mt-0.5 flex h-6 w-6 shrink-0 items-center justify-center rounded-full border text-xs font-semibold ${s.done ? "border-green-600 bg-green-600 text-white" : "border-gray-400 text-gray-700"}`}
              >
                {s.done ? "✓" : i + 1}
              </span>
              <div>
                <p className={`font-medium ${s.done ? "text-gray-700 line-through" : "text-ink"}`}>
                  {s.label}
                  <span className="sr-only">{s.done ? " (done)" : " (to do)"}</span>
                </p>
                <p className="text-sm text-gray-700">{s.help}</p>
              </div>
            </div>
            {!s.done && (
              <Link href={s.href} className="inline-flex min-h-11 items-center rounded-md border border-gray-300 bg-white px-4 text-sm font-medium hover:bg-gray-100">
                {s.cta}
              </Link>
            )}
          </li>
        ))}
      </ol>
    </section>
  );
}

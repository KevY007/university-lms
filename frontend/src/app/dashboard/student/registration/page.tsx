"use client";

import SectionMain from "../../../_components/Section/Main";
import SectionTitleLineWithButton from "../../../_components/Section/TitleLineWithButton";
import CardBox from "../../../_components/CardBox";
import CardBoxModal from "../../../_components/CardBox/Modal";
import Button from "../../../_components/Button";
import { useEffect, useState } from "react";
import { 
  fetchUser,
  fetchCurrentSemester, 
  fetchCurrentSemesterCourses,
  fetchMyCourses,
  selfRegisterForCourse,
  Course,
  RegisteredCourse,
  SemesterConfig,
  ApiError,
  User
} from "@/lib/api";
import EmptyState from "../../../_components/EmptyState";
import { SkeletonRows } from "../../../_components/Skeleton";

function semesterLabel(course: Course): string {
  if (!course.semester || !course.year) return "";
  return `${course.semester} ${course.year}`;
}

const TIME_SLOT_LABELS: Record<string, string> = {
  "08:30-10:30": "8:30–10:30 AM",
  "11:00-13:00": "11:00 AM–1:00 PM",
  "13:30-15:30": "1:30–3:30 PM",
};

type Slot = { day: string; schedule_time: string; room_number: string | null };

// Per-day slots for a course, preferring `schedules`, falling back to legacy fields.
function courseSlots(course: Course): Slot[] {
  if (course.schedules && course.schedules.length > 0) {
    return course.schedules.map((s) => ({ day: s.day, schedule_time: s.schedule_time, room_number: s.room_number }));
  }
  try {
    const d = JSON.parse(course.schedule_days || "[]");
    if (Array.isArray(d) && course.schedule_time) {
      return d.map((day: string) => ({ day, schedule_time: course.schedule_time as string, room_number: course.room_number }));
    }
  } catch { /* ignore */ }
  return [];
}

function scheduleLabel(course: Course): string {
  const slots = courseSlots(course);
  if (!slots.length) return "";
  const uniqTimes = new Set(slots.map((s) => s.schedule_time));
  const uniqRooms = new Set(slots.map((s) => s.room_number || ""));
  if (uniqTimes.size === 1 && uniqRooms.size === 1) {
    return [slots.map((s) => s.day).join(", "), TIME_SLOT_LABELS[slots[0].schedule_time] ?? slots[0].schedule_time, slots[0].room_number]
      .filter(Boolean)
      .join(" · ");
  }
  return slots
    .map((s) => `${s.day} ${TIME_SLOT_LABELS[s.schedule_time] ?? s.schedule_time}${s.room_number ? ` @ ${s.room_number}` : ""}`)
    .join(" · ");
}

function seatsLabel(course: Course): string {
  return `${course.enrolled_count ?? 0}/${course.max_seats ?? 30}`;
}

function isFull(course: Course): boolean {
  return (course.enrolled_count ?? 0) >= (course.max_seats ?? 30);
}

function getMissingPrereqs(course: Course, myCourses: RegisteredCourse[]): string[] {
  if (!course.prerequisite_names) return [];
  const prereqs = course.prerequisite_names.split(",").map(s => s.trim().toLowerCase()).filter(Boolean);
  const completed = new Set(
    myCourses
      .filter(rc => rc.course && rc.course.is_active === false)
      .map(rc => rc.course!.name.trim().toLowerCase())
  );
  return prereqs.filter(p => !completed.has(p));
}

function groupByName(courses: Course[]): Map<string, Course[]> {
  const map = new Map<string, Course[]>();
  for (const c of courses) {
    const key = c.name;
    if (!map.has(key)) map.set(key, []);
    map.get(key)!.push(c);
  }
  return map;
}

export default function StudentRegistrationPage() {
  const [config, setConfig] = useState<SemesterConfig | null>(null);
  const [user, setUser] = useState<User | null>(null);
  const [availableCourses, setAvailableCourses] = useState<Course[]>([]);
  const [myCourses, setMyCourses] = useState<RegisteredCourse[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [successMsg, setSuccessMsg] = useState<string | null>(null);
  
  const [enrollModalActive, setEnrollModalActive] = useState(false);
  const [selectedCourseForEnroll, setSelectedCourseForEnroll] = useState<Course | null>(null);

  const loadData = async () => {
    try {
      setLoading(true);
      const [userData, semData, registeredData, csResponse] = await Promise.all([
        fetchUser(),
        fetchCurrentSemester(),
        fetchMyCourses(1, 100),
        fetchCurrentSemesterCourses(1, 100)
      ]);
      
      setUser(userData);
      setConfig(semData);
      setMyCourses(registeredData);
      
      // Filter out courses already enrolled
      const enrolledCourseIds = registeredData.map(rc => rc.course_id);
      const available = csResponse.items.filter(course => !enrolledCourseIds.includes(course.id));
      setAvailableCourses(available);
      
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load data");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadData();
  }, []);

  const onEnroll = async (course: Course) => {
    try {
      setError(null);
      setSuccessMsg(null);
      
      // 1. Client-side per-day clash pre-check (backend re-validates authoritatively).
      const parseTime = (t: string) => {
        const [start, end] = (t || "").split('-').map(s => {
          const [h, m] = s.trim().split(':').map(Number);
          return h * 60 + m;
        });
        return { start, end };
      };
      const newSlots = courseSlots(course);
      const overlaps = (a: string, b: string) => {
        const x = parseTime(a), y = parseTime(b);
        return x.start < y.end && y.start < x.end;
      };
      let clashFound = false;
      for (const rc of myCourses) {
        const c = rc.course;
        if (!c || !c.is_active) continue;
        for (const cs of courseSlots(c)) {
          for (const ns of newSlots) {
            if (ns.day === cs.day && overlaps(ns.schedule_time, cs.schedule_time)) {
              setError(`This clashes with "${c.name}" on ${cs.day}. Pick a different section or drop that course first.`);
              clashFound = true;
              break;
            }
          }
          if (clashFound) break;
        }
        if (clashFound) break;
      }
      if (clashFound) return;

      // 2. Proceed with enrollment
      await selfRegisterForCourse(course.id);
      setSuccessMsg(`You are now registered for ${course.name}.`);
      setEnrollModalActive(false);
      setSelectedCourseForEnroll(null);
      
      // Reload data to reflect changes
      await loadData();
      
    } catch (err) {
      const msg = err instanceof ApiError ? err.message : "Registration failed. Please try again.";
      setError(msg);
      // Keep modal open so user sees the error
    }
  };

  if (loading) {
    return (
      <SectionMain>
        <SectionTitleLineWithButton title="Course registration" main />
        <CardBox><SkeletonRows rows={5} /></CardBox>
      </SectionMain>
    );
  }

  if (config && !config.is_self_registration_open) {
    return (
      <SectionMain>
        <SectionTitleLineWithButton title="Course registration" main />
        <EmptyState title="Registration is closed">
          Self-registration for {config.current_semester} {config.current_year} is closed. If you need a change to your
          courses, contact the administration office.
        </EmptyState>
      </SectionMain>
    );
  }

  const groupedAvailable = groupByName(availableCourses);

  return (
    <SectionMain>
      <SectionTitleLineWithButton
        title="Course registration"
        description={config ? `Open courses for ${config.current_semester} ${config.current_year}.` : undefined}
        main
      />

      {error && !enrollModalActive && (
        <div role="alert" className="mb-4 rounded-md border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800">{error}</div>
      )}
      {successMsg && (
        <div role="status" className="mb-4 rounded-md border border-green-200 bg-green-50 px-4 py-3 text-sm text-green-800">{successMsg}</div>
      )}

      {availableCourses.length === 0 ? (
        <EmptyState title="No courses to register for right now">
          Courses you are not yet enrolled in will be listed here while registration is open.
        </EmptyState>
      ) : (
        <CardBox>
          <div className="divide-y divide-gray-300">
          {Array.from(groupedAvailable.entries()).map(([courseName, variants]) => (
            <section key={courseName} className="py-5 first:pt-0 last:pb-0">
              <h2 className="text-xl font-semibold">{courseName}</h2>
              <ul className="mt-1 divide-y divide-gray-200">
                {variants.map((course) => {
                  const full = isFull(course);
                  const missingPrereqs = getMissingPrereqs(course, myCourses);
                  const prereqBlocked = missingPrereqs.length > 0;
                  const blocked = full || prereqBlocked;
                  const instructor = `${course.instructor?.first_name ?? ""} ${course.instructor?.last_name ?? ""}`.trim();
                  return (
                    <li key={course.id} className="flex flex-wrap items-start justify-between gap-x-4 gap-y-3 py-4">
                      <div className="min-w-0">
                        {instructor && <p className="font-medium" title={course.instructor?.email}>{instructor}</p>}
                        {scheduleLabel(course) && <p className="text-sm text-gray-700">{scheduleLabel(course)}</p>}
                        <p className="mt-1 text-sm">
                          <span className={full ? "font-semibold text-red-700" : "text-gray-700"}>
                            {full ? "Full" : "Seats"} {seatsLabel(course)}
                          </span>
                          {prereqBlocked ? (
                            <span className="ml-3 font-medium text-red-700">Needs first: {missingPrereqs.join(", ")}</span>
                          ) : course.prerequisite_names ? (
                            <span className="ml-3 text-green-700">Prerequisites met</span>
                          ) : null}
                        </p>
                      </div>
                      <Button
                        color="info"
                        label={full ? "Full" : prereqBlocked ? "Locked" : "Register"}
                        disabled={blocked}
                        onClick={() => {
                          setError(null);
                          setSelectedCourseForEnroll(course);
                          setEnrollModalActive(true);
                        }}
                      />
                    </li>
                  );
                })}
              </ul>
            </section>
          ))}
          </div>
        </CardBox>
      )}

      {enrollModalActive && selectedCourseForEnroll && (
        <CardBoxModal
          title="Confirm registration"
          buttonColor="info"
          buttonLabel="Register"
          isActive={enrollModalActive}
          onConfirm={() => onEnroll(selectedCourseForEnroll)}
          onCancel={() => { setEnrollModalActive(false); setSelectedCourseForEnroll(null); setError(null); }}
        >
          {error && (
            <div role="alert" className="rounded-md border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-800">{error}</div>
          )}
          <p>
            Register for <strong>{selectedCourseForEnroll.name}</strong>?
          </p>
          <dl className="divide-y divide-gray-200 rounded-md border border-gray-200 text-sm">
            <div className="flex justify-between gap-4 px-3 py-2">
              <dt className="text-gray-700">Teacher</dt>
              <dd className="font-medium">
                {selectedCourseForEnroll.instructor?.first_name} {selectedCourseForEnroll.instructor?.last_name}
              </dd>
            </div>
            {scheduleLabel(selectedCourseForEnroll) && (
              <div className="flex justify-between gap-4 px-3 py-2">
                <dt className="text-gray-700">When</dt>
                <dd className="text-right font-medium">{scheduleLabel(selectedCourseForEnroll)}</dd>
              </div>
            )}
          </dl>
          {selectedCourseForEnroll.prerequisite_names && (
            <p className="rounded-md border border-yellow-200 bg-yellow-50 px-3 py-2 text-sm text-yellow-800">
              Prerequisites: {selectedCourseForEnroll.prerequisite_names}
            </p>
          )}
        </CardBoxModal>
      )}
    </SectionMain>
  );
}

"use client";

import { mdiBookPlus, mdiLockAlert, mdiCheckDecagram } from "@mdi/js";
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
import Icon from "@/app/_components/Icon";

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
              setError(`Schedule Clash Detected: overlaps your enrolled course "${c.name}" on ${cs.day}.`);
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
      setSuccessMsg(`Successfully enrolled in ${course.name}!`);
      setEnrollModalActive(false);
      setSelectedCourseForEnroll(null);
      
      // Reload data to reflect changes
      await loadData();
      
    } catch (err) {
      const msg = err instanceof ApiError ? err.message : "Failed to enroll in course";
      setError(msg);
      // Keep modal open so user sees the error
    }
  };

  if (loading) return <SectionMain><p>Loading...</p></SectionMain>;
  
  if (config && !config.is_self_registration_open) {
    return (
      <SectionMain>
        <SectionTitleLineWithButton icon={mdiBookPlus} title="Course Registration" main />
        <CardBox className="py-24 flex flex-col items-center justify-center text-center bg-gray-50/50 dark:bg-slate-800/50 min-h-[400px]">
          <div className="flex flex-col items-center gap-6 max-w-lg mx-auto">
            <svg className="w-20 h-20 text-red-500 mb-2" viewBox="0 0 24 24">
              <path fill="currentColor" d="M12 17A2 2 0 0 0 14 15A2 2 0 0 0 12 13A2 2 0 0 0 10 15A2 2 0 0 0 12 17M18 8A2 2 0 0 1 20 10V20A2 2 0 0 1 18 22H6A2 2 0 0 1 4 20V10C4 8.89 4.9 8 6 8H7V6A5 5 0 0 1 12 1A5 5 0 0 1 17 6V8H18M12 3A3 3 0 0 0 9 6V8H15V6A3 3 0 0 0 12 3Z" />
            </svg>
            <h2 className="text-4xl font-black tracking-tight text-gray-800 dark:text-gray-100 italic uppercase">Registration is Closed</h2>
            <p className="text-gray-500 dark:text-gray-400 text-lg leading-relaxed">
              The self-registration period for <span className="font-bold text-gray-700 dark:text-gray-200">{config.current_semester} {config.current_year}</span> is currently closed. If you believe this is an error or need a manual adjustment, please contact the administration.
            </p>
          </div>
        </CardBox>
      </SectionMain>
    );
  }

  const groupedAvailable = groupByName(availableCourses);

  return (
    <SectionMain>
      <SectionTitleLineWithButton icon={mdiBookPlus} title="Course Registration" main />

      {error && (
        <div className="mb-4 bg-red-100 border border-red-400 text-red-700 px-4 py-3 rounded relative">
          <span className="block sm:inline">{error}</span>
        </div>
      )}
      
      {successMsg && (
        <div className="mb-4 bg-green-100 border border-green-400 text-green-700 px-4 py-3 rounded relative">
          <span className="block sm:inline">{successMsg}</span>
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {Array.from(groupedAvailable.entries()).map(([courseName, variants]) => (
          <CardBox key={courseName} className="border-l-4 border-l-blue-500 flex flex-col h-full">
            <h3 className="text-lg font-bold dark:text-gray-100 mb-4">
              {courseName}
            </h3>
            
            <div className="space-y-3 flex-1 flex flex-col">
              {variants.map(course => {
                const full = isFull(course);
                const missingPrereqs = getMissingPrereqs(course, myCourses);
                const prereqBlocked = missingPrereqs.length > 0;
                const blocked = full || prereqBlocked;
                return (
                  <div key={course.id} className={`p-4 border rounded-lg flex flex-col gap-3 relative flex-1 ${prereqBlocked ? 'bg-red-50/50 dark:bg-red-950/20 border-red-200 dark:border-red-900' : 'bg-gray-50 dark:bg-slate-800/50'}`}>
                    {/* Badge Overlay */}
                    {full && (
                      <div className="absolute top-2 right-2 px-2 py-0.5 rounded-full text-xs font-bold bg-red-100 text-red-800 dark:bg-red-900 dark:text-red-200 shadow-sm border border-red-200 dark:border-red-800">
                        FULL
                      </div>
                    )}
                    {!full && prereqBlocked && (
                      <div className="absolute top-2 right-2 px-2 py-0.5 rounded-full text-xs font-bold bg-orange-100 text-orange-800 dark:bg-orange-900 dark:text-orange-200 shadow-sm border border-orange-200 dark:border-orange-800">
                        LOCKED
                      </div>
                    )}

                    <div className="flex flex-col gap-1 pr-14">
                      <span className="text-sm font-semibold truncate" title={course.instructor?.email}>
                        Prof. {course.instructor?.first_name} {course.instructor?.last_name}
                      </span>
                      {scheduleLabel(course) && (
                        <span className="text-xs text-gray-600 dark:text-gray-400">
                          {scheduleLabel(course)}
                        </span>
                      )}
                    </div>

                    <div className="flex items-center justify-between mt-auto pt-2 border-t border-gray-200 dark:border-slate-700">
                      <div className="text-xs text-gray-500 dark:text-gray-400">
                        Seats: <span className={`font-semibold ${full ? 'text-red-600 dark:text-red-400' : 'text-blue-600 dark:text-blue-400'}`}>{seatsLabel(course)}</span>
                      </div>
                      <Button
                        color="info"
                        label="Enroll"
                        small
                        disabled={blocked}
                        onClick={() => {
                          setSelectedCourseForEnroll(course);
                          setEnrollModalActive(true);
                        }}
                      />
                    </div>
                    {prereqBlocked && (
                      <div className="text-xs text-red-700 dark:text-red-400 bg-red-50 dark:bg-red-950/30 p-2 rounded border border-red-200 dark:border-red-800">
                        <span className="font-bold">Prerequisites not met:</span>{" "}
                        {missingPrereqs.join(", ")}
                      </div>
                    )}
                    {!prereqBlocked && course.prerequisite_names && (
                      <div className="text-xs text-green-700 dark:text-green-400 bg-green-50 dark:bg-green-950/20 p-2 rounded border border-green-200 dark:border-green-800">
                        <span className="font-bold">Prerequisites met</span>
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
          </CardBox>
        ))}
      </div>
      {availableCourses.length === 0 && (
        <div className="p-12 text-center text-gray-500 border-2 border-dashed rounded-xl dark:border-slate-700">
          No courses available to register for right now.
        </div>
      )}

      {enrollModalActive && selectedCourseForEnroll && (
        <CardBoxModal
          title="Confirm Enrollment"
          buttonColor="info"
          buttonLabel="Confirm Enrollment"
          isActive={enrollModalActive}
          onConfirm={() => onEnroll(selectedCourseForEnroll)}
          onCancel={() => { setEnrollModalActive(false); setSelectedCourseForEnroll(null); setError(null); }}
        >
          {error && (
            <div className="mb-4 bg-red-100 border border-red-400 text-red-700 px-4 py-3 rounded relative">
              {error}
            </div>
          )}
          <div className="space-y-4">
             <p className="text-gray-600 dark:text-gray-300">
               Confirm registration for <strong>{selectedCourseForEnroll.name}</strong>?
             </p>
             <div className="p-3 bg-blue-50 dark:bg-slate-800 rounded-lg text-sm">
               <div className="font-bold">Prof. {selectedCourseForEnroll.instructor?.first_name} {selectedCourseForEnroll.instructor?.last_name}</div>
               <div className="text-gray-500">{scheduleLabel(selectedCourseForEnroll)}</div>
               <div className="text-gray-400 text-[10px] mt-1 italic">ID: {selectedCourseForEnroll.id}</div>
             </div>
             {selectedCourseForEnroll.prerequisite_names && (
               <div className="p-3 bg-yellow-50 dark:bg-yellow-900/20 border border-yellow-200 dark:border-yellow-800 rounded text-xs">
                 <p className="text-yellow-800 dark:text-yellow-400 font-bold mb-1">Prerequisites Warning:</p>
                 <p className="text-yellow-700 dark:text-yellow-500">
                   Ensure you have completed: {selectedCourseForEnroll.prerequisite_names}
                 </p>
               </div>
             )}
          </div>
        </CardBoxModal>
      )}
    </SectionMain>
  );
}

"use client";

import { mdiSchool, mdiBookEducation, mdiPlus, mdiDelete, mdiPencil, mdiAccountPlus, mdiAccountMinus, mdiAccountGroup, mdiCalendarClock, mdiArrowRight } from "@mdi/js";
import SectionMain from "../_components/Section/Main";
import SectionTitleLineWithButton from "../_components/Section/TitleLineWithButton";
import CardBox from "../_components/CardBox";
import CardBoxModal from "../_components/CardBox/Modal";
import Button from "../_components/Button";
import FormField from "../_components/FormField";
import { useEffect, useMemo, useState } from "react";
import { 
  fetchCourses, 
  Course, 
  User, 
  fetchUser, 
  fetchMyCourses, 
  RegisteredCourse,
  createCourse,
  updateCourse,
  fetchUsers,
  CreateCourseRequest,
  CourseScheduleSlot,
  ApiError,
  enrollUserToCourse,
  unenrollUserFromCourse,
  fetchCourseStudents,
  selfRegisterForCourse,
  fetchCurrentSemester,
  fetchCurrentSemesterCourses,
  fetchUniqueSemesters,
  fetchAvailableRooms,
  Room,
  SemesterConfig,
} from "@/lib/api";
import { Field, Formik } from "formik";
import EnrollModalWithDrag from "./EnrollModalWithDrag";
import UnenrollModalWithDrag from "./UnenrollModalWithDrag";
import AISetupWizard from "./AISetupWizard";

// ── Constants ────────────────────────────────────────────────────

const WEEK_DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];

const TIME_SLOTS = [
  { label: "Slot 1: 8:30 AM – 10:30 AM", value: "08:30-10:30" },
  { label: "Slot 2: 11:00 AM – 1:00 PM",  value: "11:00-13:00" },
  { label: "Slot 3: 1:30 PM – 3:30 PM",   value: "13:30-15:30" },
];

function parseDaysArray(raw: string): string[] {
  try {
    const parsed = JSON.parse(raw || "[]");
    return Array.isArray(parsed) ? parsed : [];
  } catch {
    return raw ? raw.split(",").map(s => s.trim()).filter(Boolean) : [];
  }
}

// ── Helpers ──────────────────────────────────────────────────────

function semesterLabel(course: Course): string {
  if (!course.semester || !course.year) return "";
  return `${course.semester} ${course.year}`;
}

const TIME_SLOT_LABELS: Record<string, string> = {
  "08:30-10:30": "8:30–10:30 AM",
  "11:00-13:00": "11:00 AM–1:00 PM",
  "13:30-15:30": "1:30–3:30 PM",
};

const timeLabel = (t: string) => TIME_SLOT_LABELS[t] ?? t;

// Order slots Mon→Sat regardless of input order.
function orderSlots(arr: CourseScheduleSlot[]): CourseScheduleSlot[] {
  return WEEK_DAYS
    .map((d) => arr.find((s) => s.day === d))
    .filter((s): s is CourseScheduleSlot => Boolean(s));
}

// Per-day slots for a course, preferring the `schedules` array, falling back
// to the legacy schedule_days × schedule_time for any un-migrated course.
function courseToSlots(course: Course): CourseScheduleSlot[] {
  if (course.schedules && course.schedules.length > 0) {
    return orderSlots(
      course.schedules.map((s) => ({ day: s.day, room_id: s.room_id ?? null, room_number: s.room_number ?? "", schedule_time: s.schedule_time }))
    );
  }
  const days = parseDaysArray(course.schedule_days || "[]");
  if (days.length && course.schedule_time) {
    return orderSlots(days.map((d) => ({ day: d, room_id: null, room_number: course.room_number ?? "", schedule_time: course.schedule_time as string })));
  }
  return [];
}

function scheduleLabel(course: Course): string {
  const slots = courseToSlots(course);
  if (!slots.length) return "";
  const uniqTimes = new Set(slots.map((s) => s.schedule_time));
  const uniqRooms = new Set(slots.map((s) => s.room_number || ""));
  // Compact form when every day shares the same time + room.
  if (uniqTimes.size === 1 && uniqRooms.size === 1) {
    return [slots.map((s) => s.day).join(", "), timeLabel(slots[0].schedule_time), slots[0].room_number]
      .filter(Boolean)
      .join(" · ");
  }
  // Otherwise show each day's own time + room.
  return slots
    .map((s) => `${s.day} ${timeLabel(s.schedule_time)}${s.room_number ? ` @ ${s.room_number}` : ""}`)
    .join(" · ");
}

// Room picker for one schedule slot: only rooms free on that day+time are
// offered (from the admin-managed registry). The currently assigned room is
// kept selectable even if booked elsewhere (server re-validates on save).
function RoomSelect({
  day,
  scheduleTime,
  semester,
  year,
  excludeCourseId,
  roomId,
  roomName,
  onPick,
  className,
}: {
  day: string;
  scheduleTime: string;
  semester?: string;
  year?: number;
  excludeCourseId?: number;
  roomId: number | null | undefined;
  roomName: string;
  onPick: (roomId: number | null, roomName: string) => void;
  className: string;
}) {
  const [rooms, setRooms] = useState<Room[] | null>(null);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    fetchAvailableRooms({
      day,
      schedule_time: scheduleTime,
      semester,
      year,
      exclude_course_id: excludeCourseId,
    })
      .then((resp) => { if (!cancelled) setRooms(resp.items); })
      .catch(() => { if (!cancelled) setRooms(null); })
      .finally(() => { if (!cancelled) setLoading(false); });
    return () => { cancelled = true; };
  }, [day, scheduleTime, semester, year, excludeCourseId]);

  const noneAvailable = rooms !== null && rooms.length === 0 && !roomId;
  const currentMissing = roomId != null && rooms !== null && !rooms.some((r) => r.id === roomId);

  return (
    <div className="w-44 shrink-0">
      <select
        value={roomId != null ? String(roomId) : ""}
        onChange={(e) => {
          const id = e.target.value ? parseInt(e.target.value) : null;
          const all = rooms || [];
          const picked = all.find((r) => r.id === id);
          onPick(id, picked ? picked.name : id != null ? roomName : "");
        }}
        className={`${className} w-full`}
        disabled={loading}
      >
        {loading ? (
          <option value="">Loading rooms…</option>
        ) : noneAvailable ? (
          <option value="">No room available for this time slot</option>
        ) : (
          <>
            <option value="">— No room —</option>
            {currentMissing && (
              <option value={String(roomId)}>{roomName || `Room #${roomId}`} (currently assigned)</option>
            )}
            {(rooms || []).map((r) => (
              <option key={r.id} value={String(r.id)}>
                {r.name}{r.capacity ? ` · ${r.capacity} seats` : ""}
              </option>
            ))}
          </>
        )}
      </select>
      {noneAvailable && (
        <p className="text-[11px] text-amber-600 dark:text-amber-400 mt-0.5">
          No room available for {day} {scheduleTime} — pick another time or add rooms.
        </p>
      )}
    </div>
  );
}

// Per-day schedule editor: pick which weekdays a course meets, and give each
// selected day its own time slot + room (from the room registry). One session per day.
function PerDayScheduleEditor({
  slots,
  onChange,
  semester,
  year,
  excludeCourseId,
}: {
  slots: CourseScheduleSlot[];
  onChange: (next: CourseScheduleSlot[]) => void;
  semester?: string;
  year?: number;
  excludeCourseId?: number;
}) {
  const byDay = (d: string) => slots.find((s) => s.day === d);
  const toggleDay = (day: string, enable: boolean) => {
    const next = enable
      ? [...slots, { day, room_id: null, room_number: "", schedule_time: TIME_SLOTS[0].value }]
      : slots.filter((s) => s.day !== day);
    onChange(orderSlots(next));
  };
  const patch = (day: string, field: "room_number" | "schedule_time", value: string) => {
    onChange(orderSlots(slots.map((s) => (s.day === day ? { ...s, [field]: value } : s))));
  };
  const patchRoom = (day: string, roomId: number | null, roomName: string) => {
    onChange(orderSlots(slots.map((s) => (s.day === day ? { ...s, room_id: roomId, room_number: roomName } : s))));
  };
  const copyFirstToAll = () => {
    const ordered = orderSlots(slots);
    if (ordered.length < 2) return;
    const first = ordered[0];
    onChange(ordered.map((s) => ({ ...s, room_id: first.room_id ?? null, room_number: first.room_number, schedule_time: first.schedule_time })));
  };
  const inputCls = "px-2 py-1.5 border rounded-md text-sm dark:border-slate-600 dark:bg-slate-800";
  return (
    <div className="mb-4">
      <div className="flex items-center justify-between mb-2">
        <label className="block text-sm font-medium">Weekly Schedule (room + time per day)</label>
        {orderSlots(slots).length > 1 && (
          <button type="button" onClick={copyFirstToAll} className="text-xs text-blue-600 dark:text-blue-400 hover:underline">
            Copy first day to all
          </button>
        )}
      </div>
      <div className="space-y-2">
        {WEEK_DAYS.map((day) => {
          const slot = byDay(day);
          const enabled = !!slot;
          return (
            <div key={day} className="flex items-center gap-2">
              <label className="flex items-center gap-1.5 w-20 cursor-pointer select-none shrink-0">
                <input type="checkbox" checked={enabled} onChange={() => toggleDay(day, !enabled)} className="rounded" />
                <span className="text-sm font-medium">{day}</span>
              </label>
              {enabled ? (
                <>
                  <select value={slot!.schedule_time} onChange={(e) => patch(day, "schedule_time", e.target.value)} className={`${inputCls} flex-1`}>
                    {TIME_SLOTS.map((s) => (
                      <option key={s.value} value={s.value}>{s.label}</option>
                    ))}
                  </select>
                  <RoomSelect
                    day={day}
                    scheduleTime={slot!.schedule_time}
                    semester={semester}
                    year={year}
                    excludeCourseId={excludeCourseId}
                    roomId={slot!.room_id ?? null}
                    roomName={slot!.room_number ?? ""}
                    onPick={(rid, rname) => patchRoom(day, rid, rname)}
                    className={inputCls}
                  />
                </>
              ) : (
                <span className="text-xs text-gray-400 dark:text-slate-500 flex-1">Not scheduled</span>
              )}
            </div>
          );
        })}
      </div>
      {orderSlots(slots).length === 0 && (
        <p className="text-xs text-amber-600 dark:text-amber-400 mt-1">Select at least one day (a single day is fine).</p>
      )}
    </div>
  );
}

function seatsLabel(course: Course): string {
  return `${course.enrolled_count ?? 0}/${course.max_seats ?? 30}`;
}

function isFull(course: Course): boolean {
  return (course.enrolled_count ?? 0) >= (course.max_seats ?? 30);
}




// ── Course Card Component ────────────────────────────────────────

function CourseInfoBadges({ course }: { course: Course }) {
  return (
    <div className="flex flex-wrap gap-2 mt-2">
      {course.semester && course.year && (
        <span className="px-2 py-0.5 rounded-full text-xs bg-indigo-100 text-indigo-800 dark:bg-indigo-900 dark:text-indigo-200">
          {semesterLabel(course)}
        </span>
      )}
      <span className={`px-2 py-0.5 rounded-full text-xs ${
        isFull(course) 
          ? "bg-red-100 text-red-800 dark:bg-red-900 dark:text-red-200" 
          : "bg-blue-100 text-blue-800 dark:bg-blue-900 dark:text-blue-200"
      }`}>
        Seats: {seatsLabel(course)} {isFull(course) && "· FULL"}
      </span>
      {scheduleLabel(course) && (
        <span className="px-2 py-0.5 rounded-full text-xs bg-gray-100 text-gray-700 dark:bg-gray-800 dark:text-gray-300">
          {scheduleLabel(course)}
        </span>
      )}
      {course.prerequisite_names && (
        <span className="px-2 py-0.5 rounded-full text-xs bg-yellow-100 text-yellow-800 dark:bg-yellow-900 dark:text-yellow-200">
          Prereqs: {course.prerequisite_names}
        </span>
      )}
    </div>
  );
}

// ── Main Page ────────────────────────────────────────────────────

export default function CoursesPage() {
  const [courses, setCourses] = useState<Course[]>([]);
  const allCourseNames = useMemo(
    () => [...new Set(courses.map(c => c.name))].sort(),
    [courses]
  );
  const [myCourses, setMyCourses] = useState<RegisteredCourse[]>([]);
  const [allMyCourses, setAllMyCourses] = useState<RegisteredCourse[]>([]);
  const [availableCourses, setAvailableCourses] = useState<Course[]>([]);
  const [loading, setLoading] = useState(true);
  const [user, setUser] = useState<User | null>(null);
  const [facultyUsers, setFacultyUsers] = useState<User[]>([]);
  const [allUsers, setAllUsers] = useState<User[]>([]);
  const [courseStudents, setCourseStudents] = useState<{ [courseId: number]: RegisteredCourse[] }>({});
  const [activeTab, setActiveTab] = useState<string>("active");
  const [enrollModalActive, setEnrollModalActive] = useState(false);
  const [unenrollModalActive, setUnenrollModalActive] = useState(false);
  const [selectedCourseForEnroll, setSelectedCourseForEnroll] = useState<Course | null>(null);
  const [showStudents, setShowStudents] = useState<{ [courseId: number]: boolean }>({});
  const [semConfig, setSemConfig] = useState<SemesterConfig | null>(null);
  const [semesterFilter, setSemesterFilter] = useState<string>("current");
  
  // Modal states
  const [isAddModalActive, setIsAddModalActive] = useState(false);
  const [isDeleteModalActive, setIsDeleteModalActive] = useState(false);
  const [isEditModalActive, setIsEditModalActive] = useState(false);
  const [uniqueSemesters, setUniqueSemesters] = useState<{semester: string, year: number}[]>([]);
  const [selectedCourse, setSelectedCourse] = useState<Course | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [successMsg, setSuccessMsg] = useState<string | null>(null);
  const [aiWizardCourse, setAiWizardCourse] = useState<Course | null>(null);

  useEffect(() => {
    const loadData = async () => {
      try {
        const [userData, semData, uniqueSems] = await Promise.all([
          fetchUser(),
          fetchCurrentSemester(),
          fetchUniqueSemesters(),
        ]);
        setUser(userData);
        setSemConfig(semData);
        setUniqueSemesters(uniqueSems || []);

        if (userData.role === "Admin") {
          setActiveTab("active");
          const coursesResponse = await fetchCourses(1, 100);
          setCourses(coursesResponse.items);
          
          try {
            const usersResponse = await fetchUsers(1, 100);
            const faculty = usersResponse.items.filter(u => u.role === "Faculty");
            setFacultyUsers(faculty);
            setAllUsers(usersResponse.items);
          } catch (err) {
            console.error("Failed to fetch users:", err);
          }
        } else if (userData.role === "Student") {
          setActiveTab("my-courses");
          const registeredCourses = await fetchMyCourses(1, 100);
          setAllMyCourses(registeredCourses);
          const currentCourses = registeredCourses.filter(rc => 
            rc.course?.is_active === true
          );
          setMyCourses(currentCourses);
          // Available = current semester active courses not already enrolled
          const csResponse = await fetchCurrentSemesterCourses(1, 100);
          const enrolledCourseIds = registeredCourses.map(rc => rc.course_id);
          const available = csResponse.items.filter(course => !enrolledCourseIds.includes(course.id));
          setAvailableCourses(available);
        } else if (userData.role === "Faculty") {
          setActiveTab("teaching");
          const coursesResponse = await fetchCourses(1, 100);
          const allTeachingCourses = coursesResponse.items.filter(c => c.instructor_id === userData.id);
          setCourses(allTeachingCourses);
          
          const allRegistrations: RegisteredCourse[] = [];
          for (const course of allTeachingCourses) {
            try {
              const students = await fetchCourseStudents(course.id, 1, 100);
              allRegistrations.push(...students);
            } catch (err) {
              console.error(`Failed to fetch students for course ${course.id}:`, err);
            }
          }
          setMyCourses(allRegistrations);
        }
      } catch (error) {
        console.error("Failed to load courses:", error);
        setError(error instanceof ApiError ? error.message : "Failed to load courses");
      } finally {
        setLoading(false);
      }
    };

    loadData();
  }, []);

  // ── Handlers ─────────────────────────────────────────────────

  const reloadAdminCourses = async () => {
    const coursesResponse = await fetchCourses(1, 100);
    setCourses(coursesResponse.items);
  };

  const handleAddCourse = async (values: CreateCourseRequest) => {
    try {
      setError(null);
      const created = await createCourse(values);
      await reloadAdminCourses();
      setIsAddModalActive(false);
      setAiWizardCourse(created);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to create course");
    }
  };

  const handleSetInactiveCourse = async () => {
    if (!selectedCourse) return;
    try {
      setError(null);
      await updateCourse(selectedCourse.id, { is_active: false });
      await reloadAdminCourses();
      setIsDeleteModalActive(false);
      setSelectedCourse(null);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to set course inactive");
    }
  };

  const handleEditCourse = async (values: Record<string, any>) => {
    if (!selectedCourse) return;
    const updateData: any = { ...values };
    if (typeof updateData.is_active === 'string') {
      updateData.is_active = updateData.is_active === 'true';
    }
    if (typeof updateData.instructor_id === 'string') {
      updateData.instructor_id = parseInt(updateData.instructor_id);
    }
    if (typeof updateData.max_seats === 'string') {
      updateData.max_seats = parseInt(updateData.max_seats);
    }
    if (typeof updateData.year === 'string') {
      updateData.year = parseInt(updateData.year);
    }
    try {
      setError(null);
      await updateCourse(selectedCourse.id, updateData);
      await reloadAdminCourses();
      setIsEditModalActive(false);
      setSelectedCourse(null);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to update course");
    }
  };

  const loadCourseStudents = async (courseId: number) => {
    try {
      const students = await fetchCourseStudents(courseId, 1, 100);
      setCourseStudents(prev => ({ ...prev, [courseId]: students }));
    } catch (err) {
      console.error("Failed to load course students:", err);
    }
  };

  // Semester Advance logic removed to Semantic Config page

  const handleUnenrollUser = async (courseId: number, userId: number) => {
    try {
      setError(null);
      await unenrollUserFromCourse(courseId, userId);
      await loadCourseStudents(courseId);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to unenroll user");
    }
  };

  // ── Filter helpers ───────────────────────────────────────────

  const adminFilteredCourses = (isActive: boolean) => {
    let filtered = courses.filter(c => c.is_active === isActive);
    if (semesterFilter !== "all" && isActive) {
      if (semesterFilter === "current" && semConfig) {
        filtered = filtered.filter(c => c.semester === semConfig.current_semester && c.year === semConfig.current_year);
      } else {
        const [fSem, fYear] = semesterFilter.split(" ");
        filtered = filtered.filter(c => c.semester === fSem && c.year === parseInt(fYear));
      }
    }
    return filtered;
  };

  // ── Rendering ────────────────────────────────────────────────

  if (loading) {
    return (
      <SectionMain>
        <div className="flex items-center justify-center h-64">
          <div className="text-lg">Loading...</div>
        </div>
      </SectionMain>
    );
  }

  if (!user) {
    return (
      <SectionMain>
        <div className="flex items-center justify-center h-64">
          <div className="text-lg text-red-600">Failed to load user data</div>
        </div>
      </SectionMain>
    );
  }

  const getIcon = () => user.role === "Admin" ? mdiSchool : mdiBookEducation;
  const getTitle = () => {
    if (user.role === "Admin") return "Courses Management";
    if (user.role === "Faculty") return "My Courses";
    return "Courses";
  };

  const ErrorBanner = () => error ? (
    <div className="mb-4 p-3 bg-red-100 text-red-700 rounded-md dark:bg-red-900/20 dark:text-red-400">
      {error}
      <button className="ml-2 underline text-sm" onClick={() => setError(null)}>dismiss</button>
    </div>
  ) : null;

  const SuccessBanner = () => successMsg ? (
    <div className="mb-4 p-3 bg-green-100 text-green-700 rounded-md dark:bg-green-900/20 dark:text-green-400">
      {successMsg}
    </div>
  ) : null;

  // ════════════════════════════════════════════════════════════════
  // ADMIN VIEW
  // ════════════════════════════════════════════════════════════════
  if (user.role === "Admin") {
    return (
      <SectionMain>
        <SectionTitleLineWithButton icon={getIcon()} title={getTitle()} main>
          <div className="flex space-x-2">
            <Button
              icon={mdiPlus}
              label="Add Course"
              color="info"
              roundedFull
              small
              onClick={() => setIsAddModalActive(true)}
            />
          </div>
        </SectionTitleLineWithButton>

        <div className="flex justify-end mb-4">
          <select
            className="text-sm border rounded px-2 py-1 dark:bg-slate-800 dark:border-slate-600 max-w-full"
            value={semesterFilter}
            onChange={(e) => setSemesterFilter(e.target.value)}
          >
            <option value="current">Current Semester Only</option>
            {uniqueSemesters.map((s, idx) => (
              <option key={idx} value={`${s.semester} ${s.year}`}>
                {s.semester} {s.year}
              </option>
            ))}
            <option value="all">All Semesters</option>
          </select>
        </div>

        <ErrorBanner />
        <SuccessBanner />

        <CardBox>
          <div className="space-y-4">
            <div className="flex border-b dark:border-slate-700 mb-4">
              <button
                onClick={() => setActiveTab("active")}
                className={`px-4 py-2 font-semibold ${
                  activeTab === "active"
                    ? "border-b-2 border-blue-500 text-blue-600 dark:text-blue-400"
                    : "text-gray-600 dark:text-slate-400 hover:text-gray-800 dark:hover:text-slate-200"
                }`}
              >
                Active Courses ({adminFilteredCourses(true).length})
              </button>
              <button
                onClick={() => setActiveTab("inactive")}
                className={`px-4 py-2 font-semibold ${
                  activeTab === "inactive"
                    ? "border-b-2 border-blue-500 text-blue-600 dark:text-blue-400"
                    : "text-gray-600 dark:text-slate-400 hover:text-gray-800 dark:hover:text-slate-200"
                }`}
              >
                Inactive / Past ({courses.filter(c => !c.is_active).length})
              </button>
            </div>

            {activeTab === "active" ? (
              <>
                {adminFilteredCourses(true).length === 0 ? (
                  <p className="text-gray-600 dark:text-slate-400">No active courses{semesterFilter === "current" ? ` for ${semConfig?.current_semester} ${semConfig?.current_year}` : ""}.</p>
                ) : (
                  <div className="space-y-3">
                    {adminFilteredCourses(true).map((course) => (
                      <div
                        key={course.id}
                        className="p-3 sm:p-4 border rounded-lg dark:border-slate-700 hover:bg-gray-50 dark:hover:bg-slate-700"
                      >
                        {/* Info row */}
                        <div
                          className="flex-1 cursor-pointer min-w-0"
                          onClick={() => window.location.href = `/courses/${course.id}`}
                        >
                          <h3 className="font-semibold text-base sm:text-lg hover:text-blue-600 dark:hover:text-blue-400 truncate">
                            {course.name}
                          </h3>
                          {course.instructor && (
                            <p className="text-xs sm:text-sm text-gray-500 dark:text-slate-400 mt-0.5 truncate">
                              {course.instructor.first_name} {course.instructor.last_name}
                              <span className="hidden sm:inline"> ({course.instructor.email})</span>
                            </p>
                          )}
                          <CourseInfoBadges course={course} />
                        </div>
                        {/* Action buttons — wrap on mobile */}
                        <div
                          className="flex flex-wrap gap-1.5 mt-2 pt-2 border-t dark:border-slate-700"
                          onClick={(e) => e.stopPropagation()}
                        >
                          <Button icon={mdiAccountPlus} color="success" small label="Enroll"
                            onClick={async () => {
                              setSelectedCourseForEnroll(course);
                              await loadCourseStudents(course.id);
                              setEnrollModalActive(true);
                            }}
                          />
                          <Button icon={mdiAccountMinus} color="warning" small label="Unenroll"
                            onClick={async () => {
                              setSelectedCourseForEnroll(course);
                              await loadCourseStudents(course.id);
                              setUnenrollModalActive(true);
                            }}
                          />
                          <Button icon={mdiAccountGroup} color="info" small
                            label={showStudents[course.id] ? "Hide" : "Students"}
                            onClick={async () => {
                              if (!showStudents[course.id]) await loadCourseStudents(course.id);
                              setShowStudents(prev => ({ ...prev, [course.id]: !prev[course.id] }));
                            }}
                          />
                          <Button icon={mdiPencil} color="info" small
                            onClick={() => { setSelectedCourse(course); setIsEditModalActive(true); }}
                          />
                          <Button icon={mdiDelete} color="danger" small
                            onClick={() => { setSelectedCourse(course); setIsDeleteModalActive(true); }}
                          />
                        </div>
                        {/* Enrolled students expansion */}
                        {showStudents[course.id] && courseStudents[course.id] && (
                          <div className="mt-3 pt-3 border-t dark:border-slate-700">
                            <p className="text-sm font-semibold mb-2">Enrolled Students ({courseStudents[course.id].length}):</p>
                            {courseStudents[course.id].length === 0 ? (
                              <p className="text-sm text-gray-500 dark:text-slate-400">No enrolled students.</p>
                            ) : (
                              <div className="space-y-2">
                                {courseStudents[course.id].map((reg) => (
                                  <div key={reg.id} className="flex items-center justify-between gap-2 text-sm min-w-0">
                                    <span className="truncate min-w-0 text-gray-700 dark:text-slate-300">
                                      {reg.user?.first_name} {reg.user?.last_name}
                                      <span className="hidden sm:inline text-gray-400"> ({reg.user?.email})</span>
                                    </span>
                                    <Button icon={mdiAccountMinus} color="danger" small label="Unenroll"
                                      onClick={() => handleUnenrollUser(course.id, reg.user_id)}
                                    />
                                  </div>
                                ))}
                              </div>
                            )}
                          </div>
                        )}
                      </div>
                    ))}
                  </div>
                )}
              </>
            ) : activeTab === "inactive" ? (
              <>
                {courses.filter(c => !c.is_active).length === 0 ? (
                  <p className="text-gray-600 dark:text-slate-400">No inactive courses.</p>
                ) : (
                  <div className="space-y-3">
                    {courses.filter(c => !c.is_active).map((course) => (
                      <div key={course.id} className="p-3 sm:p-4 border rounded-lg dark:border-slate-700 hover:bg-gray-50 dark:hover:bg-slate-700">
                        <div className="min-w-0">
                          <div className="flex items-start justify-between gap-2">
                            <h3 className="font-semibold text-base sm:text-lg truncate">{course.name}</h3>
                            <span className="shrink-0 px-2 py-0.5 rounded-full text-xs font-semibold bg-red-100 text-red-800 dark:bg-red-900 dark:text-red-200">
                              Inactive
                            </span>
                          </div>
                          {course.instructor && (
                            <p className="text-xs sm:text-sm text-gray-500 dark:text-slate-400 mt-0.5 truncate">
                              {course.instructor.first_name} {course.instructor.last_name}
                            </p>
                          )}
                          <CourseInfoBadges course={course} />
                        </div>
                        <div className="flex flex-wrap gap-1.5 mt-2 pt-2 border-t dark:border-slate-700">
                          <Button icon={mdiPencil} color="info" small
                            onClick={() => { setSelectedCourse(course); setIsEditModalActive(true); }}
                          />
                          <Button icon={mdiDelete} color="success" small label="Reactivate"
                            onClick={async () => {
                              try {
                                setError(null);
                                await updateCourse(course.id, { is_active: true });
                                await reloadAdminCourses();
                              } catch (err) {
                                setError(err instanceof ApiError ? err.message : "Failed to reactivate");
                              }
                            }}
                          />
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </>
            ) : null}
          </div>
        </CardBox>

        {/* ── Add Course Modal ── */}
        {isAddModalActive && (
          <Formik
            initialValues={{
              name: "",
              instructor_id: facultyUsers.length > 0 ? facultyUsers[0].id : 0,
              semester: semConfig?.current_semester || "Spring",
              year: semConfig?.current_year || 2026,
              max_seats: 30,
              prerequisite_names: "",
              schedules: [] as CourseScheduleSlot[],
            }}
            onSubmit={(values) => handleAddCourse({
              ...values,
              instructor_id: typeof values.instructor_id === 'string' ? parseInt(values.instructor_id) : values.instructor_id,
              max_seats: typeof values.max_seats === 'string' ? parseInt(values.max_seats) : values.max_seats,
              year: typeof values.year === 'string' ? parseInt(values.year) : values.year,
            })}
          >
            {({ submitForm, values, setFieldValue }) => (
              <CardBoxModal
                title="Add New Course"
                buttonColor="info"
                buttonLabel="Create Course"
                isActive={isAddModalActive}
                onConfirm={submitForm}
                onCancel={() => { setIsAddModalActive(false); setError(null); }}
              >
                {error && <div className="mb-4 p-3 bg-red-100 text-red-700 rounded-md dark:bg-red-900/20 dark:text-red-400">{error}</div>}
                <FormField label="Course Name" labelFor="name">
                  {({ className }: { className: string }) => <Field name="name" id="name" placeholder="e.g. Database Management Systems" className={className} required />}
                </FormField>
                <FormField label="Instructor" labelFor="instructor_id">
                  {({ className }: { className: string }) => (
                    <Field name="instructor_id" id="instructor_id" component="select" className={className}>
                      {facultyUsers.length === 0 ? (
                        <option value={0}>No faculty available</option>
                      ) : (
                        facultyUsers.map((f) => (
                          <option key={f.id} value={f.id}>{f.first_name} {f.last_name} ({f.email})</option>
                        ))
                      )}
                    </Field>
                  )}
                </FormField>
                <div className="grid grid-cols-2 gap-4">
                  <FormField label="Semester" labelFor="semester">
                    {({ className }: { className: string }) => (
                      <Field name="semester" id="semester" component="select" className={className}>
                        <option value="Spring">Spring</option>
                        <option value="Summer">Summer</option>
                        <option value="Fall">Fall</option>
                      </Field>
                    )}
                  </FormField>
                  <FormField label="Year" labelFor="year">
                    {({ className }: { className: string }) => <Field name="year" id="year" type="number" className={className} />}
                  </FormField>
                </div>
                <FormField label="Max Seats" labelFor="max_seats">
                  {({ className }: { className: string }) => <Field name="max_seats" id="max_seats" type="number" className={className} />}
                </FormField>
                <PerDayScheduleEditor
                  slots={values.schedules}
                  onChange={(next) => setFieldValue("schedules", next)}
                  semester={values.semester}
                  year={typeof values.year === "string" ? parseInt(values.year) : values.year}
                />
                <div className="mb-4">
                  <label className="block text-sm font-medium mb-2">Prerequisites</label>
                  <div className="max-h-48 overflow-y-auto border rounded-md p-2 space-y-1 dark:border-slate-600 bg-white dark:bg-slate-800">
                    {allCourseNames.filter(n => n !== values.name).length === 0 ? (
                      <p className="text-sm text-gray-400 dark:text-slate-500 p-1">No other courses in database</p>
                    ) : (
                      allCourseNames.filter(n => n !== values.name).map(name => {
                        const selected = values.prerequisite_names
                          ? values.prerequisite_names.split(",").map(s => s.trim()).filter(Boolean)
                          : [];
                        const checked = selected.includes(name);
                        return (
                          <label key={name} className="flex items-center gap-2 cursor-pointer hover:bg-gray-50 dark:hover:bg-slate-700 px-1 py-0.5 rounded">
                            <input
                              type="checkbox"
                              checked={checked}
                              onChange={() => {
                                const next = checked ? selected.filter(p => p !== name) : [...selected, name];
                                setFieldValue("prerequisite_names", next.join(", "));
                              }}
                              className="rounded"
                            />
                            <span className="text-sm">{name}</span>
                          </label>
                        );
                      })
                    )}
                  </div>
                  {values.prerequisite_names && (
                    <p className="text-xs text-gray-500 mt-1">Selected: {values.prerequisite_names}</p>
                  )}
                </div>
              </CardBoxModal>
            )}
          </Formik>
        )}

        {/* ── Edit Course Modal ── */}
        {isEditModalActive && selectedCourse && (
          <Formik
            initialValues={{
              name: selectedCourse.name,
              instructor_id: selectedCourse.instructor_id,
              is_active: selectedCourse.is_active ?? true,
              semester: selectedCourse.semester || "",
              year: selectedCourse.year || 2026,
              max_seats: selectedCourse.max_seats || 30,
              prerequisite_names: selectedCourse.prerequisite_names || "",
              schedules: courseToSlots(selectedCourse),
            }}
            onSubmit={handleEditCourse}
          >
            {({ submitForm, values, setFieldValue }) => (
              <CardBoxModal
                title="Edit Course"
                buttonColor="info"
                buttonLabel="Update Course"
                isActive={isEditModalActive}
                onConfirm={submitForm}
                onCancel={() => { setIsEditModalActive(false); setSelectedCourse(null); setError(null); }}
              >
                {error && <div className="mb-4 p-3 bg-red-100 text-red-700 rounded-md dark:bg-red-900/20 dark:text-red-400">{error}</div>}
                <FormField label="Course Name" labelFor="name">
                  {({ className }: { className: string }) => <Field name="name" id="name" className={className} required />}
                </FormField>
                <FormField label="Instructor" labelFor="instructor_id">
                  {({ className }: { className: string }) => (
                    <Field name="instructor_id" id="instructor_id" component="select" className={className}>
                      {facultyUsers.map((f) => (
                        <option key={f.id} value={f.id}>{f.first_name} {f.last_name} ({f.email})</option>
                      ))}
                    </Field>
                  )}
                </FormField>
                <FormField label="Status" labelFor="is_active">
                  {({ className }: { className: string }) => (
                    <Field name="is_active" id="is_active" component="select" className={className}>
                      <option value="true">Active</option>
                      <option value="false">Inactive</option>
                    </Field>
                  )}
                </FormField>
                <div className="grid grid-cols-2 gap-4">
                  <FormField label="Semester" labelFor="semester">
                    {({ className }: { className: string }) => (
                      <Field name="semester" id="semester" component="select" className={className}>
                        <option value="Spring">Spring</option>
                        <option value="Summer">Summer</option>
                        <option value="Fall">Fall</option>
                      </Field>
                    )}
                  </FormField>
                  <FormField label="Year" labelFor="year">
                    {({ className }: { className: string }) => <Field name="year" id="year" type="number" className={className} />}
                  </FormField>
                </div>
                <FormField label="Max Seats" labelFor="max_seats">
                  {({ className }: { className: string }) => <Field name="max_seats" id="max_seats" type="number" className={className} />}
                </FormField>
                <PerDayScheduleEditor
                  slots={values.schedules}
                  onChange={(next) => setFieldValue("schedules", next)}
                  semester={values.semester}
                  year={typeof values.year === "string" ? parseInt(values.year) : values.year}
                  excludeCourseId={selectedCourse?.id}
                />
                <div className="mb-4">
                  <label className="block text-sm font-medium mb-2">Prerequisites</label>
                  <div className="max-h-48 overflow-y-auto border rounded-md p-2 space-y-1 dark:border-slate-600 bg-white dark:bg-slate-800">
                    {allCourseNames.filter(n => n !== values.name).length === 0 ? (
                      <p className="text-sm text-gray-400 dark:text-slate-500 p-1">No other courses in database</p>
                    ) : (
                      allCourseNames.filter(n => n !== values.name).map(name => {
                        const selected = values.prerequisite_names
                          ? values.prerequisite_names.split(",").map(s => s.trim()).filter(Boolean)
                          : [];
                        const checked = selected.includes(name);
                        return (
                          <label key={name} className="flex items-center gap-2 cursor-pointer hover:bg-gray-50 dark:hover:bg-slate-700 px-1 py-0.5 rounded">
                            <input
                              type="checkbox"
                              checked={checked}
                              onChange={() => {
                                const next = checked ? selected.filter(p => p !== name) : [...selected, name];
                                setFieldValue("prerequisite_names", next.join(", "));
                              }}
                              className="rounded"
                            />
                            <span className="text-sm">{name}</span>
                          </label>
                        );
                      })
                    )}
                  </div>
                  {values.prerequisite_names && (
                    <p className="text-xs text-gray-500 mt-1">Selected: {values.prerequisite_names}</p>
                  )}
                </div>
              </CardBoxModal>
            )}
          </Formik>
        )}

        {/* Set Inactive Modal */}
        {isDeleteModalActive && selectedCourse && (
          <CardBoxModal
            title="Set Course Inactive"
            buttonColor="danger"
            buttonLabel="Deactivate"
            isActive={isDeleteModalActive}
            onConfirm={handleSetInactiveCourse}
            onCancel={() => { setIsDeleteModalActive(false); setSelectedCourse(null); setError(null); }}
          >
            <p className="mb-4">
              Are you sure you want to deactivate <strong>{selectedCourse.name}</strong>?
              This will hide it from active course listings.
            </p>
          </CardBoxModal>
        )}

        {/* Enroll/Unenroll Modals */}
        {enrollModalActive && selectedCourseForEnroll && (
          <EnrollModalWithDrag
            isActive={enrollModalActive}
            courseName={selectedCourseForEnroll.name}
            allUsers={allUsers}
            enrolledStudents={(courseStudents[selectedCourseForEnroll.id] || []).map((rc) => rc.user).filter((u): u is User => u !== undefined)}
            onEnroll={async (userIds) => {
              try {
                setError(null);
                for (const userId of userIds) { await enrollUserToCourse(selectedCourseForEnroll.id, userId); }
                await loadCourseStudents(selectedCourseForEnroll.id);
                await reloadAdminCourses();
                setEnrollModalActive(false);
                setSelectedCourseForEnroll(null);
              } catch (err) {
                setError(err instanceof ApiError ? err.message : "Failed to enroll users");
                throw err;
              }
            }}
            onCancel={() => { setEnrollModalActive(false); setSelectedCourseForEnroll(null); setError(null); }}
            error={error}
          />
        )}

        {unenrollModalActive && selectedCourseForEnroll && (
          <UnenrollModalWithDrag
            isActive={unenrollModalActive}
            courseName={selectedCourseForEnroll.name}
            enrolledStudents={(courseStudents[selectedCourseForEnroll.id] || []).map((rc) => rc.user).filter((user): user is User => user !== undefined)}
            onUnenroll={async (userIds) => {
              try {
                setError(null);
                for (const userId of userIds) { await unenrollUserFromCourse(selectedCourseForEnroll.id, userId); }
                await loadCourseStudents(selectedCourseForEnroll.id);
                await reloadAdminCourses();
                setUnenrollModalActive(false);
                setSelectedCourseForEnroll(null);
              } catch (err) {
                setError(err instanceof ApiError ? err.message : "Failed to unenroll users");
                throw err;
              }
            }}
            onCancel={() => { setUnenrollModalActive(false); setSelectedCourseForEnroll(null); setError(null); }}
            error={error}
          />
        )}

        {/* AI Setup Wizard — shown after course creation */}
        {aiWizardCourse && (
          <AISetupWizard
            courseId={aiWizardCourse.id}
            courseName={aiWizardCourse.name}
            onDone={() => setAiWizardCourse(null)}
            onSkip={() => setAiWizardCourse(null)}
          />
        )}
      </SectionMain>
    );
  }

  // ════════════════════════════════════════════════════════════════
  // STUDENT VIEW
  // ════════════════════════════════════════════════════════════════
  if (user.role === "Student") {
    const activeMyCourses = allMyCourses.filter(rc => rc.course?.is_active === true);
    const inactiveMyCourses = allMyCourses.filter(rc => rc.course?.is_active === false);

    // Group inactive by semester/year for history view
    const historyBySemester: Record<string, RegisteredCourse[]> = {};
    inactiveMyCourses.forEach(rc => {
      const key = rc.course?.semester && rc.course?.year
        ? `${rc.course.semester} ${rc.course.year}`
        : "Unknown";
      if (!historyBySemester[key]) historyBySemester[key] = [];
      historyBySemester[key].push(rc);
    });
    const historySemesterKeys = Object.keys(historyBySemester).sort((a, b) => b.localeCompare(a));

    return (
      <SectionMain>
        <SectionTitleLineWithButton icon={getIcon()} title={getTitle()} main />

        <ErrorBanner />
        <SuccessBanner />

        <CardBox>
          <div className="space-y-4">
            {/* Tabs */}
            <div className="flex border-b dark:border-slate-700 mb-4 overflow-x-auto">
              {[
                { id: "my-courses", label: `Active Courses (${activeMyCourses.length})` },
                { id: "inactive", label: `Inactive Courses (${inactiveMyCourses.length})` },
                { id: "history", label: `Semester History (${historySemesterKeys.length} sems)` },
                { id: "available", label: `Register (${availableCourses.length})` },
              ].map(tab => (
                <button
                  key={tab.id}
                  onClick={() => setActiveTab(tab.id)}
                  className={`px-4 py-2 text-sm font-semibold whitespace-nowrap ${
                    activeTab === tab.id
                      ? "border-b-2 border-blue-500 text-blue-600 dark:text-blue-400"
                      : "text-gray-600 dark:text-slate-400 hover:text-gray-800 dark:hover:text-slate-200"
                  }`}
                >
                  {tab.label}
                </button>
              ))}
            </div>

            {/* Active Courses */}
            {activeTab === "my-courses" && (
              <>
                {activeMyCourses.length === 0 ? (
                  <p className="text-gray-600 dark:text-slate-400 py-4">No active course enrollments.</p>
                ) : (
                  <div className="space-y-3">
                    {activeMyCourses.map((rc) => (
                      <div key={rc.id} className="p-4 border rounded-lg dark:border-slate-700 hover:bg-gray-50 dark:hover:bg-slate-700 cursor-pointer"
                        onClick={() => rc.course_id && (window.location.href = `/courses/${rc.course_id}`)}>
                        <div className="flex justify-between items-start">
                          <div className="flex-1">
                            <h3 className="font-semibold text-lg hover:text-blue-600 dark:hover:text-blue-400">{rc.course?.name || "Unknown"}</h3>
                            {rc.course?.instructor && (
                              <p className="text-sm text-gray-500 dark:text-slate-400 mt-1">
                                Instructor: {rc.course.instructor.first_name} {rc.course.instructor.last_name}
                              </p>
                            )}
                            {rc.course && <CourseInfoBadges course={rc.course} />}
                          </div>
                          <span className="ml-4 px-3 py-1 rounded-full text-xs font-semibold bg-green-100 text-green-800 dark:bg-green-900 dark:text-green-200">Active</span>
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </>
            )}

            {/* Inactive Courses */}
            {activeTab === "inactive" && (
              <>
                {inactiveMyCourses.length === 0 ? (
                  <p className="text-gray-600 dark:text-slate-400 py-4">No inactive/past course enrollments.</p>
                ) : (
                  <div className="space-y-3">
                    {inactiveMyCourses.map((rc) => (
                      <div key={rc.id} className="p-4 border rounded-lg dark:border-slate-700 opacity-80">
                        <div className="flex justify-between items-start">
                          <div className="flex-1">
                            <h3 className="font-semibold text-lg">{rc.course?.name || "Unknown"}</h3>
                            {rc.course?.instructor && (
                              <p className="text-sm text-gray-500 dark:text-slate-400 mt-1">
                                Instructor: {rc.course.instructor.first_name} {rc.course.instructor.last_name}
                              </p>
                            )}
                            {rc.course && (
                              <div className="flex flex-wrap gap-2 mt-2">
                                {rc.course.semester && rc.course.year && (
                                  <span className="px-2 py-0.5 rounded-full text-xs bg-gray-100 text-gray-700 dark:bg-gray-800 dark:text-gray-300">
                                    {rc.course.semester} {rc.course.year}
                                  </span>
                                )}
                              </div>
                            )}
                          </div>
                          <span className="ml-4 px-3 py-1 rounded-full text-xs font-semibold bg-gray-100 text-gray-700 dark:bg-slate-700 dark:text-slate-300">Completed</span>
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </>
            )}

            {/* Semester History */}
            {activeTab === "history" && (
              <>
                {historySemesterKeys.length === 0 ? (
                  <p className="text-gray-600 dark:text-slate-400 py-4">No past semester history yet.</p>
                ) : (
                  <div className="space-y-6">
                    {historySemesterKeys.map(sem => (
                      <div key={sem}>
                        <h3 className="text-base font-bold text-gray-700 dark:text-slate-300 mb-2 flex items-center gap-2">
                          <span className="px-2 py-0.5 rounded bg-indigo-100 dark:bg-indigo-900/40 text-indigo-700 dark:text-indigo-300 text-sm">{sem}</span>
                        </h3>
                        <div className="space-y-2 pl-3 border-l-2 border-indigo-200 dark:border-indigo-800">
                          {historyBySemester[sem].map(rc => (
                            <div key={rc.id} className="p-3 border rounded-lg dark:border-slate-700 bg-white dark:bg-slate-800">
                              <div className="flex justify-between items-center">
                                <div>
                                  <p className="font-semibold">{rc.course?.name || "Unknown"}</p>
                                  {rc.course?.instructor && (
                                    <p className="text-xs text-gray-500 dark:text-slate-400">
                                      {rc.course.instructor.first_name} {rc.course.instructor.last_name}
                                    </p>
                                  )}
                                </div>
                                <span className="px-2 py-0.5 rounded-full text-xs bg-gray-100 text-gray-600 dark:bg-slate-700 dark:text-slate-300">Completed</span>
                              </div>
                            </div>
                          ))}
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </>
            )}

            {/* Available to Register */}
            {activeTab === "available" && (
              <>
                {availableCourses.length === 0 ? (
                  <p className="text-gray-600 dark:text-slate-400 py-4">No courses available for registration this semester.</p>
                ) : (
                  <div className="space-y-3">
                    {availableCourses.map((course) => (
                      <div key={course.id} className="p-4 border rounded-lg dark:border-slate-700 hover:bg-gray-50 dark:hover:bg-slate-700">
                        <div className="flex justify-between items-start">
                          <div className="flex-1">
                            <h3 className="font-semibold text-lg">{course.name}</h3>
                            {course.instructor && (
                              <p className="text-sm text-gray-500 dark:text-slate-400 mt-1">
                                Instructor: {course.instructor.first_name} {course.instructor.last_name}
                              </p>
                            )}
                            <CourseInfoBadges course={course} />
                          </div>
                          <button
                            className={`ml-4 px-3 py-1.5 rounded text-sm font-semibold transition-colors ${
                              isFull(course)
                                ? "bg-gray-200 text-gray-500 cursor-not-allowed dark:bg-slate-700 dark:text-slate-400"
                                : "bg-blue-600 text-white hover:bg-blue-700"
                            }`}
                            disabled={isFull(course)}
                            onClick={async () => {
                              try {
                                setError(null);
                                await selfRegisterForCourse(course.id);
                                setSuccessMsg(`Enrolled in ${course.name}!`);
                                // Refresh
                                const registeredCourses = await fetchMyCourses(1, 100);
                                setAllMyCourses(registeredCourses);
                                const enrolledIds = registeredCourses.map(rc => rc.course_id);
                                const csResponse = await fetchCurrentSemesterCourses(1, 100);
                                setAvailableCourses(csResponse.items.filter(c => !enrolledIds.includes(c.id)));
                                setTimeout(() => setSuccessMsg(null), 3000);
                              } catch (err) {
                                setError(err instanceof ApiError ? err.message : "Registration failed");
                              }
                            }}
                          >
                            {isFull(course) ? "Full" : "Register"}
                          </button>
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </>
            )}
          </div>
        </CardBox>
      </SectionMain>
    );
  }

  // ════════════════════════════════════════════════════════════════
  // FACULTY VIEW
  // ════════════════════════════════════════════════════════════════
  if (user.role === "Faculty") {
    return (
      <SectionMain>
        <SectionTitleLineWithButton icon={getIcon()} title={getTitle()} main />

        <ErrorBanner />

        <CardBox>
          <div className="space-y-4">
            <div className="flex border-b dark:border-slate-700 mb-4">
              <button
                onClick={() => setActiveTab("teaching")}
                className={`px-4 py-2 font-semibold ${
                  activeTab === "teaching"
                    ? "border-b-2 border-blue-500 text-blue-600 dark:text-blue-400"
                    : "text-gray-600 dark:text-slate-400 hover:text-gray-800 dark:hover:text-slate-200"
                }`}
              >
                Current Courses ({courses.filter(c => c.is_active).length})
              </button>
              <button
                onClick={() => setActiveTab("taught")}
                className={`px-4 py-2 font-semibold ${
                  activeTab === "taught"
                    ? "border-b-2 border-blue-500 text-blue-600 dark:text-blue-400"
                    : "text-gray-600 dark:text-slate-400 hover:text-gray-800 dark:hover:text-slate-200"
                }`}
              >
                Past Courses ({courses.filter(c => !c.is_active).length})
              </button>
            </div>

            {activeTab === "teaching" ? (
              <>
                <h2 className="text-xl font-semibold mb-4">Currently Teaching</h2>
                {courses.filter(c => c.is_active).length === 0 ? (
                  <p className="text-gray-600 dark:text-slate-400">No active courses assigned.</p>
                ) : (
                  <div className="space-y-3">
                    {courses.filter(c => c.is_active).map((course) => {
                      const registrationCount = myCourses.filter(reg => reg.course_id === course.id).length;
                      return (
                        <div key={course.id} className="p-4 border rounded-lg dark:border-slate-700 hover:bg-gray-50 dark:hover:bg-slate-700">
                          <div className="flex justify-between items-start">
                            <div className="flex-1 cursor-pointer" onClick={() => window.location.href = `/courses/${course.id}`}>
                              <h3 className="font-semibold text-lg hover:text-blue-600 dark:hover:text-blue-400">{course.name}</h3>
                              <p className="text-sm text-gray-500 dark:text-slate-400">Registrations: {registrationCount}</p>
                              <CourseInfoBadges course={course} />
                            </div>
                            <span className="px-3 py-1 rounded-full text-xs font-semibold bg-green-100 text-green-800 dark:bg-green-900 dark:text-green-200 ml-4">
                              Active
                            </span>
                          </div>
                        </div>
                      );
                    })}
                  </div>
                )}
              </>
            ) : activeTab === "taught" ? (
              <>
                <h2 className="text-xl font-semibold mb-4">Past Courses (Read Only)</h2>
                {courses.filter(c => !c.is_active).length === 0 ? (
                  <p className="text-gray-600 dark:text-slate-400">No past courses.</p>
                ) : (
                  <div className="space-y-3">
                    {courses.filter(c => !c.is_active).map((course) => {
                      const registrationCount = myCourses.filter(reg => reg.course_id === course.id).length;
                      return (
                        <div key={course.id} className="p-4 border rounded-lg dark:border-slate-700 hover:bg-gray-50 dark:hover:bg-slate-700">
                          <div className="flex justify-between items-start">
                            <div className="flex-1 cursor-pointer" onClick={() => window.location.href = `/courses/${course.id}`}>
                              <h3 className="font-semibold text-lg hover:text-blue-600 dark:hover:text-blue-400">{course.name}</h3>
                              <p className="text-sm text-gray-500 dark:text-slate-400">Registrations: {registrationCount}</p>
                              <CourseInfoBadges course={course} />
                            </div>
                            <span className="px-3 py-1 rounded-full text-xs font-semibold bg-gray-100 text-gray-800 dark:bg-gray-800 dark:text-gray-300 ml-4">
                              Inactive
                            </span>
                          </div>
                        </div>
                      );
                    })}
                  </div>
                )}
              </>
            ) : null}
          </div>
        </CardBox>
      </SectionMain>
    );
  }

  return null;
}

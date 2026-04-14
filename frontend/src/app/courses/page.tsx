"use client";

import { mdiSchool, mdiBookEducation, mdiPlus, mdiDelete, mdiPencil, mdiAccountPlus, mdiAccountMinus, mdiAccountGroup, mdiCalendarClock, mdiArrowRight } from "@mdi/js";
import SectionMain from "../_components/Section/Main";
import SectionTitleLineWithButton from "../_components/Section/TitleLineWithButton";
import CardBox from "../_components/CardBox";
import CardBoxModal from "../_components/CardBox/Modal";
import Button from "../_components/Button";
import FormField from "../_components/FormField";
import { useEffect, useState } from "react";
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
  ApiError,
  enrollUserToCourse,
  unenrollUserFromCourse,
  fetchCourseStudents,
  selfRegisterForCourse,
  fetchCurrentSemester,
  advanceSemester,
  fetchCurrentSemesterCourses,
  SemesterConfig,
} from "@/lib/api";
import { Field, Formik } from "formik";
import EnrollModalWithDrag from "./EnrollModalWithDrag";
import UnenrollModalWithDrag from "./UnenrollModalWithDrag";

// ── Helpers ──────────────────────────────────────────────────────

function semesterLabel(course: Course): string {
  if (!course.semester || !course.year) return "";
  return `${course.semester} ${course.year}`;
}

function scheduleLabel(course: Course): string {
  const parts: string[] = [];
  if (course.schedule_days) {
    try {
      const days = JSON.parse(course.schedule_days);
      parts.push(Array.isArray(days) ? days.join(", ") : course.schedule_days);
    } catch {
      parts.push(course.schedule_days);
    }
  }
  if (course.schedule_time) parts.push(course.schedule_time);
  if (course.room_number) parts.push(`Room ${course.room_number}`);
  return parts.join(" · ");
}

function seatsLabel(course: Course): string {
  return `${course.enrolled_count ?? 0}/${course.max_seats ?? 30}`;
}

function isFull(course: Course): boolean {
  return (course.enrolled_count ?? 0) >= (course.max_seats ?? 30);
}

/** Group courses by name for student available view */
function groupByName(courses: Course[]): Map<string, Course[]> {
  const map = new Map<string, Course[]>();
  for (const c of courses) {
    const key = c.name;
    if (!map.has(key)) map.set(key, []);
    map.get(key)!.push(c);
  }
  return map;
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
  const [isAdvanceSemesterModalActive, setIsAdvanceSemesterModalActive] = useState(false);
  const [selectedCourse, setSelectedCourse] = useState<Course | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [successMsg, setSuccessMsg] = useState<string | null>(null);

  useEffect(() => {
    const loadData = async () => {
      try {
        const [userData, semData] = await Promise.all([
          fetchUser(),
          fetchCurrentSemester(),
        ]);
        setUser(userData);
        setSemConfig(semData);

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
      await createCourse(values);
      await reloadAdminCourses();
      setIsAddModalActive(false);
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

  const handleSelfEnroll = async (courseId: number) => {
    try {
      setError(null);
      await selfRegisterForCourse(courseId);
      setSuccessMsg("Successfully enrolled!");
      setTimeout(() => setSuccessMsg(null), 3000);
      // Reload
      const registeredCourses = await fetchMyCourses(1, 100);
      setAllMyCourses(registeredCourses);
      setMyCourses(registeredCourses.filter(rc => rc.course?.is_active === true));
      const csResponse = await fetchCurrentSemesterCourses(1, 100);
      const enrolledCourseIds = registeredCourses.map(rc => rc.course_id);
      setAvailableCourses(csResponse.items.filter(c => !enrolledCourseIds.includes(c.id)));
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to enroll");
    }
  };

  const handleAdvanceSemester = async () => {
    try {
      setError(null);
      const result = await advanceSemester();
      setSuccessMsg(`Advanced to ${result.new_semester} ${result.new_year}. ${result.courses_deactivated} courses deactivated.`);
      setTimeout(() => setSuccessMsg(null), 5000);
      setSemConfig({ current_semester: result.new_semester, current_year: result.new_year });
      await reloadAdminCourses();
      setIsAdvanceSemesterModalActive(false);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to advance semester");
    }
  };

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
            <Button
              icon={mdiCalendarClock}
              label="Advance Semester"
              color="warning"
              roundedFull
              small
              onClick={() => setIsAdvanceSemesterModalActive(true)}
            />
          </div>
        </SectionTitleLineWithButton>

        {/* Current Semester Info */}
        {semConfig && (
          <div className="mb-4 p-3 bg-indigo-50 dark:bg-indigo-900/20 rounded-md flex items-center justify-between">
            <span className="font-semibold text-indigo-700 dark:text-indigo-300">
              Current Semester: {semConfig.current_semester} {semConfig.current_year}
            </span>
            {/* Semester filter for active tab */}
            <select
              className="text-sm border rounded px-2 py-1 dark:bg-slate-800 dark:border-slate-600"
              value={semesterFilter}
              onChange={(e) => setSemesterFilter(e.target.value)}
            >
              <option value="current">Current Semester Only</option>
              <option value="all">All Semesters</option>
            </select>
          </div>
        )}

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
                        className="p-4 border rounded-lg dark:border-slate-700 hover:bg-gray-50 dark:hover:bg-slate-700"
                      >
                        <div className="flex justify-between items-start">
                          <div className="flex-1 cursor-pointer" onClick={() => window.location.href = `/courses/${course.id}`}>
                            <h3 className="font-semibold text-lg hover:text-blue-600 dark:hover:text-blue-400">{course.name}</h3>
                            {course.instructor && (
                              <p className="text-sm text-gray-500 dark:text-slate-400 mt-1">
                                Instructor: {course.instructor.first_name} {course.instructor.last_name} ({course.instructor.email})
                              </p>
                            )}
                            <CourseInfoBadges course={course} />
                          </div>
                          <div className="flex items-center space-x-2 ml-4 flex-shrink-0" onClick={(e) => e.stopPropagation()}>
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
                                  <div key={reg.id} className="flex items-center justify-between text-sm">
                                    <span>{reg.user?.first_name} {reg.user?.last_name} ({reg.user?.email}) - ID: {reg.user_id}</span>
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
                          <div className="flex items-center space-x-2 ml-4 flex-shrink-0">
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
                            <span className="px-3 py-1 rounded-full text-xs font-semibold bg-red-100 text-red-800 dark:bg-red-900 dark:text-red-200">
                              Inactive
                            </span>
                          </div>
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
              room_number: "",
              schedule_days: "",
              schedule_time: "",
              max_seats: 30,
              prerequisite_names: "",
            }}
            onSubmit={(values) => handleAddCourse({
              ...values,
              instructor_id: typeof values.instructor_id === 'string' ? parseInt(values.instructor_id) : values.instructor_id,
              max_seats: typeof values.max_seats === 'string' ? parseInt(values.max_seats) : values.max_seats,
              year: typeof values.year === 'string' ? parseInt(values.year) : values.year,
            })}
          >
            {({ submitForm }) => (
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
                <div className="grid grid-cols-2 gap-4">
                  <FormField label="Room" labelFor="room_number">
                    {({ className }: { className: string }) => <Field name="room_number" id="room_number" placeholder="e.g. A-101" className={className} />}
                  </FormField>
                  <FormField label="Max Seats" labelFor="max_seats">
                    {({ className }: { className: string }) => <Field name="max_seats" id="max_seats" type="number" className={className} />}
                  </FormField>
                </div>
                <FormField label="Schedule Days" labelFor="schedule_days">
                  {({ className }: { className: string }) => <Field name="schedule_days" id="schedule_days" placeholder='e.g. Mon, Wed, Fri' className={className} />}
                </FormField>
                <FormField label="Schedule Time" labelFor="schedule_time">
                  {({ className }: { className: string }) => <Field name="schedule_time" id="schedule_time" placeholder="e.g. 09:00-10:30" className={className} />}
                </FormField>
                <FormField label="Prerequisites (comma-separated course names)" labelFor="prerequisite_names">
                  {({ className }: { className: string }) => <Field name="prerequisite_names" id="prerequisite_names" placeholder="e.g. Programming Fundamentals, Data Structures" className={className} />}
                </FormField>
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
              room_number: selectedCourse.room_number || "",
              schedule_days: selectedCourse.schedule_days || "",
              schedule_time: selectedCourse.schedule_time || "",
              max_seats: selectedCourse.max_seats || 30,
              prerequisite_names: selectedCourse.prerequisite_names || "",
            }}
            onSubmit={handleEditCourse}
          >
            {({ submitForm }) => (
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
                <div className="grid grid-cols-2 gap-4">
                  <FormField label="Room" labelFor="room_number">
                    {({ className }: { className: string }) => <Field name="room_number" id="room_number" className={className} />}
                  </FormField>
                  <FormField label="Max Seats" labelFor="max_seats">
                    {({ className }: { className: string }) => <Field name="max_seats" id="max_seats" type="number" className={className} />}
                  </FormField>
                </div>
                <FormField label="Schedule Days" labelFor="schedule_days">
                  {({ className }: { className: string }) => <Field name="schedule_days" id="schedule_days" className={className} />}
                </FormField>
                <FormField label="Schedule Time" labelFor="schedule_time">
                  {({ className }: { className: string }) => <Field name="schedule_time" id="schedule_time" className={className} />}
                </FormField>
                <FormField label="Prerequisites" labelFor="prerequisite_names">
                  {({ className }: { className: string }) => <Field name="prerequisite_names" id="prerequisite_names" className={className} />}
                </FormField>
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

        {/* Advance Semester Modal */}
        {isAdvanceSemesterModalActive && semConfig && (
          <CardBoxModal
            title="Advance Semester"
            buttonColor="warning"
            buttonLabel="Advance"
            isActive={isAdvanceSemesterModalActive}
            onConfirm={handleAdvanceSemester}
            onCancel={() => { setIsAdvanceSemesterModalActive(false); setError(null); }}
          >
            <p className="mb-4">
              Current semester: <strong>{semConfig.current_semester} {semConfig.current_year}</strong>
            </p>
            <p className="mb-4 text-orange-600 dark:text-orange-400">
              ⚠️ This will deactivate <strong>all</strong> courses in the current semester
              and advance to the next one.
            </p>
            <p>Semester order: Spring → Summer → Fall</p>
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
      </SectionMain>
    );
  }

  // ════════════════════════════════════════════════════════════════
  // STUDENT VIEW
  // ════════════════════════════════════════════════════════════════
  if (user.role === "Student") {
    const grouped = groupByName(availableCourses);
    
    return (
      <SectionMain>
        <SectionTitleLineWithButton icon={getIcon()} title={getTitle()} main />

        {semConfig && (
          <div className="mb-4 p-3 bg-indigo-50 dark:bg-indigo-900/20 rounded-md">
            <span className="font-semibold text-indigo-700 dark:text-indigo-300">
              {semConfig.current_semester} {semConfig.current_year}
            </span>
          </div>
        )}

        <ErrorBanner />
        <SuccessBanner />

        <CardBox>
          <div className="space-y-4">
            <div className="flex border-b dark:border-slate-700 mb-4">
              <button
                onClick={() => setActiveTab("my-courses")}
                className={`px-4 py-2 font-semibold ${
                  activeTab === "my-courses"
                    ? "border-b-2 border-blue-500 text-blue-600 dark:text-blue-400"
                    : "text-gray-600 dark:text-slate-400 hover:text-gray-800 dark:hover:text-slate-200"
                }`}
              >
                My Courses ({myCourses.length})
              </button>
              <button
                onClick={() => setActiveTab("available")}
                className={`px-4 py-2 font-semibold ${
                  activeTab === "available"
                    ? "border-b-2 border-blue-500 text-blue-600 dark:text-blue-400"
                    : "text-gray-600 dark:text-slate-400 hover:text-gray-800 dark:hover:text-slate-200"
                }`}
              >
                Available Courses ({availableCourses.length})
              </button>
            </div>

            {activeTab === "my-courses" ? (
              <>
                <h2 className="text-xl font-semibold mb-4">My Current Courses</h2>
                {myCourses.length === 0 ? (
                  <p className="text-gray-600 dark:text-slate-400">You are not enrolled in any active courses.</p>
                ) : (
                  <div className="space-y-3">
                    {myCourses.map((rc) => (
                      <div key={rc.id} className="p-4 border rounded-lg dark:border-slate-700 hover:bg-gray-50 dark:hover:bg-slate-700">
                        <div className="flex justify-between items-start">
                          <div className="flex-1 cursor-pointer" onClick={() => rc.course && (window.location.href = `/courses/${rc.course.id}`)}>
                            <h3 className="font-semibold text-lg hover:text-blue-600 dark:hover:text-blue-400">{rc.course?.name || "Unknown Course"}</h3>
                            {rc.course?.instructor && (
                              <p className="text-sm text-gray-500 dark:text-slate-400 mt-1">
                                Instructor: {rc.course.instructor.first_name} {rc.course.instructor.last_name}
                              </p>
                            )}
                            {rc.course && <CourseInfoBadges course={rc.course} />}
                          </div>
                          <div className="text-right ml-4">
                            <span className="px-3 py-1 rounded-full text-xs font-semibold bg-green-100 text-green-800 dark:bg-green-900 dark:text-green-200">
                              Active
                            </span>
                          </div>
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </>
            ) : activeTab === "available" ? (
              <>
                <h2 className="text-xl font-semibold mb-4">Available Courses — {semConfig?.current_semester} {semConfig?.current_year}</h2>
                {availableCourses.length === 0 ? (
                  <p className="text-gray-600 dark:text-slate-400">No courses available for registration this semester.</p>
                ) : (
                  <div className="space-y-6">
                    {Array.from(grouped.entries()).map(([name, sections]) => (
                      <div key={name} className="border rounded-lg dark:border-slate-700 overflow-hidden">
                        <div className="bg-gray-50 dark:bg-slate-800 px-4 py-3 border-b dark:border-slate-700">
                          <h3 className="font-bold text-lg">{name}</h3>
                          <p className="text-xs text-gray-500 dark:text-slate-400">{sections.length} section{sections.length > 1 ? "s" : ""} available</p>
                        </div>
                        <div className="divide-y dark:divide-slate-700">
                          {sections.map((course) => (
                            <div key={course.id} className="p-4 hover:bg-gray-50 dark:hover:bg-slate-700/50">
                              <div className="flex justify-between items-start">
                                <div className="flex-1">
                                  {course.instructor && (
                                    <p className="text-sm text-gray-600 dark:text-slate-400">
                                      Instructor: {course.instructor.first_name} {course.instructor.last_name}
                                    </p>
                                  )}
                                  <CourseInfoBadges course={course} />
                                </div>
                                <div className="ml-4 flex-shrink-0">
                                  {isFull(course) ? (
                                    <span className="px-4 py-2 rounded-full text-sm font-semibold bg-red-100 text-red-800 dark:bg-red-900 dark:text-red-200">
                                      Full
                                    </span>
                                  ) : (
                                    <Button
                                      icon={mdiAccountPlus}
                                      label="Enroll"
                                      color="success"
                                      small
                                      onClick={() => handleSelfEnroll(course.id)}
                                    />
                                  )}
                                </div>
                              </div>
                            </div>
                          ))}
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </>
            ) : null}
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

        {semConfig && (
          <div className="mb-4 p-3 bg-indigo-50 dark:bg-indigo-900/20 rounded-md">
            <span className="font-semibold text-indigo-700 dark:text-indigo-300">
              {semConfig.current_semester} {semConfig.current_year}
            </span>
          </div>
        )}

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

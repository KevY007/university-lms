"use client";

import {
  mdiAccountMultiple,
  mdiBookEducation,
  mdiChartTimelineVariant,
  mdiSchool,
  mdiAccountGroup,
  mdiFileDocument,
  mdiCalendarClock,
  mdiCalendarSync,
  mdiTrophy,
} from "@mdi/js";
import Icon from "../_components/Icon";
import SectionMain from "../_components/Section/Main";
import SectionTitleLineWithButton from "../_components/Section/TitleLineWithButton";
import CardBoxWidget from "../_components/CardBox/Widget";
import CardBox from "../_components/CardBox";
import { useEffect, useState } from "react";
import {
  Chart as ChartJS,
  CategoryScale,
  LinearScale,
  PointElement,
  LineElement,
  BarElement,
  Title,
  Tooltip,
  Legend,
  Filler,
} from "chart.js";
import { Line } from "react-chartjs-2";
import { fetchUser, User, fetchMyCourses, fetchCourses, fetchActiveCourses, Course, RegisteredCourse, UsersResponse, fetchUsers, fetchAllRegisteredCourses, fetchCourseStudents, fetchAllAssignmentsByCourse, fetchAllQuizzesByCourse, getStudentSubmissionForAssignment, getStudentSubmissionForQuiz, fetchAssignmentSubmissions, fetchQuizSubmissions, fetchCurrentSemester, SemesterConfig, fetchMyPerformanceSummary, StudentPerformanceSummary, fetchMyAssessmentHistory, AssessmentAttemptItem } from "@/lib/api";
import { useRouter } from "next/navigation";
import { useDispatch } from "react-redux";
import { setUser } from "../_stores/mainSlice";

ChartJS.register(CategoryScale, LinearScale, PointElement, LineElement, BarElement, Title, Tooltip, Legend, Filler);

export default function DashboardPage() {
  const getScheduleDays = (daysJson?: string) => {
    if (!daysJson) return "";
    try {
      const days = JSON.parse(daysJson);
      return Array.isArray(days) ? days.join(", ") : days;
    } catch {
      return daysJson?.split(',').map(d => d.trim()).join(", ") || "";
    }
  }
  const [user, setUserState] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);
  const [courses, setCourses] = useState<Course[]>([]);
  const [myCourses, setMyCourses] = useState<RegisteredCourse[]>([]);
  const [coursesLoading, setCoursesLoading] = useState(false);
  const [coursePendingCounts, setCoursePendingCounts] = useState<{ [courseId: number]: { submissions: number; grading: number } }>({});
  const [usersCount, setUsersCount] = useState({ active: 0, inactive: 0 });
  const [coursesCount, setCoursesCount] = useState({ active: 0, inactive: 0 });
  const [registrationsCount, setRegistrationsCount] = useState(0);
  const [semConfig, setSemConfig] = useState<SemesterConfig | null>(null);
  const [perfSummary, setPerfSummary] = useState<StudentPerformanceSummary | null>(null);
  const [assessmentHistory, setAssessmentHistory] = useState<AssessmentAttemptItem[]>([]);
  const router = useRouter();
  const dispatch = useDispatch();
  const currentDay = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"][new Date().getDay()];

  useEffect(() => {
    const getUser = async () => {
      try {
        const userData = await fetchUser();
        setUserState(userData);
        
        // Update Redux store with user data
        const displayName = userData.first_name || userData.last_name
          ? `${userData.first_name || ''} ${userData.last_name || ''}`.trim()
          : userData.email;
        dispatch(setUser({ name: displayName, email: userData.email }));

        // Fetch role-specific data
        setCoursesLoading(true);
        try {
          if (userData.role === "Student") {
            const registeredCourses = await fetchMyCourses(1, 10);
            // Show all registered courses (no filtering by registration status)
            setMyCourses(registeredCourses);
            // Also fetch active courses for students to see available courses
            // Filter out courses the student is already enrolled in
            const activeCourses = await fetchActiveCourses(1, 10);
            const enrolledCourseIds = registeredCourses.map(rc => rc.course_id);
            const availableCourses = activeCourses.filter(course => !enrolledCourseIds.includes(course.id));
            setCourses(availableCourses);
            
            // Calculate pending submissions for each course
            const pendingCounts: { [courseId: number]: { submissions: number; grading: number } } = {};
            for (const registeredCourse of registeredCourses) {
              if (!registeredCourse.course_id) continue;
              try {
                const assignments = await fetchAllAssignmentsByCourse(registeredCourse.course_id);
                const quizzes = await fetchAllQuizzesByCourse(registeredCourse.course_id);
                let pendingSubmissions = 0;
                
                for (const assignment of assignments) {
                  try {
                    const submission = await getStudentSubmissionForAssignment(assignment.id, userData.id);
                    if (!submission) pendingSubmissions++;
                  } catch (err) {
                    pendingSubmissions++; // No submission found
                  }
                }
                
                for (const quiz of quizzes) {
                  try {
                    const submission = await getStudentSubmissionForQuiz(quiz.id, userData.id);
                    if (!submission) pendingSubmissions++;
                  } catch (err) {
                    pendingSubmissions++; // No submission found
                  }
                }
                
                pendingCounts[registeredCourse.course_id] = { submissions: pendingSubmissions, grading: 0 };
              } catch (err) {
                console.error(`Failed to calculate pending submissions for course ${registeredCourse.course_id}:`, err);
                pendingCounts[registeredCourse.course_id] = { submissions: 0, grading: 0 };
              }
            }
            setCoursePendingCounts(pendingCounts);

            // Fetch student performance summary for the chart
            try {
              const [perf, history] = await Promise.all([
                fetchMyPerformanceSummary(),
                fetchMyAssessmentHistory(),
              ]);
              setPerfSummary(perf);
              setAssessmentHistory(history);
            } catch (err) {
              // Non-critical — chart just won't show
            }
          } else if (userData.role === "Faculty") {
            // For faculty, fetch courses they teach
            const coursesResponse = await fetchCourses(1, 100);
            const myTeachingCourses = coursesResponse.items.filter(c => c.instructor_id === userData.id);
            // Only show active courses in dashboard
            const activeTeachingCourses = myTeachingCourses.filter(c => c.is_active);
            setCourses(activeTeachingCourses);
            // Fetch students for each active course
            const allRegistrations: RegisteredCourse[] = [];
            for (const course of activeTeachingCourses) {
              try {
                const students = await fetchCourseStudents(course.id, 1, 100);
                allRegistrations.push(...students);
              } catch (err) {
                console.error(`Failed to fetch students for course ${course.id}:`, err);
              }
            }
            setMyCourses(allRegistrations);
            
            // Calculate pending grading for each course
            const pendingCounts: { [courseId: number]: { submissions: number; grading: number } } = {};
            for (const course of activeTeachingCourses) {
              try {
                const assignments = await fetchAllAssignmentsByCourse(course.id);
                const quizzes = await fetchAllQuizzesByCourse(course.id);
                let pendingGrading = 0;
                
                for (const assignment of assignments) {
                  try {
                    const submissions = await fetchAssignmentSubmissions(assignment.id, 1, 100);
                    const ungraded = submissions.filter(s => s.grade === null).length;
                    pendingGrading += ungraded;
                  } catch (err) {
                    console.error(`Failed to fetch assignment submissions for ${assignment.id}:`, err);
                  }
                }
                
                for (const quiz of quizzes) {
                  try {
                    const submissions = await fetchQuizSubmissions(quiz.id, 1, 100);
                    const ungraded = submissions.filter(s => s.total_score === null).length;
                    pendingGrading += ungraded;
                  } catch (err) {
                    console.error(`Failed to fetch quiz submissions for ${quiz.id}:`, err);
                  }
                }
                
                pendingCounts[course.id] = { submissions: 0, grading: pendingGrading };
              } catch (err) {
                console.error(`Failed to calculate pending grading for course ${course.id}:`, err);
                pendingCounts[course.id] = { submissions: 0, grading: 0 };
              }
            }
            setCoursePendingCounts(pendingCounts);
          } else if (userData.role === "Admin") {
            // For admin, fetch all courses and users
            const coursesResponse = await fetchCourses(1, 100);
            // Only show active courses in dashboard
            setCourses(coursesResponse.items.filter(c => c.is_active));
            setCoursesCount({
              active: coursesResponse.active_count,
              inactive: coursesResponse.inactive_count,
            });
            
            // Fetch users for counts
            try {
              const usersResponse = await fetchUsers(1, 100);
              setUsersCount({
                active: usersResponse.active_count,
                inactive: usersResponse.inactive_count,
              });
            } catch (err) {
              console.error("Failed to fetch users:", err);
            }
            
            // Fetch course registrations for total count
            try {
              const registrationsResponse = await fetchAllRegisteredCourses(1, 1); // Only need counts, so minimal page size
              setRegistrationsCount(registrationsResponse.total);
            } catch (err) {
              console.error("Failed to fetch course registrations:", err);
            }
            
            setMyCourses([]);
          }
          
          // Always fetch semester config for Admin or other views if needed
          try {
            const config = await fetchCurrentSemester();
            setSemConfig(config);
          } catch (err) {
            console.error("Failed to fetch semester config:", err);
          }
        } catch (error) {
          console.error("Failed to fetch courses:", error);
        } finally {
          setCoursesLoading(false);
        }
      } catch (error) {
        console.error("Failed to fetch user:", error);
        router.push("/login");
      } finally {
        setLoading(false);
      }
    };

    getUser();
  }, [router, dispatch]);

  if (loading) {
    return (
      <SectionMain>
        <div className="flex items-center justify-center h-64">
          <div className="text-lg">Loading...</div>
        </div>
      </SectionMain>
    );
  }

  if (!user) return null;

  const getDisplayName = (user: User): string => {
    if (user.first_name || user.last_name) {
      return `${user.first_name || ''} ${user.last_name || ''}`.trim();
    }
    return user.email;
  };

  const getRoleColor = (role: string) => {
    switch (role) {
      case "Student":
        return "success";
      case "Faculty":
        return "info";
      case "Admin":
        return "danger";
      default:
        return "contrast";
    }
  };

  const getInstructorName = (course: Course): string => {
    if (course.instructor) {
      const firstName = course.instructor.first_name || "";
      const lastName = course.instructor.last_name || "";
      return `${firstName} ${lastName}`.trim() || course.instructor.email;
    }
    return "Unknown Instructor";
  };

  const getDayDensity = () => {
    const days = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];
    const counts: { [key: string]: number } = {
      'Mon': 0, 'Tue': 0, 'Wed': 0, 'Thu': 0, 'Fri': 0, 'Sat': 0, 'Sun': 0
    };

    courses.filter(c => c.is_active).forEach(course => {
      if (!course.schedule_days) return;
      try {
        const parsed = JSON.parse(course.schedule_days);
        if (Array.isArray(parsed)) {
          parsed.forEach(d => { if (counts[d] !== undefined) counts[d]++; });
        }
      } catch {
        const split = course.schedule_days.split(',').map(d => d.trim());
        split.forEach(d => { if (counts[d] !== undefined) counts[d]++; });
      }
    });

    return days.map(day => ({ day, count: counts[day] }));
  };

  // Total class sessions per week across the student's active enrollments
  // (per-day schedules first, legacy day-list fallback).
  const weeklyClassCount = myCourses
    .filter((rc) => rc.course?.is_active)
    .reduce((acc, rc) => {
      const c = rc.course!;
      if (c.schedules && c.schedules.length > 0) return acc + c.schedules.length;
      try {
        const d = JSON.parse(c.schedule_days || "[]");
        return acc + (Array.isArray(d) ? d.length : 0);
      } catch {
        return acc;
      }
    }, 0);

  // Student Dashboard
  if (user.role === "Student") {
    return (
      <SectionMain>
        <SectionTitleLineWithButton icon={mdiChartTimelineVariant} title="Student Dashboard" main />

        <div className="mb-6 grid grid-cols-1 gap-6 lg:grid-cols-3">
          <CardBoxWidget
            trendLabel="Enrolled"
            trendType="up"
            trendColor="success"
            icon={mdiBookEducation}
            iconColor="success"
            number={myCourses.length}
            label="Enrolled Courses"
          />
          <CardBoxWidget
            trendLabel="Finished"
            trendType="info"
            trendColor="info"
            icon={mdiSchool}
            iconColor="info"
            number={myCourses.filter(rc => rc.course?.is_active === false).length}
            label="Total Passed Courses"
          />
          <CardBoxWidget
            trendLabel="Sessions / week"
            trendType="info"
            trendColor="info"
            icon={mdiCalendarClock}
            iconColor="info"
            number={weeklyClassCount}
            label="Weekly Classes"
          />
        </div>

        <div className="mb-6 grid grid-cols-1 gap-6 lg:grid-cols-2">
          <CardBox>
            <div className="space-y-4">
              <h2 className="text-xl font-semibold mb-4">Current Courses</h2>
              {coursesLoading ? (
                <div className="text-center py-4">Loading courses...</div>
              ) : myCourses.length === 0 ? (
                <div className="text-center py-4 text-gray-500">No course registrations</div>
              ) : (
                <div className="space-y-3">
                  {myCourses
                    .sort((a, b) => {
                      // Sort by pending submissions (highest first)
                      const aPending = coursePendingCounts[a.course_id || 0]?.submissions || 0;
                      const bPending = coursePendingCounts[b.course_id || 0]?.submissions || 0;
                      return bPending - aPending;
                    })
                    .filter(registeredCourse => registeredCourse.course?.is_active) // remove inactive courses
                    .map((registeredCourse) => (
                      <div
                        key={registeredCourse.id}
                        onClick={() => registeredCourse.course_id && router.push(`/courses/${registeredCourse.course_id}`)}
                        className="p-2.5 border rounded-lg dark:border-slate-700 cursor-pointer hover:shadow-lg hover:border-blue-500 dark:hover:border-blue-400 transition-all"
                      >
                        <div className="flex justify-between items-start">
                          <div>
                            <h3 className="font-semibold text-base leading-tight">
                              {registeredCourse.course?.name || "Unknown Course"}
                              {user?.role === "Student" && registeredCourse.course_id && coursePendingCounts[registeredCourse.course_id]?.submissions > 0 && (
                                <span className="ml-2 px-1.5 py-0.5 text-[10px] bg-yellow-100 text-yellow-800 dark:bg-yellow-900 dark:text-yellow-200 rounded">
                                  {coursePendingCounts[registeredCourse.course_id].submissions} Pending
                                </span>
                              )}
                            </h3>
                            <p className="text-sm font-mono text-gray-400 dark:text-slate-500 mt-1">
                              ID: {registeredCourse.course_id} {registeredCourse.course?.room_number ? `· ${registeredCourse.course.room_number}` : ""}
                            </p>
                            <p className="text-sm text-gray-500 dark:text-slate-400 mt-0.5">
                              {getScheduleDays(registeredCourse.course?.schedule_days ?? undefined)} · {registeredCourse.course?.schedule_time || "No Time"}
                            </p>
                          </div>
                        </div>
                      </div>
                    ))}
                </div>
              )}
            </div>
          </CardBox>

          <CardBox className="h-full">
            <div className="flex flex-col h-full">
              <h2 className="text-xl font-semibold mb-6 flex items-center gap-2">
                <span className="p-2 bg-indigo-100 dark:bg-indigo-900/40 text-indigo-600 dark:text-indigo-400 rounded-lg">
                  <Icon path={mdiCalendarClock} w="w-5" h="h-5" size={20} />
                </span>
                Weekly Schedule Density
              </h2>
              
              <div className="space-y-4">
                <div className="grid grid-cols-7 gap-2 h-32 items-end mb-4">
                  {(() => {
                    const days = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];
                    const counts: { [key: string]: number } = {
                      'Mon': 0, 'Tue': 0, 'Wed': 0, 'Thu': 0, 'Fri': 0, 'Sat': 0, 'Sun': 0
                    };
                    myCourses.filter(rc => rc.course?.is_active).forEach(rc => {
                      if (!rc.course?.schedule_days) return;
                      try {
                        const parsed = JSON.parse(rc.course.schedule_days);
                        if (Array.isArray(parsed)) {
                          parsed.forEach(d => { if (counts[d] !== undefined) counts[d]++; });
                        }
                      } catch {
                        const split = rc.course.schedule_days.split(',').map(d => d.trim());
                        split.forEach(d => { if (counts[d] !== undefined) counts[d]++; });
                      }
                    });
                    const dayStats = days.map(day => ({ day, count: counts[day] }));
                    const maxCount = Math.max(...dayStats.map(d => d.count), 1);

                    return dayStats.map(({ day, count }) => {
                      const height = (count / maxCount) * 100;
                      return (
                        <div key={day} className="flex flex-col items-center gap-2 group">
                          <div className="relative w-full h-32 flex items-end">
                            <div 
                              className={`w-full rounded-t-lg transition-all duration-500 ${
                                day === currentDay
                                  ? "bg-indigo-500 dark:bg-indigo-600 shadow-lg shadow-indigo-500/20 scale-x-110 origin-bottom" 
                                  : "bg-indigo-200 dark:bg-indigo-800/40 hover:bg-indigo-300 dark:hover:bg-indigo-800/60"
                              }`}
                              style={{ height: `${height}%`, minHeight: count > 0 ? '4px' : '0' }}
                            >
                              <div className="absolute -top-8 left-1/2 -translate-x-1/2 bg-gray-800 text-white text-[10px] px-2 py-1 rounded opacity-0 group-hover:opacity-100 transition-opacity whitespace-nowrap z-10">
                                {count} classes
                              </div>
                            </div>
                          </div>
                          <span className={`text-[10px] font-bold ${day === currentDay ? "text-indigo-600 dark:text-indigo-400" : "text-gray-500"}`}>
                            {day}
                          </span>
                        </div>
                      );
                    });
                  })()}
                </div>

                <div className="space-y-2 border-t dark:border-slate-700 pt-4">
                  {(() => {
                    const days = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];
                    const counts: { [key: string]: number } = {
                      'Mon': 0, 'Tue': 0, 'Wed': 0, 'Thu': 0, 'Fri': 0, 'Sat': 0, 'Sun': 0
                    };
                    myCourses.filter(rc => rc.course?.is_active).forEach(rc => {
                      if (!rc.course?.schedule_days) return;
                      try {
                        const parsed = JSON.parse(rc.course.schedule_days);
                        if (Array.isArray(parsed)) {
                          parsed.forEach(d => { if (counts[d] !== undefined) counts[d]++; });
                        }
                      } catch {
                        const split = rc.course.schedule_days.split(',').map(d => d.trim());
                        split.forEach(d => { if (counts[d] !== undefined) counts[d]++; });
                      }
                    });
                    
                    return days
                      .map(day => ({ day, count: counts[day] }))
                      .filter(d => d.count > 0)
                      .sort((a, b) => b.count - a.count)
                      .slice(0, 3)
                      .map(({ day, count }, idx) => (
                        <div key={day} className="flex items-center justify-between text-xs">
                          <div className="flex items-center gap-2">
                            <span className={`w-1.5 h-1.5 rounded-full ${day === currentDay ? "bg-indigo-500" : "bg-gray-300 dark:bg-slate-600"}`}></span>
                            <span className="text-gray-600 dark:text-slate-300">{day}</span>
                          </div>
                          <span className="font-bold">{count} Classes</span>
                        </div>
                      ));
                  })()}
                </div>
              </div>
            </div>
          </CardBox>
        </div>

        {/* Performance Analytics */}
        {perfSummary && (
          <div className="mb-6 grid grid-cols-1 gap-6 lg:grid-cols-4">
            <div className="p-4 rounded-xl bg-blue-50 dark:bg-blue-900/20 border border-blue-200 dark:border-blue-800 text-center">
              <div className="text-3xl font-bold text-blue-600 dark:text-blue-400">
                {perfSummary.overall_avg_pct !== null ? `${perfSummary.overall_avg_pct}%` : "—"}
              </div>
              <div className="text-sm text-gray-600 dark:text-slate-300 mt-1">Overall Average</div>
            </div>
            <div className="p-4 rounded-xl bg-green-50 dark:bg-green-900/20 border border-green-200 dark:border-green-800 text-center">
              <div className="text-3xl font-bold text-green-600 dark:text-green-400">{perfSummary.attempted}</div>
              <div className="text-sm text-gray-600 dark:text-slate-300 mt-1">Assessments Attempted</div>
            </div>
            <div className="p-4 rounded-xl bg-purple-50 dark:bg-purple-900/20 border border-purple-200 dark:border-purple-800 text-center">
              <div className="text-3xl font-bold text-purple-600 dark:text-purple-400">{perfSummary.graded}</div>
              <div className="text-sm text-gray-600 dark:text-slate-300 mt-1">Graded</div>
            </div>
            <div className="p-4 rounded-xl bg-orange-50 dark:bg-orange-900/20 border border-orange-200 dark:border-orange-800 text-center">
              <div className="text-3xl font-bold text-orange-600 dark:text-orange-400">{perfSummary.total_assessments}</div>
              <div className="text-sm text-gray-600 dark:text-slate-300 mt-1">Total Assessments</div>
            </div>
          </div>
        )}

        {perfSummary && perfSummary.trend.length > 0 && (
          <CardBox className="mb-6">
            <h2 className="text-xl font-semibold mb-4 flex items-center gap-2">
              <span className="p-2 bg-blue-100 dark:bg-blue-900/40 text-blue-600 dark:text-blue-400 rounded-lg">
                <Icon path={mdiTrophy} w="w-5" h="h-5" size={20} />
              </span>
              Performance Trend
            </h2>
            <Line
              data={{
                labels: perfSummary.trend.map((t) => {
                  const d = new Date(t.date);
                  return `${t.title.slice(0, 12)}${t.title.length > 12 ? "…" : ""} (${d.toLocaleDateString("en-US", { month: "short", day: "numeric" })})`;
                }),
                datasets: [
                  {
                    label: "Score %",
                    data: perfSummary.trend.map((t) => t.score_pct),
                    borderColor: "#6366f1",
                    backgroundColor: "rgba(99,102,241,0.1)",
                    pointBackgroundColor: perfSummary.trend.map((t) =>
                      t.type === "quiz" ? "#10b981" : "#f59e0b"
                    ),
                    pointRadius: 5,
                    tension: 0.3,
                    fill: true,
                  },
                ],
              }}
              options={{
                responsive: true,
                plugins: {
                  legend: { display: false },
                  tooltip: {
                    callbacks: {
                      afterLabel: (ctx) => {
                        const item = perfSummary.trend[ctx.dataIndex];
                        return `${item.type === "quiz" ? "Quiz" : "Assignment"} · ${item.course}`;
                      },
                    },
                  },
                },
                scales: {
                  y: {
                    min: 0,
                    max: 100,
                    ticks: { callback: (v) => `${v}%` },
                  },
                },
              }}
            />
            <div className="flex gap-4 mt-3 text-xs text-gray-500 dark:text-slate-400">
              <span className="flex items-center gap-1"><span className="w-2 h-2 rounded-full bg-green-500 inline-block" /> Quiz</span>
              <span className="flex items-center gap-1"><span className="w-2 h-2 rounded-full bg-yellow-500 inline-block" /> Assignment</span>
            </div>
          </CardBox>
        )}

        {assessmentHistory.length > 0 && (
          <CardBox className="mb-6">
            <h2 className="text-xl font-semibold mb-4">Assessment History</h2>
            <div className="space-y-2 max-h-72 overflow-y-auto pr-1">
              {assessmentHistory.slice(0, 20).map((item) => (
                <div key={`${item.type}-${item.submission_id}`}
                  className="flex items-center justify-between p-3 rounded-lg border dark:border-slate-700 bg-white dark:bg-slate-800">
                  <div className="flex items-center gap-3 min-w-0">
                    <span className={`shrink-0 px-2 py-0.5 rounded text-[10px] font-semibold uppercase ${
                      item.type === "quiz"
                        ? "bg-blue-100 text-blue-700 dark:bg-blue-900/40 dark:text-blue-300"
                        : "bg-orange-100 text-orange-700 dark:bg-orange-900/40 dark:text-orange-300"
                    }`}>{item.type}</span>
                    <div className="min-w-0">
                      <p className="font-medium text-sm truncate">{item.title}</p>
                      <p className="text-xs text-gray-500 dark:text-slate-400 truncate">{item.course_name}</p>
                    </div>
                  </div>
                  <div className="shrink-0 text-right ml-4">
                    {item.graded ? (
                      <p className={`font-bold text-sm ${
                        (item.score_pct ?? 0) >= 80 ? "text-green-600 dark:text-green-400"
                          : (item.score_pct ?? 0) >= 60 ? "text-yellow-600 dark:text-yellow-400"
                          : "text-red-500 dark:text-red-400"
                      }`}>
                        {item.score_pct !== null ? `${item.score_pct}%` : "—"}
                      </p>
                    ) : (
                      <p className="text-xs text-gray-400 dark:text-slate-500">Pending grade</p>
                    )}
                    <p className="text-[10px] text-gray-400 dark:text-slate-500">
                      {new Date(item.submitted_at).toLocaleDateString("en-US", { month: "short", day: "numeric", year: "numeric" })}
                    </p>
                  </div>
                </div>
              ))}
            </div>
          </CardBox>
        )}

        <CardBox>
          <div className="space-y-4">
            <h2 className="text-xl font-semibold mb-2">Student Information</h2>
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              <div>
                <p className="text-sm text-gray-500 dark:text-slate-400">Name</p>
                <p className="font-semibold">{getDisplayName(user)}</p>
              </div>
              <div>
                <p className="text-sm text-gray-500 dark:text-slate-400">Email</p>
                <p className="font-semibold">{user.email}</p>
              </div>
              <div>
                <p className="text-sm text-gray-500 dark:text-slate-400">Role</p>
                <p className="font-semibold">{user.role}</p>
              </div>
              <div>
                <p className="text-sm text-gray-500 dark:text-slate-400">Status</p>
                <p className="font-semibold">{user.is_active ? "Active" : "Inactive"}</p>
              </div>
            </div>
          </div>
        </CardBox>
      </SectionMain>
    );
  }

  // Faculty Dashboard
  if (user.role === "Faculty") {
    const activeCoursesCount = courses.filter(c => c.is_active).length;
    const totalStudents = myCourses.length; // Count of active registrations in faculty's courses

    return (
      <SectionMain>
        <SectionTitleLineWithButton icon={mdiChartTimelineVariant} title="Faculty Dashboard" main />

        <div className="mb-6 grid grid-cols-1 gap-6 lg:grid-cols-3">
          <CardBoxWidget
            trendLabel="Teaching"
            trendType="up"
            trendColor="info"
            icon={mdiSchool}
            iconColor="info"
            number={courses.length}
            label="My Courses"
          />
          <CardBoxWidget
            trendLabel="Active"
            trendType="success"
            trendColor="success"
            icon={mdiBookEducation}
            iconColor="success"
            number={activeCoursesCount}
            label="Active Courses"
          />
          <CardBoxWidget
            trendLabel="Students"
            trendType="info"
            trendColor="info"
            icon={mdiAccountGroup}
            iconColor="info"
            number={totalStudents}
            label="Total Students"
          />
        </div>

        <div className="mb-6 grid grid-cols-1 gap-6 lg:grid-cols-2">
          <CardBox>
            <div className="space-y-4">
              <h2 className="text-xl font-semibold mb-4 text-gray-800 dark:text-gray-100 flex items-center gap-2">
                <span className="p-2 bg-blue-100 dark:bg-blue-900/40 text-blue-600 dark:text-blue-400 rounded-lg">
                  <Icon path={mdiCalendarClock} w="w-5" h="h-5" size={20} />
                </span>
                Weekly Teaching Density
              </h2>

              <div className="grid grid-cols-7 gap-2 h-32 items-end mb-4">
                {(() => {
                  const days = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];
                  const counts: { [key: string]: number } = {
                    'Mon': 0, 'Tue': 0, 'Wed': 0, 'Thu': 0, 'Fri': 0, 'Sat': 0, 'Sun': 0
                  };
                  courses.filter(c => c.is_active).forEach(course => {
                    if (!course.schedule_days) return;
                    try {
                      const parsed = JSON.parse(course.schedule_days);
                      if (Array.isArray(parsed)) {
                        parsed.forEach(d => { if (counts[d] !== undefined) counts[d]++; });
                      }
                    } catch {
                      const split = course.schedule_days.split(',').map(d => d.trim());
                      split.forEach(d => { if (counts[d] !== undefined) counts[d]++; });
                    }
                  });
                  const dayStats = days.map(day => ({ day, count: counts[day] }));
                  const maxCount = Math.max(...dayStats.map(d => d.count), 1);

                  return dayStats.map(({ day, count }) => {
                    const height = (count / maxCount) * 100;
                    return (
                      <div key={day} className="flex flex-col items-center gap-2 group">
                        <div className="relative w-full h-32 flex items-end">
                          <div 
                            className={`w-full rounded-t-lg transition-all duration-500 ${
                              day === currentDay
                                ? "bg-blue-500 dark:bg-blue-600 shadow-lg shadow-blue-500/20 scale-x-110 origin-bottom" 
                                : "bg-blue-200 dark:bg-blue-800/40 hover:bg-blue-300 dark:hover:bg-blue-800/60"
                            }`}
                            style={{ height: `${height}%`, minHeight: count > 0 ? '4px' : '0' }}
                          >
                            <div className="absolute -top-8 left-1/2 -translate-x-1/2 bg-gray-800 text-white text-[10px] px-2 py-1 rounded opacity-0 group-hover:opacity-100 transition-opacity whitespace-nowrap z-10">
                              {count} classes
                            </div>
                          </div>
                        </div>
                        <span className={`text-[10px] font-bold ${day === currentDay ? "text-blue-600 dark:text-blue-400" : "text-gray-500"}`}>
                          {day}
                        </span>
                      </div>
                    );
                  });
                })()}
              </div>

              <div className="space-y-2 border-t dark:border-slate-700 pt-4">
                {(() => {
                  const days = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];
                  const counts: { [key: string]: number } = {
                    'Mon': 0, 'Tue': 0, 'Wed': 0, 'Thu': 0, 'Fri': 0, 'Sat': 0, 'Sun': 0
                  };
                  courses.filter(c => c.is_active).forEach(course => {
                    if (!course.schedule_days) return;
                    try {
                      const parsed = JSON.parse(course.schedule_days);
                      if (Array.isArray(parsed)) {
                        parsed.forEach(d => { if (counts[d] !== undefined) counts[d]++; });
                      }
                    } catch {
                      const split = course.schedule_days.split(',').map(d => d.trim());
                      split.forEach(d => { if (counts[d] !== undefined) counts[d]++; });
                    }
                  });
                  
                  return days
                    .map(day => ({ day, count: counts[day] }))
                    .filter(d => d.count > 0)
                    .sort((a, b) => b.count - a.count)
                    .slice(0, 3)
                    .map(({ day, count }, idx) => (
                      <div key={day} className="flex items-center justify-between text-xs">
                        <div className="flex items-center gap-2">
                          <span className={`w-1.5 h-1.5 rounded-full ${day === currentDay ? "bg-blue-500" : "bg-gray-300 dark:bg-slate-600"}`}></span>
                          <span className="text-gray-600 dark:text-slate-300">{day}</span>
                        </div>
                        <span className="font-bold">{count} Classes</span>
                      </div>
                    ));
                })()}
              </div>
            </div>
          </CardBox>

          <CardBox>
            <div className="space-y-4">
              <h2 className="text-xl font-semibold mb-4">Current Courses</h2>
              {coursesLoading ? (
                <div className="text-center py-4">Loading courses...</div>
              ) : courses.length === 0 ? (
                <div className="text-center py-4 text-gray-500">No courses assigned</div>
              ) : (
                <div className="space-y-2">
                  {courses
                    .sort((a, b) => {
                      const aPending = coursePendingCounts[a.id]?.grading || 0;
                      const bPending = coursePendingCounts[b.id]?.grading || 0;
                      return bPending - aPending;
                    })
                    .map((course) => (
                      <div
                        key={course.id}
                        onClick={() => router.push(`/courses/${course.id}`)}
                        className="p-2.5 border rounded-lg dark:border-slate-700 cursor-pointer hover:shadow-lg hover:border-blue-500 dark:hover:border-blue-400 transition-all font-sans"
                      >
                        <div className="flex justify-between items-start">
                          <div className="flex-1">
                            <h3 className="font-semibold text-base leading-tight">
                              {course.name}
                              {coursePendingCounts[course.id]?.grading > 0 && (
                                <span className="ml-2 px-1.5 py-0.5 text-[10px] bg-orange-100 text-orange-800 dark:bg-orange-900 dark:text-orange-200 rounded">
                                  {coursePendingCounts[course.id].grading} Pending
                                </span>
                              )}
                            </h3>
                            <p className="text-sm font-mono text-gray-400 dark:text-slate-500 mt-1">
                              ID: {course.id} {course.room_number ? `· ${course.room_number}` : ""}
                            </p>
                            <p className="text-sm text-gray-500 dark:text-slate-400 mt-0.5">
                            {getScheduleDays(course.schedule_days ?? undefined)} · {course.schedule_time || "No Time"}
                          </p>
                          </div>
                        </div>
                      </div>
                    ))}
                </div>
              )}
              </div>
          </CardBox>
        </div>

        <CardBox>
          <div className="space-y-4">
            <h2 className="text-xl font-semibold mb-2">Faculty Information</h2>
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              <div>
                <p className="text-sm text-gray-500 dark:text-slate-400">Name</p>
                <p className="font-semibold">{getDisplayName(user)}</p>
              </div>
              <div>
                <p className="text-sm text-gray-500 dark:text-slate-400">Email</p>
                <p className="font-semibold">{user.email}</p>
              </div>
              <div>
                <p className="text-sm text-gray-500 dark:text-slate-400">Role</p>
                <p className="font-semibold">{user.role}</p>
              </div>
              <div>
                <p className="text-sm text-gray-500 dark:text-slate-400">Status</p>
                <p className="font-semibold">{user.is_active ? "Active" : "Inactive"}</p>
              </div>
            </div>
          </div>
        </CardBox>
      </SectionMain>
    );
  }

  // Admin Dashboard
  if (user.role === "Admin") {
    return (
      <SectionMain>
        <SectionTitleLineWithButton icon={mdiChartTimelineVariant} title="Admin Dashboard" main />

        <div className="mb-6 grid grid-cols-1 gap-6 lg:grid-cols-3">
          <CardBoxWidget
            trendLabel="Active"
            trendType="up"
            trendColor="success"
            icon={mdiAccountMultiple}
            iconColor="success"
            number={usersCount.active}
            label="All Users"
          />
          <CardBoxWidget
            trendLabel="Active"
            trendType="success"
            trendColor="success"
            icon={mdiBookEducation}
            iconColor="success"
            number={courses.length}
            label="All Courses"
          />
          <CardBoxWidget
            trendLabel="Active"
            trendType="up"
            trendColor="success"
            icon={mdiAccountGroup}
            iconColor="success"
            number={registrationsCount}
            label="Course Registrations"
          />
        </div>

        <CardBox className="mb-6">
          <h2 className="text-xl font-semibold mb-6 flex items-center gap-2">
            <span className="p-2 bg-orange-100 dark:bg-orange-900/40 text-orange-600 dark:text-orange-400 rounded-lg">
              <Icon path={mdiChartTimelineVariant} w="w-5" h="h-5" size={20} />
            </span>
            Weekly Schedule Density
          </h2>
          
          <div className="space-y-4">
            <div className="grid grid-cols-7 gap-4 h-48 items-end mb-4">
              {getDayDensity().map(({ day, count }) => {
                const maxCount = Math.max(...getDayDensity().map(d => d.count), 1);
                const height = (count / maxCount) * 100;
                return (
                  <div key={day} className="flex flex-col items-center gap-2 group">
                    <div className="relative w-full h-48 flex items-end">
                      <div 
                        className={`w-full rounded-t-xl transition-all duration-500 ${
                          day === currentDay
                            ? "bg-blue-500 dark:bg-blue-600 shadow-lg shadow-blue-500/20 scale-x-110 origin-bottom" 
                            : "bg-blue-100 dark:bg-blue-800/40 hover:bg-blue-200 dark:hover:bg-blue-800/60"
                        }`}
                        style={{ height: `${height}%`, minHeight: count > 0 ? '6px' : '0' }}
                      >
                        <div className="absolute -top-10 left-1/2 -translate-x-1/2 bg-gray-900 text-white text-xs px-3 py-1.5 rounded-lg opacity-0 group-hover:opacity-100 transition-opacity shadow-xl whitespace-nowrap z-10 border border-gray-700">
                          {count} Classes
                        </div>
                      </div>
                    </div>
                    <span className={`text-sm font-bold ${day === currentDay ? "text-blue-600 dark:text-blue-400" : "text-gray-500"}`}>
                      {day}
                    </span>
                  </div>
                );
              })}
            </div>

            <div className="grid grid-cols-1 md:grid-cols-3 gap-4 border-t dark:border-slate-700 pt-6">
              {getDayDensity()
                .filter(d => d.count > 0)
                .sort((a, b) => b.count - a.count)
                .slice(0, 3)
                .map(({ day, count }, idx) => (
                  <div key={day} className="flex items-center justify-between p-3 bg-gray-50 dark:bg-slate-800/50 rounded-xl border border-gray-100 dark:border-slate-700">
                    <div className="flex items-center gap-3">
                      <span className={`w-3 h-3 rounded-full ${day === currentDay ? "bg-blue-500 animate-pulse" : "bg-gray-300 dark:bg-slate-600"}`}></span>
                      <span className="text-sm font-medium text-gray-700 dark:text-slate-200">{day}</span>
                    </div>
                    <span className="text-sm font-black text-blue-600 dark:text-blue-400">{count} Classes</span>
                  </div>
                ))}
            </div>
          </div>
        </CardBox>

        <div className="mb-6 grid grid-cols-1 gap-6 lg:grid-cols-2">
          <CardBox className="h-full">
            <div className="flex flex-col h-full justify-between">
              <div>
                <h2 className="text-xl font-semibold mb-6 flex items-center gap-2">
                  <span className="p-2 bg-blue-100 dark:bg-blue-900/40 text-blue-600 dark:text-blue-400 rounded-lg">
                    <Icon path={mdiCalendarSync} w="w-5" h="h-5" size={20} />
                  </span>
                  Semester Overview
                </h2>
                
                {semConfig ? (
                  <div className="space-y-6">
                    <div className="flex items-center justify-between">
                      <span className="text-gray-500 dark:text-slate-400 font-medium">Current Semester</span>
                      <span className="text-2xl font-black text-gray-800 dark:text-white">
                        {semConfig.current_semester} {semConfig.current_year}
                      </span>
                    </div>

                    <div className={`p-8 rounded-3xl flex flex-col items-center justify-center border-4 border-dashed transition-all ${
                      semConfig.is_self_registration_open 
                        ? "bg-green-50/50 dark:bg-green-900/10 border-green-200 dark:border-green-800/30" 
                        : "bg-red-50/50 dark:bg-red-900/10 border-red-200 dark:border-red-800/30"
                    }`}>
                      <span className={`text-xs font-black uppercase tracking-[0.2em] mb-3 ${
                        semConfig.is_self_registration_open ? "text-green-600" : "text-red-600"
                      }`}>
                        Registration Window
                      </span>
                      <div className="flex items-center gap-4">
                        <div className={`w-3 h-3 rounded-full ${semConfig.is_self_registration_open ? "bg-green-500 animate-ping" : "bg-red-500"}`}></div>
                        <span className={`text-5xl font-black tracking-tighter ${
                          semConfig.is_self_registration_open ? "text-green-700 dark:text-green-400" : "text-red-700 dark:text-red-400"
                        }`}>
                          {semConfig.is_self_registration_open ? "OPEN" : "CLOSED"}
                        </span>
                      </div>
                    </div>
                  </div>
                ) : (
                  <div className="py-12 text-center text-gray-500 italic">
                    Loading semester configuration...
                  </div>
                )}
              </div>
            </div>
          </CardBox>

          <CardBox className="h-full">
            <div className="space-y-4">
              <h2 className="text-xl font-semibold mb-6 flex items-center gap-2">
                <span className="p-2 bg-purple-100 dark:bg-purple-900/40 text-purple-600 dark:text-purple-400 rounded-lg">
                  <Icon path={mdiAccountGroup} w="w-5" h="h-5" size={20} />
                </span>
                System Statistics
              </h2>
              <div className="space-y-3">
                <div className="flex justify-between items-center p-3.5 bg-gray-50 dark:bg-slate-800/50 border border-gray-100 dark:border-slate-700 rounded-xl">
                  <span className="text-sm font-medium text-gray-600 dark:text-slate-300">Active Users</span>
                  <span className="font-bold text-green-600 dark:text-green-400">{usersCount.active}</span>
                </div>
                <div className="flex justify-between items-center p-3.5 bg-gray-50 dark:bg-slate-800/50 border border-gray-100 dark:border-slate-700 rounded-xl">
                  <span className="text-sm font-medium text-gray-600 dark:text-slate-300">Inactive Users</span>
                  <span className="font-bold text-red-600 dark:text-red-400">{usersCount.inactive}</span>
                </div>
                <div className="flex justify-between items-center p-3.5 bg-gray-50 dark:bg-slate-800/50 border border-gray-100 dark:border-slate-700 rounded-xl">
                  <span className="text-sm font-medium text-gray-600 dark:text-slate-300">Active Courses</span>
                  <span className="font-bold text-blue-600 dark:text-blue-400">{coursesCount.active}</span>
                </div>
                <div className="flex justify-between items-center p-3.5 bg-gray-50 dark:bg-slate-800/50 border border-gray-100 dark:border-slate-700 rounded-xl">
                  <span className="text-sm font-medium text-gray-600 dark:text-slate-300">Course Registrations</span>
                  <span className="font-bold text-indigo-600 dark:text-indigo-400">{registrationsCount}</span>
                </div>
              </div>
            </div>
          </CardBox>
        </div>

        <CardBox className="mb-6">
          <div className="space-y-4">
            <h2 className="text-xl font-semibold mb-4">Admin Session Information</h2>
            <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
              <div className="p-4 bg-gray-50 dark:bg-slate-800 rounded-xl border border-gray-100 dark:border-slate-700">
                <p className="text-xs font-bold text-gray-400 uppercase tracking-widest mb-1">Name</p>
                <p className="font-bold text-gray-800 dark:text-slate-100">{getDisplayName(user)}</p>
              </div>
              <div className="p-4 bg-gray-50 dark:bg-slate-800 rounded-xl border border-gray-100 dark:border-slate-700">
                <p className="text-xs font-bold text-gray-400 uppercase tracking-widest mb-1">Email</p>
                <p className="font-bold text-gray-800 dark:text-slate-100">{user.email}</p>
              </div>
              <div className="p-4 bg-gray-50 dark:bg-slate-800 rounded-xl border border-gray-100 dark:border-slate-700">
                <p className="text-xs font-bold text-gray-400 uppercase tracking-widest mb-1">Status</p>
                <p className="font-bold text-green-600 dark:text-green-400">Authenticated ({user.is_active ? "Active" : "Inactive"})</p>
              </div>
            </div>
          </div>
        </CardBox>
      </SectionMain>
    );
  }

  // Fallback for unknown roles
  return (
    <SectionMain>
      <SectionTitleLineWithButton icon={mdiChartTimelineVariant} title="Dashboard" main />
      <CardBox>
        <div className="text-center py-8">
          <p className="text-lg text-gray-500">Unknown role: {user.role}</p>
        </div>
      </CardBox>
    </SectionMain>
  );
}

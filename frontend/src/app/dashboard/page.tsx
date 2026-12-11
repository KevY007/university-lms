"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import {
  Chart as ChartJS,
  CategoryScale,
  LinearScale,
  PointElement,
  LineElement,
  Tooltip,
  Legend,
} from "chart.js";
import { Line } from "react-chartjs-2";
import SectionMain from "../_components/Section/Main";
import SectionTitleLineWithButton from "../_components/Section/TitleLineWithButton";
import CardBox from "../_components/CardBox";
import Button from "../_components/Button";
import StatStrip from "../_components/StatStrip";
import SetupChecklist from "./_components/SetupChecklist";
import DayLoad from "../_components/DayLoad";
import EmptyState from "../_components/EmptyState";
import { PageSkeleton, SkeletonRows } from "../_components/Skeleton";
import { plural, scheduleSummary, todayAbbrev, weekdayCounts } from "../_lib/schedule";
import { fetchUser, User, fetchMyCourses, fetchCourses, fetchActiveCourses, Course, RegisteredCourse, fetchUsers, fetchAllRegisteredCourses, fetchCourseStudents, fetchAllAssignmentsByCourse, fetchAllQuizzesByCourse, getStudentSubmissionForAssignment, getStudentSubmissionForQuiz, fetchAssignmentSubmissions, fetchQuizSubmissions, fetchCurrentSemester, SemesterConfig, fetchMyPerformanceSummary, StudentPerformanceSummary, fetchMyAssessmentHistory, AssessmentAttemptItem } from "@/lib/api";
import { useRouter } from "next/navigation";
import { useDispatch } from "react-redux";
import { setUser } from "../_stores/mainSlice";

ChartJS.register(CategoryScale, LinearScale, PointElement, LineElement, Tooltip, Legend);

type PendingCounts = { [courseId: number]: { submissions: number; grading: number } };

function CourseRows({
  items,
  pendingLabel,
}: {
  items: { course: Course; pending: number }[];
  pendingLabel: (n: number) => string;
}) {
  return (
    <ul className="-mx-2 divide-y divide-gray-200">
      {items.map(({ course, pending }) => (
        <li key={course.id}>
          <Link
            href={`/courses/${course.id}`}
            className="flex items-start justify-between gap-4 rounded-md px-2 py-3 transition-colors hover:bg-gray-100"
          >
            <span className="min-w-0">
              <span className="block font-medium text-ink">{course.name}</span>
              <span className="mt-0.5 block text-sm text-gray-700">{scheduleSummary(course)}</span>
            </span>
            {pending > 0 && (
              <span className="mt-0.5 shrink-0 rounded-full bg-yellow-100 px-2.5 py-0.5 text-xs font-medium text-yellow-800">
                {pendingLabel(pending)}
              </span>
            )}
          </Link>
        </li>
      ))}
    </ul>
  );
}

function SectionHeading({ children, action }: { children: React.ReactNode; action?: React.ReactNode }) {
  return (
    <div className="mb-3 flex items-center justify-between gap-3">
      <h2 className="text-xl font-semibold text-ink">{children}</h2>
      {action}
    </div>
  );
}

export default function DashboardPage() {
  const [user, setUserState] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);
  const [courses, setCourses] = useState<Course[]>([]);
  const [myCourses, setMyCourses] = useState<RegisteredCourse[]>([]);
  const [coursesLoading, setCoursesLoading] = useState(false);
  const [coursePendingCounts, setCoursePendingCounts] = useState<PendingCounts>({});
  const [usersCount, setUsersCount] = useState({ active: 0, inactive: 0 });
  const [coursesCount, setCoursesCount] = useState({ active: 0, inactive: 0 });
  const [registrationsCount, setRegistrationsCount] = useState(0);
  const [semConfig, setSemConfig] = useState<SemesterConfig | null>(null);
  const [perfSummary, setPerfSummary] = useState<StudentPerformanceSummary | null>(null);
  const [assessmentHistory, setAssessmentHistory] = useState<AssessmentAttemptItem[]>([]);
  const router = useRouter();
  const dispatch = useDispatch();
  const currentDay = todayAbbrev();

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

  useEffect(() => {
    // Charts draw on canvas, which cannot read CSS variables: resolve the page font and ink once.
    ChartJS.defaults.font.family = getComputedStyle(document.body).fontFamily;
    ChartJS.defaults.color = "#5f4f3b";
  }, []);

  if (loading) {
    return <PageSkeleton />;
  }

  if (!user) return null;

  const getDisplayName = (u: User): string =>
    u.first_name || u.last_name ? `${u.first_name || ""} ${u.last_name || ""}`.trim() : u.email;

  const activeEnrolments = myCourses.filter((rc) => rc.course?.is_active);
  const studentCourseItems = activeEnrolments
    .map((rc) => ({ course: rc.course as Course, pending: coursePendingCounts[rc.course_id]?.submissions ?? 0 }))
    .filter((i) => i.course)
    .sort((a, b) => b.pending - a.pending);

  // Student Dashboard
  if (user.role === "Student") {
    const weeklyClasses = weekdayCounts(activeEnrolments.map((rc) => rc.course as Course)).reduce((a, d) => a + d.count, 0);
    const finished = myCourses.filter((rc) => rc.course?.is_active === false).length;
    return (
      <SectionMain>
        <SectionTitleLineWithButton title="Home" description={`Welcome back, ${getDisplayName(user)}.`} main />

        <StatStrip
          stats={[
            { label: "Enrolled courses", value: activeEnrolments.length },
            { label: "Completed courses", value: finished },
            { label: "Classes each week", value: weeklyClasses },
          ]}
        />

        <div className="mb-6 grid grid-cols-1 items-start gap-6 lg:grid-cols-2">
          <CardBox>
            <SectionHeading action={<Button href="/courses" label="Browse courses" small />}>Your courses</SectionHeading>
            {coursesLoading ? (
              <SkeletonRows rows={3} />
            ) : studentCourseItems.length === 0 ? (
              <EmptyState
                title="You are not enrolled in any course yet"
                action={<Button href="/courses" label="Find a course" color="info" />}
              >
                Courses you join appear here with what is due.
              </EmptyState>
            ) : (
              <CourseRows items={studentCourseItems} pendingLabel={(n) => `${n} to submit`} />
            )}
          </CardBox>

          <CardBox>
            <SectionHeading action={<Button href="/schedule" label="Full timetable" small />}>This week</SectionHeading>
            <DayLoad data={weekdayCounts(activeEnrolments.map((rc) => rc.course as Course))} today={currentDay} />
          </CardBox>
        </div>

        {perfSummary && (
          <>
            <h2 className="mb-3 text-xl font-semibold text-ink">Performance</h2>
            <StatStrip
              stats={[
                { label: "Overall average", value: perfSummary.overall_avg_pct !== null ? `${perfSummary.overall_avg_pct}%` : "—" },
                { label: "Attempted", value: perfSummary.attempted },
                { label: "Graded", value: perfSummary.graded },
                { label: "Total assessments", value: perfSummary.total_assessments },
              ]}
            />
          </>
        )}

        {perfSummary && perfSummary.trend.length > 0 && (
          <CardBox className="mb-6">
            <SectionHeading>Score trend</SectionHeading>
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
                    borderColor: "#2f5d4a",
                    backgroundColor: "#2f5d4a",
                    pointBackgroundColor: perfSummary.trend.map((t) => (t.type === "quiz" ? "#2f5d4a" : "#b4851a")),
                    pointBorderColor: "#fcf9f2",
                    pointBorderWidth: 2,
                    pointRadius: 5,
                    borderWidth: 2,
                    tension: 0,
                    fill: false,
                  },
                ],
              }}
              options={{
                responsive: true,
                plugins: {
                  legend: { display: false },
                  tooltip: {
                    backgroundColor: "#fcf9f2",
                    titleColor: "#231b13",
                    bodyColor: "#483c2d",
                    borderColor: "#cdbb99",
                    borderWidth: 1,
                    padding: 10,
                    callbacks: {
                      afterLabel: (ctx) => {
                        const item = perfSummary.trend[ctx.dataIndex];
                        return `${item.type === "quiz" ? "Quiz" : "Assignment"} · ${item.course}`;
                      },
                    },
                  },
                },
                scales: {
                  x: { grid: { display: false }, border: { color: "#cdbb99" } },
                  y: { min: 0, max: 100, grid: { color: "#e8dcc6" }, border: { display: false }, ticks: { callback: (v) => `${v}%` } },
                },
              }}
            />
            <p className="mt-3 flex gap-5 text-sm text-gray-700">
              <span className="flex items-center gap-2"><span className="inline-block h-2.5 w-2.5 rounded-full bg-blue-600" /> Quiz</span>
              <span className="flex items-center gap-2"><span className="inline-block h-2.5 w-2.5 rounded-full bg-yellow-500" /> Assignment</span>
            </p>
          </CardBox>
        )}

        {assessmentHistory.length > 0 && (
          <CardBox className="mb-6">
            <SectionHeading>Assessment history</SectionHeading>
            <div className="max-h-96 overflow-y-auto">
              <table>
                <thead>
                  <tr>
                    <th>Assessment</th>
                    <th>Course</th>
                    <th>Submitted</th>
                    <th className="lg:text-right">Result</th>
                  </tr>
                </thead>
                <tbody>
                  {assessmentHistory.slice(0, 20).map((item) => (
                    <tr key={`${item.type}-${item.submission_id}`}>
                      <td data-label="Assessment">
                        <span className="font-medium text-ink">{item.title}</span>{" "}
                        <span className="ml-1 rounded-full border border-gray-300 px-2 py-0.5 text-xs text-gray-700">
                          {item.type === "quiz" ? "Quiz" : "Assignment"}
                        </span>
                      </td>
                      <td data-label="Course">{item.course_name}</td>
                      <td data-label="Submitted" className="whitespace-nowrap">
                        {new Date(item.submitted_at).toLocaleDateString("en-US", { month: "short", day: "numeric", year: "numeric" })}
                      </td>
                      <td data-label="Result" className="lg:text-right">
                        {item.graded ? (
                          <span
                            className={`font-semibold tabular-nums ${
                              (item.score_pct ?? 0) >= 80 ? "text-green-700" : (item.score_pct ?? 0) >= 60 ? "text-yellow-700" : "text-red-700"
                            }`}
                          >
                            {item.score_pct !== null ? `${item.score_pct}%` : "—"}
                          </span>
                        ) : (
                          <span className="text-gray-700">Awaiting grade</span>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </CardBox>
        )}
      </SectionMain>
    );
  }

  // Faculty Dashboard
  if (user.role === "Faculty") {
    const teaching = courses.filter((c) => c.is_active);
    const toGrade = Object.values(coursePendingCounts).reduce((a, c) => a + c.grading, 0);
    const items = teaching
      .map((course) => ({ course, pending: coursePendingCounts[course.id]?.grading ?? 0 }))
      .sort((a, b) => b.pending - a.pending);

    return (
      <SectionMain>
        <SectionTitleLineWithButton title="Home" description={`Welcome back, ${getDisplayName(user)}.`} main />

        <StatStrip
          stats={[
            { label: "Courses you teach", value: teaching.length },
            { label: "Students enrolled", value: myCourses.length },
            { label: "Submissions to grade", value: toGrade },
          ]}
        />

        <div className="mb-6 grid grid-cols-1 items-start gap-6 lg:grid-cols-2">
          <CardBox>
            <SectionHeading action={<Button href="/courses" label="All courses" small />}>Your courses</SectionHeading>
            {coursesLoading ? (
              <SkeletonRows rows={3} />
            ) : items.length === 0 ? (
              <EmptyState title="No courses assigned to you yet">
                An administrator assigns you to a course; it will appear here with its pending grading.
              </EmptyState>
            ) : (
              <CourseRows items={items} pendingLabel={(n) => `${n} to grade`} />
            )}
          </CardBox>

          <CardBox>
            <SectionHeading action={<Button href="/schedule" label="Full timetable" small />}>Teaching week</SectionHeading>
            <DayLoad data={weekdayCounts(teaching)} today={currentDay} />
          </CardBox>
        </div>
      </SectionMain>
    );
  }

  // Admin Dashboard
  if (user.role === "Admin") {
    return (
      <SectionMain>
        <SectionTitleLineWithButton title="Home" description={user.institution ? `${user.institution.name} overview` : "Institution overview"} main />

        <SetupChecklist institutionId={user.institution_id} institutionName={user.institution?.name ?? "your institution"} />

        <StatStrip
          stats={[
            { label: "Active users", value: usersCount.active, hint: usersCount.inactive > 0 ? `${usersCount.inactive} inactive` : undefined },
            { label: "Active courses", value: coursesCount.active, hint: coursesCount.inactive > 0 ? `${coursesCount.inactive} inactive` : undefined },
            { label: "Course registrations", value: registrationsCount },
          ]}
        />

        <div className="mb-6 grid grid-cols-1 items-start gap-6 lg:grid-cols-2">
          <CardBox>
            <SectionHeading action={<Button href="/dashboard/admin/settings" label="Manage" small />}>Semester</SectionHeading>
            {semConfig ? (
              <dl className="divide-y divide-gray-200 text-sm">
                <div className="flex items-center justify-between py-3">
                  <dt className="text-gray-700">Current semester</dt>
                  <dd className="font-serif text-lg font-semibold text-ink">
                    {semConfig.current_semester} {semConfig.current_year}
                  </dd>
                </div>
                <div className="flex items-center justify-between py-3">
                  <dt className="text-gray-700">Student self-registration</dt>
                  <dd className={`flex items-center gap-2 font-semibold ${semConfig.is_self_registration_open ? "text-green-700" : "text-red-700"}`}>
                    <span
                      aria-hidden="true"
                      className={`h-2.5 w-2.5 rounded-full ${semConfig.is_self_registration_open ? "bg-green-600" : "bg-red-600"}`}
                    />
                    {semConfig.is_self_registration_open ? "Open" : "Closed"}
                  </dd>
                </div>
              </dl>
            ) : (
              <SkeletonRows rows={2} />
            )}
          </CardBox>

          <CardBox>
            <SectionHeading action={<Button href="/schedule" label="Full timetable" small />}>Classes by weekday</SectionHeading>
            <DayLoad data={weekdayCounts(courses)} today={currentDay} />
          </CardBox>
        </div>
      </SectionMain>
    );
  }

  // Fallback for unknown roles
  return (
    <SectionMain>
      <SectionTitleLineWithButton title="Home" main />
      <EmptyState title={`Unknown role: ${user.role}`}>Ask an administrator to check your account.</EmptyState>
    </SectionMain>
  );
}

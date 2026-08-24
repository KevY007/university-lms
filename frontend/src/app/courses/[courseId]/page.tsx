"use client";

import { mdiBookOpen, mdiFileDocument, mdiHelpCircle, mdiAccountGroup, mdiChartBar, mdiPlus, mdiPencil, mdiDelete, mdiUpload, mdiCheckCircle, mdiClockOutline, mdiRobotHappy, mdiLockAlert } from "@mdi/js";
import Icon from "../../_components/Icon";
import SectionMain from "../../_components/Section/Main";
import SectionTitleLineWithButton from "../../_components/Section/TitleLineWithButton";
import CardBox from "../../_components/CardBox";
import CardBoxModal from "../../_components/CardBox/Modal";
import Button from "../../_components/Button";
import { useEffect, useState } from "react";
import { useParams, useRouter } from "next/navigation";
import Link from "next/link";
import { useDispatch } from "react-redux";
import { setUser as setReduxUser } from "../../_stores/mainSlice";
import {
  fetchCourseById,
  fetchCourseStudents,
  fetchAllAssignmentsByCourse,
  fetchAllQuizzesByCourse,
  Assignment,
  Quiz,
  User,
  fetchUser,
  RegisteredCourse,
  Course,
  getStudentSubmissionForAssignment,
  getStudentSubmissionForQuiz,
  AssignmentSubmission,
  QuizSubmission,
  CourseUpload,
  fetchCourseMaterials,
  deleteCourseUpload,
} from "@/lib/api";
import { ApiError, API_BASE_URL, sessionPing } from "@/lib/api";
import CreateAssignmentModal from "./_components/CreateAssignmentModal";
import CreateQuizModal from "./_components/CreateQuizModal";
import UploadMaterialModal from "./_components/UploadMaterialModal";
import AIAssistantModal from "./_components/AIAssistantModal";
import MediaGallery from "./_components/MediaGallery";
import AIChatPanel from "./_components/AIChatPanel";
import CLOPanel from "./_components/CLOPanel";
import RoadmapPanel from "./_components/RoadmapPanel";
import CourseAuditPanel from "./_components/CourseAuditPanel";
import ReviewSubmitForm from "./_components/ReviewSubmitForm";
import TeacherReviewDashboard from "./_components/TeacherReviewDashboard";
import AdminReviewPanel from "./_components/AdminReviewPanel";
import WeeklyFeedbackButton from "./_components/WeeklyFeedbackButton";
import WeeklyFeedbackDashboard from "./_components/WeeklyFeedbackDashboard";

interface WeekData {
  startDate: Date;
  endDate: Date;
  assignments: Assignment[];
  quizzes: Quiz[];
  materials: CourseUpload[];
}

export default function CourseViewPage() {
  const params = useParams();
  const router = useRouter();
  const dispatch = useDispatch();
  const courseId = parseInt(params.courseId as string);
  const [forceUpdateCounter, setForceUpdateCounter] = useState(0);

  const [course, setCourse] = useState<Course | null>(null);
  const [user, setUser] = useState<User | null>(null);
  const [assignments, setAssignments] = useState<Assignment[]>([]);
  const [quizzes, setQuizzes] = useState<Quiz[]>([]);
  const [courseMaterials, setCourseMaterials] = useState<CourseUpload[]>([]);
  const [enrolledStudents, setEnrolledStudents] = useState<RegisteredCourse[]>([]);
  const [loading, setLoading] = useState(true);
  const [isEnrolled, setIsEnrolled] = useState(false);
  const [isStudyingSameCourse, setIsStudyingSameCourse] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [weeks, setWeeks] = useState<WeekData[]>([]);
  const [courseHistory, setCourseHistory] = useState<Course[]>([]);
  const [isHistoryModalActive, setIsHistoryModalActive] = useState(false);
  const [statistics, setStatistics] = useState({
    totalAssignments: 0,
    totalQuizzes: 0,
    totalStudents: 0,
    assignmentsSubmitted: 0,
    quizzesSubmitted: 0,
    assignmentsRemaining: 0,
    quizzesRemaining: 0,
  });

  // Modal states
  const [isCreateAssignmentModalActive, setIsCreateAssignmentModalActive] = useState(false);
  const [isCreateQuizModalActive, setIsCreateQuizModalActive] = useState(false);
  const [editingAssignment, setEditingAssignment] = useState<Assignment | null>(null);
  const [editingQuiz, setEditingQuiz] = useState<Quiz | null>(null);
  const [studentSubmissions, setStudentSubmissions] = useState<{
    assignments: { [assignmentId: number]: AssignmentSubmission | null };
    quizzes: { [quizId: number]: QuizSubmission | null };
  }>({ assignments: {}, quizzes: {} });
  const [isUploadMaterialModalActive, setIsUploadMaterialModalActive] = useState(false);
  const [isAIAssistantModalActive, setIsAIAssistantModalActive] = useState(false);

  useEffect(() => {
    const loadData = async () => {
      try {
        setLoading(true);
        setError(null);

        // Load user
        const userData = await fetchUser();
        setUser(userData);
        
        // Update Redux store with user data
        const displayName = userData.first_name || userData.last_name
          ? `${userData.first_name || ''} ${userData.last_name || ''}`.trim()
          : userData.email;
        dispatch(setReduxUser({ name: displayName, email: userData.email }));

        // Load course
        const courseData = await fetchCourseById(courseId);
        setCourse(courseData);

        let assignmentsData: Assignment[] = [];
        let quizzesData: Quiz[] = [];

        // Load assignments, quizzes, and course materials
        try {
          const [a, q, materialsData] = await Promise.all([
            fetchAllAssignmentsByCourse(courseId),
            fetchAllQuizzesByCourse(courseId),
            fetchCourseMaterials(courseId, 1, 100).catch(() => []), // Don't fail if materials fail
          ]);
          assignmentsData = a;
          quizzesData = q;
          setAssignments(assignmentsData);
          setQuizzes(quizzesData);
          setCourseMaterials(materialsData);
        } catch (err) {
          console.warn("Restricted access to assignments/quizzes:", err);
        }

        // Check enrollment for students
        if (userData.role === "Student") {
          const { fetchMyCourses } = await import("@/lib/api");
          const myCoursesData = await fetchMyCourses(1, 100);
          const enrolled = myCoursesData.some((rc) => rc.course_id === courseId);
          setIsEnrolled(enrolled);
          
          // Check if student is studying the same course in another section/semester
          const studyingSame = myCoursesData.some((rc) => 
            rc.course?.name.toLowerCase() === courseData.name.toLowerCase()
          );
          setIsStudyingSameCourse(studyingSame);
        } else {
          setIsEnrolled(true);
          setIsStudyingSameCourse(true);
        }

        if (userData.role === "Faculty") {
          if (courseData.instructor_id !== userData.id) {
            setError("You are not the instructor of this course");
            setLoading(false);
            return;
          }
        } else if (userData.role === "Admin") {
          // Admin can view all courses
        } else if (userData.role !== "Student") {
          setError("You don't have permission to view this course");
          setLoading(false);
          return;
        }

        // Load enrolled students (for faculty/admin)
        let activeStudents: RegisteredCourse[] = [];
        if (userData.role === "Faculty" || userData.role === "Admin") {
          try {
            const students = await fetchCourseStudents(courseId, 1, 100);
            activeStudents = students;
            setEnrolledStudents(activeStudents);
          } catch (err) {
            console.error("Failed to load students:", err);
          }
        }

        // Calculate statistics
        if (userData.role === "Faculty" || userData.role === "Admin") {
          // For faculty/admin, calculate submission statistics
          const { fetchAssignmentSubmissions, fetchQuizSubmissions } = await import("@/lib/api");
          let assignmentsSubmitted = 0;
          let quizzesSubmitted = 0;

          for (const assignment of assignmentsData) {
            try {
              const submissions = await fetchAssignmentSubmissions(assignment.id, 1, 100);
              assignmentsSubmitted += submissions.length;
            } catch (err) {
              console.error(`Failed to load submissions for assignment ${assignment.id}:`, err);
            }
          }

          for (const quiz of quizzesData) {
            try {
              const submissions = await fetchQuizSubmissions(quiz.id, 1, 100);
              quizzesSubmitted += submissions.length;
            } catch (err) {
              console.error(`Failed to load submissions for quiz ${quiz.id}:`, err);
            }
          }

          const assignmentsRemaining = assignmentsData.length - assignmentsSubmitted;
          const quizzesRemaining = quizzesData.length - quizzesSubmitted;

          setStatistics({
            totalAssignments: assignmentsData.length,
            totalQuizzes: quizzesData.length,
            totalStudents: activeStudents.length,
            assignmentsSubmitted,
            quizzesSubmitted,
            assignmentsRemaining,
            quizzesRemaining,
          });
        } else {
          // For students, calculate their own submission statistics and track submissions
          let assignmentsSubmitted = 0;
          let quizzesSubmitted = 0;
          const submissionMap: {
            assignments: { [assignmentId: number]: AssignmentSubmission | null };
            quizzes: { [quizId: number]: QuizSubmission | null };
          } = { assignments: {}, quizzes: {} };

          for (const assignment of assignmentsData) {
            try {
              const submission = await getStudentSubmissionForAssignment(assignment.id, userData.id);
              submissionMap.assignments[assignment.id] = submission;
              if (submission) assignmentsSubmitted++;
            } catch (err) {
              submissionMap.assignments[assignment.id] = null;
            }
          }

          for (const quiz of quizzesData) {
            try {
              const submission = await getStudentSubmissionForQuiz(quiz.id, userData.id);
              submissionMap.quizzes[quiz.id] = submission;
              if (submission) quizzesSubmitted++;
            } catch (err) {
              submissionMap.quizzes[quiz.id] = null;
            }
          }

          setStudentSubmissions(submissionMap);

          // Calculate remaining submissions
          const assignmentsRemaining = assignmentsData.length - assignmentsSubmitted;
          const quizzesRemaining = quizzesData.length - quizzesSubmitted;

          // Load total students count for students too
          let totalStudentsCount = 0;
          try {
            const { fetchCourseStudentCount } = await import("@/lib/api");
            totalStudentsCount = await fetchCourseStudentCount(courseId);
          } catch (err) {
            console.error("Failed to load student count:", err);
          }

          setStatistics({
            totalAssignments: assignmentsData.length,
            totalQuizzes: quizzesData.length,
            totalStudents: totalStudentsCount,
            assignmentsSubmitted,
            quizzesSubmitted,
            assignmentsRemaining,
            quizzesRemaining,
          });
        }
      } catch (err) {
        console.error("Failed to load course data:", err);
        setError(err instanceof ApiError ? err.message : "Failed to load course data");
      } finally {
        setLoading(false);
      }
    };

    if (courseId) {
      loadData();
    }
  }, [courseId]);

  const loadAssignmentsAndQuizzes = async () => {
    try {
      const [assignmentsData, quizzesData, materialsData] = await Promise.all([
        fetchAllAssignmentsByCourse(courseId),
        fetchAllQuizzesByCourse(courseId),
        fetchCourseMaterials(courseId, 1, 100).catch(() => []),
      ]);
      console.log('Loaded data:', { 
        assignments: assignmentsData.length, 
        quizzes: quizzesData.length, 
        materials: materialsData.length 
      });
      
      // Use a callback to ensure state updates are batched and processed
      setAssignments(assignmentsData);
      setQuizzes(quizzesData);
      setCourseMaterials(materialsData);
      
      // Small delay to ensure state updates are processed
      setTimeout(() => {
        setForceUpdateCounter(prev => prev + 1);
      }, 0);
    } catch (err) {
      console.error("Failed to load assignments/quizzes/materials:", err);
    }
  };

  // Course-scoped session ping — overrides layout-level generic ping with course context
  useEffect(() => {
    if (!courseId) return;
    const ping = () => {
      if (document.visibilityState === "visible") sessionPing(Number(courseId));
    };
    ping(); // immediate on mount
    const interval = setInterval(ping, 5 * 60 * 1000);
    return () => clearInterval(interval);
  }, [courseId]);

  // Generate weeks layout
  useEffect(() => {
    console.log('Recalculating weeks with:', {
      assignments: assignments.length,
      quizzes: quizzes.length,
      materials: courseMaterials.length
    });
    
    console.log('Assignment deadlines:', assignments.map(a => ({ title: a.title, deadline: a.deadline })));
    console.log('Quiz deadlines:', quizzes.map(q => ({ title: q.title, deadline: q.deadline })));
    console.log('Material dates:', courseMaterials.map(m => ({ name: m.name, date: m.material_date })));
    
    const now = new Date();

    // Collect all dates from assignments, quizzes, and materials
    const allDates: Date[] = [];
    assignments.forEach((a) => allDates.push(new Date(a.deadline)));
    quizzes.forEach((q) => allDates.push(new Date(q.deadline)));
    courseMaterials.forEach((m) => {
      if (m.material_date) {
        allDates.push(new Date(m.material_date));
      }
    });
    
    console.log('All dates collected:', allDates.map(d => d.toISOString()));

    // If no content exists, show 7 empty weeks centered around now
    if (allDates.length === 0) {
      const threeWeeksAgo = new Date(now);
      threeWeeksAgo.setDate(threeWeeksAgo.getDate() - 21);
      
      const weeksData: WeekData[] = [];
      let currentDate = new Date(threeWeeksAgo);
      for (let i = 0; i < 7; i++) {
        const weekStart = new Date(currentDate);
        weekStart.setDate(weekStart.getDate() - weekStart.getDay()); // Start of week (Sunday)
        const weekEnd = new Date(weekStart);
        weekEnd.setDate(weekEnd.getDate() + 6); // End of week (Saturday)

        weeksData.push({
          startDate: weekStart,
          endDate: weekEnd,
          assignments: [],
          quizzes: [],
          materials: [],
        });

        currentDate.setDate(currentDate.getDate() + 7);
      }
      setWeeks(weeksData);
      console.log('No content, created', weeksData.length, 'empty weeks');
      return;
    }

    // Find the earliest and latest dates from all content (assignments, quizzes, materials)
    const earliestDate = new Date(Math.min(...allDates.map((d) => d.getTime())));
    const latestDate = new Date(Math.max(...allDates.map((d) => d.getTime())));
    
    console.log('Date range:', { earliest: earliestDate.toISOString(), latest: latestDate.toISOString() });

    // Add 3 weeks before earliest and 3 weeks after latest
    const startDate = new Date(earliestDate);
    startDate.setDate(startDate.getDate() - 21); // 3 weeks before earliest
    const endDate = new Date(latestDate);
    endDate.setDate(endDate.getDate() + 21); // 3 weeks after latest
    
    console.log('Week generation range:', { start: startDate.toISOString(), end: endDate.toISOString() });

    // Generate ALL weeks in the range (including empty ones for smooth timeline)
    const weeksData: WeekData[] = [];
    let currentDate = new Date(startDate);
    while (currentDate <= endDate) {
      const weekStart = new Date(currentDate);
      weekStart.setDate(weekStart.getDate() - weekStart.getDay()); // Start of week (Sunday)
      weekStart.setHours(0, 0, 0, 0); // Start of day
      
      const weekEnd = new Date(weekStart);
      weekEnd.setDate(weekEnd.getDate() + 6); // End of week (Saturday)
      weekEnd.setHours(23, 59, 59, 999); // End of day

      // Find assignments, quizzes, and materials in this week
      const weekAssignments = assignments.filter((a) => {
        const deadline = new Date(a.deadline);
        return deadline >= weekStart && deadline <= weekEnd;
      });

      const weekQuizzes = quizzes.filter((q) => {
        const deadline = new Date(q.deadline);
        return deadline >= weekStart && deadline <= weekEnd;
      });

      const weekMaterials = courseMaterials.filter((m) => {
        if (!m.material_date) return false;
        const materialDate = new Date(m.material_date);
        return materialDate >= weekStart && materialDate <= weekEnd;
      });

      // Add ALL weeks (both with content and empty) to avoid abrupt date jumps
      weeksData.push({
        startDate: weekStart,
        endDate: weekEnd,
        assignments: weekAssignments,
        quizzes: weekQuizzes,
        materials: weekMaterials,
      });
      
      if (weekAssignments.length > 0 || weekQuizzes.length > 0 || weekMaterials.length > 0) {
        console.log('Week', weekStart.toLocaleDateString(), '-', weekEnd.toLocaleDateString(), ':', {
          assignments: weekAssignments.length,
          quizzes: weekQuizzes.length,
          materials: weekMaterials.length
        });
      }

      currentDate.setDate(currentDate.getDate() + 7);
    }

    setWeeks(weeksData);
    console.log('Weeks calculated:', weeksData.length);
  }, [assignments, quizzes, courseMaterials, forceUpdateCounter]);
  // Define authorization for internal academic details
  const isAuthorized = user?.role === "Admin" || (user?.role === "Faculty" && course?.instructor_id === user?.id) || isEnrolled || isStudyingSameCourse;

  if (loading) {
    return (
      <SectionMain>
        <div className="flex items-center justify-center h-64">
          <div className="text-lg">Loading...</div>
        </div>
      </SectionMain>
    );
  }

  if (error || !course || !user) {
    return (
      <SectionMain>
        <div className="flex items-center justify-center h-64">
          <div className="text-lg text-red-600">{error || "Failed to load course data"}</div>
        </div>
      </SectionMain>
    );
  }

  const formatDate = (date: Date) => {
    return date.toLocaleDateString("en-US", { month: "short", day: "numeric", year: "numeric" });
  };

  const formatDateTime = (dateString: string) => {
    const date = new Date(dateString);
    return date.toLocaleString("en-US", {
      month: "numeric",
      day: "numeric",
      year: "numeric",
      hour: "numeric",
      minute: "2-digit",
      hour12: true,
    });
  };

  const formatMarks = (marks: number | string) => {
    const num = typeof marks === "string" ? parseFloat(marks) : marks;
    if (isNaN(num)) return marks;
    // If it's a whole number, return without decimals
    if (num % 1 === 0) return num.toString();
    // Otherwise return with 2 decimal places
    return num.toFixed(2);
  };

  const formatWeekRange = (start: Date, end: Date) => {
    return `${formatDate(start)} - ${formatDate(end)}`;
  };

  const isPastDeadline = (deadline: string) => {
    return new Date(deadline) < new Date();
  };

  const isLocked = (item: Assignment | Quiz) => {
    return item.lock_after_deadline && isPastDeadline(item.deadline);
  };

  return (
    <SectionMain>
      <SectionTitleLineWithButton icon={mdiBookOpen} title={isAuthorized ? course.name : "Restricted Access"} main>
        <Button
          icon={mdiBookOpen}
          label="Back to Courses"
          color="info"
          roundedFull
          small
          onClick={() => router.push("/courses")}
        />
      </SectionTitleLineWithButton>

      {/* Course Info */}
      {isAuthorized && (
        <CardBox className="mb-4">
          <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
            <div className="space-y-2">
              {course.instructor && (
                <div className="flex items-center space-x-2">
                  <span className="font-semibold text-gray-700 dark:text-slate-300">Instructor:</span>
                  <span>
                    {course.instructor.first_name} {course.instructor.last_name}
                    {course.instructor.email && ` (${course.instructor.email})`}
                  </span>
                </div>
              )}
              {(course.semester || course.year) && (
                <div className="flex items-center space-x-2">
                  <span className="font-semibold text-gray-700 dark:text-slate-300">Semester:</span>
                  <span>{course.semester} {course.year}</span>
                </div>
              )}
              {(() => {
                const slots = (course.schedules && course.schedules.length > 0)
                  ? course.schedules
                  : (() => {
                      try {
                        const d = JSON.parse(course.schedule_days || "[]");
                        return Array.isArray(d) && course.schedule_time
                          ? d.map((day: string) => ({ day, schedule_time: course.schedule_time as string, room_number: course.room_number }))
                          : [];
                      } catch { return []; }
                    })();
                if (!slots.length) return null;
                return (
                  <div className="space-y-1">
                    <div className="font-semibold text-gray-700 dark:text-slate-300">Schedule:</div>
                    <div className="flex flex-col text-sm ml-2 gap-0.5">
                      {slots.map((s: { day: string; schedule_time: string; room_number: string | null }, i: number) => (
                        <span key={i} className="flex gap-2 items-baseline">
                          <span className="font-medium w-12">{s.day}</span>
                          <span>{s.schedule_time}</span>
                          {s.room_number && <span className="text-gray-500 dark:text-slate-400">· {s.room_number}</span>}
                        </span>
                      ))}
                    </div>
                  </div>
                );
              })()}
              {course.prerequisite_names && (
                <div className="flex items-center space-x-2">
                  <span className="font-semibold text-gray-700 dark:text-slate-300">Prerequisites:</span>
                  <span className="px-2 font-mono py-0.5 rounded-md text-xs bg-yellow-100 text-yellow-800 dark:bg-yellow-900 dark:text-yellow-200">{course.prerequisite_names}</span>
                </div>
              )}
            </div>
            
            <div className="flex-shrink-0">
              {user?.role !== 'Faculty' && (
                <Button
                  icon={mdiClockOutline}
                  label="View Other Classes"
                  color="info"
                  outline
                  onClick={async () => {
                    try {
                      const { fetchCoursesByName } = await import("@/lib/api");
                      const history = await fetchCoursesByName(course.name, true);
                      // Filter out the current course itself
                      setCourseHistory(history.filter(c => c.id !== course.id));
                      setIsHistoryModalActive(true);
                    } catch (err) {
                      alert(err instanceof ApiError ? err.message : "Failed to fetch course history");
                    }
                  }}
                />
              )}
            </div>
          </div>
        </CardBox>
      )}

      {error && (
        <div className="mb-4 p-3 bg-red-100 text-red-700 rounded-md dark:bg-red-900/20 dark:text-red-400">
          {error}
        </div>
      )}

      {isAuthorized && (
        <div className="grid grid-cols-1 lg:grid-cols-4 gap-4 mb-6">
          {/* Statistics Card */}
          <CardBox className="lg:col-span-4">
          <div className="flex items-center mb-4">
            <h2 className="text-xl font-semibold flex items-center">
              <span className="mr-2">📊</span>
              Statistics
            </h2>
          </div>
          <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
            <div className="text-center p-4 bg-blue-50 dark:bg-blue-900/20 rounded-lg">
              <div className="text-2xl font-bold text-blue-600 dark:text-blue-400">
                {statistics.totalAssignments}
              </div>
              <div className="text-sm text-gray-600 dark:text-slate-400">Assignments</div>
            </div>
            <div className="text-center p-4 bg-green-50 dark:bg-green-900/20 rounded-lg">
              <div className="text-2xl font-bold text-green-600 dark:text-green-400">
                {statistics.totalQuizzes}
              </div>
              <div className="text-sm text-gray-600 dark:text-slate-400">Quizzes</div>
            </div>
            <div className="text-center p-4 bg-purple-50 dark:bg-purple-900/20 rounded-lg">
              <div className="text-2xl font-bold text-purple-600 dark:text-purple-400">
                {statistics.totalStudents}
              </div>
              <div className="text-sm text-gray-600 dark:text-slate-400">Total Students</div>
            </div>
            <div className="text-center p-4 bg-orange-50 dark:bg-orange-900/20 rounded-lg">
              <div className="text-2xl font-bold text-orange-600 dark:text-orange-400">
                {user.role === "Student" 
                  ? statistics.assignmentsSubmitted + statistics.quizzesSubmitted
                  : statistics.assignmentsSubmitted + statistics.quizzesSubmitted}
              </div>
              <div className="text-sm text-gray-600 dark:text-slate-400">
                Total Submissions
              </div>
            </div>
            {user.role === "Student" && (
              <div className="text-center p-4 bg-red-50 dark:bg-red-900/20 rounded-lg">
                <div className="text-2xl font-bold text-red-600 dark:text-red-400">
                  {statistics.assignmentsRemaining + statistics.quizzesRemaining}
                </div>
                <div className="text-sm text-gray-600 dark:text-slate-400">
                  Remaining Submissions
                </div>
              </div>
            )}
          </div>
        </CardBox>

      </div>
      )}

      {/* Enrolled Students Row (Full Width) */}
      {(user.role === "Faculty" || user.role === "Admin") && (
        <CardBox className="mb-4">
          <div className="flex items-center mb-4">
            <h2 className="text-lg font-semibold flex items-center">
              <span className="mr-2">👥</span>
              Enrolled Students ({enrolledStudents.length})
            </h2>
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-3 lg:grid-cols-4 xl:grid-cols-5 gap-3 max-h-60 overflow-y-auto p-1">
            {enrolledStudents.length === 0 ? (
              <p className="text-sm text-gray-500 dark:text-slate-400 col-span-full py-4 text-center">No students enrolled</p>
            ) : (
              enrolledStudents.map((registration) => (
                <div
                  key={registration.id}
                  className="p-3 border rounded-lg dark:border-slate-700 text-sm bg-gray-50 dark:bg-slate-800/50 hover:border-blue-400 transition-colors shadow-sm"
                >
                  <div className="font-bold truncate" title={`${registration.user?.first_name} ${registration.user?.last_name}`}>
                    {registration.user?.first_name} {registration.user?.last_name}
                  </div>
                  <div className="text-[10px] text-gray-500 dark:text-slate-400 truncate" title={registration.user?.email}>
                    {registration.user?.email}
                  </div>
                </div>
              ))
            )}
          </div>
        </CardBox>
      )}

      {/* Quick Links — Chatroom (all authorized), Gradebook & Analytics (Faculty/Admin) */}
      {isAuthorized && (
        <div className="flex gap-3 mb-4 flex-wrap">
          <button
            onClick={() => router.push(`/courses/${courseId}/chatroom`)}
            className="flex items-center gap-2 px-4 py-2 bg-green-600 hover:bg-green-700 text-white text-sm font-medium rounded-lg shadow"
          >
            💬 Course Chatroom
          </button>
          {(user?.role === "Faculty" || user?.role === "Admin") && (
            <>
              <button
                onClick={() => router.push(`/courses/${courseId}/gradebook`)}
                className="flex items-center gap-2 px-4 py-2 bg-purple-600 hover:bg-purple-700 text-white text-sm font-medium rounded-lg shadow"
              >
                📊 Gradebook
              </button>
              <button
                onClick={() => router.push(`/courses/${courseId}/analytics`)}
                className="flex items-center gap-2 px-4 py-2 bg-blue-600 hover:bg-blue-700 text-white text-sm font-medium rounded-lg shadow"
              >
                📈 Analytics
              </button>
            </>
          )}
        </div>
      )}

      {/* Course Activity Log — Faculty/Admin only */}
      {isAuthorized && (user?.role === "Faculty" || user?.role === "Admin") && (
        <CardBox className="mb-4">
          <details>
            <summary className="cursor-pointer font-semibold text-gray-700 px-1 py-1 select-none">
              🛡 Course Activity Log
            </summary>
            <div className="mt-3">
              <CourseAuditPanel courseId={courseId} />
            </div>
          </details>
        </CardBox>
      )}

      {/* CLO Panel */}
      {isAuthorized && (
        <CardBox className="mb-4">
          <CLOPanel courseId={courseId} isFaculty={user?.role === "Faculty" || user?.role === "Admin"} />
        </CardBox>
      )}

      {/* Weekly Roadmap Panel */}
      {isAuthorized && (
        <CardBox className="mb-4">
          <details>
            <summary className="cursor-pointer font-semibold text-gray-700 dark:text-slate-200 px-1 py-1 select-none">
              Weekly Teaching Roadmap
            </summary>
            <div className="mt-3">
              <RoadmapPanel courseId={courseId} isFaculty={user?.role === "Faculty" || user?.role === "Admin"} />
            </div>
          </details>
        </CardBox>
      )}

      {/* Weekly Layout */}
      {isAuthorized ? (
        <CardBox>
          <div className="flex flex-col sm:flex-row sm:items-center justify-between mb-4 gap-3">
            <h2 className="text-xl font-semibold shrink-0">Course Timeline</h2>
            {user?.role === "Faculty" && (
              <div className="flex flex-wrap gap-2">
                <Button
                  icon={mdiRobotHappy}
                  label="AI Assistant"
                  color="info"
                  small
                  onClick={() => setIsAIAssistantModalActive(true)}
                />
                <Button
                  icon={mdiUpload}
                  label="Upload Material"
                  color="warning"
                  small
                  onClick={() => setIsUploadMaterialModalActive(true)}
                />
                <Button
                  icon={mdiPlus}
                  label="New Assignment"
                  color="info"
                  small
                  onClick={() => {
                    setEditingAssignment(null);
                    setIsCreateAssignmentModalActive(true);
                  }}
                />
                <Button
                  icon={mdiPlus}
                  label="New Quiz"
                  color="success"
                  small
                  onClick={() => {
                    setEditingQuiz(null);
                    setIsCreateQuizModalActive(true);
                  }}
                />
              </div>
            )}
          </div>

          <div className="space-y-6">
            {weeks.length === 0 ? (
              <p className="text-gray-600 dark:text-slate-400 text-center py-8">
                No assignments or quizzes scheduled yet.
              </p>
            ) : (
            weeks.map((week) => (
              <div
                key={`week-${week.startDate.getTime()}`}
                className="border-l-4 border-blue-500 pl-4 pb-4 dark:border-blue-400"
              >
                <h3 className="font-semibold text-lg mb-3">
                  {formatWeekRange(week.startDate, week.endDate)}
                </h3>

                <div className="space-y-3">
                  {/* Assignments */}
                  {week.assignments.map((assignment) => {
                    const submission = user.role === "Student" ? studentSubmissions.assignments[assignment.id] : null;
                    const isSubmitted = !!submission;
                    const hasGrade = submission && submission.grade !== null;
                    
                    return (
                    <div
                      key={assignment.id}
                      className="p-3 border rounded-lg dark:border-slate-700 bg-white dark:bg-slate-800 hover:shadow-md transition-shadow"
                    >
                      <div className="flex items-start gap-2">
                        <div className="flex-1 min-w-0">
                          <Link
                            href={`/courses/${courseId}/assignments/${assignment.id}`}
                            className="cursor-pointer"
                          >
                          <div className="flex flex-wrap items-center gap-1.5">
                            <span className="text-blue-600 dark:text-blue-400 shrink-0">📄</span>
                            <h4 className="font-semibold hover:text-blue-600 dark:hover:text-blue-400 break-words">{assignment.title}</h4>
                            {isLocked(assignment) && (
                              <span className="px-2 py-0.5 text-xs bg-red-100 text-red-800 dark:bg-red-900 dark:text-red-200 rounded whitespace-nowrap">
                                Locked
                              </span>
                            )}
                            {user.role === "Student" && isSubmitted && (
                              <span className="px-2 py-0.5 text-xs bg-green-100 text-green-800 dark:bg-green-900 dark:text-green-200 rounded flex items-center whitespace-nowrap">
                                <span className="mr-1">✓</span>
                                {hasGrade ? `Graded (${formatMarks(submission.grade!)}/${formatMarks(assignment.total_marks)})` : "Submitted"}
                              </span>
                            )}
                            {user.role === "Student" && !isEnrolled && (
                              <span className="px-2 py-0.5 text-xs bg-gray-100 text-gray-800 dark:bg-gray-700 dark:text-gray-300 rounded border border-gray-200 dark:border-gray-600 italic whitespace-nowrap">
                                Read Only
                              </span>
                            )}
                          </div>
                          {assignment.description && (
                            <p className="text-sm text-gray-600 dark:text-slate-400 mt-1">
                              {assignment.description}
                            </p>
                          )}
                          </Link>
                          {assignment.assignment_file && (
                            <div className="mt-2 min-w-0">
                              <a
                                href={`${API_BASE_URL}/course-uploads/${assignment.assignment_file.id}/download/`}
                                download
                                className="inline-flex items-center text-sm text-blue-600 dark:text-blue-400 hover:underline max-w-full"
                                onClick={async (e) => {
                                  e.preventDefault();
                                  try {
                                    if (!assignment.assignment_file) {
                                      alert("No file available for download");
                                      return;
                                    }
                                    const token = localStorage.getItem("auth_token");
                                    if (!token) {
                                      alert("Authentication required");
                                      return;
                                    }
                                    const response = await fetch(`${API_BASE_URL}/course-uploads/${assignment.assignment_file.id}/download/`, {
                                      headers: {
                                        'accept': 'application/octet-stream',
                                        'Authorization': `Bearer ${token}`
                                      },
                                    });
                                    if (!response.ok) throw new Error("Failed to download");
                                    const blob = await response.blob();
                                    const url = window.URL.createObjectURL(blob);
                                    const a = document.createElement('a');
                                    a.href = url;
                                    a.download = assignment.assignment_file.name;
                                    document.body.appendChild(a);
                                    a.click();
                                    window.URL.revokeObjectURL(url);
                                    document.body.removeChild(a);
                                  } catch (error) {
                                    console.error("Download failed:", error);
                                    alert("Failed to download file");
                                  }
                                }}
                              >
                                <span className="mr-1 shrink-0">📎</span>
                                <span className="truncate">{assignment.assignment_file.name}</span>
                              </a>
                            </div>
                          )}
                          <div className="flex flex-wrap items-center gap-2 sm:gap-4 mt-2 text-xs text-gray-500 dark:text-slate-400">
                            <span className="flex items-center whitespace-nowrap">
                              <span className="mr-1">⏰</span>
                              Due: {formatDateTime(assignment.deadline)}
                            </span>
                            <span className="whitespace-nowrap">Marks: {formatMarks(assignment.total_marks)}</span>
                          </div>
                        </div>
                        <div className="shrink-0">
                          {user.role === "Faculty" && (
                            <div className="flex gap-1">
                              <Button
                                icon={mdiPencil}
                                color="info"
                                small
                                onClick={() => {
                                  setEditingAssignment(assignment);
                                  setIsCreateAssignmentModalActive(true);
                                }}
                              />
                              <Button
                                icon={mdiDelete}
                                color="danger"
                                small
                                onClick={async () => {
                                  if (confirm(`Are you sure you want to delete "${assignment.title}"?`)) {
                                    try {
                                      const { deleteAssignment } = await import("@/lib/api");
                                      await deleteAssignment(assignment.id);
                                      await loadAssignmentsAndQuizzes();
                                    } catch (err) {
                                      alert(err instanceof ApiError ? err.message : "Failed to delete assignment");
                                    }
                                  }
                                }}
                              />
                            </div>
                          )}
                        </div>
                      </div>
                    </div>
                    );
                  })}

                  {/* Quizzes */}
                  {week.quizzes.map((quiz) => {
                    const submission = user.role === "Student" ? studentSubmissions.quizzes[quiz.id] : null;
                    const isSubmitted = !!submission;
                    const hasGrade = submission && submission.total_score !== null;
                    
                    return (
                    <div
                      key={quiz.id}
                      className="p-3 border rounded-lg dark:border-slate-700 bg-white dark:bg-slate-800 hover:shadow-md transition-shadow"
                    >
                      <div className="flex items-start gap-2">
                        <Link
                          href={`/courses/${courseId}/quizzes/${quiz.id}`}
                          className="flex-1 min-w-0 cursor-pointer"
                        >
                          <div className="flex flex-wrap items-center gap-1.5">
                            <span className="text-green-600 dark:text-green-400 shrink-0">❓</span>
                            <h4 className="font-semibold hover:text-green-600 dark:hover:text-green-400 break-words">{quiz.title}</h4>
                            {isLocked(quiz) && (
                              <span className="px-2 py-0.5 text-xs bg-red-100 text-red-800 dark:bg-red-900 dark:text-red-200 rounded whitespace-nowrap">
                                Locked
                              </span>
                            )}
                            {user.role === "Student" && isSubmitted && (
                              <span className="px-2 py-0.5 text-xs bg-green-100 text-green-800 dark:bg-green-900 dark:text-green-200 rounded flex items-center whitespace-nowrap">
                                <span className="mr-1">✓</span>
                                {hasGrade ? `Graded (${formatMarks(submission.total_score!)}/${formatMarks(quiz.total_marks)})` : "Submitted"}
                              </span>
                            )}
                            {user.role === "Student" && !isEnrolled && (
                              <span className="px-2 py-0.5 text-xs bg-gray-100 text-gray-800 dark:bg-gray-700 dark:text-gray-300 rounded border border-gray-200 dark:border-gray-600 italic whitespace-nowrap">
                                Read Only
                              </span>
                            )}
                          </div>
                          {quiz.description && (
                            <p className="text-sm text-gray-600 dark:text-slate-400 mt-1">
                              {quiz.description}
                            </p>
                          )}
                          <div className="flex flex-wrap items-center gap-2 sm:gap-4 mt-2 text-xs text-gray-500 dark:text-slate-400">
                            <span className="flex items-center whitespace-nowrap">
                              <span className="mr-1">⏰</span>
                              Due: {formatDateTime(quiz.deadline)}
                            </span>
                            <span className="whitespace-nowrap">Marks: {formatMarks(quiz.total_marks)}</span>
                            {quiz.time_limit_minutes && (
                              <span className="whitespace-nowrap">Time: {quiz.time_limit_minutes} min</span>
                            )}
                          </div>
                        </Link>
                        <div className="shrink-0">
                          {user.role === "Faculty" && (
                            <div className="flex gap-1">
                              <Button
                                icon={mdiPencil}
                                color="info"
                                small
                                onClick={() => {
                                  setEditingQuiz(quiz);
                                  setIsCreateQuizModalActive(true);
                                }}
                              />
                              <Button
                                icon={mdiDelete}
                                color="danger"
                                small
                                onClick={async () => {
                                  if (confirm(`Are you sure you want to delete "${quiz.title}"?`)) {
                                    try {
                                      const { deleteQuiz } = await import("@/lib/api");
                                      await deleteQuiz(quiz.id);
                                      await loadAssignmentsAndQuizzes();
                                    } catch (err) {
                                      alert(err instanceof ApiError ? err.message : "Failed to delete quiz");
                                    }
                                  }
                                }}
                              />
                            </div>
                          )}
                        </div>
                      </div>
                    </div>
                    );
                  })}

                  {/* Course Materials */}
                  {week.materials.map((material) => (
                    <div
                      key={material.id}
                      className="p-3 border rounded-lg dark:border-slate-700 bg-white dark:bg-slate-800 hover:shadow-md transition-shadow"
                    >
                      <div className="flex items-start gap-2">
                        <div className="flex-1 min-w-0">
                          <div className="flex items-center gap-2 min-w-0">
                            <span className="text-purple-600 dark:text-purple-400 shrink-0">📚</span>
                            <h4 className="font-semibold truncate min-w-0">{material.name}</h4>
                          </div>
                          {material.material_date && (
                            <p className="text-xs text-gray-500 dark:text-slate-400 mt-1">
                              Posted: {formatDateTime(material.material_date)}
                            </p>
                          )}
                        </div>
                        <div className="shrink-0 flex items-center gap-1">
                          <a
                            href={`${API_BASE_URL}/course-uploads/${material.id}/download/`}
                            download
                            className="inline-flex items-center px-2 sm:px-3 py-1 text-xs sm:text-sm font-medium text-blue-600 dark:text-blue-400 hover:underline whitespace-nowrap"
                            onClick={async (e) => {
                              e.preventDefault();
                              try {
                                const token = localStorage.getItem("auth_token");
                                if (!token) {
                                  alert("Authentication required");
                                  return;
                                }
                                const response = await fetch(`${API_BASE_URL}/course-uploads/${material.id}/download/`, {
                                  headers: {
                                    'accept': 'application/octet-stream',
                                    'Authorization': `Bearer ${token}`
                                  },
                                });
                                if (!response.ok) throw new Error("Failed to download");
                                const blob = await response.blob();
                                const url = window.URL.createObjectURL(blob);
                                const a = document.createElement("a");
                                a.href = url;
                                a.download = material.name;
                                document.body.appendChild(a);
                                a.click();
                                window.URL.revokeObjectURL(url);
                                document.body.removeChild(a);
                              } catch (err) {
                                alert("Failed to download file");
                              }
                            }}
                          >
                            ↓ Download
                          </a>
                          {(user.role === "Faculty" || user.role === "Admin") && (
                            <Button
                              icon={mdiDelete}
                              color="danger"
                              small
                              onClick={async () => {
                                if (confirm(`Are you sure you want to delete "${material.name}"?`)) {
                                  try {
                                    await deleteCourseUpload(material.id);
                                    await loadAssignmentsAndQuizzes();
                                  } catch (err) {
                                    alert(err instanceof ApiError ? err.message : "Failed to delete material");
                                  }
                                }
                              }}
                            />
                          )}
                        </div>
                      </div>
                    </div>
                  ))}

                  {/* Empty week message */}
                  {week.assignments.length === 0 && week.quizzes.length === 0 && week.materials.length === 0 && (
                    <p className="text-sm text-gray-400 dark:text-slate-500 italic">
                      No assignments, quizzes, or materials scheduled for this week.
                    </p>
                  )}

                  {/* Weekly feedback button — always present for enrolled students */}
                  {user.role === "Student" && isEnrolled && (
                    <WeeklyFeedbackButton
                      courseId={courseId}
                      weekStart={week.startDate}
                    />
                  )}
                </div>
              </div>
            ))
          )}
        </div>
      </CardBox>
    ) : (
      <CardBox className="text-center py-20 bg-gray-50 dark:bg-slate-800/50 border-dashed border-2">
        <div className="max-w-md mx-auto">
          <div className="w-16 h-16 bg-red-100 dark:bg-red-900/30 text-red-600 dark:text-red-400 rounded-full flex items-center justify-center mx-auto mb-4">
            <Icon path={mdiLockAlert} size={1.5} />
          </div>
          <h2 className="text-2xl font-bold mb-2">Access Restricted</h2>
          <p className="text-gray-500 dark:text-slate-400 mb-6">
            You do not have permission to view the internal academic details (assignments/quizzes) for this course. 
            Contact the administration if you believe this is an error.
          </p>
          <Button 
            label="Return to Dashboard" 
            color="info" 
            onClick={() => router.push('/dashboard')} 
          />
        </div>
      </CardBox>
    )}

      {/* Media Library */}
      {isAuthorized && (
        <CardBox className="mt-4">
          <h2 className="text-xl font-semibold mb-4">Media Library</h2>
          <MediaGallery
            materials={courseMaterials}
            userRole={user.role}
            currentUserId={user.id}
            onUpload={() => setIsUploadMaterialModalActive(true)}
            onDelete={loadAssignmentsAndQuizzes}
          />
        </CardBox>
      )}

      {/* Weekly Feedback Dashboard — Faculty + Admin */}
      {isAuthorized && (user.role === "Faculty" || user.role === "Admin") && (
        <CardBox className="mt-4">
          <details>
            <summary className="cursor-pointer font-semibold text-gray-700 dark:text-slate-200 px-1 py-1 select-none">
              📊 Weekly Class Feedback Analytics
            </summary>
            <div className="mt-4">
              <WeeklyFeedbackDashboard courseId={courseId} userRole={user.role} />
            </div>
          </details>
        </CardBox>
      )}

      {/* Teacher Reviews Section */}
      {isAuthorized && (
        <CardBox className="mt-4">
          {user.role === "Student" && isEnrolled && (
            <>
              <h2 className="text-lg font-semibold mb-3">⭐ Rate Your Instructor</h2>
              <ReviewSubmitForm courseId={courseId} />
            </>
          )}

          {user.role === "Faculty" && course.instructor_id === user.id && (
            <>
              <h2 className="text-lg font-semibold mb-3">⭐ Course Reviews (Anonymized)</h2>
              <TeacherReviewDashboard courseId={courseId} />
            </>
          )}

          {user.role === "Admin" && (
            <>
              <h2 className="text-lg font-semibold mb-3">🛡 Review Moderation</h2>
              <AdminReviewPanel courseId={courseId} />
            </>
          )}
        </CardBox>
      )}

      {/* Modals */}
      {course && (
        <>
          <UploadMaterialModal
            isActive={isUploadMaterialModalActive}
            courseId={courseId}
            onClose={() => setIsUploadMaterialModalActive(false)}
            onSuccess={loadAssignmentsAndQuizzes}
          />
          <CreateAssignmentModal
            isActive={isCreateAssignmentModalActive}
            courseId={courseId}
            assignment={editingAssignment}
            onClose={() => {
              setIsCreateAssignmentModalActive(false);
              setEditingAssignment(null);
            }}
            onSuccess={loadAssignmentsAndQuizzes}
          />

          <CreateQuizModal
            isActive={isCreateQuizModalActive}
            courseId={courseId}
            quiz={editingQuiz}
            onClose={() => {
              setIsCreateQuizModalActive(false);
              setEditingQuiz(null);
            }}
            onSuccess={loadAssignmentsAndQuizzes}
          />

          <AIAssistantModal
            isActive={isAIAssistantModalActive}
            courseId={courseId}
            userRole={user.role}
            pdfMaterials={courseMaterials.filter(m => m.name.toLowerCase().endsWith('.pdf'))}
            onClose={() => setIsAIAssistantModalActive(false)}
            onSuccess={loadAssignmentsAndQuizzes}
          />

          <CardBoxModal
            title={`Other Classes for "${course.name}"`}
            buttonColor="info"
            buttonLabel="Close"
            isActive={isHistoryModalActive}
            onConfirm={() => setIsHistoryModalActive(false)}
            onCancel={() => setIsHistoryModalActive(false)}
          >
            <div className="space-y-4 max-h-96 overflow-y-auto pr-2">
              {courseHistory.length === 0 ? (
                <p className="text-gray-500 italic">No other classes found for this course.</p>
              ) : (
                courseHistory.map(c => (
                  <div key={c.id} className="p-3 border rounded-xl dark:border-slate-700 bg-gray-50 dark:bg-slate-800 hover:border-blue-500 transition-colors shadow-sm">
                    <div className="flex justify-between items-start mb-2">
                      <div className="font-bold text-gray-800 dark:text-gray-100">
                        {c.id} - {c.instructor ? `${c.instructor.first_name} ${c.instructor.last_name}` : "No Instructor"}
                      </div>
                      <Link href={`/courses/${c.id}`}>
                        <Button color="info" small label="View" outline />
                      </Link>
                    </div>
                    
                    <div className="flex items-center gap-2 text-xs">
                      <span className="text-blue-600 dark:text-blue-400 font-medium">
                        {c.schedule_days ? (() => { 
                          try { 
                            const d = JSON.parse(c.schedule_days); 
                            return Array.isArray(d) ? d.join(", ") : c.schedule_days;
                          } catch { return c.schedule_days; } 
                        })() : "No Days"}
                      </span>
                      <span className="text-gray-400">·</span>
                      <span className="text-gray-600 dark:text-slate-400">
                        {c.schedule_time || "No Time"}
                      </span>
                      <span className="text-gray-400 ml-1">·</span>
                      <span className="bg-gray-200 dark:bg-slate-700 px-1.5 py-0.5 rounded text-[10px] font-bold">
                        {c.semester} {c.year}
                      </span>
                    </div>

                    {!c.is_active && (
                      <span className="inline-block mt-2 px-2 py-0.5 rounded text-[10px] bg-red-100 text-red-700 dark:bg-red-900/30 dark:text-red-400 font-bold uppercase tracking-wider">
                        Inactive / Past
                      </span>
                    )}
                  </div>
                ))
              )}
            </div>
          </CardBoxModal>

        </>
      )}

      {/* AI Chat — tutor for students, teaching coach for faculty/admin */}
      {user && (
        <AIChatPanel
          courseId={courseId}
          courseName={course?.name ?? ""}
          userRole={user.role as "Student" | "Faculty" | "Admin"}
        />
      )}
    </SectionMain>
  );
}


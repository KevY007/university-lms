"use client";

import Link from "next/link";
import { Suspense, useCallback, useEffect, useMemo, useState } from "react";
import { useParams, usePathname, useRouter, useSearchParams } from "next/navigation";
import { useDispatch } from "react-redux";
import SectionMain from "../../_components/Section/Main";
import CardBoxModal from "../../_components/CardBox/Modal";
import Button from "../../_components/Button";
import EmptyState from "../../_components/EmptyState";
import Tabs from "../../_components/Tabs";
import { PageSkeleton } from "../../_components/Skeleton";
import { setUser as setReduxUser } from "../../_stores/mainSlice";
import {
  ApiError,
  Assignment,
  AssignmentSubmission,
  Course,
  CourseUpload,
  Quiz,
  QuizSubmission,
  RegisteredCourse,
  User,
  fetchAllAssignmentsByCourse,
  fetchAllQuizzesByCourse,
  fetchAssignmentSubmissions,
  fetchCourseById,
  fetchCourseMaterials,
  fetchCourseStudentCount,
  fetchCourseStudents,
  fetchCoursesByName,
  fetchMyCourses,
  fetchQuizSubmissions,
  fetchUser,
  getStudentSubmissionForAssignment,
  getStudentSubmissionForQuiz,
  sessionPing,
} from "@/lib/api";
import CourseHeader from "./_components/CourseHeader";
import OverviewTab, { CourseStats } from "./_components/OverviewTab";
import MaterialsTab from "./_components/MaterialsTab";
import WorkTab from "./_components/WorkTab";
import InsightsTab from "./_components/InsightsTab";
import TutorPanel from "./_components/TutorPanel";
import PracticeQuiz from "./_components/PracticeQuiz";
import CreateAssignmentModal from "./_components/CreateAssignmentModal";
import CreateQuizModal from "./_components/CreateQuizModal";
import UploadMaterialModal from "./_components/UploadMaterialModal";
import AIAssistantModal from "./_components/AIAssistantModal";
import { scheduleSummary } from "../../_lib/schedule";
import { personName } from "./_lib/format";

type SubmissionMap = {
  assignments: Record<number, AssignmentSubmission | null>;
  quizzes: Record<number, QuizSubmission | null>;
};

const EMPTY_STATS: CourseStats = {
  totalAssignments: 0, totalQuizzes: 0, totalStudents: 0,
  assignmentsSubmitted: 0, quizzesSubmitted: 0, assignmentsRemaining: 0, quizzesRemaining: 0,
};

const TAB_IDS = ["overview", "materials", "work", "tutor", "chat", "insights"] as const;
type TabId = (typeof TAB_IDS)[number];

function CourseView() {
  const params = useParams();
  const router = useRouter();
  const pathname = usePathname();
  const search = useSearchParams();
  const dispatch = useDispatch();
  const courseId = parseInt(params.courseId as string);

  const [course, setCourse] = useState<Course | null>(null);
  const [user, setUser] = useState<User | null>(null);
  const [assignments, setAssignments] = useState<Assignment[]>([]);
  const [quizzes, setQuizzes] = useState<Quiz[]>([]);
  const [materials, setMaterials] = useState<CourseUpload[]>([]);
  const [students, setStudents] = useState<RegisteredCourse[]>([]);
  const [submissions, setSubmissions] = useState<SubmissionMap>({ assignments: {}, quizzes: {} });
  const [stats, setStats] = useState<CourseStats>(EMPTY_STATS);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [isEnrolled, setIsEnrolled] = useState(false);
  const [sameCourseElsewhere, setSameCourseElsewhere] = useState(false);

  const [otherClasses, setOtherClasses] = useState<Course[] | null>(null);
  const [otherError, setOtherError] = useState<string | null>(null);
  const [uploadOpen, setUploadOpen] = useState(false);
  const [aiOpen, setAiOpen] = useState(false);
  const [assignmentModal, setAssignmentModal] = useState<{ open: boolean; editing: Assignment | null }>({ open: false, editing: null });
  const [quizModal, setQuizModal] = useState<{ open: boolean; editing: Quiz | null }>({ open: false, editing: null });
  const [practiceOpen, setPracticeOpen] = useState(false);

  const isTeacher = user?.role === "Faculty" || user?.role === "Admin";

  // Everything the page needs, fetched in parallel. Student submission state and teacher counts are
  // derived afterwards so nothing waits on a serial loop.
  const loadAll = useCallback(async (initial: boolean) => {
    try {
      if (initial) setLoading(true);
      const userData = await fetchUser();
      setUser(userData);
      const displayName = `${userData.first_name ?? ""} ${userData.last_name ?? ""}`.trim() || userData.email;
      dispatch(setReduxUser({ name: displayName, email: userData.email }));

      const courseData = await fetchCourseById(courseId);
      setCourse(courseData);

      if (userData.role === "Faculty" && courseData.instructor_id !== userData.id) {
        setError("You are not the teacher of this course.");
        return;
      }
      if (userData.role !== "Faculty" && userData.role !== "Admin" && userData.role !== "Student") {
        setError("You don't have permission to view this course.");
        return;
      }

      const [a, q, m] = await Promise.all([
        fetchAllAssignmentsByCourse(courseId).catch(() => [] as Assignment[]),
        fetchAllQuizzesByCourse(courseId).catch(() => [] as Quiz[]),
        fetchCourseMaterials(courseId, 1, 100).catch(() => [] as CourseUpload[]),
      ]);
      setAssignments(a);
      setQuizzes(q);
      setMaterials(m);

      if (userData.role === "Student") {
        const mine = await fetchMyCourses(1, 100);
        setIsEnrolled(mine.some((rc) => rc.course_id === courseId));
        setSameCourseElsewhere(mine.some((rc) => rc.course?.name.toLowerCase() === courseData.name.toLowerCase()));

        const [aSubs, qSubs, count] = await Promise.all([
          Promise.all(a.map((x) => getStudentSubmissionForAssignment(x.id, userData.id).catch(() => null))),
          Promise.all(q.map((x) => getStudentSubmissionForQuiz(x.id, userData.id).catch(() => null))),
          fetchCourseStudentCount(courseId).catch(() => 0),
        ]);
        const map: SubmissionMap = { assignments: {}, quizzes: {} };
        a.forEach((x, i) => (map.assignments[x.id] = aSubs[i]));
        q.forEach((x, i) => (map.quizzes[x.id] = qSubs[i]));
        setSubmissions(map);
        const aDone = aSubs.filter(Boolean).length;
        const qDone = qSubs.filter(Boolean).length;
        setStats({
          totalAssignments: a.length, totalQuizzes: q.length, totalStudents: count,
          assignmentsSubmitted: aDone, quizzesSubmitted: qDone,
          assignmentsRemaining: a.length - aDone, quizzesRemaining: q.length - qDone,
        });
      } else {
        setIsEnrolled(true);
        setSameCourseElsewhere(true);
        const [roster, aCounts, qCounts] = await Promise.all([
          fetchCourseStudents(courseId, 1, 100).catch(() => [] as RegisteredCourse[]),
          Promise.all(a.filter((x) => x.status !== "draft").map((x) => fetchAssignmentSubmissions(x.id, 1, 100).then((s) => s.length).catch(() => 0))),
          Promise.all(q.filter((x) => x.status !== "draft").map((x) => fetchQuizSubmissions(x.id, 1, 100).then((s) => s.length).catch(() => 0))),
        ]);
        setStudents(roster);
        const aSum = aCounts.reduce((s, n) => s + n, 0);
        const qSum = qCounts.reduce((s, n) => s + n, 0);
        setStats({
          totalAssignments: a.length, totalQuizzes: q.length, totalStudents: roster.length,
          assignmentsSubmitted: aSum, quizzesSubmitted: qSum,
          assignmentsRemaining: a.length - aCounts.length, quizzesRemaining: q.length - qCounts.length,
        });
      }
    } catch (err) {
      console.error("Failed to load course data:", err);
      setError(err instanceof ApiError ? err.message : "Couldn't load this course.");
    } finally {
      setLoading(false);
    }
  }, [courseId, dispatch]);

  useEffect(() => {
    if (courseId) loadAll(true);
  }, [courseId, loadAll]);

  const reload = useCallback(async () => { await loadAll(false); }, [loadAll]);

  // Tab title: the course name (AppShell adds the institution and re-applies it after navigation).
  useEffect(() => {
    const root = document.documentElement;
    if (course?.name) {
      root.dataset.pageTitle = course.name;
      document.title = `${course.name} — ${user?.institution?.name ?? "UniLMS"}`;
    }
    return () => {
      delete root.dataset.pageTitle;
    };
  }, [course?.name, user?.institution?.name]);

  // Course-scoped usage ping (every 5 minutes while the tab is visible).
  useEffect(() => {
    if (!courseId) return;
    const ping = () => { if (document.visibilityState === "visible") sessionPing(courseId); };
    ping();
    const t = setInterval(ping, 5 * 60 * 1000);
    return () => clearInterval(t);
  }, [courseId]);

  const authorized = !!user && !!course && (isTeacher || isEnrolled || sameCourseElsewhere);

  const tabs = useMemo(() => {
    const base = [
      { id: "overview", label: "Overview" },
      { id: "materials", label: "Materials" },
      { id: "work", label: "Work" },
      { id: "tutor", label: isTeacher ? "Coach" : "Tutor" },
      { id: "chat", label: "Chat" },
      { id: "insights", label: isTeacher ? "Insights" : "Progress" },
    ];
    return base;
  }, [isTeacher]);

  const requested = search.get("tab");
  const active: TabId = (TAB_IDS as readonly string[]).includes(requested ?? "") && requested !== "chat" ? (requested as TabId) : "overview";

  const goTab = useCallback((id: string) => {
    if (id === "chat") {
      router.push(`/courses/${courseId}/chatroom`);
      return;
    }
    const next = new URLSearchParams(search.toString());
    next.set("tab", id);
    router.replace(`${pathname}?${next.toString()}`, { scroll: false });
  }, [courseId, pathname, router, search]);

  async function openOtherClasses() {
    if (!course) return;
    setOtherError(null);
    try {
      const all = await fetchCoursesByName(course.name, true);
      setOtherClasses(all.filter((c) => c.id !== course.id));
    } catch (err) {
      setOtherClasses([]);
      setOtherError(err instanceof ApiError ? err.message : "Couldn't load the other classes.");
    }
  }

  if (loading) return <PageSkeleton />;

  if (error || !course || !user) {
    return (
      <SectionMain>
        <EmptyState title="This course isn't available" action={<Button label="Back to courses" color="info" onClick={() => router.push("/courses")} />}>
          {error || "We couldn't load this course."}
        </EmptyState>
      </SectionMain>
    );
  }

  if (!authorized) {
    return (
      <SectionMain>
        <EmptyState
          title="You don't have access to this course"
          action={
            user.role === "Student"
              ? <Button label="See courses you can join" color="info" onClick={() => router.push("/dashboard/student/registration")} />
              : <Button label="Go to home" color="info" onClick={() => router.push("/dashboard")} />
          }
        >
          Only enrolled students, the course teacher and admins can open it. Contact your institution&rsquo;s admin if you think this is a mistake.
        </EmptyState>
      </SectionMain>
    );
  }

  return (
    <SectionMain>
      <CourseHeader course={course} user={user} onOtherClasses={openOtherClasses} onMeetingChange={(url) => setCourse((c) => (c ? { ...c, meeting_url: url } : c))} />

      <Tabs tabs={tabs} active={active} onChange={goTab} ariaLabel="Course sections" className="mb-6" />

      <div role="tabpanel" id={`panel-${active}`} aria-labelledby={`tab-${active}`} className="pb-20 sm:pb-0">
        {active === "overview" && (
          <OverviewTab
            courseId={courseId} course={course} user={user} isEnrolled={isEnrolled}
            assignments={assignments} quizzes={quizzes} stats={stats} students={students}
            goTab={goTab}
            onNewAssignment={() => setAssignmentModal({ open: true, editing: null })}
            onOpenAI={() => setAiOpen(true)}
            onUpload={() => setUploadOpen(true)}
          />
        )}
        {active === "materials" && (
          <MaterialsTab courseId={courseId} user={user} materials={materials} onUpload={() => setUploadOpen(true)} onChanged={reload} />
        )}
        {active === "work" && (
          <WorkTab
            courseId={courseId} user={user} isEnrolled={isEnrolled}
            assignments={assignments} quizzes={quizzes} submissions={submissions}
            onReload={reload}
            onNewAssignment={() => setAssignmentModal({ open: true, editing: null })}
            onNewQuiz={() => setQuizModal({ open: true, editing: null })}
            onEditAssignment={(a) => setAssignmentModal({ open: true, editing: a })}
            onEditQuiz={(q) => setQuizModal({ open: true, editing: q })}
            onOpenAI={() => setAiOpen(true)}
            onPractice={() => setPracticeOpen(true)}
          />
        )}
        {active === "tutor" && (
          <TutorPanel
            courseId={courseId}
            courseName={course.name}
            userRole={user.role}
            onPractice={isEnrolled ? () => setPracticeOpen(true) : undefined}
            onOpenMaterials={() => goTab("materials")}
          />
        )}
        {active === "insights" && (
          <InsightsTab courseId={courseId} course={course} user={user} isEnrolled={isEnrolled} stats={stats} />
        )}
      </div>

      <UploadMaterialModal isActive={uploadOpen} courseId={courseId} onClose={() => setUploadOpen(false)} onSuccess={reload} />
      <CreateAssignmentModal
        isActive={assignmentModal.open} courseId={courseId} assignment={assignmentModal.editing}
        onClose={() => setAssignmentModal({ open: false, editing: null })} onSuccess={reload}
      />
      <CreateQuizModal
        isActive={quizModal.open} courseId={courseId} quiz={quizModal.editing}
        onClose={() => setQuizModal({ open: false, editing: null })} onSuccess={reload}
      />
      <AIAssistantModal
        isActive={aiOpen}
        courseId={courseId}
        userRole={user.role}
        pdfMaterials={materials.filter((m) => m.name.toLowerCase().endsWith(".pdf"))}
        onClose={() => setAiOpen(false)}
        onSuccess={reload}
        onReviewDrafts={() => { setAiOpen(false); goTab("work"); }}
      />

      <CardBoxModal
        title="Practice quiz"
        buttonColor="white"
        buttonLabel="Close"
        isActive={practiceOpen}
        onConfirm={() => setPracticeOpen(false)}
        onCancel={() => setPracticeOpen(false)}
        size="large"
        hideCancel
      >
        <PracticeQuiz courseId={courseId} />
      </CardBoxModal>

      <CardBoxModal
        title={`Other classes of ${course.name}`}
        buttonColor="info"
        buttonLabel="Close"
        isActive={otherClasses !== null}
        onConfirm={() => setOtherClasses(null)}
        onCancel={() => setOtherClasses(null)}
        hideCancel
      >
        {otherError && <p role="alert" className="text-sm text-red-900">{otherError}</p>}
        {otherClasses && otherClasses.length === 0 && !otherError && <p className="text-sm text-gray-700">There are no other classes of this course this term.</p>}
        <ul className="divide-y divide-gray-200">
          {otherClasses?.map((c) => (
            <li key={c.id} className="flex items-center justify-between gap-3 py-3">
              <div className="min-w-0">
                <p className="font-medium">{c.instructor ? personName(c.instructor) : "No teacher assigned"}</p>
                <p className="text-sm text-gray-700">{scheduleSummary(c)} · {[c.semester, c.year].filter(Boolean).join(" ")}{!c.is_active ? " · inactive" : ""}</p>
              </div>
              <Link href={`/courses/${c.id}`} className="shrink-0 text-sm font-semibold text-blue-700 underline">Open</Link>
            </li>
          ))}
        </ul>
      </CardBoxModal>
    </SectionMain>
  );
}

export default function CourseViewPage() {
  return (
    <Suspense fallback={<PageSkeleton />}>
      <CourseView />
    </Suspense>
  );
}

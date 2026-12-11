"use client";

import Link from "next/link";
import { useCallback, useEffect, useMemo, useState } from "react";
import { useParams } from "next/navigation";
import SectionMain from "../../../../_components/Section/Main";
import Button from "../../../../_components/Button";
import EmptyState from "../../../../_components/EmptyState";
import { PageSkeleton } from "../../../../_components/Skeleton";
import {
  ApiError,
  Assignment,
  AssignmentSubmission,
  Course,
  RegisteredCourse,
  User,
  deleteAssignmentSubmission,
  fetchAssignmentById,
  fetchAssignmentSubmissions,
  fetchCourseById,
  fetchCourseStudents,
  fetchMyCourses,
  fetchUser,
  getStudentSubmissionForAssignment,
  gradeAssignmentSubmission,
} from "@/lib/api";
import SubmitAssignmentModal from "../../_components/SubmitAssignmentModal";
import { HANDWRITING, hasAddon } from "../../../../_lib/addons";
import { Notice } from "../../../../_components/Fields";
import {
  HANDWRITING_MIN_APPROVED,
  analyzeAllSubmissionsForAssignment,
  analyzeSubmission,
  getEnrollmentStatus,
  type BaselineEnrollmentStatus,
} from "@/lib/forensics";
import ConfirmDialog from "../../_components/ConfirmDialog";
import StatusChip from "../../_components/StatusChip";
import { downloadUpload } from "../../_lib/download";
import { formatDateTime, formatMarks, personName, relativeTime } from "../../_lib/format";

function timing(submitted: string, deadline: string): { text: string; late: boolean } | null {
  const diff = new Date(submitted).getTime() - new Date(deadline).getTime();
  if (diff === 0) return null;
  const abs = Math.abs(diff);
  const d = Math.floor(abs / 86_400_000);
  const h = Math.floor((abs % 86_400_000) / 3_600_000);
  const m = Math.floor((abs % 3_600_000) / 60_000);
  const span = d > 0 ? `${d} day${d === 1 ? "" : "s"}` : h > 0 ? `${h} hour${h === 1 ? "" : "s"}` : `${Math.max(m, 1)} minute${m === 1 ? "" : "s"}`;
  return diff > 0 ? { text: `${span} late`, late: true } : { text: `${span} early`, late: false };
}

function similarity(score: number, coding: boolean): { tone: "danger" | "warning" | "success"; label: string } {
  const flag = coding ? 90 : 70;
  if (score >= flag) return { tone: "danger", label: `Above the ${flag}% review line. Open both files and compare.` };
  if (score >= 40) return { tone: "warning", label: "Some overlap. Likely shared topic wording, but worth a glance." };
  return { tone: "success", label: "Low overlap with other submissions." };
}

export default function AssignmentDetailPage() {
  const params = useParams();
  const courseId = parseInt(params.courseId as string);
  const assignmentId = parseInt(params.assignmentId as string);

  const [assignment, setAssignment] = useState<Assignment | null>(null);
  const [course, setCourse] = useState<Course | null>(null);
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const [isEnrolled, setIsEnrolled] = useState(false);
  const [mine, setMine] = useState<AssignmentSubmission | null>(null);
  const [all, setAll] = useState<AssignmentSubmission[]>([]);
  const [roster, setRoster] = useState<RegisteredCourse[]>([]);
  const [submitOpen, setSubmitOpen] = useState(false);
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [open, setOpen] = useState<Record<number, boolean>>({});
  const [inputs, setInputs] = useState<Record<number, { grade: string; feedback: string }>>({});
  const [inputErrors, setInputErrors] = useState<Record<number, string>>({});
  const [saving, setSaving] = useState<Record<number, boolean>>({});
  const [enrolment, setEnrolment] = useState<BaselineEnrollmentStatus | null | "unknown">(null);
  const [analysingAll, setAnalysingAll] = useState(false);
  const [analysing, setAnalysing] = useState<Record<number, boolean>>({});
  const [analysisNote, setAnalysisNote] = useState<string | null>(null);

  const isTeacher = user?.role === "Faculty" || user?.role === "Admin";

  const load = useCallback(async () => {
    try {
      setError(null);
      const u = await fetchUser();
      setUser(u);
      const [c, a] = await Promise.all([fetchCourseById(courseId), fetchAssignmentById(assignmentId)]);
      setCourse(c);
      setAssignment(a);

      if (u.role === "Faculty" && c.instructor_id !== u.id) return setError("You are not the teacher of this course.");
      if (u.role !== "Faculty" && u.role !== "Admin" && u.role !== "Student") return setError("You don't have permission to view this assignment.");

      if (u.role === "Student") {
        const enrolled = (await fetchMyCourses(1, 100)).some((rc) => rc.course_id === courseId);
        setIsEnrolled(enrolled);
        if (enrolled) setMine(await getStudentSubmissionForAssignment(assignmentId, u.id).catch(() => null));
        if (a.requires_handwriting && hasAddon(u, HANDWRITING)) {
          setEnrolment(await getEnrollmentStatus().catch(() => "unknown" as const));
        }
      } else {
        setIsEnrolled(true);
        const [subs, students] = await Promise.all([fetchAssignmentSubmissions(assignmentId, 1, 100), fetchCourseStudents(courseId, 1, 100)]);
        setAll(subs);
        setRoster(students);
      }
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Couldn't load this assignment.");
    } finally {
      setLoading(false);
    }
  }, [courseId, assignmentId]);

  useEffect(() => {
    if (courseId && assignmentId) load();
  }, [courseId, assignmentId, load]);

  // While a plagiarism check is running, refresh every 2 seconds until it's done.
  const handwriting = !!assignment?.requires_handwriting && hasAddon(user, HANDWRITING);
  const checking = !!assignment?.requires_typed_plagiarism || handwriting;
  const mineBusy = checking && !!mine && !mine.forensic_analysis_completed && (mine.forensic_progress ?? 0) < 100;
  const allBusy = checking && all.some((s) => !s.forensic_analysis_completed && (s.forensic_progress ?? 0) < 100);
  useEffect(() => {
    if (!user || (!mineBusy && !allBusy)) return;
    const t = setInterval(async () => {
      try {
        if (isTeacher) setAll(await fetchAssignmentSubmissions(assignmentId, 1, 100));
        else setMine(await getStudentSubmissionForAssignment(assignmentId, user.id));
      } catch { /* keep the last known state */ }
    }, 2000);
    return () => clearInterval(t);
  }, [user, isTeacher, mineBusy, allBusy, assignmentId]);

  const sorted = useMemo(
    () =>
      [...roster].sort((a, b) => {
        const sa = all.find((s) => s.student_id === a.user_id);
        const sb = all.find((s) => s.student_id === b.user_id);
        const rank = (s?: AssignmentSubmission) => (!s ? 2 : s.grade === null ? 0 : 1); // ungraded submissions first
        return rank(sa) - rank(sb);
      }),
    [roster, all],
  );

  async function grade(sub: AssignmentSubmission) {
    if (!assignment) return;
    const input = inputs[sub.id] ?? { grade: sub.grade ?? "", feedback: sub.feedback ?? "" };
    const max = parseFloat(String(assignment.total_marks));
    const n = parseFloat(input.grade);
    if (input.grade === "" || Number.isNaN(n)) return setInputErrors((p) => ({ ...p, [sub.id]: "Enter a mark." }));
    if (n < 0 || n > max) return setInputErrors((p) => ({ ...p, [sub.id]: `The mark must be between 0 and ${formatMarks(max)}.` }));
    setInputErrors((p) => ({ ...p, [sub.id]: "" }));
    setSaving((p) => ({ ...p, [sub.id]: true }));
    try {
      const updated = await gradeAssignmentSubmission(sub.id, { grade: input.grade, feedback: input.feedback || undefined });
      setAll((prev) => prev.map((s) => (s.id === sub.id ? { ...updated, upload: updated.upload || s.upload } : s)));
      setInputs((p) => { const next = { ...p }; delete next[sub.id]; return next; });
    } catch (e) {
      setInputErrors((p) => ({ ...p, [sub.id]: e instanceof ApiError ? e.message : "Couldn't save the mark. Try again." }));
    } finally {
      setSaving((p) => ({ ...p, [sub.id]: false }));
    }
  }

  async function removeMine() {
    if (!mine) return;
    setDeleting(true);
    try {
      await deleteAssignmentSubmission(mine.id);
      setMine(null);
      setConfirmDelete(false);
    } catch (e) {
      setActionError(e instanceof Error ? e.message : "Couldn't delete your submission.");
      setConfirmDelete(false);
    } finally {
      setDeleting(false);
    }
  }

  const download = (id: number, name: string) => downloadUpload(id, name).catch((e: Error) => setActionError(e.message));

  if (loading) return <PageSkeleton />;
  if (error || !assignment || !course || !user) {
    return (
      <SectionMain>
        <EmptyState title="This assignment isn't available" action={<Link href={`/courses/${courseId}?tab=work`}><Button label="Back to the course" color="info" /></Link>}>
          {error || "We couldn't load it."}
        </EmptyState>
      </SectionMain>
    );
  }

  const closed = new Date(assignment.deadline) < new Date();
  const locked = assignment.lock_after_deadline && closed;
  const coding = assignment.is_coding_assignment;

  const plagiarismBlock = (s: AssignmentSubmission) => {
    if (!assignment.requires_typed_plagiarism && !handwriting) return null;
    if (!s.forensic_analysis_completed) {
      return <p className="text-sm text-gray-700" role="status">Plagiarism check running{typeof s.forensic_progress === "number" && s.forensic_progress > 0 ? `, ${s.forensic_progress}%` : ""}…</p>;
    }
    if (s.plagiarism_score === null || s.plagiarism_score === undefined) {
      return <p className="text-sm text-gray-700">Compared when submitted: there were no earlier submissions to check against. A later submission that matches this one is flagged on its own row.</p>;
    }
    const sim = similarity(s.plagiarism_score, coding);
    return (
      <p className="flex flex-wrap items-center gap-2 text-sm">
        <StatusChip tone={sim.tone}>Highest match {s.plagiarism_score.toFixed(0)}%</StatusChip>
        <span className="text-gray-800">{sim.label}</span>
      </p>
    );
  };

  const writerBlock = (s: AssignmentSubmission) => {
    if (!handwriting) return null;
    const st = s.writer_verification_status;
    const score = s.writer_similarity_score;
    const tone = st === "verified" ? "success" : st === "flagged" ? "danger" : st === "review_needed" ? "warning" : "neutral";
    const label = st === "verified" ? "Handwriting matches" : st === "flagged" ? "Handwriting doesn't match" : st === "review_needed" ? "Needs a human look" : s.forensic_analysis_completed ? "No handwriting result" : "Handwriting check pending";
    return (
      <div className="space-y-2 rounded-md border border-gray-200 bg-gray-50 p-3">
        <p className="flex flex-wrap items-center gap-2 text-sm">
          <StatusChip tone={tone}>{label}</StatusChip>
          {typeof score === "number" && <span className="tabular-nums text-gray-900">{score.toFixed(0)}% match with their samples</span>}
        </p>
        <p className="text-xs text-gray-700">A prompt for you to look, not proof. Open the review to see the writing side by side with their samples.</p>
        <div className="flex flex-wrap gap-2">
          <Link href={`/dashboard/forensics/review/${s.id}`} className="inline-flex min-h-11 items-center rounded-md border border-gray-300 bg-white px-4 text-sm font-medium hover:bg-gray-100">Open review</Link>
          <Button label={analysing[s.id] ? "Analysing…" : s.forensic_analysis_completed ? "Analyse again" : "Analyse now"} color="white" small disabled={!!analysing[s.id]} onClick={() => runAnalysis(s.id)} />
        </div>
      </div>
    );
  };

  const enrol = enrolment && enrolment !== "unknown" ? enrolment : null;
  const needEnrolment = !isTeacher && handwriting && !!enrol && enrol.approved_samples < HANDWRITING_MIN_APPROVED;

  async function runAnalysis(submissionId: number) {
    setAnalysing((p) => ({ ...p, [submissionId]: true }));
    setAnalysisNote(null);
    try {
      await analyzeSubmission(submissionId);
      setAnalysisNote("Analysis started. Results appear here in a moment.");
      setAll(await fetchAssignmentSubmissions(assignmentId, 1, 100));
    } catch (e) {
      setActionError(e instanceof ApiError ? e.message : "Couldn't start the analysis.");
    } finally {
      setAnalysing((p) => ({ ...p, [submissionId]: false }));
    }
  }

  async function runAnalysisForAll() {
    setAnalysingAll(true);
    setAnalysisNote(null);
    setActionError(null);
    try {
      const r = await analyzeAllSubmissionsForAssignment(assignmentId);
      setAnalysisNote(`Analysed ${r.analyzed} of ${r.total_submissions} waiting submissions${r.failed ? `; ${r.failed} couldn't be analysed` : ""}.`);
      setAll(await fetchAssignmentSubmissions(assignmentId, 1, 100));
    } catch (e) {
      setActionError(e instanceof ApiError ? e.message : "Couldn't analyse the submissions.");
    } finally {
      setAnalysingAll(false);
    }
  }

  return (
    <SectionMain>
      <Link href={`/courses/${courseId}?tab=work`} className="text-sm font-semibold text-blue-700 underline">← {course.name}</Link>
      <div className="mt-2 flex flex-wrap items-center gap-3">
        <h1 className="text-3xl font-semibold">{assignment.title}</h1>
        {isTeacher && (assignment.status === "draft" ? <StatusChip tone="warning">Draft</StatusChip> : <StatusChip tone="success">Published</StatusChip>)}
      </div>

      {isTeacher && assignment.status === "draft" && (
        <p className="mt-3 rounded border border-yellow-200 bg-yellow-50 px-4 py-3 text-sm text-yellow-900">
          This is a draft, so students can&rsquo;t see it. Publish it from the course&rsquo;s <Link href={`/courses/${courseId}?tab=work`} className="font-semibold underline">Work tab</Link>.
        </p>
      )}

      {actionError && <p role="alert" className="mt-4 rounded border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-900">{actionError}</p>}

      <section className="mt-6 rounded-lg border border-gray-200 bg-white p-5" aria-labelledby="details-h">
        <h2 id="details-h" className="sr-only">Assignment details</h2>
        <p className="whitespace-pre-wrap text-gray-900">{assignment.description || "No description was provided."}</p>
        {assignment.assignment_file && (
          <p className="mt-3">
            <button type="button" className="min-h-8 font-semibold text-blue-700 underline" onClick={() => download(assignment.assignment_file!.id, assignment.assignment_file!.name)}>
              Download {assignment.assignment_file.name}
            </button>
          </p>
        )}
        <dl className="mt-4 grid grid-cols-2 gap-4 border-t border-gray-200 pt-4 text-sm md:grid-cols-4">
          <div><dt className="text-gray-700">Deadline</dt><dd className="font-semibold">{formatDateTime(assignment.deadline)}</dd><dd className="text-xs text-gray-700">{closed ? "Closed" : "Due"} {relativeTime(assignment.deadline)}</dd></div>
          <div><dt className="text-gray-700">Marks</dt><dd className="font-semibold">{formatMarks(assignment.total_marks)}</dd></div>
          <div><dt className="text-gray-700">Status</dt><dd className="font-semibold">{locked ? "Locked" : closed ? "Past deadline" : "Open"}</dd></div>
          {assignment.requires_typed_plagiarism && <div><dt className="text-gray-700">Plagiarism check</dt><dd className="font-semibold">On</dd></div>}
          {handwriting && <div><dt className="text-gray-700">Handwriting verification</dt><dd className="font-semibold">On</dd></div>}
        </dl>
      </section>

      {!isTeacher && (
        <section className="mt-8" aria-labelledby="mine-h">
          <h2 id="mine-h" className="mb-3 text-xl font-semibold">Your submission</h2>
          {mine ? (
            <div className="space-y-4 rounded-lg border border-gray-200 bg-white p-5">
              <p className="flex flex-wrap items-center gap-2 text-sm">
                <StatusChip tone={mine.grade !== null ? "success" : "accent"}>{mine.grade !== null ? "Graded" : "Submitted"}</StatusChip>
                <span>{formatDateTime(mine.submission_time)}</span>
                {(() => { const t = timing(mine.submission_time, assignment.deadline); return t ? <StatusChip tone={t.late ? "danger" : "success"}>{t.text}</StatusChip> : null; })()}
              </p>
              {mine.upload && (
                <p className="flex flex-wrap items-center gap-3 text-sm">
                  <span className="min-w-0 truncate font-medium">{mine.upload.name}</span>
                  <Button label="Download" color="white" small onClick={() => download(mine.upload!.id, mine.upload!.name)} />
                </p>
              )}
              {checking && !mine.forensic_analysis_completed && <p role="status" className="text-sm text-gray-700">{handwriting ? "Your handwritten work is being checked…" : "Your file is being checked for similarity to other submissions…"}</p>}
              {mine.grade !== null && (
                <div className="border-t border-gray-200 pt-4">
                  <p className="font-serif text-2xl font-semibold tabular-nums">{formatMarks(mine.grade)} <span className="text-base font-normal text-gray-700">out of {formatMarks(assignment.total_marks)}</span></p>
                  {mine.feedback && <p className="mt-2 whitespace-pre-wrap text-sm text-gray-900"><strong>Feedback:</strong> {mine.feedback}</p>}
                </div>
              )}
              {!locked && (
                <div className="border-t border-gray-200 pt-4">
                  <p className="mb-2 text-sm text-gray-700">To replace your file, delete this submission and submit again.</p>
                  <Button label="Delete my submission" color="white" small onClick={() => setConfirmDelete(true)} />
                </div>
              )}
            </div>
          ) : (
            <div className="rounded-lg border border-gray-200 bg-white p-5">
              {!isEnrolled ? (
                <p className="text-sm text-gray-800">You aren&rsquo;t enrolled in this class, so you can read this assignment but not submit.</p>
              ) : locked ? (
                <p className="text-sm text-red-800"><strong>Locked.</strong> The deadline has passed and submissions are closed.</p>
              ) : (
                <>
                  <p className="mb-3 text-sm text-gray-800">{closed ? "The deadline has passed, but late submissions are still accepted." : "You haven't submitted yet."}</p>
                  {needEnrolment && enrol && (
                    <Notice kind="warning" className="mb-3">
                      <p className="font-semibold">Enrol your handwriting first</p>
                      <p className="mt-1">This assignment is checked against your handwriting. You need {HANDWRITING_MIN_APPROVED} approved samples and you have {enrol.approved_samples}.</p>
                      <p className="mt-2"><Link href="/dashboard/handwriting/enroll" className="font-semibold underline">Add handwriting samples</Link></p>
                    </Notice>
                  )}
                  {handwriting && enrolment === "unknown" && (
                    <Notice kind="info" className="mb-3">We couldn&rsquo;t check your handwriting enrolment just now. You can still submit, but the check works best once you have {HANDWRITING_MIN_APPROVED} approved samples.</Notice>
                  )}
                  <Button label="Submit assignment" color="info" disabled={!!needEnrolment} onClick={() => setSubmitOpen(true)} />
                </>
              )}
            </div>
          )}
        </section>
      )}

      {isTeacher && (
        <section className="mt-8" aria-labelledby="subs-h">
          <h2 id="subs-h" className="mb-1 text-xl font-semibold">Student submissions</h2>
          <p className="mb-3 text-sm text-gray-700">
            {all.length} of {roster.length} submitted · {all.filter((s) => s.grade !== null).length} marked. Work that needs marking is listed first.
          </p>
          {handwriting && (
            <div className="mb-3 flex flex-wrap items-center gap-3">
              <Button label={analysingAll ? "Analysing…" : "Analyse all submissions"} color="white" small disabled={analysingAll || all.length === 0} onClick={runAnalysisForAll} />
              <span className="text-sm text-gray-700">Runs the handwriting check on every submission that hasn&rsquo;t been analysed. It can take a minute or more.</span>
            </div>
          )}
          {analysisNote && <Notice kind="info" className="mb-3">{analysisNote}</Notice>}
          {roster.length === 0 ? (
            <EmptyState title="No students are enrolled">Submissions appear here once students join the course.</EmptyState>
          ) : (
            <ul className="divide-y divide-gray-200 rounded-lg border border-gray-200 bg-white">
              {sorted.map((reg) => {
                const s = all.find((x) => x.student_id === reg.user_id);
                const graded = s ? s.grade !== null : false;
                const expanded = s ? open[s.id] ?? !graded : false;
                const input = s ? inputs[s.id] ?? { grade: s.grade ?? "", feedback: s.feedback ?? "" } : null;
                return (
                  <li key={reg.id} className="px-4 py-3">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="min-w-0">
                        <p className="truncate font-semibold">{personName(reg.user)}</p>
                        <p className="truncate text-xs text-gray-700">{reg.user?.email}</p>
                      </div>
                      <div className="flex items-center gap-2 text-sm">
                        {!s ? <StatusChip>Not submitted</StatusChip> : graded ? <StatusChip tone="success">{formatMarks(s.grade)} / {formatMarks(assignment.total_marks)}</StatusChip> : <StatusChip tone="warning">Needs marking</StatusChip>}
                        {s && <Button label={expanded ? "Hide" : "Open"} color="white" small onClick={() => setOpen((p) => ({ ...p, [s.id]: !expanded }))} ariaLabel={`${expanded ? "Hide" : "Open"} submission from ${personName(reg.user)}`} />}
                      </div>
                    </div>

                    {s && expanded && input && (
                      <div className="mt-3 space-y-3 border-t border-gray-200 pt-3">
                        <p className="flex flex-wrap items-center gap-2 text-sm">
                          <span>Submitted {formatDateTime(s.submission_time)}</span>
                          {(() => { const t = timing(s.submission_time, assignment.deadline); return t?.late ? <StatusChip tone="danger">{t.text}</StatusChip> : null; })()}
                        </p>
                        {s.upload && (
                          <p className="flex flex-wrap items-center gap-3 text-sm">
                            <span className="min-w-0 truncate font-medium">{s.upload.name}</span>
                            <Button label="Download" color="white" small onClick={() => download(s.upload!.id, s.upload!.name)} />
                          </p>
                        )}
                        {writerBlock(s)}
                        {plagiarismBlock(s)}
                        <form
                          className="grid gap-3 sm:grid-cols-[10rem_1fr]"
                          onSubmit={(e) => { e.preventDefault(); grade(s); }}
                          noValidate
                        >
                          <div>
                            <label htmlFor={`g-${s.id}`} className="mb-1 block text-sm font-medium">Mark (out of {formatMarks(assignment.total_marks)})</label>
                            <input
                              id={`g-${s.id}`}
                              type="number"
                              inputMode="decimal"
                              min={0}
                              max={parseFloat(String(assignment.total_marks))}
                              step="0.1"
                              value={input.grade}
                              onChange={(e) => setInputs((p) => ({ ...p, [s.id]: { ...input, grade: e.target.value } }))}
                              aria-invalid={!!inputErrors[s.id]}
                              className="w-full rounded-md border border-gray-300 bg-white px-3 py-2"
                            />
                          </div>
                          <div>
                            <label htmlFor={`f-${s.id}`} className="mb-1 block text-sm font-medium">Feedback <span className="font-normal text-gray-700">(optional)</span></label>
                            <textarea
                              id={`f-${s.id}`}
                              rows={2}
                              value={input.feedback}
                              onChange={(e) => setInputs((p) => ({ ...p, [s.id]: { ...input, feedback: e.target.value } }))}
                              className="w-full rounded-md border border-gray-300 bg-white px-3 py-2"
                            />
                          </div>
                          <div className="sm:col-span-2">
                            {inputErrors[s.id] && <p role="alert" className="mb-2 text-sm text-red-800">{inputErrors[s.id]}</p>}
                            <Button type="submit" label={saving[s.id] ? "Saving…" : graded ? "Update mark" : "Save mark"} color="info" small disabled={saving[s.id]} />
                          </div>
                        </form>
                      </div>
                    )}
                  </li>
                );
              })}
            </ul>
          )}
        </section>
      )}

      <SubmitAssignmentModal
        isActive={submitOpen}
        assignment={assignment}
        courseId={courseId}
        onClose={() => setSubmitOpen(false)}
        onSuccess={() => { setSubmitOpen(false); load(); }}
      />

      <ConfirmDialog
        isActive={confirmDelete}
        title="Delete your submission?"
        message="Your file and any mark on it will be removed. You can submit again afterwards if the deadline hasn't locked."
        confirmLabel="Delete"
        danger
        busy={deleting}
        onConfirm={removeMine}
        onCancel={() => setConfirmDelete(false)}
      />
    </SectionMain>
  );
}

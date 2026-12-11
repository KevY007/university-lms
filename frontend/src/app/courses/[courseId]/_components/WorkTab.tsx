"use client";

import Link from "next/link";
import { useMemo, useState } from "react";
import Button from "../../../_components/Button";
import EmptyState from "../../../_components/EmptyState";
import {
  ApiError,
  Assignment,
  AssignmentSubmission,
  Quiz,
  QuizSubmission,
  User,
  deleteAssignment,
  deleteQuiz,
  publishAssignment,
  publishQuiz,
  unpublishAssignment,
  unpublishQuiz,
} from "@/lib/api";
import ConfirmDialog from "./ConfirmDialog";
import StatusChip from "./StatusChip";
import { downloadUpload } from "../_lib/download";
import { formatDateTime, formatMarks, relativeTime } from "../_lib/format";

type Item =
  | { kind: "assignment"; data: Assignment }
  | { kind: "quiz"; data: Quiz };

type Props = {
  courseId: number;
  user: User;
  isEnrolled: boolean;
  assignments: Assignment[];
  quizzes: Quiz[];
  submissions: { assignments: Record<number, AssignmentSubmission | null>; quizzes: Record<number, QuizSubmission | null> };
  onReload: () => Promise<void> | void;
  onNewAssignment: () => void;
  onNewQuiz: () => void;
  onEditAssignment: (a: Assignment) => void;
  onEditQuiz: (q: Quiz) => void;
  onOpenAI: () => void;
  onPractice: () => void;
};

export default function WorkTab({
  courseId, user, isEnrolled, assignments, quizzes, submissions,
  onReload, onNewAssignment, onNewQuiz, onEditAssignment, onEditQuiz, onOpenAI, onPractice,
}: Props) {
  const isTeacher = user.role === "Faculty" || user.role === "Admin";
  const [busyId, setBusyId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [pendingDelete, setPendingDelete] = useState<Item | null>(null);
  const [deleting, setDeleting] = useState(false);

  const items: Item[] = useMemo(
    () => [
      ...assignments.map((a) => ({ kind: "assignment" as const, data: a })),
      ...quizzes.map((q) => ({ kind: "quiz" as const, data: q })),
    ],
    [assignments, quizzes],
  );

  const now = Date.now();
  const isDraft = (i: Item) => i.data.status === "draft";
  const isClosed = (i: Item) => new Date(i.data.deadline).getTime() < now;
  const byDeadline = (a: Item, b: Item) => new Date(a.data.deadline).getTime() - new Date(b.data.deadline).getTime();

  const drafts = items.filter(isDraft).sort(byDeadline);
  const open = items.filter((i) => !isDraft(i) && !isClosed(i)).sort(byDeadline);
  const closed = items.filter((i) => !isDraft(i) && isClosed(i)).sort((a, b) => byDeadline(b, a));

  async function run(key: string, fn: () => Promise<unknown>) {
    setBusyId(key);
    setError(null);
    try {
      await fn();
      await onReload();
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "That didn't work. Try again.");
    } finally {
      setBusyId(null);
    }
  }

  async function confirmDelete() {
    if (!pendingDelete) return;
    setDeleting(true);
    try {
      if (pendingDelete.kind === "assignment") await deleteAssignment(pendingDelete.data.id);
      else await deleteQuiz(pendingDelete.data.id);
      await onReload();
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Couldn't delete it. Try again.");
    } finally {
      setDeleting(false);
      setPendingDelete(null);
    }
  }

  function studentState(i: Item): { tone: "success" | "accent" | "warning" | "neutral"; label: string } | null {
    if (isTeacher) return null;
    if (i.kind === "assignment") {
      const s = submissions.assignments[i.data.id];
      if (!s) return isClosed(i) ? { tone: "warning", label: "Not submitted" } : null;
      return s.grade !== null ? { tone: "success", label: `Graded ${formatMarks(s.grade)}/${formatMarks(i.data.total_marks)}` } : { tone: "accent", label: "Submitted" };
    }
    const s = submissions.quizzes[i.data.id];
    if (!s) return isClosed(i) ? { tone: "warning", label: "Not attempted" } : null;
    return s.total_score !== null ? { tone: "success", label: `Scored ${formatMarks(s.total_score)}/${formatMarks(i.data.total_marks)}` } : { tone: "accent", label: "Submitted" };
  }

  function Row({ item }: { item: Item }) {
    const { kind, data } = item;
    const key = `${kind}-${data.id}`;
    const href = `/courses/${courseId}/${kind === "assignment" ? "assignments" : "quizzes"}/${data.id}`;
    const st = studentState(item);
    const draft = isDraft(item);
    const closedNow = isClosed(item);
    const locked = data.lock_after_deadline && closedNow;
    const busy = busyId === key;
    const file = kind === "assignment" ? (data as Assignment).assignment_file : undefined;
    const counts = isTeacher && !draft && data.submission_count !== undefined ? `${data.submission_count} submitted${data.graded_count !== undefined ? `, ${data.graded_count} graded` : ""}` : null;

    return (
      <li className="flex flex-col gap-3 px-4 py-3 sm:flex-row sm:items-start sm:justify-between">
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2">
            <Link href={href} className="font-semibold text-ink underline decoration-gray-300 underline-offset-2 hover:text-blue-700 hover:decoration-blue-700">
              {data.title}
            </Link>
            <StatusChip>{kind === "assignment" ? "Assignment" : "Quiz"}</StatusChip>
            {isTeacher && (draft ? <StatusChip tone="warning" title="Students can't see this yet">Draft</StatusChip> : <StatusChip tone="success">Published</StatusChip>)}
            {locked && <StatusChip tone="danger">Locked</StatusChip>}
            {!isTeacher && closedNow && !locked && !st && <StatusChip>Closed</StatusChip>}
            {st && <StatusChip tone={st.tone}>{st.label}</StatusChip>}
            {!isTeacher && !isEnrolled && <StatusChip>Read only</StatusChip>}
          </div>
          {data.description && <p className="mt-1 line-clamp-2 text-sm text-gray-800">{data.description}</p>}
          <p className="mt-1 flex flex-wrap gap-x-3 text-xs text-gray-700">
            <span title={formatDateTime(data.deadline)}>{closedNow ? "Closed" : "Due"} {relativeTime(data.deadline)}</span>
            <span>{formatMarks(data.total_marks)} marks</span>
            {kind === "quiz" && (data as Quiz).time_limit_minutes ? <span>{(data as Quiz).time_limit_minutes} min limit</span> : null}
            {counts && <span>{counts}</span>}
          </p>
          {file && (
            <button
              type="button"
              className="mt-1 min-h-8 text-sm text-blue-700 underline"
              onClick={() => downloadUpload(file.id, file.name).catch((e: Error) => setError(e.message))}
            >
              Download {file.name}
            </button>
          )}
          {draft && isTeacher && (
            <p className="mt-1 text-xs text-yellow-900">Review the content, then publish it. Students can&rsquo;t see drafts.</p>
          )}
        </div>
        {isTeacher && (
          <div className="flex flex-wrap gap-2 sm:justify-end">
            {draft ? (
              <Button
                label={busy ? "Publishing…" : "Publish"}
                color="info"
                small
                disabled={busy}
                onClick={() => run(key, () => (kind === "assignment" ? publishAssignment(data.id) : publishQuiz(data.id)))}
              />
            ) : (
              <Button
                label={busy ? "Working…" : "Unpublish"}
                color="white"
                small
                disabled={busy}
                onClick={() => run(key, () => (kind === "assignment" ? unpublishAssignment(data.id) : unpublishQuiz(data.id)))}
                title="Hide from students. Not possible once students have submitted."
              />
            )}
            <Button label="Edit" color="white" small onClick={() => (kind === "assignment" ? onEditAssignment(data as Assignment) : onEditQuiz(data as Quiz))} ariaLabel={`Edit ${data.title}`} />
            <Button label="Delete" color="white" small onClick={() => setPendingDelete(item)} ariaLabel={`Delete ${data.title}`} />
          </div>
        )}
      </li>
    );
  }

  function Section({ title, hint, list }: { title: string; hint?: string; list: Item[] }) {
    if (list.length === 0) return null;
    return (
      <section className="mb-6">
        <div className="mb-2">
          <h3 className="font-serif text-lg font-semibold">{title} <span className="font-sans text-sm font-normal text-gray-700 tabular-nums">({list.length})</span></h3>
          {hint && <p className="text-sm text-gray-700">{hint}</p>}
        </div>
        <ul className="divide-y divide-gray-200 rounded-lg border border-gray-200 bg-white">
          {list.map((i) => <Row key={`${i.kind}-${i.data.id}`} item={i} />)}
        </ul>
      </section>
    );
  }

  return (
    <div>
      <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
        <h2 className="text-xl font-semibold">Assignments and quizzes</h2>
        <div className="flex flex-wrap gap-2">
          {isTeacher ? (
            <>
              <Button label="AI assistant" color="white" small onClick={onOpenAI} />
              <Button label="New quiz" color="white" small onClick={onNewQuiz} />
              <Button label="New assignment" color="info" small onClick={onNewAssignment} />
            </>
          ) : (
            isEnrolled && <Button label="Practice quiz" color="white" small onClick={onPractice} />
          )}
        </div>
      </div>

      {error && <p role="alert" className="mb-4 rounded border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-900">{error}</p>}

      {items.length === 0 ? (
        <EmptyState
          title={isTeacher ? "Nothing set yet" : "Nothing to do yet"}
          action={isTeacher ? <Button label="New assignment" color="info" onClick={onNewAssignment} /> : undefined}
        >
          {isTeacher
            ? "Create an assignment or quiz, or let the AI assistant draft one from your PDFs. AI drafts stay hidden until you publish them."
            : "Assignments and quizzes your teacher publishes will appear here."}
        </EmptyState>
      ) : (
        <>
          {isTeacher && drafts.length > 0 && (
            <Section title="Drafts" hint="Only you can see these. Publish when you're happy with them." list={drafts} />
          )}
          <Section title={isTeacher ? "Open" : "To do"} list={open} />
          <Section title="Closed" list={closed} />
        </>
      )}

      <ConfirmDialog
        isActive={!!pendingDelete}
        title={`Delete this ${pendingDelete?.kind ?? "item"}?`}
        message={<><strong>{pendingDelete?.data.title}</strong>{pendingDelete && !isDraft(pendingDelete) ? " and all student submissions to it" : ""} will be removed. This can&rsquo;t be undone.</>}
        confirmLabel="Delete"
        danger
        busy={deleting}
        onConfirm={confirmDelete}
        onCancel={() => setPendingDelete(null)}
      />
    </div>
  );
}

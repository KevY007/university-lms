"use client";

import { useState } from "react";
import Button from "../../../_components/Button";
import { ApiError, deleteAssignment, deleteQuiz, publishAssignment, publishQuiz } from "@/lib/api";
import StatusChip from "./StatusChip";
import ConfirmDialog from "./ConfirmDialog";

type QuizQuestion = { question_number: number; question_text: string; options: Record<string, string>; correct_answer: string; marks?: number };
type AssignmentQuestion = { question_number: number; question_text: string };

type Props =
  | {
      kind: "quiz";
      data: { quiz_id?: number | null; questions: QuizQuestion[]; total_questions: number; total_marks: number; model?: string | null; sources?: Array<{ file_name?: string; page?: number | null }> };
      onChanged: () => void;
      onKeepDraft: () => void;
      onDiscarded: () => void;
    }
  | {
      kind: "assignment";
      data: { assignment_id: number; questions: AssignmentQuestion[]; total_questions: number; total_marks: number; solution_file_name?: string; solution_file_base64?: string };
      onChanged: () => void;
      onKeepDraft: () => void;
      onDiscarded: () => void;
    };

function downloadBase64Docx(base64: string, name: string) {
  const bytes = Uint8Array.from(atob(base64), (c) => c.charCodeAt(0));
  const blob = new Blob([bytes], { type: "application/vnd.openxmlformats-officedocument.wordprocessingml.document" });
  const url = window.URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = name;
  document.body.appendChild(a);
  a.click();
  window.URL.revokeObjectURL(url);
  document.body.removeChild(a);
}

/** After the AI writes something, the teacher reads it here and decides. Nothing is visible to students until Publish. */
export default function AIDraftReview(props: Props) {
  const { kind, data, onChanged, onKeepDraft, onDiscarded } = props;
  const id = kind === "quiz" ? (data as { quiz_id?: number | null }).quiz_id ?? null : (data as { assignment_id: number }).assignment_id;
  const [published, setPublished] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [confirmDiscard, setConfirmDiscard] = useState(false);
  const noun = kind === "quiz" ? "quiz" : "assignment";

  async function publish() {
    if (id === null) return;
    setBusy(true);
    setError(null);
    try {
      if (kind === "quiz") await publishQuiz(id);
      else await publishAssignment(id);
      setPublished(true);
      onChanged();
    } catch (e) {
      setError(e instanceof ApiError ? e.message : `Couldn't publish the ${noun}. Try again.`);
    } finally {
      setBusy(false);
    }
  }

  async function discard() {
    if (id === null) return;
    setBusy(true);
    setError(null);
    try {
      if (kind === "quiz") await deleteQuiz(id);
      else await deleteAssignment(id);
      setConfirmDiscard(false);
      onChanged();
      onDiscarded();
    } catch (e) {
      setError(e instanceof ApiError ? e.message : `Couldn't discard the ${noun}. Try again.`);
      setConfirmDiscard(false);
    } finally {
      setBusy(false);
    }
  }

  const sourceNames = kind === "quiz" ? Array.from(new Set(((data as { sources?: Array<{ file_name?: string }> }).sources ?? []).map((s) => s.file_name).filter(Boolean))) : [];
  const model = kind === "quiz" ? (data as { model?: string | null }).model : null;

  return (
    <div className="space-y-5">
      {published ? (
        <p role="status" className="rounded border border-green-200 bg-green-50 px-4 py-3 text-sm text-green-900">
          <strong>Published.</strong> Enrolled students can now see this {noun}. You can unpublish it from the Work tab until someone submits.
        </p>
      ) : (
        <p role="status" className="rounded border border-yellow-200 bg-yellow-50 px-4 py-3 text-sm text-yellow-900">
          <strong>Draft: students can&rsquo;t see this yet.</strong> Read it through, then publish, keep it as a draft to edit later, or discard it. AI can make mistakes, so check every answer.
        </p>
      )}

      <div className="flex flex-wrap items-center gap-2 text-sm text-gray-800">
        <StatusChip tone={published ? "success" : "warning"}>{published ? "Published" : "Draft"}</StatusChip>
        <span>{data.total_questions} questions</span>
        <span>·</span>
        <span>{data.total_marks} marks</span>
        {model && <><span>·</span><span>written by {model}</span></>}
      </div>
      {sourceNames.length > 0 && <p className="text-sm text-gray-700">Built from: {sourceNames.join(", ")}</p>}

      {kind === "assignment" && "solution_file_base64" in data && data.solution_file_base64 && data.solution_file_name && (
        <div className="rounded border border-gray-200 bg-gray-50 px-4 py-3 text-sm">
          <p>The assignment document is attached to the draft. The answer key is for you only.</p>
          <Button
            label="Download answer key"
            color="white"
            small
            className="mt-2"
            onClick={() => downloadBase64Docx(data.solution_file_base64 as string, data.solution_file_name as string)}
          />
        </div>
      )}

      <ol className="max-h-[22rem] space-y-4 overflow-y-auto rounded-lg border border-gray-200 bg-white p-4">
        {kind === "quiz"
          ? (data as { questions: QuizQuestion[] }).questions.map((q) => (
              <li key={q.question_number}>
                <p className="font-semibold">{q.question_number}. {q.question_text}</p>
                <ul className="mt-1 space-y-0.5 pl-4 text-sm">
                  {Object.entries(q.options).map(([key, text]) => (
                    <li key={key} className={key === q.correct_answer ? "font-semibold text-green-800" : "text-gray-800"}>
                      {key}. {text}{key === q.correct_answer && <span className="ml-2 text-xs">(correct answer)</span>}
                    </li>
                  ))}
                </ul>
              </li>
            ))
          : (data as { questions: AssignmentQuestion[] }).questions.map((q) => (
              <li key={q.question_number} className="font-medium">{q.question_number}. {q.question_text}</li>
            ))}
      </ol>

      {error && <p role="alert" className="rounded border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-900">{error}</p>}

      <div className="flex flex-wrap gap-2">
        {!published && <Button label={busy ? "Working…" : `Publish ${noun}`} color="info" disabled={busy || id === null} onClick={publish} />}
        <Button label={published ? "Done" : "Keep as draft"} color="white" disabled={busy} onClick={onKeepDraft} />
        {!published && <Button label="Discard" color="white" disabled={busy || id === null} onClick={() => setConfirmDiscard(true)} />}
      </div>

      <ConfirmDialog
        isActive={confirmDiscard}
        title={`Discard this ${noun}?`}
        message={<>The generated {noun} will be deleted. You can generate a new one at any time.</>}
        confirmLabel="Discard"
        danger
        busy={busy}
        onConfirm={discard}
        onCancel={() => setConfirmDiscard(false)}
      />
    </div>
  );
}

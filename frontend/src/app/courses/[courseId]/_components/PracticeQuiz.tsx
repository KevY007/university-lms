"use client";

import { useState } from "react";
import Button from "../../../_components/Button";
import StatusChip from "./StatusChip";
import { ApiError, PracticeQuiz as PracticeQuizData, generatePracticeQuiz } from "@/lib/api";
import { sourceLabel } from "./Citations";

type Phase = "setup" | "loading" | "answering" | "results";

function explain(e: unknown): string {
  if (e instanceof ApiError) {
    const wait = e.retryAfter ? ` Try again in ${e.retryAfter} second${e.retryAfter === 1 ? "" : "s"}.` : "";
    if (e.status === 422) return "This course has no PDF material yet, so there is nothing to build questions from. Ask your teacher to upload a PDF.";
    if (e.status === 429) return `You're generating quizzes quickly.${wait}`;
    if (e.status === 503) return `Question generation is busy or unavailable right now.${wait}`;
    if (e.status === 403) return "You can only practise courses you are enrolled in.";
    return e.message;
  }
  return "Something went wrong. Check your connection and try again.";
}

/** Ungraded practice built from the course PDFs. Nothing is saved. */
export default function PracticeQuiz({ courseId }: { courseId: number }) {
  const [phase, setPhase] = useState<Phase>("setup");
  const [count, setCount] = useState(5);
  const [topic, setTopic] = useState("");
  const [quiz, setQuiz] = useState<PracticeQuizData | null>(null);
  const [answers, setAnswers] = useState<Record<number, string>>({});
  const [error, setError] = useState<string | null>(null);

  async function start() {
    setError(null);
    setPhase("loading");
    try {
      const q = await generatePracticeQuiz(courseId, count, topic);
      setQuiz(q);
      setAnswers({});
      setPhase("answering");
    } catch (e) {
      setError(explain(e));
      setPhase("setup");
    }
  }

  if (phase === "setup" || phase === "loading") {
    return (
      <div className="space-y-4">
        <p className="text-sm text-gray-800">
          Practice questions are written from your course PDFs. They are <strong>not graded</strong> and nothing is saved.
        </p>
        <div className="grid gap-4 sm:grid-cols-[10rem_1fr]">
          <div>
            <label htmlFor="pq-count" className="mb-1 block text-sm font-medium">Questions</label>
            <select id="pq-count" value={count} onChange={(e) => setCount(Number(e.target.value))} disabled={phase === "loading"} className="w-full rounded-md border border-gray-300 bg-white px-3 py-2">
              {[3, 5, 8, 10].map((n) => <option key={n} value={n}>{n}</option>)}
            </select>
          </div>
          <div>
            <label htmlFor="pq-topic" className="mb-1 block text-sm font-medium">Topic <span className="font-normal text-gray-600">(optional)</span></label>
            <input id="pq-topic" value={topic} maxLength={120} onChange={(e) => setTopic(e.target.value)} disabled={phase === "loading"} placeholder="e.g. electron shells" className="w-full rounded-md border border-gray-300 bg-white px-3 py-2" />
          </div>
        </div>
        {error && <p role="alert" className="rounded border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-900">{error}</p>}
        {phase === "loading" ? (
          <p role="status" className="text-sm text-gray-700">Writing {count} questions from your material… this can take up to half a minute.</p>
        ) : (
          <Button label="Start practice" color="info" onClick={start} />
        )}
      </div>
    );
  }

  if (!quiz) return null;
  const answered = Object.keys(answers).length;
  const score = quiz.questions.filter((q, i) => answers[i] === q.correct_label).length;

  if (phase === "answering") {
    return (
      <form
        className="space-y-6"
        onSubmit={(e) => { e.preventDefault(); setPhase("results"); }}
      >
        <p className="text-sm text-gray-700">Ungraded practice{quiz.topic ? ` on ${quiz.topic}` : ""}. Choose one answer for each question.</p>
        {quiz.questions.map((q, i) => (
          <fieldset key={i} className="space-y-2">
            <legend className="mb-1 text-sm font-semibold">{i + 1}. {q.question_text}</legend>
            {q.options.map((o) => (
              <label key={o.label} className={`flex min-h-11 cursor-pointer items-start gap-3 rounded-md border px-3 py-2 text-sm ${answers[i] === o.label ? "border-blue-600 bg-blue-50" : "border-gray-200 hover:border-gray-400"}`}>
                <input type="radio" name={`q${i}`} value={o.label} checked={answers[i] === o.label} onChange={() => setAnswers((a) => ({ ...a, [i]: o.label }))} className="mt-0.5" />
                <span><span className="font-semibold">{o.label}.</span> {o.text}</span>
              </label>
            ))}
          </fieldset>
        ))}
        <div className="flex flex-wrap items-center gap-3">
          <Button type="submit" label="Check answers" color="info" disabled={answered === 0} />
          <span className="text-sm text-gray-700 tabular-nums">{answered} of {quiz.questions.length} answered</span>
        </div>
      </form>
    );
  }

  return (
    <div className="space-y-5">
      <p role="status" className="font-serif text-xl font-semibold">
        You got {score} of {quiz.questions.length} right <span className="text-sm font-normal text-gray-700">(practice only, not recorded)</span>
      </p>
      {quiz.questions.map((q, i) => {
        const mine = answers[i];
        const correct = mine === q.correct_label;
        const right = q.options.find((o) => o.label === q.correct_label);
        return (
          <section key={i} className="border-t border-gray-200 pt-3">
            <h3 className="font-sans text-sm font-semibold">{i + 1}. {q.question_text}</h3>
            <p className="mt-1 flex flex-wrap items-center gap-2 text-sm">
              <StatusChip tone={correct ? "success" : mine ? "danger" : "warning"}>{correct ? "Correct" : mine ? "Not quite" : "Skipped"}</StatusChip>
              {!correct && mine && <span className="text-gray-800">You chose {mine}.</span>}
              <span className="text-gray-900">Answer: <strong>{q.correct_label}. {right?.text}</strong></span>
            </p>
            <p className="mt-1 text-sm text-gray-800">{q.explanation}</p>
            {q.source && <p className="mt-1 text-xs text-gray-600">From {sourceLabel(q.source)}</p>}
          </section>
        );
      })}
      <div className="flex gap-2">
        <Button label="Practise again" color="info" onClick={() => { setPhase("setup"); setQuiz(null); }} />
      </div>
    </div>
  );
}

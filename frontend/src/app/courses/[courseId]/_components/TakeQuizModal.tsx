"use client";

import { useState, useEffect } from "react";
import CardBoxModal from "../../../_components/CardBox/Modal";
import Button from "../../../_components/Button";
import { mdiCheckCircle, mdiClockOutline } from "@mdi/js";
import { submitQuiz, fetchQuizById, Quiz, QuizQuestion, QuizOption, QuizSubmission } from "@/lib/api";
import { ApiError } from "@/lib/api";

interface TakeQuizModalProps {
  isActive: boolean;
  quiz: Quiz;
  onClose: () => void;
  onSuccess: () => void;
}

export default function TakeQuizModal({
  isActive,
  quiz,
  onClose,
  onSuccess,
}: TakeQuizModalProps) {
  const [quizDetails, setQuizDetails] = useState<Quiz | null>(null);
  const [answers, setAnswers] = useState<{ [questionId: number]: number }>({});
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [timeRemaining, setTimeRemaining] = useState<number | null>(null);
  const [startTime] = useState<Date>(new Date());

  useEffect(() => {
    if (isActive && quiz) {
      loadQuizDetails();
    }
  }, [isActive, quiz]);

  useEffect(() => {
    if (quizDetails && quizDetails.time_limit_minutes && isActive) {
      const limitMs = quizDetails.time_limit_minutes * 60 * 1000;
      setTimeRemaining(limitMs);

      const interval = setInterval(() => {
        setTimeRemaining((prev) => {
          if (prev === null || prev <= 1000) {
            clearInterval(interval);
            handleAutoSubmit();
            return 0;
          }
          return prev - 1000;
        });
      }, 1000);

      return () => clearInterval(interval);
    }
  }, [quizDetails, isActive]);

  const loadQuizDetails = async () => {
    try {
      const details = await fetchQuizById(quiz.id, false); // Don't include correct answers
      setQuizDetails(details);
    } catch (err) {
      console.error("Failed to load quiz details:", err);
      setError(err instanceof ApiError ? err.message : "Failed to load quiz");
    }
  };

  const handleAnswerChange = (questionId: number, optionId: number) => {
    setAnswers((prev) => ({
      ...prev,
      [questionId]: optionId,
    }));
  };

  const handleAutoSubmit = async () => {
    if (submitting) return;
    await handleSubmit(true);
  };

  const handleSubmit = async (autoSubmit: boolean = false) => {
    if (!quizDetails) return;

    // Check if all questions are answered
    const unansweredQuestions = quizDetails.questions?.filter(
      (q) => !answers[q.id]
    );

    if (unansweredQuestions && unansweredQuestions.length > 0 && !autoSubmit) {
      setError(`Please answer all questions. ${unansweredQuestions.length} question(s) remaining.`);
      return;
    }

    try {
      setSubmitting(true);
      setError(null);

      const timeTaken = Math.round((new Date().getTime() - startTime.getTime()) / 1000 / 60);

      await submitQuiz({
        quiz_id: quizDetails.id, // FIX: Use quizDetails.id instead of quiz.id
        answers: Object.entries(answers).map(([questionId, optionId]) => ({
          question_id: parseInt(questionId),
          selected_option_id: optionId,
        })),
        time_taken_minutes: timeTaken,
      });

      onSuccess();
      onClose();
    } catch (err) {
      console.error("Failed to submit quiz:", err);
      setError(err instanceof ApiError ? err.message : "Failed to submit quiz");
    } finally {
      setSubmitting(false);
    }
  };

  const formatTime = (ms: number) => {
    const minutes = Math.floor(ms / 60000);
    const seconds = Math.floor((ms % 60000) / 1000);
    return `${minutes}:${seconds.toString().padStart(2, "0")}`;
  };

  const isLocked = quiz.lock_after_deadline && new Date(quiz.deadline) < new Date();
  const allAnswered = quizDetails?.questions?.every((q) => answers[q.id]) ?? false;

  return (
    <CardBoxModal
      title="Take Quiz"
      buttonColor="success"
      buttonLabel={submitting ? "Submitting..." : "Submit Quiz"}
      isActive={isActive}
      onConfirm={() => handleSubmit(false)}
      onCancel={onClose}
    >
      {error && (
        <div className="mb-4 p-3 bg-red-100 text-red-700 rounded-md dark:bg-red-900/20 dark:text-red-400">
          {error}
        </div>
      )}

      {isLocked && (
        <div className="mb-4 p-3 bg-yellow-100 text-yellow-700 rounded-md dark:bg-yellow-900/20 dark:text-yellow-400">
          This quiz is locked. The deadline has passed and submissions are no longer accepted.
        </div>
      )}

      <div className="mb-3">
        <h3 className="text-base font-semibold mb-1">{quiz.title}</h3>
        {quiz.description && (
          <p className="text-xs text-gray-600 dark:text-slate-400 mb-1">{quiz.description}</p>
        )}
        <div className="flex items-center space-x-3 text-xs text-gray-500 dark:text-slate-400">
          <span>Deadline: {new Date(quiz.deadline).toLocaleString()}</span>
          <span>Total Marks: {quiz.total_marks}</span>
          {quiz.time_limit_minutes && (
            <span>Time Limit: {quiz.time_limit_minutes} minutes</span>
          )}
        </div>
        {timeRemaining !== null && (
          <div className="mt-1 p-1.5 bg-blue-50 dark:bg-blue-900/20 rounded">
            <div className="flex items-center space-x-2">
              <span className="text-sm text-blue-600 dark:text-blue-400">⏰</span>
              <span className="text-sm font-semibold text-blue-600 dark:text-blue-400">
                Time Remaining: {formatTime(timeRemaining)}
              </span>
            </div>
          </div>
        )}
      </div>

      <div className="max-h-[calc(100vh-250px)] overflow-y-auto space-y-4">
        {quizDetails?.questions?.map((question: QuizQuestion, index: number) => (
          <div
            key={question.id}
            className="p-3 border rounded-lg dark:border-slate-700"
          >
            <div className="flex items-start justify-between mb-2">
              <h4 className="text-sm font-semibold">
                Question {index + 1} {question.marks && `(${question.marks} marks)`}
              </h4>
              {answers[question.id] && (
                <span className="text-xs text-green-600 dark:text-green-400">✓ Answered</span>
              )}
            </div>
            <p className="mb-3 text-sm text-gray-700 dark:text-slate-300">{question.question_text}</p>
            <div className="space-y-1.5">
              {question.options?.map((option: QuizOption) => (
                <label
                  key={option.id}
                  className={`flex items-center p-2 border rounded cursor-pointer transition-colors ${
                    answers[question.id] === option.id
                      ? "border-blue-500 bg-blue-50 dark:bg-blue-900/20"
                      : "border-gray-300 dark:border-slate-600 hover:border-blue-300"
                  }`}
                >
                  <input
                    type="radio"
                    name={`question-${question.id}`}
                    value={option.id}
                    checked={answers[question.id] === option.id}
                    onChange={() => handleAnswerChange(question.id, option.id)}
                    className="mr-2"
                    disabled={isLocked || submitting}
                  />
                  <span className="flex-1 text-sm">{option.option_text}</span>
                </label>
              ))}
            </div>
          </div>
        ))}
      </div>

      <div className="mt-4 p-3 bg-gray-50 dark:bg-slate-800 rounded">
        <div className="flex items-center justify-between text-sm">
          <span>
            Answered: {Object.keys(answers).length} / {quizDetails?.questions?.length || 0}
          </span>
          {!allAnswered && (
            <span className="text-orange-600 dark:text-orange-400">
              Please answer all questions
            </span>
          )}
        </div>
      </div>
    </CardBoxModal>
  );
}


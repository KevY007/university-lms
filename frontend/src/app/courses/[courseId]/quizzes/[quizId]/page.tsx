"use client";

import { mdiArrowLeft, mdiHelpCircle, mdiCheckCircle, mdiChevronDown, mdiChevronUp } from "@mdi/js";
import SectionMain from "../../../../_components/Section/Main";
import SectionTitleLineWithButton from "../../../../_components/Section/TitleLineWithButton";
import CardBox from "../../../../_components/CardBox";
import Button from "../../../../_components/Button";
import Icon from "../../../../_components/Icon";
import { useEffect, useState } from "react";
import { useParams, useRouter } from "next/navigation";
import {
  fetchCourseById,
  fetchQuizById,
  fetchQuizSubmissions,
  getStudentSubmissionForQuiz,
  gradeQuizSubmission,
  Quiz,
  QuizSubmission,
  User,
  fetchUser,
  Course,
  RegisteredCourse,
  fetchCourseStudents,
  GradeQuizSubmissionRequest,
} from "@/lib/api";
import { ApiError } from "@/lib/api";
import TakeQuizModal from "../../_components/TakeQuizModal";

export default function QuizDetailPage() {
  const params = useParams();
  const router = useRouter();
  const courseId = parseInt(params.courseId as string);
  const quizId = parseInt(params.quizId as string);

  const [quiz, setQuiz] = useState<Quiz | null>(null);
  const [course, setCourse] = useState<Course | null>(null);
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);
  const [isEnrolled, setIsEnrolled] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [studentSubmission, setStudentSubmission] = useState<QuizSubmission | null>(null);
  const [allSubmissions, setAllSubmissions] = useState<QuizSubmission[]>([]);
  const [enrolledStudents, setEnrolledStudents] = useState<RegisteredCourse[]>([]);
  const [isTakeQuizModalActive, setIsTakeQuizModalActive] = useState(false);
  const [gradingSubmissions, setGradingSubmissions] = useState<{ [submissionId: number]: boolean }>({});
  const [gradeInputs, setGradeInputs] = useState<{ [submissionId: number]: { total_score: string; feedback: string } }>({});
  const [expandedSubmissions, setExpandedSubmissions] = useState<{ [submissionId: number]: boolean }>({});
  const [expandedAnswers, setExpandedAnswers] = useState<{ [submissionId: number]: boolean }>({});
  const [showQuestions, setShowQuestions] = useState(false);

  useEffect(() => {
    const loadData = async () => {
      try {
        setLoading(true);
        setError(null);

        const userData = await fetchUser();
        setUser(userData);

        // Fetch quiz with correct answers if user is faculty or admin
        const includeCorrectAnswers = userData.role === "Faculty" || userData.role === "Admin";

        const [courseData, quizData] = await Promise.all([
          fetchCourseById(courseId),
          fetchQuizById(quizId, includeCorrectAnswers),
        ]);
        setCourse(courseData);
        setQuiz(quizData);

        // Check enrollment for students
        if (userData.role === "Student") {
          const { fetchMyCourses } = await import("@/lib/api");
          const myCourses = await fetchMyCourses(1, 100);
          const enrolled = myCourses.some((rc) => rc.course_id === courseId);
          setIsEnrolled(enrolled);
        } else {
          // Faculty/Admin are "enrolled" for UI purposes
          setIsEnrolled(true);
        }

        if (userData.role === "Faculty") {
          if (courseData.instructor_id !== userData.id) {
            setError("You are not the instructor of this course");
            setLoading(false);
            return;
          }
        } else if (userData.role === "Admin") {
          // Admin can view all
        } else if (userData.role !== "Student") {
          setError("You don't have permission to view this quiz");
          setLoading(false);
          return;
        }

        // Only load student submission if enrolled
        if (userData.role === "Student" && isEnrolled) {
          try {
            const submission = await getStudentSubmissionForQuiz(quizId, userData.id);
            setStudentSubmission(submission);
          } catch (err) {
            setStudentSubmission(null);
          }
        }

        if (userData.role === "Faculty") {
          // Load all submissions
          const submissions = await fetchQuizSubmissions(quizId, 1, 100);
          setAllSubmissions(submissions);

          // Load enrolled students
          const students = await fetchCourseStudents(courseId, 1, 100);
          setEnrolledStudents(students);
        } else if (userData.role === "Admin") {
          // Load all submissions
          const submissions = await fetchQuizSubmissions(quizId, 1, 100);
          setAllSubmissions(submissions);

          // Load enrolled students
          const students = await fetchCourseStudents(courseId, 1, 100);
          setEnrolledStudents(students);
        }
      } catch (err) {
        console.error("Failed to load quiz data:", err);
        setError(err instanceof ApiError ? err.message : "Failed to load quiz data");
      } finally {
        setLoading(false);
      }
    };

    if (courseId && quizId) {
      loadData();
    }
  }, [courseId, quizId]);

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
    if (num % 1 === 0) return num.toString();
    return num.toFixed(2);
  };

  const formatSubmissionTiming = (submissionTime: string, deadline: string) => {
    const submission = new Date(submissionTime);
    const deadlineDate = new Date(deadline);
    const diffMs = submission.getTime() - deadlineDate.getTime();
    
    if (diffMs === 0) return null;
    
    const isLate = diffMs > 0;
    const absDiffMs = Math.abs(diffMs);
    const diffDays = Math.floor(absDiffMs / (1000 * 60 * 60 * 24));
    const diffHours = Math.floor((absDiffMs % (1000 * 60 * 60 * 24)) / (1000 * 60 * 60));
    const diffMinutes = Math.floor((absDiffMs % (1000 * 60 * 60)) / (1000 * 60));
    
    let timingText = isLate ? "Late: " : "Early: ";
    if (diffDays > 0) {
      timingText += `${diffDays} day(s)`;
    } else if (diffHours > 0) {
      timingText += `${diffHours} hour(s)`;
    } else {
      timingText += `${diffMinutes} minute(s)`;
    }
    
    return {
      text: timingText,
      isLate,
    };
  };

  const handleGradeSubmission = async (submissionId: number) => {
    if (!quiz) return;
    
    const gradeInput = gradeInputs[submissionId];
    if (!gradeInput || !gradeInput.total_score) {
      alert("Please enter a score");
      return;
    }

    const scoreNum = parseFloat(gradeInput.total_score);
    const maxMarks = typeof quiz.total_marks === "string" ? parseFloat(quiz.total_marks) : quiz.total_marks;
    if (isNaN(scoreNum) || scoreNum < 0 || scoreNum > maxMarks) {
      alert(`Score must be between 0 and ${maxMarks}`);
      return;
    }

    try {
      setGradingSubmissions((prev) => ({ ...prev, [submissionId]: true }));
      
      const gradeData: GradeQuizSubmissionRequest = {
        total_score: gradeInput.total_score,
        feedback: gradeInput.feedback || undefined,
      };

      const updatedSubmission = await gradeQuizSubmission(submissionId, gradeData);
      
      // Update the submission in the list, preserving the answers field if it exists
      setAllSubmissions((prev) =>
        prev.map((s) => {
          if (s.id === submissionId) {
            // Preserve the answers field from the original submission if the updated one doesn't have it or is empty
            // The grading API might not return the full answers array, so we preserve the original
            const preservedAnswers = (updatedSubmission.answers && updatedSubmission.answers.length > 0) 
              ? updatedSubmission.answers 
              : (s.answers && s.answers.length > 0 ? s.answers : []);
            return {
              ...updatedSubmission,
              answers: preservedAnswers,
            };
          }
          return s;
        })
      );
      
      // Also update studentSubmission if it's the same submission
      if (studentSubmission && studentSubmission.id === submissionId) {
        setStudentSubmission((prev) => {
          if (!prev) return prev;
          const preservedAnswers = (updatedSubmission.answers && updatedSubmission.answers.length > 0) 
            ? updatedSubmission.answers 
            : (prev.answers && prev.answers.length > 0 ? prev.answers : []);
          return {
            ...updatedSubmission,
            answers: preservedAnswers,
          };
        });
      }

      // Clear the input
      setGradeInputs((prev) => {
        const newInputs = { ...prev };
        delete newInputs[submissionId];
        return newInputs;
      });
    } catch (err) {
      console.error("Failed to grade submission:", err);
      alert(err instanceof ApiError ? err.message : "Failed to grade submission");
    } finally {
      setGradingSubmissions((prev) => ({ ...prev, [submissionId]: false }));
    }
  };

  if (loading) {
    return (
      <SectionMain>
        <div className="flex items-center justify-center h-64">
          <div className="text-lg">Loading...</div>
        </div>
      </SectionMain>
    );
  }

  if (error || !quiz || !course || !user) {
    return (
      <SectionMain>
        <div className="flex items-center justify-center h-64">
          <div className="text-lg text-red-600">{error || "Failed to load quiz data"}</div>
        </div>
      </SectionMain>
    );
  }

  const isPastDeadline = new Date(quiz.deadline) < new Date();
  const isLocked = quiz.lock_after_deadline && isPastDeadline;

  return (
    <SectionMain>
      <SectionTitleLineWithButton icon={mdiHelpCircle} title={quiz.title} main>
        <Button
          icon={mdiArrowLeft}
          label="Back to Course"
          color="info"
          roundedFull
          small
          onClick={() => router.push(`/courses/${courseId}`)}
        />
      </SectionTitleLineWithButton>

      <CardBox className="mb-4">
        <div className="space-y-4">
          <div>
            <h3 className="font-semibold text-lg mb-2">Description</h3>
            <p className="text-gray-600 dark:text-slate-400">
              {quiz.description || "No description provided."}
            </p>
          </div>

          <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
            <div>
              <span className="text-sm text-gray-500 dark:text-slate-400">Deadline:</span>
              <p className="font-semibold">{formatDateTime(quiz.deadline)}</p>
            </div>
            <div>
              <span className="text-sm text-gray-500 dark:text-slate-400">Total Marks:</span>
              <p className="font-semibold">{formatMarks(quiz.total_marks)}</p>
            </div>
            {quiz.time_limit_minutes && (
              <div>
                <span className="text-sm text-gray-500 dark:text-slate-400">Time Limit:</span>
                <p className="font-semibold">{quiz.time_limit_minutes} minutes</p>
              </div>
            )}
            <div>
              <span className="text-sm text-gray-500 dark:text-slate-400">Status:</span>
              <p className="font-semibold">
                {isLocked ? (
                  <span className="text-red-600">Locked</span>
                ) : isPastDeadline ? (
                  <span className="text-orange-600">Past Deadline</span>
                ) : (
                  <span className="text-green-600">Open</span>
                )}
              </p>
            </div>
          </div>
        </div>
      </CardBox>

      {(user.role === "Faculty" || user.role === "Admin") && (
        <CardBox className="mb-4">
          <div className="space-y-4">
            <button
              onClick={() => setShowQuestions(!showQuestions)}
              className="flex items-center justify-between w-full text-left hover:opacity-70 transition-opacity"
            >
              <div className="flex items-center space-x-2">
                <Icon
                  path={showQuestions ? mdiChevronDown : mdiChevronUp}
                  size={1}
                  className="text-gray-500"
                />
                <h3 className="font-semibold text-lg">Quiz Questions & Answers</h3>
              </div>
              <span className="text-sm text-gray-500 dark:text-slate-400">
                {showQuestions ? "Hide" : "Show"} ({quiz.questions?.length || 0} questions)
              </span>
            </button>
            
            {showQuestions && (
              <div className="space-y-4 mt-4">
                {quiz.questions && quiz.questions.length > 0 ? (
                  quiz.questions.map((question, index) => {
                    const correctOption = question.options?.find((o) => o.is_correct);
                    return (
                      <div
                        key={question.id}
                        className="p-4 border rounded-lg dark:border-slate-700 bg-gray-50 dark:bg-slate-900"
                      >
                        <p className="font-semibold mb-3">
                          Question {index + 1}: {question.question_text}
                        </p>
                        <p className="text-sm text-gray-500 dark:text-slate-400 mb-2">
                          Marks: {formatMarks(question.marks)}
                        </p>
                        <div className="space-y-2 ml-4">
                          {question.options?.map((option) => {
                            const isCorrect = option.is_correct;
                            return (
                              <div
                                key={option.id}
                                className={`p-2 rounded ${
                                  isCorrect
                                    ? "bg-green-50 dark:bg-green-900/20 border-2 border-green-500 dark:border-green-600"
                                    : "border border-gray-200 dark:border-slate-700"
                                }`}
                              >
                                <span className={isCorrect ? "text-green-600 dark:text-green-400 font-semibold" : ""}>
                                  {option.option_text}
                                  {isCorrect && " ✓"}
                                </span>
                              </div>
                            );
                          })}
                        </div>
                      </div>
                    );
                  })
                ) : (
                  <p className="text-gray-500 dark:text-slate-400">No questions available.</p>
                )}
              </div>
            )}
          </div>
        </CardBox>
      )}

      {user.role === "Student" && (
        <CardBox>
          <h3 className="font-semibold text-lg mb-4">My Submission</h3>
          {studentSubmission ? (
            <div className="space-y-4">
              <div className="p-4 bg-green-50 dark:bg-green-900/20 rounded-lg border-2 border-green-200 dark:border-green-800">
                <div className="flex items-center space-x-2 mb-2">
                  <span className="text-green-600 text-xl">✓</span>
                  <span className="font-semibold text-lg">Submitted</span>
                </div>
                <div className="flex flex-wrap items-center gap-2">
                  <p className="text-sm text-gray-600 dark:text-slate-400 flex-1 min-w-0">
                    Submitted on: {formatDateTime(studentSubmission.submission_time)}
                  </p>
                  {(() => {
                    const timing = formatSubmissionTiming(studentSubmission.submission_time, quiz.deadline);
                    if (!timing) return null;
                    return (
                      <span className={`px-2 py-1 text-xs rounded shrink-0 whitespace-nowrap ${
                        timing.isLate
                          ? "bg-red-100 text-red-800 dark:bg-red-900 dark:text-red-200"
                          : "bg-green-100 text-green-800 dark:bg-green-900 dark:text-green-200"
                      }`}>
                        {timing.text}
                      </span>
                    );
                  })()}
                </div>
                <p className="text-xs text-gray-500 dark:text-slate-500 mt-1">
                  Note: You cannot resubmit quizzes. Your submission is final.
                </p>
              </div>

              {studentSubmission.total_score !== null && (
                <div className="p-4 bg-blue-50 dark:bg-blue-900/20 rounded-lg">
                  <div className="flex items-center justify-between">
                    <span className="font-semibold">Score:</span>
                    <span className="text-xl font-bold text-blue-600">
                      {formatMarks(studentSubmission.total_score)} / {formatMarks(quiz.total_marks)}
                    </span>
                  </div>
                </div>
              )}

              {studentSubmission.answers && studentSubmission.answers.length > 0 && (
                <div className="space-y-4">
                  <h4 className="font-semibold">Your Answers:</h4>
                  {studentSubmission.answers.map((answer, index) => {
                    const question = quiz.questions?.find((q) => q.id === answer.question_id);
                    const selectedOption = question?.options?.find((o) => o.id === answer.selected_option_id);
                    const isCorrect = answer.is_correct === true;
                    const correctOption = question?.options?.find((o) => o.is_correct === true);
                    
                    return (
                      <div 
                        key={answer.id || `student-answer-${answer.question_id}-${index}`} 
                        className={`p-4 border rounded-lg ${
                          isCorrect
                            ? "bg-green-50 border-green-200 dark:bg-green-900/20 dark:border-green-800"
                            : "bg-red-50 border-red-200 dark:bg-red-900/20 dark:border-red-800"
                        }`}
                      >
                        <div className="flex flex-wrap items-start gap-2 mb-2">
                          <p className="font-semibold flex-1 min-w-0">
                            Question {index + 1}: {question?.question_text}
                          </p>
                          <span className={`px-2 py-1 text-xs rounded shrink-0 whitespace-nowrap ${
                            isCorrect
                              ? "bg-green-100 text-green-800 dark:bg-green-900 dark:text-green-200"
                              : "bg-red-100 text-red-800 dark:bg-red-900 dark:text-red-200"
                          }`}>
                            {isCorrect ? "✓ Correct" : "✗ Incorrect"}
                          </span>
                        </div>
                        <div className="space-y-2">
                          <div className="text-sm">
                            <span className="font-medium">Your Answer:</span> {selectedOption?.option_text || "Unknown option"}
                          </div>
                          {!isCorrect && correctOption && (
                            <div className="text-sm text-green-700 dark:text-green-300">
                              <span className="font-medium">Correct Answer:</span> {correctOption.option_text}
                            </div>
                          )}
                          {answer.marks_earned !== null && answer.marks_earned !== undefined && (
                            <div className="text-sm text-gray-600 dark:text-slate-400">
                              Marks: {answer.marks_earned} / {question?.marks || 0}
                            </div>
                          )}
                        </div>
                      </div>
                    );
                  })}
                </div>
              )}
            </div>
          ) : (
            <div className="space-y-4">
              <div className="p-4 bg-yellow-50 dark:bg-yellow-900/20 rounded-lg border-2 border-yellow-200 dark:border-yellow-800">
                <div className="flex items-center space-x-2 mb-2">
                  <span className="text-yellow-600 text-xl">⚠</span>
                  <span className="font-semibold text-lg">Not Taken Yet</span>
                </div>
                {isEnrolled ? (
                  <>
                    <p className="text-yellow-800 dark:text-yellow-200">
                      You haven't taken this quiz yet.
                    </p>
                    {isLocked && (
                      <p className="text-sm text-red-600 dark:text-red-400 mt-2 font-semibold">
                        This quiz is locked. The deadline has passed and submissions are no longer accepted.
                      </p>
                    )}
                  </>
                ) : (
                  <p className="text-gray-600 dark:text-slate-400">
                    You are not enrolled in this course section. Quizzes are only available for enrolled students.
                  </p>
                )}
              </div>
              {!isLocked && isEnrolled && (
                <div className="flex justify-center">
                  <Button
                    icon={mdiHelpCircle}
                    label="Take Quiz"
                    color="success"
                    onClick={() => setIsTakeQuizModalActive(true)}
                  />
                </div>
              )}
            </div>
          )}
        </CardBox>
      )}

      {(user.role === "Faculty" || user.role === "Admin") && (
        <CardBox>
          <h3 className="font-semibold text-lg mb-4">Student Submissions</h3>
          <div className="space-y-3">
            {(() => {
              // Sort: ungraded submissions first, then graded
              const sortedStudents = [...enrolledStudents].sort((a, b) => {
                const submissionA = allSubmissions.find((s) => s.student_id === a.user_id);
                const submissionB = allSubmissions.find((s) => s.student_id === b.user_id);
                const gradedA = submissionA?.total_score !== null;
                const gradedB = submissionB?.total_score !== null;
                if (gradedA === gradedB) return 0;
                return gradedA ? 1 : -1; // Ungraded first
              });
              
              return sortedStudents.map((registration) => {
                const submission = allSubmissions.find((s) => s.student_id === registration.user_id);
                const isGraded = submission?.total_score !== null;
                const isExpanded = expandedSubmissions[submission?.id || 0] ?? !isGraded; // Default: expanded if ungraded, collapsed if graded
                const isAnswersExpanded = expandedAnswers[submission?.id || 0] ?? false; // Default: collapsed
                
                return (
                  <div
                    key={registration.id}
                    className="p-4 border rounded-lg dark:border-slate-700"
                  >
                    <div className="flex flex-wrap items-start gap-2 mb-2">
                      <div className="flex items-center gap-2 flex-1 min-w-0">
                        <button
                          onClick={() => {
                            if (submission) {
                              setExpandedSubmissions((prev) => ({
                                ...prev,
                                [submission.id]: !isExpanded,
                              }));
                            }
                          }}
                          className="flex items-center gap-2 hover:opacity-70 min-w-0"
                          disabled={!submission}
                        >
                          {submission && (
                            <Icon
                              path={isExpanded ? mdiChevronUp : mdiChevronDown}
                              size={20}
                              className="text-gray-500 shrink-0"
                            />
                          )}
                          <div className="min-w-0">
                            <h4 className="font-semibold truncate">
                              {registration.user?.first_name} {registration.user?.last_name}
                            </h4>
                            <p className="text-sm text-gray-500 dark:text-slate-400 truncate">
                              {registration.user?.email}
                            </p>
                          </div>
                        </button>
                      </div>
                      {submission ? (
                        <div className="flex items-center gap-1.5 shrink-0 flex-wrap">
                          <span className="px-2 py-1 text-xs bg-green-100 text-green-800 dark:bg-green-900 dark:text-green-200 rounded whitespace-nowrap">
                            Submitted
                          </span>
                          {submission.total_score !== null && (
                            <span className="font-semibold text-sm whitespace-nowrap">
                              {formatMarks(submission.total_score)} / {formatMarks(quiz.total_marks)}
                            </span>
                          )}
                        </div>
                      ) : (
                        <span className="px-2 py-1 text-xs bg-red-100 text-red-800 dark:bg-red-900 dark:text-red-200 rounded">
                          Not Submitted
                        </span>
                      )}
                    </div>

                    {submission && isExpanded && (
                      <div className="mt-3 space-y-3">
                      <div className="flex items-center justify-between">
                        <p className="text-sm text-gray-600 dark:text-slate-400">
                          Submitted: {formatDateTime(submission.submission_time)}
                        </p>
                        {(() => {
                          const submissionTime = new Date(submission.submission_time);
                          const deadline = new Date(quiz.deadline);
                          if (submissionTime > deadline) {
                            const diffMs = submissionTime.getTime() - deadline.getTime();
                            const diffDays = Math.floor(diffMs / (1000 * 60 * 60 * 24));
                            const diffHours = Math.floor((diffMs % (1000 * 60 * 60 * 24)) / (1000 * 60 * 60));
                            const diffMinutes = Math.floor((diffMs % (1000 * 60 * 60)) / (1000 * 60));
                            
                            let lateText = "Late: ";
                            if (diffDays > 0) {
                              lateText += `${diffDays} day(s)`;
                            } else if (diffHours > 0) {
                              lateText += `${diffHours} hour(s)`;
                            } else {
                              lateText += `${diffMinutes} minute(s)`;
                            }
                            
                            return (
                              <span className="px-2 py-1 text-xs bg-red-100 text-red-800 dark:bg-red-900 dark:text-red-200 rounded">
                                {lateText}
                              </span>
                            );
                          }
                          return null;
                        })()}
                      </div>

                      {/* Quiz Answers Section - Collapsed by default */}
                      {submission.answers && submission.answers.length > 0 && (
                        <div className="mt-3">
                          <button
                            onClick={() => {
                              setExpandedAnswers((prev) => ({
                                ...prev,
                                [submission.id]: !isAnswersExpanded,
                              }));
                            }}
                            className="flex items-center space-x-2 text-sm font-semibold text-blue-600 hover:text-blue-800 dark:text-blue-400 dark:hover:text-blue-300"
                          >
                            <Icon
                              path={isAnswersExpanded ? mdiChevronUp : mdiChevronDown}
                              size={16}
                            />
                            <span>View Quiz Answers</span>
                          </button>
                          {isAnswersExpanded && submission.answers && submission.answers.length > 0 && (
                            <div className="mt-2 p-3 bg-gray-50 dark:bg-slate-800 rounded-lg space-y-3">
                              {submission.answers.map((answer, index) => {
                                const question = quiz.questions?.find((q) => q.id === answer.question_id);
                                const selectedOption = question?.options?.find((o) => o.id === answer.selected_option_id);
                                const isCorrect = answer.is_correct === true; // Explicitly check for true
                                
                                return (
                                  <div
                                    key={answer.id || `answer-${submission.id}-${answer.question_id}-${index}`}
                                    className={`p-3 border rounded ${
                                      isCorrect
                                        ? "bg-green-50 border-green-200 dark:bg-green-900/20 dark:border-green-800"
                                        : "bg-red-50 border-red-200 dark:bg-red-900/20 dark:border-red-800"
                                    }`}
                                  >
                                    <div className="flex items-center justify-between mb-2">
                                      <p className="font-semibold">
                                        Question {index + 1}: {question?.question_text}
                                      </p>
                                      <span className={`px-2 py-1 text-xs rounded ${
                                        isCorrect
                                          ? "bg-green-100 text-green-800 dark:bg-green-900 dark:text-green-200"
                                          : "bg-red-100 text-red-800 dark:bg-red-900 dark:text-red-200"
                                      }`}>
                                        {isCorrect ? "Correct" : "Incorrect"}
                                      </span>
                                    </div>
                                    <div className="space-y-1">
                                      <div className="text-sm">
                                        <span className="font-medium">Selected:</span> {selectedOption?.option_text || "Unknown option"}
                                      </div>
                                      {answer.marks_earned !== null && answer.marks_earned !== undefined && (
                                        <div className="text-sm text-gray-600 dark:text-slate-400">
                                          Marks: {formatMarks(answer.marks_earned)} / {formatMarks(question?.marks || 0)}
                                        </div>
                                      )}
                                    </div>
                                  </div>
                                );
                              })}
                            </div>
                          )}
                        </div>
                      )}
                      
                      {submission.total_score !== null ? (
                        <div className="p-3 bg-blue-50 dark:bg-blue-900/20 rounded-lg">
                          <div className="flex items-center justify-between mb-1">
                            <span className="font-semibold">Score:</span>
                            <span className="text-lg font-bold text-blue-600">
                              {formatMarks(submission.total_score)} / {formatMarks(quiz.total_marks)}
                            </span>
                          </div>
                          {submission.feedback && (
                            <p className="text-sm text-gray-600 dark:text-slate-400 mt-2">
                              Feedback: {submission.feedback}
                            </p>
                          )}
                          <div className="mt-3 pt-3 border-t border-blue-200 dark:border-blue-800">
                            <p className="text-xs text-gray-600 dark:text-slate-400 mb-2">Update Score:</p>
                            <div className="space-y-2">
                              <div>
                                <label className="block text-sm font-medium mb-1">
                                  Score (out of {formatMarks(quiz.total_marks)}):
                                </label>
                                <input
                                  type="number"
                                  min="0"
                                  max={parseFloat(quiz.total_marks.toString())}
                                  step="0.1"
                                  className="w-full px-3 py-2 border rounded-lg dark:bg-slate-700 dark:border-slate-600"
                                  placeholder="Enter score"
                                  defaultValue={submission.total_score || ""}
                                  onChange={(e) =>
                                    setGradeInputs((prev) => ({
                                      ...prev,
                                      [submission.id]: {
                                        ...prev[submission.id],
                                        total_score: e.target.value,
                                      },
                                    }))
                                  }
                                />
                              </div>
                              <div>
                                <label className="block text-sm font-medium mb-1">Feedback (optional):</label>
                                <textarea
                                  className="w-full px-3 py-2 border rounded-lg dark:bg-slate-700 dark:border-slate-600"
                                  rows={3}
                                  placeholder="Enter feedback"
                                  defaultValue={submission.feedback || ""}
                                  onChange={(e) =>
                                    setGradeInputs((prev) => ({
                                      ...prev,
                                      [submission.id]: {
                                        ...prev[submission.id],
                                        feedback: e.target.value,
                                      },
                                    }))
                                  }
                                />
                              </div>
                              <Button
                                label={gradingSubmissions[submission.id] ? "Updating..." : "Update Score"}
                                color="success"
                                small
                                disabled={gradingSubmissions[submission.id]}
                                onClick={() => handleGradeSubmission(submission.id)}
                              />
                            </div>
                          </div>
                        </div>
                      ) : (
                        <div className="p-3 bg-yellow-50 dark:bg-yellow-900/20 rounded-lg border border-yellow-200 dark:border-yellow-800">
                          <p className="text-sm font-semibold text-yellow-800 dark:text-yellow-200 mb-2">
                            Not Graded Yet
                          </p>
                          <div className="space-y-2">
                            <div>
                              <label className="block text-sm font-medium mb-1">
                                Score (out of {formatMarks(quiz.total_marks)}):
                              </label>
                              <input
                                type="number"
                                min="0"
                                max={parseFloat(quiz.total_marks.toString())}
                                step="0.1"
                                className="w-full px-3 py-2 border rounded-lg dark:bg-slate-700 dark:border-slate-600"
                                placeholder="Enter score"
                                value={gradeInputs[submission.id]?.total_score || ""}
                                onChange={(e) =>
                                  setGradeInputs((prev) => ({
                                    ...prev,
                                    [submission.id]: {
                                      ...prev[submission.id],
                                      total_score: e.target.value,
                                    },
                                  }))
                                }
                              />
                            </div>
                            <div>
                              <label className="block text-sm font-medium mb-1">Feedback (optional):</label>
                              <textarea
                                className="w-full px-3 py-2 border rounded-lg dark:bg-slate-700 dark:border-slate-600"
                                rows={3}
                                placeholder="Enter feedback"
                                value={gradeInputs[submission.id]?.feedback || ""}
                                onChange={(e) =>
                                  setGradeInputs((prev) => ({
                                    ...prev,
                                    [submission.id]: {
                                      ...prev[submission.id],
                                      feedback: e.target.value,
                                    },
                                  }))
                                }
                              />
                            </div>
                            <Button
                              label={gradingSubmissions[submission.id] ? "Grading..." : "Submit Grade"}
                              color="success"
                              small
                              disabled={gradingSubmissions[submission.id]}
                              onClick={() => handleGradeSubmission(submission.id)}
                            />
                          </div>
                        </div>
                      )}
                    </div>
                    )}
                  </div>
                );
              });
            })()}
          </div>
        </CardBox>
      )}

      {user.role === "Student" && quiz && (
        <TakeQuizModal
          isActive={isTakeQuizModalActive}
          quiz={quiz}
          onClose={() => setIsTakeQuizModalActive(false)}
          onSuccess={async () => {
            setIsTakeQuizModalActive(false);
            // Reload submission
            try {
              const submission = await getStudentSubmissionForQuiz(quizId, user.id);
              setStudentSubmission(submission);
            } catch (err) {
              setStudentSubmission(null);
            }
          }}
        />
      )}
    </SectionMain>
  );
}


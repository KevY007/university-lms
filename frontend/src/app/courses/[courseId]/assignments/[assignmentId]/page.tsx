"use client";

import { mdiArrowLeft, mdiDownload, mdiFileDocument, mdiCheckCircle, mdiClockOutline, mdiChevronDown, mdiChevronUp, mdiFingerprint, mdiDelete } from "@mdi/js";
import SectionMain from "../../../../_components/Section/Main";
import SectionTitleLineWithButton from "../../../../_components/Section/TitleLineWithButton";
import CardBox from "../../../../_components/CardBox";
import Button from "../../../../_components/Button";
import Icon from "../../../../_components/Icon";
import { useEffect, useState } from "react";
import { useParams, useRouter } from "next/navigation";
import {
  fetchCourseById,
  fetchAssignmentById,
  fetchAssignmentSubmissions,
  getStudentSubmissionForAssignment,
  gradeAssignmentSubmission,
  Assignment,
  AssignmentSubmission,
  User,
  fetchUser,
  Course,
  RegisteredCourse,
  fetchCourseStudents,
  API_BASE_URL,
  GradeAssignmentSubmissionRequest,
  getForensicReport,
  analyzeSubmission,
  getEnrollmentStatus,
  deleteAssignmentSubmission,
} from "@/lib/api";
import { ApiError } from "@/lib/api";
import SubmitAssignmentModal from "../../_components/SubmitAssignmentModal";

export default function AssignmentDetailPage() {
  const params = useParams();
  const router = useRouter();
  const courseId = parseInt(params.courseId as string);
  const assignmentId = parseInt(params.assignmentId as string);

  const [assignment, setAssignment] = useState<Assignment | null>(null);
  const [course, setCourse] = useState<Course | null>(null);
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);
  const [isEnrolled, setIsEnrolled] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [studentSubmission, setStudentSubmission] = useState<AssignmentSubmission | null>(null);
  const [allSubmissions, setAllSubmissions] = useState<AssignmentSubmission[]>([]);
  const [enrolledStudents, setEnrolledStudents] = useState<RegisteredCourse[]>([]);
  const [gradingSubmissions, setGradingSubmissions] = useState<{ [submissionId: number]: boolean }>({});
  const [gradeInputs, setGradeInputs] = useState<{ [submissionId: number]: { grade: string; feedback: string } }>({});
  const [isSubmitModalActive, setIsSubmitModalActive] = useState(false);
  const [expandedSubmissions, setExpandedSubmissions] = useState<{ [submissionId: number]: boolean }>({});
  const [analyzingAll, setAnalyzingAll] = useState(false);

  useEffect(() => {
    const loadData = async () => {
      try {
        setLoading(true);
        setError(null);

        const userData = await fetchUser();
        setUser(userData);

        const [courseData, assignmentData] = await Promise.all([
          fetchCourseById(courseId),
          fetchAssignmentById(assignmentId),
        ]);
        setCourse(courseData);
        setAssignment(assignmentData);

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
          setError("You don't have permission to view this assignment");
          setLoading(false);
          return;
        }

        // Only load student submission if enrolled
        if (userData.role === "Student" && isEnrolled) {
          try {
            const submission = await getStudentSubmissionForAssignment(assignmentId, userData.id);
            setStudentSubmission(submission);
          } catch (err) {
            setStudentSubmission(null);
          }
        }

        if (userData.role === "Faculty") {
          // Load all submissions
          const submissions = await fetchAssignmentSubmissions(assignmentId, 1, 100);
          setAllSubmissions(submissions);

          // Load enrolled students
          const students = await fetchCourseStudents(courseId, 1, 100);
          setEnrolledStudents(students);
        } else if (userData.role === "Admin") {
          // Load all submissions
          const submissions = await fetchAssignmentSubmissions(assignmentId, 1, 100);
          setAllSubmissions(submissions);

          // Load enrolled students
          const students = await fetchCourseStudents(courseId, 1, 100);
          setEnrolledStudents(students);
        }
      } catch (err) {
        console.error("Failed to load assignment data:", err);
        setError(err instanceof ApiError ? err.message : "Failed to load assignment data");
      } finally {
        setLoading(false);
      }
    };

    if (courseId && assignmentId) {
      loadData();
    }
  }, [courseId, assignmentId]);

  // Poll for forensic analysis progress updates
  useEffect(() => {
    if (!user || !studentSubmission) return;
    
    // Only poll if analysis is in progress
    const isAnalyzing = studentSubmission && 
                       !studentSubmission.forensic_analysis_completed && 
                       (studentSubmission.forensic_progress || 0) < 100;
    
    if (!isAnalyzing) return;

    const pollInterval = setInterval(async () => {
      try {
        const updatedSubmission = await getStudentSubmissionForAssignment(assignmentId, user.id);
        setStudentSubmission(updatedSubmission);
        
        // Stop polling when complete
        if (updatedSubmission && (updatedSubmission.forensic_analysis_completed || updatedSubmission.forensic_progress >= 100)) {
          clearInterval(pollInterval);
        }
      } catch (err) {
        console.error('Failed to poll submission status:', err);
      }
    }, 2000); // Poll every 2 seconds

    return () => clearInterval(pollInterval);
  }, [user, studentSubmission, assignmentId]);

  // Poll for all submissions progress (Faculty/Admin view)
  useEffect(() => {
    if (!user || user.role === 'Student' || !assignment?.requires_handwriting) return;
    
    // Check if any submissions are being analyzed
    const hasAnalyzingSubmissions = allSubmissions.some(
      sub => !sub.forensic_analysis_completed && (sub.forensic_progress || 0) < 100
    );
    
    if (!hasAnalyzingSubmissions) return;

    const pollInterval = setInterval(async () => {
      try {
        const updatedSubmissions = await fetchAssignmentSubmissions(assignmentId, 1, 100);
        setAllSubmissions(updatedSubmissions);
        
        // Stop polling when all are complete
        const stillAnalyzing = updatedSubmissions.some(
          sub => !sub.forensic_analysis_completed && (sub.forensic_progress || 0) < 100
        );
        if (!stillAnalyzing) {
          clearInterval(pollInterval);
        }
      } catch (err) {
        console.error('Failed to poll submissions status:', err);
      }
    }, 2000); // Poll every 2 seconds

    return () => clearInterval(pollInterval);
  }, [user, allSubmissions, assignmentId, assignment]);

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
    if (!assignment) return;
    
    const gradeInput = gradeInputs[submissionId];
    if (!gradeInput || !gradeInput.grade) {
      alert("Please enter a grade");
      return;
    }

    const gradeNum = parseFloat(gradeInput.grade);
    const maxMarks = typeof assignment.total_marks === "string" ? parseFloat(assignment.total_marks) : assignment.total_marks;
    if (isNaN(gradeNum) || gradeNum < 0 || gradeNum > maxMarks) {
      alert(`Grade must be between 0 and ${maxMarks}`);
      return;
    }

    try {
      setGradingSubmissions((prev) => ({ ...prev, [submissionId]: true }));
      
      const gradeData: GradeAssignmentSubmissionRequest = {
        grade: gradeInput.grade,
        feedback: gradeInput.feedback || undefined,
      };

      const updatedSubmission = await gradeAssignmentSubmission(submissionId, gradeData);
      
      // Update the submission in the list, preserving the upload field if it exists
      setAllSubmissions((prev) =>
        prev.map((s) => {
          if (s.id === submissionId) {
            // Preserve the upload field from the original submission if the updated one doesn't have it
            return {
              ...updatedSubmission,
              upload: updatedSubmission.upload || s.upload,
            };
          }
          return s;
        })
      );
      
      // Also update studentSubmission if it's the same submission
      if (studentSubmission && studentSubmission.id === submissionId) {
        setStudentSubmission((prev) => {
          if (!prev) return prev;
          return {
            ...updatedSubmission,
            upload: updatedSubmission.upload || prev.upload,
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

  const handleAnalyzeAll = async () => {
    if (!assignment) return;
    
    const confirmed = confirm(
      `This will analyze all ${allSubmissions.length} submissions for forensic analysis.\n\n` +
      `This may take several minutes. Continue?`
    );
    
    if (!confirmed) return;
    
    setAnalyzingAll(true);
    try {
      const { getAuthToken } = await import("@/lib/api");
      const token = getAuthToken();
      if (!token) {
        alert("Authentication required");
        return;
      }

      const response = await fetch(
        `${API_BASE_URL}/forensics/analyze-assignment/${assignmentId}/`,
        {
          method: 'POST',
          headers: {
            'Authorization': `Bearer ${token}`,
            'Content-Type': 'application/json',
          }
        }
      );

      if (!response.ok) {
        throw new Error('Failed to analyze submissions');
      }

      const result = await response.json();
      
      alert(
        `Batch Analysis Complete!\n\n` +
        `Total Submissions: ${result.total_submissions}\n` +
        `Successfully Analyzed: ${result.analyzed}\n` +
        `Failed: ${result.failed}\n\n` +
        (result.errors && result.errors.length > 0 
          ? `Errors:\n${result.errors.map((e: any) => `- Submission ${e.submission_id}: ${e.error}`).join('\n')}`
          : 'All submissions processed successfully!')
      );
      
      // Refresh submissions to show updated forensic status
      const submissions = await fetchAssignmentSubmissions(assignmentId, 1, 100);
      setAllSubmissions(submissions);
      
    } catch (error: any) {
      console.error('Failed to analyze submissions:', error);
      alert(`Failed to analyze submissions: ${error.message || 'Unknown error'}`);
    } finally {
      setAnalyzingAll(false);
    }
  };

  const handleSubmitClick = async () => {
    if (!assignment) return;

    // Check if assignment requires handwriting
    if (assignment.requires_handwriting) {
      try {
        // Check enrollment status
        const status = await getEnrollmentStatus();
        
        if (!status.is_enrollment_complete || (status.approved_samples || 0) < 3) {
          alert(
            'Baseline Enrollment Required\n\n' +
            'This assignment requires handwriting analysis.\n\n' +
            `You must enroll at least 3 approved handwriting baseline samples before submitting.\n\n` +
            `Current Status:\n` +
            `- Total Samples: ${status.total_samples || 0}\n` +
            `- Approved Samples: ${status.approved_samples || 0}\n` +
            `- Pending Samples: ${status.pending_samples || 0}\n\n` +
            'Redirecting you to the baseline enrollment page...'
          );
          router.push('/dashboard/handwriting/enroll');
          return;
        }
      } catch (error) {
        console.error('Failed to check enrollment status:', error);
        alert(
          'Unable to verify your baseline enrollment status.\n\n' +
          'Please ensure you have enrolled handwriting baseline samples before submitting.\n\n' +
          'Redirecting you to the enrollment page...'
        );
        router.push('/dashboard/handwriting/enroll');
        return;
      }
    }

    // If all checks pass, open the modal
    setIsSubmitModalActive(true);
  };

  const handleDeleteSubmission = async () => {
    if (!studentSubmission) return;

    const confirmed = confirm(
      'Are you sure you want to delete your submission?\n\n' +
      'This action cannot be undone. You can submit a new file after deletion.'
    );

    if (!confirmed) return;

    try {
      await deleteAssignmentSubmission(studentSubmission.id);
      alert('Submission deleted successfully');
      
      // Refresh the page data
      setStudentSubmission(null);
    } catch (error) {
      console.error('Failed to delete submission:', error);
      alert(error instanceof Error ? error.message : 'Failed to delete submission');
    }
  };

  const downloadFile = async (uploadId: number, fileName: string) => {
    try {
      const { getAuthToken } = await import("@/lib/api");
      const token = getAuthToken();
      if (!token) {
        alert("Authentication required");
        return;
      }

      const response = await fetch(`${API_BASE_URL}/course-uploads/${uploadId}/download/`, {
        headers: {
          'accept': 'application/octet-stream',
          'Authorization': `Bearer ${token}`,
        },
      });

      if (!response.ok) {
        throw new Error("Failed to download file");
      }

      const blob = await response.blob();
      const url = window.URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = fileName;
      document.body.appendChild(a);
      a.click();
      window.URL.revokeObjectURL(url);
      document.body.removeChild(a);
    } catch (err) {
      console.error("Failed to download file:", err);
      alert("Failed to download file");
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

  if (error || !assignment || !course || !user) {
    return (
      <SectionMain>
        <div className="flex items-center justify-center h-64">
          <div className="text-lg text-red-600">{error || "Failed to load assignment data"}</div>
        </div>
      </SectionMain>
    );
  }

  const isPastDeadline = new Date(assignment.deadline) < new Date();
  const isLocked = assignment.lock_after_deadline && isPastDeadline;

  return (
    <SectionMain>
      <SectionTitleLineWithButton icon={mdiFileDocument} title={assignment.title} main>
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
              {assignment.description || "No description provided."}
            </p>
          </div>

          {assignment.assignment_file && (
            <div className="pt-2">
              <h3 className="font-semibold text-lg mb-3">Attached File</h3>
              <a
                href={`${API_BASE_URL}/course-uploads/${assignment.assignment_file?.id}/download/`}
                download
                className="inline-flex items-center max-w-full px-4 py-2 bg-blue-600 text-white rounded-md hover:bg-blue-700 transition-colors cursor-pointer overflow-hidden"
                onClick={async (e) => {
                  e.preventDefault();
                  try {
                    const token = localStorage.getItem("auth_token");
                    if (!token) {
                      alert("Authentication required");
                      return;
                    }
                    const response = await fetch(`${API_BASE_URL}/course-uploads/${assignment.assignment_file?.id}/download/`, {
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
                    // @ts-ignore
                    a.download = assignment.assignment_file?.name;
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
                <Icon path={mdiDownload} size={0.8} className="mr-2 shrink-0" />
                <span className="truncate">{assignment.assignment_file?.name}</span>
              </a>
            </div>
          )}

          <div className="grid grid-cols-2 md:grid-cols-4 gap-4 pt-2">
            <div>
              <span className="text-sm text-gray-500 dark:text-slate-400">Deadline:</span>
              <p className="font-semibold">{formatDateTime(assignment.deadline)}</p>
            </div>
            <div>
              <span className="text-sm text-gray-500 dark:text-slate-400">Total Marks:</span>
              <p className="font-semibold">{formatMarks(assignment.total_marks)}</p>
            </div>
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
                    const timing = formatSubmissionTiming(studentSubmission.submission_time, assignment.deadline);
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
                  Note: To resubmit, delete this submission first and then submit a new file.
                </p>
              </div>

              {studentSubmission.upload && (
                <div className="flex items-center gap-3 p-4 border rounded-lg dark:border-slate-700 min-w-0">
                  <div className="flex items-center gap-2 min-w-0 flex-1">
                    <span className="text-blue-600 shrink-0">📄</span>
                    <span className="truncate min-w-0">{studentSubmission.upload.name}</span>
                  </div>
                  <div className="shrink-0">
                    <Button
                      icon={mdiDownload}
                      label="Download"
                      color="info"
                      small
                      onClick={() => downloadFile(studentSubmission.upload!.id, studentSubmission.upload!.name)}
                    />
                  </div>
                </div>
              )}

              {studentSubmission.grade !== null && (
                <div className="p-4 bg-blue-50 dark:bg-blue-900/20 rounded-lg">
                  <div className="flex items-center justify-between">
                    <span className="font-semibold">Grade:</span>
                    <span className="text-xl font-bold text-blue-600">
                      {formatMarks(studentSubmission.grade)} / {formatMarks(assignment.total_marks)}
                    </span>
                  </div>
                  {studentSubmission.feedback && (
                    <p className="mt-2 text-sm text-gray-600 dark:text-slate-400">
                      Feedback: {studentSubmission.feedback}
                    </p>
                  )}
                </div>
              )}


              {!isLocked && (
                <div className="flex justify-center">
                  <Button
                    icon={mdiDelete}
                    label="Delete Submission"
                    color="danger"
                    onClick={handleDeleteSubmission}
                  />
                </div>
              )}
            </div>
          ) : (
            <div className="space-y-4">
              <div className="p-4 bg-yellow-50 dark:bg-yellow-900/20 rounded-lg border-2 border-yellow-200 dark:border-yellow-800">
                <div className="flex items-center space-x-2 mb-2">
                  <span className="text-yellow-600 text-xl">⚠</span>
                  <span className="font-semibold text-lg">Not Submitted Yet</span>
                </div>
                {isEnrolled ? (
                  <>
                    <p className="text-yellow-800 dark:text-yellow-200">
                      You haven't submitted this assignment yet.
                    </p>
                    {isLocked && (
                      <p className="text-sm text-red-600 dark:text-red-400 mt-2 font-semibold">
                        This assignment is locked. The deadline has passed and submissions are no longer accepted.
                      </p>
                    )}
                  </>
                ) : (
                  <p className="text-gray-600 dark:text-slate-400">
                    You are not enrolled in this course section. Submissions are only available for enrolled students.
                  </p>
                )}
              </div>
              {!isLocked && isEnrolled && (
                <div className="flex justify-center">
                  <Button
                    icon={mdiFileDocument}
                    label="Submit Assignment"
                    color="info"
                    onClick={handleSubmitClick}
                  />
                </div>
              )}
            </div>
          )}
        </CardBox>
      )}

      {(user.role === "Faculty" || user.role === "Admin") && (
        <CardBox>
          <div className="flex flex-wrap items-center justify-between gap-3 mb-4">
            <h3 className="font-semibold text-lg">Student Submissions</h3>
            {assignment.requires_handwriting && allSubmissions.length > 0 && (
              <Button
                icon={mdiFingerprint}
                label={analyzingAll ? "Analyzing..." : "Analyze All"}
                color="info"
                onClick={handleAnalyzeAll}
                disabled={analyzingAll}
                small
              />
            )}
          </div>
          <div className="space-y-3">
            {(() => {
              // Sort: ungraded submissions first, then graded
              const sortedStudents = [...enrolledStudents].sort((a, b) => {
                const submissionA = allSubmissions.find((s) => s.student_id === a.user_id);
                const submissionB = allSubmissions.find((s) => s.student_id === b.user_id);
                const gradedA = submissionA?.grade !== null;
                const gradedB = submissionB?.grade !== null;
                if (gradedA === gradedB) return 0;
                return gradedA ? 1 : -1; // Ungraded first
              });
              
              return sortedStudents.map((registration) => {
                const submission = allSubmissions.find((s) => s.student_id === registration.user_id);
                const isGraded = submission?.grade !== null;
                const isExpanded = expandedSubmissions[submission?.id || 0] ?? !isGraded; // Default: expanded if ungraded, collapsed if graded
                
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
                          {submission.grade !== null && (
                            <span className="font-semibold text-sm whitespace-nowrap">
                              {formatMarks(submission.grade)} / {formatMarks(assignment.total_marks)}
                            </span>
                          )}
                        </div>
                      ) : (
                        <span className="px-2 py-1 text-xs bg-red-100 text-red-800 dark:bg-red-900 dark:text-red-200 rounded shrink-0 whitespace-nowrap">
                          Not Submitted
                        </span>
                      )}
                    </div>

                    {submission && isExpanded && (
                      <div className="mt-3 space-y-3">
                      <div className="flex flex-wrap items-center gap-2">
                        <p className="text-sm text-gray-600 dark:text-slate-400 flex-1 min-w-0">
                          Submitted: {formatDateTime(submission.submission_time)}
                        </p>
                        {(() => {
                          const submissionTime = new Date(submission.submission_time);
                          const deadline = new Date(assignment.deadline);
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
                      {submission.upload && (
                        <div className="flex items-center gap-3 p-2 bg-gray-50 dark:bg-slate-800 rounded min-w-0">
                          <div className="flex items-center gap-2 min-w-0 flex-1">
                            <span className="text-blue-600 shrink-0">📄</span>
                            <span className="text-sm truncate min-w-0">{submission.upload.name}</span>
                          </div>
                          <div className="shrink-0">
                            <Button
                              icon={mdiDownload}
                              label="Download"
                              color="info"
                              small
                              onClick={() => downloadFile(submission.upload!.id, submission.upload!.name)}
                            />
                          </div>
                        </div>
                      )}
                      
                      {/* Forensic / Plagiarism Analysis Quick Summary for Faculty */}
                      {(assignment.requires_handwriting || assignment.requires_typed_plagiarism) && submission.forensic_analysis_completed && (
                        <div className="p-3 border rounded-lg dark:border-slate-700 bg-purple-50 dark:bg-purple-900/20">
                          <h5 className="font-semibold mb-2 flex items-center text-sm">
                            <span className="mr-2">🔍</span>
                            Analysis Summary
                          </h5>
                          <div className="space-y-1 text-xs">
                            {/* Writer Authentication — only if handwriting enabled */}
                            {assignment.requires_handwriting && (
                              <div className="flex items-center justify-between">
                                <span className="text-gray-600 dark:text-slate-400">Writer Auth:</span>
                                <span className={`font-bold ${
                                  submission.writer_similarity_score != null
                                    ? submission.writer_similarity_score >= 60
                                      ? 'text-green-700 dark:text-green-400'
                                      : submission.writer_similarity_score >= 35
                                      ? 'text-yellow-700 dark:text-yellow-400'
                                      : 'text-red-700 dark:text-red-400'
                                    : 'text-gray-500 dark:text-gray-400'
                                }`}>
                                  {submission.writer_similarity_score != null
                                    ? `${submission.writer_similarity_score.toFixed(1)}%`
                                    : '—'}
                                </span>
                              </div>
                            )}
                            {/* Plagiarism — only if typed plagiarism or handwriting enabled */}
                            {(assignment.requires_typed_plagiarism || assignment.requires_handwriting) && (
                              <div className="flex items-center justify-between">
                                <span className="text-gray-600 dark:text-slate-400">Plagiarism:</span>
                                <span className={`font-bold ${
                                  submission.plagiarism_score != null
                                    ? submission.plagiarism_score >= 70
                                      ? 'text-red-700 dark:text-red-400'
                                      : submission.plagiarism_score >= 40
                                      ? 'text-yellow-700 dark:text-yellow-400'
                                      : 'text-green-700 dark:text-green-400'
                                    : 'text-gray-500 dark:text-gray-400'
                                }`}>
                                  {submission.plagiarism_score != null
                                    ? `${submission.plagiarism_score.toFixed(1)}%`
                                    : '—'}
                                </span>
                              </div>
                            )}
                            <div className="text-xs text-gray-500 dark:text-slate-400 mt-2">
                              <a 
                                href={`/dashboard/forensics/review/${submission.id}`}
                                className="text-blue-600 dark:text-blue-400 hover:underline"
                              >
                                View Full Report →
                              </a>
                            </div>
                          </div>
                        </div>
                      )}

                      {(assignment.requires_handwriting || assignment.requires_typed_plagiarism) && !submission.forensic_analysis_completed && (
                        <div className="p-3 border rounded-lg dark:border-slate-700 bg-yellow-50 dark:bg-yellow-900/20">
                          <div className="flex items-center text-xs">
                            <span className="mr-2">⏳</span>
                            <span className="text-gray-600 dark:text-slate-400">
                              {assignment.requires_handwriting ? 'Forensic analysis' : 'Plagiarism check'} pending...
                            </span>
                          </div>
                        </div>
                      )}
                      
                      {submission.grade !== null ? (
                        <div className="p-3 bg-blue-50 dark:bg-blue-900/20 rounded-lg">
                          <div className="flex items-center justify-between mb-1">
                            <span className="font-semibold">Grade:</span>
                            <span className="text-lg font-bold text-blue-600">
                              {formatMarks(submission.grade)} / {formatMarks(assignment.total_marks)}
                            </span>
                          </div>
                          {submission.feedback && (
                            <p className="text-sm text-gray-600 dark:text-slate-400 mt-2">
                              Feedback: {submission.feedback}
                            </p>
                          )}
                          <div className="mt-3 pt-3 border-t border-blue-200 dark:border-blue-800">
                            <p className="text-xs text-gray-600 dark:text-slate-400 mb-2">Update Grade:</p>
                            <div className="space-y-2">
                              <div>
                                <label className="block text-sm font-medium mb-1">
                                  Grade (out of {formatMarks(assignment.total_marks)}):
                                </label>
                                <input
                                  type="number"
                                  min="0"
                                  max={parseFloat(assignment.total_marks.toString())}
                                  step="0.1"
                                  className="w-full px-3 py-2 border rounded-lg dark:bg-slate-700 dark:border-slate-600"
                                  placeholder="Enter grade"
                                  defaultValue={submission.grade || ""}
                                  onChange={(e) =>
                                    setGradeInputs((prev) => ({
                                      ...prev,
                                      [submission.id]: {
                                        ...prev[submission.id],
                                        grade: e.target.value,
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
                                label={gradingSubmissions[submission.id] ? "Updating..." : "Update Grade"}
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
                                Grade (out of {formatMarks(assignment.total_marks)}):
                              </label>
                              <input
                                type="number"
                                min="0"
                                max={parseFloat(assignment.total_marks.toString())}
                                step="0.1"
                                className="w-full px-3 py-2 border rounded-lg dark:bg-slate-700 dark:border-slate-600"
                                placeholder="Enter grade"
                                value={gradeInputs[submission.id]?.grade || ""}
                                onChange={(e) =>
                                  setGradeInputs((prev) => ({
                                    ...prev,
                                    [submission.id]: {
                                      ...prev[submission.id],
                                      grade: e.target.value,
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

      {user.role === "Student" && assignment && (
        <SubmitAssignmentModal
          isActive={isSubmitModalActive}
          assignment={assignment}
          courseId={courseId}
          onClose={() => setIsSubmitModalActive(false)}
          onSuccess={async () => {
            setIsSubmitModalActive(false);
            // Reload submission
            try {
              const submission = await getStudentSubmissionForAssignment(assignmentId, user.id);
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


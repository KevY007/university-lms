"use client";

import { useState, useEffect } from "react";
import { mdiClose, mdiRobotHappy } from "@mdi/js";
import Icon from "@/app/_components/Icon";
import CardBox from "@/app/_components/CardBox";
import Button from "@/app/_components/Button";
import { CourseUpload } from "@/lib/api";
import { API_BASE_URL } from "@/lib/api";

interface AIAssistantModalProps {
  isActive: boolean;
  courseId: number;
  userRole: "Student" | "Faculty" | "Admin";
  pdfMaterials: CourseUpload[];
  onClose: () => void;
  onSuccess?: () => void;
}

export default function AIAssistantModal({
  isActive,
  courseId,
  userRole,
  pdfMaterials,
  onClose,
  onSuccess,
}: AIAssistantModalProps) {
  const [activeTab, setActiveTab] = useState<"quiz" | "assignment" | "exam">("quiz");
  const [selectedPdf, setSelectedPdf] = useState<number | null>(null);
  const [numQuestions, setNumQuestions] = useState<number | "">(5);
  const [maxMarks, setMaxMarks] = useState<number | string>("");
  const [quizName, setQuizName] = useState("");
  const [quizDescription, setQuizDescription] = useState("");
  const [difficulty, setDifficulty] = useState<"Easy" | "Medium" | "Hard">("Medium");
  const [questionType, setQuestionType] = useState<"Scenario Based" | "Theoretical Based">("Theoretical Based");
  const [emphasize, setEmphasize] = useState("");
  const [deadline, setDeadline] = useState("");
  const [lockAfterDeadline, setLockAfterDeadline] = useState(true);
  const [timeLimit, setTimeLimit] = useState<number | string>("");
  const [isGenerating, setIsGenerating] = useState(false);
  const [generationStatus, setGenerationStatus] = useState<string>("");
  const [generatedQuiz, setGeneratedQuiz] = useState<any>(null);
  const [error, setError] = useState<string | null>(null);

  // Assignment generation state
  const [assignmentPdf, setAssignmentPdf] = useState<number | null>(null);
  const [assignmentName, setAssignmentName] = useState("");
  const [assignmentDescription, setAssignmentDescription] = useState("");
  const [assignmentNumQuestions, setAssignmentNumQuestions] = useState<number | "">(5);
  const [assignmentMaxMarks, setAssignmentMaxMarks] = useState<number | string>("");
  const [assignmentDifficulty, setAssignmentDifficulty] = useState<"Easy" | "Medium" | "Hard">("Medium");
  const [assignmentQuestionType, setAssignmentQuestionType] = useState<"Scenario Based" | "Theoretical Based">("Theoretical Based");
  const [assignmentEmphasize, setAssignmentEmphasize] = useState("");
  const [assignmentDeadline, setAssignmentDeadline] = useState("");
  const [assignmentRequiresHandwriting, setAssignmentRequiresHandwriting] = useState(false);
  const [isGeneratingAssignment, setIsGeneratingAssignment] = useState(false);
  const [assignmentGenerationStatus, setAssignmentGenerationStatus] = useState<string>("");
  const [generatedAssignment, setGeneratedAssignment] = useState<any>(null);
  const [assignmentError, setAssignmentError] = useState<string | null>(null);
  // Exam generation state
  const [examPdfIds, setExamPdfIds] = useState<number[]>([]);
  const [examName, setExamName] = useState("Mid Term Exam");
  const [examDescription, setExamDescription] = useState("");
  const [examTotalMarks, setExamTotalMarks] = useState<number | string>("");
  const [examDifficulty, setExamDifficulty] = useState<"Easy" | "Medium" | "Hard">("Medium");
  const [examIncludeMcq, setExamIncludeMcq] = useState(true);
  const [examIncludeScenario, setExamIncludeScenario] = useState(true);
  const [examIncludeConceptual, setExamIncludeConceptual] = useState(true);
  const [examMcqCount, setExamMcqCount] = useState<number | string>(10);
  const [examScenarioCount, setExamScenarioCount] = useState<number | string>(3);
  const [examConceptualCount, setExamConceptualCount] = useState<number | string>(3);
  const [examAdditionalInstructions, setExamAdditionalInstructions] = useState("");
  const [examEmphasize, setExamEmphasize] = useState("");
  const [examDurationMinutes, setExamDurationMinutes] = useState<number | string>("");
  const [examIncludeMarkingKey, setExamIncludeMarkingKey] = useState(true);
  const [isGeneratingExam, setIsGeneratingExam] = useState(false);
  const [examGenerationStatus, setExamGenerationStatus] = useState<string>("");
  const [generatedExam, setGeneratedExam] = useState<any>(null);
  const [examError, setExamError] = useState<string | null>(null);

  // Reset state when modal opens/closes
  useEffect(() => {
    if (!isActive) {
      setSelectedPdf(null);
      setNumQuestions(5);
      setMaxMarks("");
      setQuizName("");
      setQuizDescription("");
      setDifficulty("Medium");
      setQuestionType("Theoretical Based");
      setEmphasize("");
      setDeadline("");
      setLockAfterDeadline(true);
      setTimeLimit("");
      setGeneratedQuiz(null);
      setError(null);
      setGenerationStatus("");
      setAssignmentPdf(null);
      setAssignmentName("");
      setAssignmentDescription("");
      setAssignmentNumQuestions(5);
      setAssignmentMaxMarks("");
      setAssignmentDifficulty("Medium");
      setAssignmentQuestionType("Theoretical Based");
      setAssignmentEmphasize("");
      setAssignmentDeadline("");
      setAssignmentRequiresHandwriting(false);
      setGeneratedAssignment(null);
      setAssignmentError(null);
      setAssignmentGenerationStatus("");
      setExamPdfIds([]);
      setExamName("Mid Term Exam");
      setExamDescription("");
      setExamTotalMarks("");
      setExamDifficulty("Medium");
      setExamIncludeMcq(true);
      setExamIncludeScenario(true);
      setExamIncludeConceptual(true);
      setExamMcqCount(10);
      setExamScenarioCount(3);
      setExamConceptualCount(3);
      setExamAdditionalInstructions("");
      setExamEmphasize("");
      setExamDurationMinutes("");
      setExamIncludeMarkingKey(true);
      setGeneratedExam(null);
      setExamError(null);
      setExamGenerationStatus("");
    }
  }, [isActive]);

  if (!isActive) return null;

  const handleGenerateQuiz = async () => {
    if (!selectedPdf) {
      setError("Please select a PDF file");
      return;
    }
    
    if (!deadline) {
      setError("Please select a deadline");
      return;
    }

    // Validate number of questions
    if (!numQuestions || numQuestions < 1 || numQuestions > 50) {
      setError("Please enter a valid number of questions (1-50)");
      return;
    }

    // Validate max marks if provided
    if (maxMarks && (parseInt(maxMarks as string) < 1)) {
      setError("Please enter valid total marks (at least 1)");
      return;
    }

    // Validate time limit if provided
    if (timeLimit && (parseInt(timeLimit as string) < 1)) {
      setError("Please enter a valid time limit (at least 1 minute)");
      return;
    }

    setIsGenerating(true);
    setError(null);
    setGeneratedQuiz(null);
    setGenerationStatus("📄 Preparing PDF...");

    try {
      const token = localStorage.getItem("auth_token");
      if (!token) {
        throw new Error("Not authenticated");
      }

      const requestBody = {
        course_upload_id: selectedPdf,
        num_questions: numQuestions,
        max_marks: maxMarks ? parseInt(maxMarks as string) : null,
        quiz_name: quizName || "Quiz",
        quiz_description: quizDescription || null,
        difficulty: difficulty,
        question_type: questionType,
        emphasize: emphasize || null,
        deadline: new Date(deadline).toISOString(),
        lock_after_deadline: lockAfterDeadline,
        time_limit_minutes: timeLimit ? parseInt(timeLimit as string) : null,
        topic: "the course material",
      };

      setGenerationStatus("📖 Loading and processing PDF...");
      
      // Simulate progress steps (since we can't get real-time updates from backend)
      const statusInterval = setInterval(() => {
        const statuses = [
          "🔍 Analyzing document content...",
          "🧠 Creating embeddings...",
          "🤖 Sending to AI (Groq Llama 3.3)...",
          "💭 AI is thinking...",
          "✍️ Generating questions...",
          "📝 Formatting quiz...",
        ];
        const randomStatus = statuses[Math.floor(Math.random() * statuses.length)];
        setGenerationStatus(randomStatus);
      }, 3000);

      const response = await fetch(`${API_BASE_URL}/ai-assistant/generate-quiz/`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${token}`,
        },
        body: JSON.stringify(requestBody),
      });

      clearInterval(statusInterval);

      if (!response.ok) {
        const errorData = await response.json();
        throw new Error(errorData.detail || "Failed to generate quiz");
      }

      setGenerationStatus("✅ Quiz generated and saved successfully!");
      const data = await response.json();
      setGeneratedQuiz(data);
      
      // Call onSuccess callback if provided
      if (onSuccess) {
        onSuccess();
      }
    } catch (err: any) {
      setError(err.message || "Failed to generate quiz");
      setGenerationStatus("");
    } finally {
      setIsGenerating(false);
    }
  };

  const handleGenerateAssignment = async () => {
    if (!assignmentPdf) {
      setAssignmentError("Please select a PDF file");
      return;
    }
    
    if (!assignmentDeadline) {
      setAssignmentError("Please select a deadline");
      return;
    }

    if (!assignmentMaxMarks || parseInt(assignmentMaxMarks as string) < 1) {
      setAssignmentError("Please provide valid maximum marks (at least 1)");
      return;
    }

    // Validate number of questions
    if (!assignmentNumQuestions || assignmentNumQuestions < 1 || assignmentNumQuestions > 50) {
      setAssignmentError("Please enter a valid number of questions (1-50)");
      return;
    }

    setIsGeneratingAssignment(true);
    setAssignmentError(null);
    setGeneratedAssignment(null);
    setAssignmentGenerationStatus("📄 Preparing PDF...");

    try {
      const token = localStorage.getItem("auth_token");
      if (!token) {
        throw new Error("Not authenticated");
      }

      const requestBody = {
        course_upload_id: assignmentPdf,
        num_questions: assignmentNumQuestions,
        max_marks: parseInt(assignmentMaxMarks as string),
        assignment_name: assignmentName || "Assignment",
        assignment_description: assignmentDescription || null,
        difficulty: assignmentDifficulty,
        question_type: assignmentQuestionType,
        emphasize: assignmentEmphasize || null,
        deadline: new Date(assignmentDeadline).toISOString(),
        topic: "the course material",
        requires_handwriting: assignmentRequiresHandwriting,
      };

      setAssignmentGenerationStatus("📖 Loading and processing PDF...");
      
      const statusInterval = setInterval(() => {
        const statuses = [
          "🤖 AI is analyzing the content...",
          "📝 Generating assignment questions...",
          "📄 Creating DOCX file...",
          "💾 Saving assignment...",
        ];
        const randomStatus = statuses[Math.floor(Math.random() * statuses.length)];
        setAssignmentGenerationStatus(randomStatus);
      }, 3000);

      const response = await fetch(`${API_BASE_URL}/ai-assistant/generate-assignment/`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${token}`,
        },
        body: JSON.stringify(requestBody),
      });

      clearInterval(statusInterval);

      if (!response.ok) {
        const errorData = await response.json();
        throw new Error(errorData.detail || "Failed to generate assignment");
      }

      setAssignmentGenerationStatus("✅ Assignment generated and saved successfully!");
      const data = await response.json();
      setGeneratedAssignment(data);
      
      // Auto-download solution file
      if (data.solution_file_base64 && data.solution_file_name) {
        const blob = base64ToBlob(data.solution_file_base64, 'application/vnd.openxmlformats-officedocument.wordprocessingml.document');
        const url = window.URL.createObjectURL(blob);
        const a = document.createElement('a');
        a.href = url;
        a.download = data.solution_file_name;
        document.body.appendChild(a);
        a.click();
        window.URL.revokeObjectURL(url);
        document.body.removeChild(a);
      }
      
      if (onSuccess) {
        onSuccess();
      }
    } catch (err: any) {
      setAssignmentError(err.message || "Failed to generate assignment");
      setAssignmentGenerationStatus("");
    } finally {
      setIsGeneratingAssignment(false);
    }
  };

  const handleToggleExamPdf = (pdfId: number, checked: boolean) => {
    if (checked) {
      setExamPdfIds((prev) => (prev.includes(pdfId) ? prev : [...prev, pdfId]));
      return;
    }
    setExamPdfIds((prev) => prev.filter((id) => id !== pdfId));
  };

  const handleGenerateExam = async () => {
    if (examPdfIds.length === 0) {
      setExamError("Please select at least one PDF file");
      return;
    }
    if (!examTotalMarks || parseInt(examTotalMarks as string) < 1) {
      setExamError("Please provide valid total marks");
      return;
    }
    if (!examIncludeMcq && !examIncludeScenario && !examIncludeConceptual) {
      setExamError("Select at least one section type");
      return;
    }

    setIsGeneratingExam(true);
    setExamError(null);
    setGeneratedExam(null);
    setExamGenerationStatus("📄 Preparing exam generation...");

    try {
      const token = localStorage.getItem("auth_token");
      if (!token) throw new Error("Not authenticated");

      const response = await fetch(`${API_BASE_URL}/ai-assistant/generate-exam/`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${token}`,
        },
        body: JSON.stringify({
          course_upload_ids: examPdfIds,
          exam_name: examName || "Mid Term Exam",
          exam_description: examDescription || null,
          total_marks: parseInt(examTotalMarks as string),
          difficulty: examDifficulty,
          include_mcq: examIncludeMcq,
          include_scenario_written: examIncludeScenario,
          include_conceptual_written: examIncludeConceptual,
          num_mcq_questions: examIncludeMcq ? (parseInt(examMcqCount as string) || 0) : 0,
          num_scenario_questions: examIncludeScenario ? (parseInt(examScenarioCount as string) || 0) : 0,
          num_conceptual_questions: examIncludeConceptual ? (parseInt(examConceptualCount as string) || 0) : 0,
          additional_instructions: examAdditionalInstructions || null,
          emphasize: examEmphasize || null,
          topic: "the course material",
          duration_minutes: examDurationMinutes ? parseInt(examDurationMinutes as string) : null,
          include_marking_key: examIncludeMarkingKey,
        }),
      });

      if (!response.ok) {
        const errorData = await response.json();
        throw new Error(errorData.detail || "Failed to generate exam");
      }

      const data = await response.json();
      setGeneratedExam(data);
      setExamGenerationStatus("✅ Exam generated successfully");

      if (data.file_base64 && data.file_name) {
        const examBlob = base64ToBlob(data.file_base64, "application/vnd.openxmlformats-officedocument.wordprocessingml.document");
        const examUrl = window.URL.createObjectURL(examBlob);
        const examAnchor = document.createElement("a");
        examAnchor.href = examUrl;
        examAnchor.download = data.file_name;
        document.body.appendChild(examAnchor);
        examAnchor.click();
        window.URL.revokeObjectURL(examUrl);
        document.body.removeChild(examAnchor);
      }

      if (data.marking_key_file_base64 && data.marking_key_file_name) {
        const keyBlob = base64ToBlob(data.marking_key_file_base64, "application/vnd.openxmlformats-officedocument.wordprocessingml.document");
        const keyUrl = window.URL.createObjectURL(keyBlob);
        const keyAnchor = document.createElement("a");
        keyAnchor.href = keyUrl;
        keyAnchor.download = data.marking_key_file_name;
        document.body.appendChild(keyAnchor);
        keyAnchor.click();
        window.URL.revokeObjectURL(keyUrl);
        document.body.removeChild(keyAnchor);
      }
    } catch (err: any) {
      setExamError(err.message || "Failed to generate exam");
      setExamGenerationStatus("");
    } finally {
      setIsGeneratingExam(false);
    }
  };

  const copyToClipboard = (text: string) => {
    navigator.clipboard.writeText(text);
    alert("Copied to clipboard!");
  };

  const base64ToBlob = (base64: string, mimeType: string): Blob => {
    const byteCharacters = atob(base64);
    const byteNumbers = new Array(byteCharacters.length);
    for (let i = 0; i < byteCharacters.length; i++) {
      byteNumbers[i] = byteCharacters.charCodeAt(i);
    }
    const byteArray = new Uint8Array(byteNumbers);
    return new Blob([byteArray], { type: mimeType });
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black bg-opacity-50 p-4">
      <div className="bg-white dark:bg-slate-800 rounded-lg shadow-xl max-w-4xl w-full max-h-[90vh] overflow-hidden flex flex-col">
        {/* Header */}
        <div className="flex items-center justify-between p-6 border-b dark:border-slate-700">
          <div className="flex items-center space-x-3">
            <Icon path={mdiRobotHappy} size={1.5} className="text-blue-600 dark:text-blue-400" />
            <h2 className="text-2xl font-bold">AI Assistant</h2>
          </div>
          <button
            onClick={onClose}
            className="text-gray-500 hover:text-gray-700 dark:text-slate-400 dark:hover:text-slate-200"
          >
            <Icon path={mdiClose} size={1} />
          </button>
        </div>

        {/* Tabs */}
        <div className="flex border-b dark:border-slate-700">
          <button
            onClick={() => setActiveTab("quiz")}
            className={`flex-1 py-3 px-6 font-semibold transition-colors ${
              activeTab === "quiz"
                ? "border-b-2 border-blue-600 text-blue-600 dark:text-blue-400"
                : "text-gray-600 dark:text-slate-400 hover:text-gray-800 dark:hover:text-slate-200"
            }`}
          >
            Quiz Generation
          </button>
          <button
            onClick={() => setActiveTab("assignment")}
            className={`flex-1 py-3 px-6 font-semibold transition-colors ${
              activeTab === "assignment"
                ? "border-b-2 border-blue-600 text-blue-600 dark:text-blue-400"
                : "text-gray-600 dark:text-slate-400 hover:text-gray-800 dark:hover:text-slate-200"
            }`}
          >
            Assignment Generation
          </button>
          {userRole === "Faculty" && (
            <button
              onClick={() => setActiveTab("exam")}
              className={`flex-1 py-3 px-6 font-semibold transition-colors ${
                activeTab === "exam"
                  ? "border-b-2 border-blue-600 text-blue-600 dark:text-blue-400"
                  : "text-gray-600 dark:text-slate-400 hover:text-gray-800 dark:hover:text-slate-200"
              }`}
            >
              Exam Generation
            </button>
          )}
        </div>

        {/* Content */}
        <div className="flex-1 overflow-y-auto p-6">
          {activeTab === "quiz" ? (
            <div className="space-y-6">
              {/* Info Box */}
              <div className="bg-blue-50 dark:bg-blue-900/20 border border-blue-200 dark:border-blue-800 rounded-lg p-4">
                <p className="text-sm text-blue-800 dark:text-blue-200">
                  <strong>Note:</strong> Quiz generation requires a PDF file from your course materials. 
                  Select a PDF below and configure the quiz parameters.
                </p>
              </div>

              {pdfMaterials.length === 0 ? (
                <div className="text-center py-12">
                  <p className="text-gray-600 dark:text-slate-400">
                    No PDF files available in course materials.
                  </p>
                  <p className="text-sm text-gray-500 dark:text-slate-500 mt-2">
                    Please upload a PDF file to the course timeline first.
                  </p>
                </div>
              ) : (
                <>
                  {/* PDF Selection */}
                  <div>
                    <label className="block text-sm font-medium mb-2">Select PDF Material</label>
                    <select
                      value={selectedPdf || ""}
                      onChange={(e) => setSelectedPdf(parseInt(e.target.value))}
                      className="w-full px-3 py-2 border rounded-md dark:bg-slate-700 dark:border-slate-600"
                      disabled={isGenerating}
                    >
                      <option value="">-- Select a PDF file --</option>
                      {pdfMaterials.map((pdf) => (
                        <option key={pdf.id} value={pdf.id}>
                          {pdf.name}
                        </option>
                      ))}
                    </select>
                  </div>

                  {/* Quiz Name */}
                  <div>
                    <label className="block text-sm font-medium mb-2">
                      Quiz Name (Optional)
                    </label>
                    <input
                      type="text"
                      value={quizName}
                      onChange={(e) => setQuizName(e.target.value)}
                      placeholder="Defaults to 'Quiz'"
                      className="w-full px-3 py-2 border rounded-md dark:bg-slate-700 dark:border-slate-600"
                      disabled={isGenerating}
                    />
                  </div>

                  {/* Quiz Description */}
                  <div>
                    <label className="block text-sm font-medium mb-2">
                      Quiz Description (Optional)
                    </label>
                    <textarea
                      value={quizDescription}
                      onChange={(e) => setQuizDescription(e.target.value)}
                      placeholder="Brief description of the quiz..."
                      rows={3}
                      className="w-full px-3 py-2 border rounded-md dark:bg-slate-700 dark:border-slate-600"
                      disabled={isGenerating}
                    />
                  </div>

                  {/* Difficulty Slider */}
                  <div>
                    <label className="block text-sm font-medium mb-2">
                      Difficulty Level: <span className="font-bold text-blue-600 dark:text-blue-400">{difficulty}</span>
                    </label>
                    <div className="flex items-center gap-4">
                      <span className="text-sm text-gray-600 dark:text-slate-400">Easy</span>
                      <input
                        type="range"
                        min="0"
                        max="2"
                        step="1"
                        value={difficulty === "Easy" ? 0 : difficulty === "Medium" ? 1 : 2}
                        onChange={(e) => {
                          const val = parseInt(e.target.value);
                          setDifficulty(val === 0 ? "Easy" : val === 1 ? "Medium" : "Hard");
                        }}
                        className="flex-1"
                        disabled={isGenerating}
                      />
                      <span className="text-sm text-gray-600 dark:text-slate-400">Hard</span>
                    </div>
                  </div>

                  {/* Question Type */}
                  <div>
                    <label className="block text-sm font-medium mb-2">
                      Question Type
                    </label>
                    <div className="flex gap-3">
                      <button
                        type="button"
                        onClick={() => setQuestionType("Theoretical Based")}
                        className={`flex-1 px-4 py-3 rounded-lg border-2 transition-all ${
                          questionType === "Theoretical Based"
                            ? "border-blue-500 bg-blue-50 dark:bg-blue-900/20 text-blue-700 dark:text-blue-300"
                            : "border-gray-300 dark:border-slate-600 hover:border-blue-300"
                        }`}
                        disabled={isGenerating}
                      >
                        <div className="text-2xl mb-1">📚</div>
                        <div className="text-sm font-medium">Theoretical Based</div>
                      </button>
                      <button
                        type="button"
                        onClick={() => setQuestionType("Scenario Based")}
                        className={`flex-1 px-4 py-3 rounded-lg border-2 transition-all ${
                          questionType === "Scenario Based"
                            ? "border-blue-500 bg-blue-50 dark:bg-blue-900/20 text-blue-700 dark:text-blue-300"
                            : "border-gray-300 dark:border-slate-600 hover:border-blue-300"
                        }`}
                        disabled={isGenerating}
                      >
                        <div className="text-2xl mb-1">🎯</div>
                        <div className="text-sm font-medium">Scenario Based</div>
                      </button>
                    </div>
                  </div>

                  {/* Emphasize */}
                  <div>
                    <label className="block text-sm font-medium mb-2">
                      Emphasize (Optional)
                    </label>
                    <input
                      type="text"
                      value={emphasize}
                      onChange={(e) => setEmphasize(e.target.value)}
                      placeholder="e.g., 'Focus on practical examples' or 'Emphasize definitions'"
                      className="w-full px-3 py-2 border rounded-md dark:bg-slate-700 dark:border-slate-600"
                      disabled={isGenerating}
                    />
                    <p className="text-xs text-gray-500 dark:text-slate-400 mt-1">
                      Provide additional guidance to the AI about what to emphasize in the quiz
                    </p>
                  </div>

                  {/* Number of Questions */}
                  <div>
                    <label className="block text-sm font-medium mb-2">
                      Number of Questions (1-50)
                    </label>
                    <input
                      type="number"
                      min="1"
                      max="50"
                      value={numQuestions}
                      onChange={(e) => setNumQuestions(e.target.value === "" ? "" : parseInt(e.target.value))}
                      className="w-full px-3 py-2 border rounded-md dark:bg-slate-700 dark:border-slate-600"
                      disabled={isGenerating}
                    />
                  </div>

                  {/* Max Marks */}
                  <div>
                    <label className="block text-sm font-medium mb-2">
                      Total Marks (Optional)
                    </label>
                    <input
                      type="number"
                      min="1"
                      step="1"
                      value={maxMarks}
                      onChange={(e) => setMaxMarks(e.target.value)}
                      placeholder="Leave empty for default (1 mark per question)"
                      className="w-full px-3 py-2 border rounded-md dark:bg-slate-700 dark:border-slate-600"
                      disabled={isGenerating}
                    />
                    {maxMarks && numQuestions && parseInt(maxMarks as string) % numQuestions !== 0 && (
                      <p className="text-xs text-amber-600 dark:text-amber-400 mt-1">
                        Note: {parseInt(maxMarks as string)} marks ÷ {numQuestions} questions = {(parseInt(maxMarks as string) / numQuestions).toFixed(2)} marks per question
                      </p>
                    )}
                  </div>

                  {/* Lock After Deadline */}
                  <div className="flex items-center gap-3">
                    <input
                      type="checkbox"
                      id="lockAfterDeadline"
                      checked={lockAfterDeadline}
                      onChange={(e) => setLockAfterDeadline(e.target.checked)}
                      className="w-4 h-4"
                      disabled={isGenerating}
                    />
                    <label htmlFor="lockAfterDeadline" className="text-sm font-medium cursor-pointer">
                      Lock quiz after deadline (students cannot submit after deadline)
                    </label>
                  </div>

                  {/* Time Limit */}
                  <div>
                    <label className="block text-sm font-medium mb-2">
                      Time Limit (Optional, in minutes)
                    </label>
                    <input
                      type="number"
                      min="1"
                      step="1"
                      value={timeLimit}
                      onChange={(e) => setTimeLimit(e.target.value)}
                      placeholder="Leave empty for no time limit"
                      className="w-full px-3 py-2 border rounded-md dark:bg-slate-700 dark:border-slate-600"
                      disabled={isGenerating}
                    />
                  </div>

                  {/* Deadline */}
                  <div>
                    <label className="block text-sm font-medium mb-2">
                      Quiz Deadline <span className="text-red-500">*</span>
                    </label>
                    <input
                      type="datetime-local"
                      value={deadline}
                      onChange={(e) => setDeadline(e.target.value)}
                      className="w-full px-3 py-2 border rounded-md dark:bg-slate-700 dark:border-slate-600"
                      disabled={isGenerating}
                      required
                    />
                  </div>

                  {/* Generate Button */}
                  <div>
                    <Button
                      label={isGenerating ? "Generating..." : "Generate Quiz"}
                      color="info"
                      onClick={handleGenerateQuiz}
                      disabled={isGenerating || !selectedPdf || !deadline}
                      className="w-full"
                    />
                    
                    {/* Generation Status */}
                    {generationStatus && (
                      <div className="mt-3 text-center">
                        <p className="text-sm font-medium text-blue-600 dark:text-blue-400 animate-pulse">
                          {generationStatus}
                        </p>
                      </div>
                    )}
                  </div>

                  {/* Error Display */}
                  {error && (
                    <div className="bg-red-50 dark:bg-red-900/20 border border-red-200 dark:border-red-800 rounded-lg p-4">
                      <p className="text-sm text-red-800 dark:text-red-200">{error}</p>
                    </div>
                  )}

                  {/* Generated Quiz Display */}
                  {generatedQuiz && (
                    <div className="space-y-4">
                      <div className="flex items-center justify-between">
                        <h3 className="text-lg font-bold">Generated Quiz</h3>
                        <Button
                          label="Copy to Clipboard"
                          color="success"
                          small
                          onClick={() => copyToClipboard(generatedQuiz.raw_text)}
                        />
                      </div>

                      <div className="bg-gray-50 dark:bg-slate-900 rounded-lg p-4 space-y-1">
                        <p><strong>Total Questions:</strong> {generatedQuiz.total_questions}</p>
                        <p><strong>Total Marks:</strong> {generatedQuiz.total_marks}</p>
                        {generatedQuiz.marks_per_question && (
                          <p><strong>Marks per Question:</strong> {generatedQuiz.marks_per_question}</p>
                        )}
                      </div>

                      <div className="space-y-4 max-h-96 overflow-y-auto">
                        {generatedQuiz.questions.map((q: any, idx: number) => (
                          <div key={idx} className="bg-white dark:bg-slate-800 border dark:border-slate-700 rounded-lg p-4">
                            <p className="font-semibold mb-2">
                              {q.question_number}. {q.question_text}
                            </p>
                            <div className="space-y-1 ml-4">
                              {Object.entries(q.options).map(([key, value]: [string, any]) => (
                                <p key={key} className={key === q.correct_answer ? "text-green-600 dark:text-green-400 font-semibold" : ""}>
                                  {key}. {value}
                                </p>
                              ))}
                            </div>
                            <p className="mt-2 text-sm text-green-600 dark:text-green-400">
                              <strong>Correct: {q.correct_answer}</strong>
                            </p>
                          </div>
                        ))}
                      </div>
                    </div>
                  )}
                </>
              )}
            </div>
          ) : activeTab === "assignment" ? (
            <div className="space-y-4">
              {/* Info Box */}
              <div className="bg-blue-50 dark:bg-blue-900/20 border border-blue-200 dark:border-blue-800 rounded-lg p-4">
                <p className="text-sm text-blue-800 dark:text-blue-200">
                  <strong>Note:</strong> Assignment generation creates a DOCX file with questions based on your PDF material.
                  The file will be attached to the assignment automatically.
                </p>
              </div>

              {pdfMaterials.length === 0 ? (
                <div className="text-center py-12">
                  <p className="text-gray-600 dark:text-slate-400">
                    No PDF files available in course materials.
                  </p>
                  <p className="text-sm text-gray-500 dark:text-slate-500 mt-2">
                    Please upload a PDF file to the course timeline first.
                  </p>
                </div>
              ) : (
                <>
                  {/* PDF Selection */}
                  <div>
                    <label className="block text-sm font-medium mb-2">Select PDF Material</label>
                    <select
                      value={assignmentPdf || ""}
                      onChange={(e) => setAssignmentPdf(parseInt(e.target.value))}
                      className="w-full px-3 py-2 border rounded-md dark:bg-slate-700 dark:border-slate-600"
                      disabled={isGeneratingAssignment}
                    >
                      <option value="">-- Select a PDF file --</option>
                      {pdfMaterials.map((pdf) => (
                        <option key={pdf.id} value={pdf.id}>
                          {pdf.name}
                        </option>
                      ))}
                    </select>
                  </div>

                  {/* Assignment Name */}
                  <div>
                    <label className="block text-sm font-medium mb-2">
                      Assignment Name (Optional)
                    </label>
                    <input
                      type="text"
                      value={assignmentName}
                      onChange={(e) => setAssignmentName(e.target.value)}
                      placeholder="Defaults to 'Assignment'"
                      className="w-full px-3 py-2 border rounded-md dark:bg-slate-700 dark:border-slate-600"
                      disabled={isGeneratingAssignment}
                    />
                  </div>

                  {/* Assignment Description */}
                  <div>
                    <label className="block text-sm font-medium mb-2">
                      Assignment Description (Optional)
                    </label>
                    <textarea
                      value={assignmentDescription}
                      onChange={(e) => setAssignmentDescription(e.target.value)}
                      placeholder="Brief description of the assignment..."
                      rows={3}
                      className="w-full px-3 py-2 border rounded-md dark:bg-slate-700 dark:border-slate-600"
                      disabled={isGeneratingAssignment}
                    />
                  </div>

                  {/* Difficulty Slider */}
                  <div>
                    <label className="block text-sm font-medium mb-2">
                      Difficulty Level: <span className="font-bold text-blue-600 dark:text-blue-400">{assignmentDifficulty}</span>
                    </label>
                    <div className="flex items-center gap-4">
                      <span className="text-sm text-gray-600 dark:text-slate-400">Easy</span>
                      <input
                        type="range"
                        min="0"
                        max="2"
                        step="1"
                        value={assignmentDifficulty === "Easy" ? 0 : assignmentDifficulty === "Medium" ? 1 : 2}
                        onChange={(e) => {
                          const val = parseInt(e.target.value);
                          setAssignmentDifficulty(val === 0 ? "Easy" : val === 1 ? "Medium" : "Hard");
                        }}
                        className="flex-1"
                        disabled={isGeneratingAssignment}
                      />
                      <span className="text-sm text-gray-600 dark:text-slate-400">Hard</span>
                    </div>
                  </div>

                  {/* Question Type */}
                  <div>
                    <label className="block text-sm font-medium mb-2">
                      Question Type
                    </label>
                    <div className="flex gap-3">
                      <button
                        type="button"
                        onClick={() => setAssignmentQuestionType("Theoretical Based")}
                        className={`flex-1 px-4 py-3 rounded-lg border-2 transition-all ${
                          assignmentQuestionType === "Theoretical Based"
                            ? "border-blue-500 bg-blue-50 dark:bg-blue-900/20 text-blue-700 dark:text-blue-300"
                            : "border-gray-300 dark:border-slate-600 hover:border-blue-300"
                        }`}
                        disabled={isGeneratingAssignment}
                      >
                        <div className="text-2xl mb-1">📚</div>
                        <div className="text-sm font-medium">Theoretical Based</div>
                      </button>
                      <button
                        type="button"
                        onClick={() => setAssignmentQuestionType("Scenario Based")}
                        className={`flex-1 px-4 py-3 rounded-lg border-2 transition-all ${
                          assignmentQuestionType === "Scenario Based"
                            ? "border-blue-500 bg-blue-50 dark:bg-blue-900/20 text-blue-700 dark:text-blue-300"
                            : "border-gray-300 dark:border-slate-600 hover:border-blue-300"
                        }`}
                        disabled={isGeneratingAssignment}
                      >
                        <div className="text-2xl mb-1">🎯</div>
                        <div className="text-sm font-medium">Scenario Based</div>
                      </button>
                    </div>
                  </div>

                  {/* Emphasize */}
                  <div>
                    <label className="block text-sm font-medium mb-2">
                      Emphasize (Optional)
                    </label>
                    <input
                      type="text"
                      value={assignmentEmphasize}
                      onChange={(e) => setAssignmentEmphasize(e.target.value)}
                      placeholder="e.g., 'Focus on practical applications' or 'Emphasize theoretical concepts'"
                      className="w-full px-3 py-2 border rounded-md dark:bg-slate-700 dark:border-slate-600"
                      disabled={isGeneratingAssignment}
                    />
                    <p className="text-xs text-gray-500 dark:text-slate-400 mt-1">
                      Provide additional guidance to the AI about what to emphasize in the assignment
                    </p>
                  </div>

                  {/* Number of Questions */}
                  <div>
                    <label className="block text-sm font-medium mb-2">
                      Number of Questions (1-50)
                    </label>
                    <input
                      type="number"
                      min="1"
                      max="50"
                      value={assignmentNumQuestions}
                      onChange={(e) => setAssignmentNumQuestions(e.target.value === "" ? "" : parseInt(e.target.value))}
                      className="w-full px-3 py-2 border rounded-md dark:bg-slate-700 dark:border-slate-600"
                      disabled={isGeneratingAssignment}
                    />
                  </div>

                  {/* Max Marks */}
                  <div>
                    <label className="block text-sm font-medium mb-2">
                      Total Marks <span className="text-red-500">*</span>
                    </label>
                    <input
                      type="number"
                      min="1"
                      step="1"
                      value={assignmentMaxMarks}
                      onChange={(e) => setAssignmentMaxMarks(e.target.value)}
                      placeholder="e.g., 100"
                      className="w-full px-3 py-2 border rounded-md dark:bg-slate-700 dark:border-slate-600"
                      disabled={isGeneratingAssignment}
                      required
                    />
                  </div>

                  {/* Deadline */}
                  <div>
                    <label className="block text-sm font-medium mb-2">
                      Assignment Deadline <span className="text-red-500">*</span>
                    </label>
                    <input
                      type="datetime-local"
                      value={assignmentDeadline}
                      onChange={(e) => setAssignmentDeadline(e.target.value)}
                      className="w-full px-3 py-2 border rounded-md dark:bg-slate-700 dark:border-slate-600"
                      disabled={isGeneratingAssignment}
                      required
                    />
                  </div>

                  {/* Requires Handwriting Analysis */}
                  <div>
                    <label className="block text-sm font-medium mb-2">
                      Requires Handwriting Analysis
                    </label>
                    <select
                      value={assignmentRequiresHandwriting ? "true" : "false"}
                      onChange={(e) => setAssignmentRequiresHandwriting(e.target.value === "true")}
                      className="w-full px-3 py-2 border rounded-md dark:bg-slate-700 dark:border-slate-600"
                      disabled={isGeneratingAssignment}
                    >
                      <option value="false">No - Regular assignment</option>
                      <option value="true">Yes - Enable forensic analysis</option>
                    </select>
                  </div>

                  {/* Generate Button */}
                  <div>
                    <Button
                      label={isGeneratingAssignment ? "Generating..." : "Generate Assignment"}
                      color="success"
                      onClick={handleGenerateAssignment}
                      disabled={isGeneratingAssignment || !assignmentPdf || !assignmentDeadline || !assignmentMaxMarks}
                      className="w-full"
                    />
                    
                    {/* Generation Status */}
                    {assignmentGenerationStatus && (
                      <div className="mt-3 text-center">
                        <p className="text-sm font-medium text-green-600 dark:text-green-400 animate-pulse">
                          {assignmentGenerationStatus}
                        </p>
                      </div>
                    )}
                  </div>

                  {/* Error Display */}
                  {assignmentError && (
                    <div className="bg-red-50 dark:bg-red-900/20 border border-red-200 dark:border-red-800 rounded-lg p-4">
                      <p className="text-sm text-red-800 dark:text-red-200">{assignmentError}</p>
                    </div>
                  )}

                  {/* Generated Assignment Display */}
                  {generatedAssignment && (
                    <div className="space-y-4">
                      <div className="flex items-center justify-between">
                        <h3 className="text-lg font-bold">Generated Assignment</h3>
                      </div>

                      <div className="bg-gray-50 dark:bg-slate-900 rounded-lg p-4 space-y-1">
                        <p><strong>Assignment ID:</strong> {generatedAssignment.assignment_id}</p>
                        <p><strong>Total Questions:</strong> {generatedAssignment.total_questions}</p>
                        <p><strong>Total Marks:</strong> {generatedAssignment.total_marks}</p>
                        <p className="text-sm text-green-600 dark:text-green-400 mt-2">
                          ✅ Assignment file created and attached successfully!
                        </p>
                      </div>

                      <div className="space-y-2 max-h-64 overflow-y-auto">
                        {generatedAssignment.questions.map((q: any, idx: number) => (
                          <div key={idx} className="bg-white dark:bg-slate-800 border dark:border-slate-700 rounded-lg p-3">
                            <p className="font-medium">
                              {q.question_number}. {q.question_text}
                            </p>
                          </div>
                        ))}
                      </div>
                    </div>
                  )}
                </>
              )}
            </div>
          ) : (
            <div className="space-y-4">
              <div className="bg-blue-50 dark:bg-blue-900/20 border border-blue-200 dark:border-blue-800 rounded-lg p-4">
                <p className="text-sm text-blue-800 dark:text-blue-200">
                  <strong>Note:</strong> Exam generation creates downloadable DOCX files directly and does not save to timeline.
                </p>
              </div>

              <div>
                <label className="block text-sm font-medium mb-2">Select source PDF materials (one or more)</label>
                <div className="space-y-2 max-h-52 overflow-y-auto border rounded-md p-3 dark:border-slate-600">
                  {pdfMaterials.map((pdf) => (
                    <label key={pdf.id} className="flex items-center gap-2 text-sm">
                      <input
                        type="checkbox"
                        checked={examPdfIds.includes(pdf.id)}
                        onChange={(e) => handleToggleExamPdf(pdf.id, e.target.checked)}
                        disabled={isGeneratingExam}
                      />
                      <span>{pdf.name}</span>
                    </label>
                  ))}
                </div>
              </div>

              <div>
                <label className="block text-sm font-medium mb-2">Paper Name</label>
                <input
                  type="text"
                  value={examName}
                  onChange={(e) => setExamName(e.target.value)}
                  className="w-full px-3 py-2 border rounded-md dark:bg-slate-700 dark:border-slate-600"
                  placeholder="e.g. Mid Term Exam or Final Term Exam"
                  disabled={isGeneratingExam}
                />
              </div>

              <div>
                <label className="block text-sm font-medium mb-2">Exam Description (Optional)</label>
                <textarea
                  value={examDescription}
                  onChange={(e) => setExamDescription(e.target.value)}
                  className="w-full px-3 py-2 border rounded-md dark:bg-slate-700 dark:border-slate-600"
                  rows={2}
                  disabled={isGeneratingExam}
                />
              </div>

              <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                <div>
                  <label className="block text-sm font-medium mb-2">Total Marks *</label>
                  <input
                    type="number"
                    min="1"
                    value={examTotalMarks}
                    onChange={(e) => setExamTotalMarks(e.target.value)}
                    className="w-full px-3 py-2 border rounded-md dark:bg-slate-700 dark:border-slate-600"
                    disabled={isGeneratingExam}
                  />
                </div>
                <div>
                  <label className="block text-sm font-medium mb-2">Duration (minutes, optional)</label>
                  <input
                    type="number"
                    min="1"
                    value={examDurationMinutes}
                    onChange={(e) => setExamDurationMinutes(e.target.value)}
                    className="w-full px-3 py-2 border rounded-md dark:bg-slate-700 dark:border-slate-600"
                    disabled={isGeneratingExam}
                  />
                </div>
              </div>

              <div>
                <label className="block text-sm font-medium mb-2">Difficulty: {examDifficulty}</label>
                <input
                  type="range"
                  min="0"
                  max="2"
                  step="1"
                  value={examDifficulty === "Easy" ? 0 : examDifficulty === "Medium" ? 1 : 2}
                  onChange={(e) => {
                    const val = parseInt(e.target.value);
                    setExamDifficulty(val === 0 ? "Easy" : val === 1 ? "Medium" : "Hard");
                  }}
                  className="w-full"
                  disabled={isGeneratingExam}
                />
              </div>

              <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
                <label className="flex items-center gap-2 text-sm">
                  <input type="checkbox" checked={examIncludeMcq} onChange={(e) => setExamIncludeMcq(e.target.checked)} disabled={isGeneratingExam} />
                  Include MCQs
                </label>
                <label className="flex items-center gap-2 text-sm">
                  <input type="checkbox" checked={examIncludeScenario} onChange={(e) => setExamIncludeScenario(e.target.checked)} disabled={isGeneratingExam} />
                  Include Scenario-Based
                </label>
                <label className="flex items-center gap-2 text-sm">
                  <input type="checkbox" checked={examIncludeConceptual} onChange={(e) => setExamIncludeConceptual(e.target.checked)} disabled={isGeneratingExam} />
                  Include Conceptual
                </label>
              </div>

              <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
                <input type="number" min="0" value={examMcqCount} onChange={(e) => setExamMcqCount(e.target.value)} placeholder="MCQ count" className="w-full px-3 py-2 border rounded-md dark:bg-slate-700 dark:border-slate-600" disabled={isGeneratingExam || !examIncludeMcq} />
                <input type="number" min="0" value={examScenarioCount} onChange={(e) => setExamScenarioCount(e.target.value)} placeholder="Scenario count" className="w-full px-3 py-2 border rounded-md dark:bg-slate-700 dark:border-slate-600" disabled={isGeneratingExam || !examIncludeScenario} />
                <input type="number" min="0" value={examConceptualCount} onChange={(e) => setExamConceptualCount(e.target.value)} placeholder="Conceptual count" className="w-full px-3 py-2 border rounded-md dark:bg-slate-700 dark:border-slate-600" disabled={isGeneratingExam || !examIncludeConceptual} />
              </div>

              <div>
                <label className="block text-sm font-medium mb-2">Additional Instructions (for students)</label>
                <textarea
                  value={examAdditionalInstructions}
                  onChange={(e) => setExamAdditionalInstructions(e.target.value)}
                  rows={3}
                  className="w-full px-3 py-2 border rounded-md dark:bg-slate-700 dark:border-slate-600"
                  disabled={isGeneratingExam}
                />
              </div>
              <div>
                <label className="block text-sm font-medium mb-2">Emphasize (A.I instructions)</label>
                <input
                  type="text"
                  value={examEmphasize}
                  onChange={(e) => setExamEmphasize(e.target.value)}
                  className="w-full px-3 py-2 border rounded-md dark:bg-slate-700 dark:border-slate-600"
                  disabled={isGeneratingExam}
                />
              </div>
              <label className="flex items-center gap-2 text-sm">
                <input type="checkbox" checked={examIncludeMarkingKey} onChange={(e) => setExamIncludeMarkingKey(e.target.checked)} disabled={isGeneratingExam} />
                Include marking key download
              </label>

              <Button
                label={isGeneratingExam ? "Generating..." : "Generate Exam"}
                color="info"
                onClick={handleGenerateExam}
                disabled={isGeneratingExam || examPdfIds.length === 0 || !examTotalMarks}
                className="w-full"
              />
              {examGenerationStatus && <p className="text-sm text-blue-600 dark:text-blue-400">{examGenerationStatus}</p>}
              {examError && <p className="text-sm text-red-600 dark:text-red-400">{examError}</p>}
              {generatedExam && (
                <div className="bg-gray-50 dark:bg-slate-900 rounded-lg p-4 space-y-1">
                  <p><strong>Exam:</strong> {generatedExam.exam_name}</p>
                  <p><strong>Total Marks:</strong> {generatedExam.total_marks}</p>
                  <p className="text-green-600 dark:text-green-400">Downloaded successfully.</p>
                </div>
              )}
            </div>
          )}
        </div>

        {/* Footer */}
        <div className="border-t dark:border-slate-700 p-4 flex justify-end">
          <Button label="Close" color="white" onClick={onClose} />
        </div>
      </div>
    </div>
  );
}

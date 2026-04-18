"use client";

import { useState } from "react";
import CardBoxModal from "../../../_components/CardBox/Modal";
import FormField from "../../../_components/FormField";
import Button from "../../../_components/Button";
import { mdiUpload, mdiFileDocument } from "@mdi/js";
import { submitAssignment, uploadCourseFile, Assignment, AssignmentSubmission } from "@/lib/api";
import { ApiError } from "@/lib/api";

interface SubmitAssignmentModalProps {
  isActive: boolean;
  assignment: Assignment;
  courseId: number;
  onClose: () => void;
  onSuccess: () => void;
}

export default function SubmitAssignmentModal({
  isActive,
  assignment,
  courseId,
  onClose,
  onSuccess,
}: SubmitAssignmentModalProps) {
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    if (e.target.files && e.target.files[0]) {
      setSelectedFile(e.target.files[0]);
      setError(null);
    }
  };

  const handleSubmit = async () => {
    if (!selectedFile) {
      setError("Please select a file to upload");
      return;
    }

    try {
      setUploading(true);
      setError(null);

      // First upload the file
      const upload = await uploadCourseFile(courseId, selectedFile, "Student");

      // Then submit the assignment with the upload ID
      const submission = await submitAssignment({
        assignment_id: assignment.id,
        upload_id: upload.id,
      });

      onSuccess();
      onClose();
      setSelectedFile(null);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to submit assignment");
    } finally {
      setUploading(false);
    }
  };

  const isLocked = assignment.lock_after_deadline && new Date(assignment.deadline) < new Date();

  return (
    <CardBoxModal
      title="Submit Assignment"
      buttonColor="info"
      buttonLabel={uploading ? "Uploading..." : "Submit Assignment"}
      isActive={isActive}
      onConfirm={handleSubmit}
      onCancel={onClose}
    >
      {error && (
        <div className="mb-4 p-3 bg-red-100 text-red-700 rounded-md dark:bg-red-900/20 dark:text-red-400">
          {error}
        </div>
      )}

      {isLocked && (
        <div className="mb-4 p-3 bg-yellow-100 text-yellow-700 rounded-md dark:bg-yellow-900/20 dark:text-yellow-400">
          This assignment is locked. The deadline has passed and submissions are no longer accepted.
        </div>
      )}

      <div className="mb-4">
        <h3 className="font-semibold mb-2">{assignment.title}</h3>
        {assignment.description && (
          <p className="text-sm text-gray-600 dark:text-slate-400 mb-2">{assignment.description}</p>
        )}
        <p className="text-xs text-gray-500 dark:text-slate-400">
          Deadline: {new Date(assignment.deadline).toLocaleString("en-US", {
            month: "numeric",
            day: "numeric",
            year: "numeric",
            hour: "numeric",
            minute: "2-digit",
            hour12: true,
          })}
        </p>
        <p className="text-xs text-gray-500 dark:text-slate-400">
          Total Marks: {(() => {
            const num = typeof assignment.total_marks === "string" ? parseFloat(assignment.total_marks) : assignment.total_marks;
            return num % 1 === 0 ? num.toString() : num.toFixed(2);
          })()}
        </p>
      </div>

      {assignment.requires_typed_plagiarism && (
        <div className="mb-4 p-3 bg-blue-50 text-blue-700 rounded-md dark:bg-blue-900/20 dark:text-blue-400 text-sm">
          Plagiarism check enabled. Submit a typed document (.txt, .docx, or .pdf). Your submission will be compared against other submissions.
        </div>
      )}

      <FormField label="Upload File" labelFor="file">
        {({ className }) => (
          <div>
            <input
              type="file"
              id="file"
              onChange={handleFileChange}
              className="hidden"
              accept={assignment.requires_typed_plagiarism ? ".txt,.docx,.pdf" : undefined}
              disabled={isLocked || uploading}
            />
            <label
              htmlFor="file"
              className={`${className} cursor-pointer flex items-center justify-center border-2 border-dashed ${
                selectedFile
                  ? "border-green-500 bg-green-50 dark:bg-green-900/20"
                  : "border-gray-300 dark:border-slate-600"
              }`}
            >
              {selectedFile ? (
                <div className="flex items-center space-x-2">
                  <span className="text-green-600 dark:text-green-400">✓</span>
                  <span className="text-sm">{selectedFile.name}</span>
                  <span className="text-xs text-gray-500">
                    ({(selectedFile.size / 1024 / 1024).toFixed(2)} MB)
                  </span>
                </div>
              ) : (
                <div className="flex flex-col items-center space-y-2">
                  <span className="text-gray-500 dark:text-slate-400">Click to select file</span>
                  <span className="text-xs text-gray-400 dark:text-slate-500">
                    {assignment.requires_typed_plagiarism
                      ? "Accepted: .txt, .docx, .pdf"
                      : "or drag and drop"}
                  </span>
                </div>
              )}
            </label>
            {selectedFile && (
              <Button
                icon={mdiFileDocument}
                label="Change File"
                color="info"
                small
                onClick={() => {
                  setSelectedFile(null);
                  const input = document.getElementById("file") as HTMLInputElement;
                  if (input) input.value = "";
                }}
                className="mt-2"
              />
            )}
          </div>
        )}
      </FormField>
    </CardBoxModal>
  );
}


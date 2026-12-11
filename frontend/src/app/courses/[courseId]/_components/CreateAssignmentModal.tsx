"use client";

import { useState } from "react";
import { Field, Formik } from "formik";
import CardBoxModal from "../../../_components/CardBox/Modal";
import FormField from "../../../_components/FormField";
import { createAssignmentWithFile, updateAssignmentWithFile, Assignment, API_BASE_URL } from "@/lib/api";
import { ApiError } from "@/lib/api";
import { HANDWRITING, useAddons } from "../../../_lib/addons";

interface CreateAssignmentModalProps {
  isActive: boolean;
  courseId: number;
  assignment?: Assignment | null;
  onClose: () => void;
  onSuccess: () => void;
}

export default function CreateAssignmentModal({
  isActive,
  courseId,
  assignment,
  onClose,
  onSuccess,
}: CreateAssignmentModalProps) {
  const isEdit = !!assignment;
  const { has } = useAddons();
  const handwritingAddon = has(HANDWRITING);
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [removeFile, setRemoveFile] = useState(false);
  const [saveError, setSaveError] = useState<string | null>(null);

  const handleSubmit = async (values: {
    title: string;
    description: string;
    deadline: string;
    lock_after_deadline: boolean;
    total_marks: string;
    requires_typed_plagiarism: boolean;
    is_coding_assignment: boolean;
    difficulty: string;
    requires_handwriting: boolean;
  }) => {
    setSaveError(null);
    try {
      if (isEdit && assignment) {
        await updateAssignmentWithFile(
          assignment.id,
          values.title,
          values.description || undefined,
          values.deadline,
          values.lock_after_deadline,
          values.total_marks || "2.00",
          values.requires_typed_plagiarism,
          values.is_coding_assignment,
          selectedFile || undefined,
          removeFile,
          values.difficulty,
          handwritingAddon ? values.requires_handwriting : undefined
        );
      } else {
        await createAssignmentWithFile(
          courseId,
          values.title,
          values.description || "",
          values.deadline,
          values.lock_after_deadline,
          values.total_marks || "2.00",
          values.requires_typed_plagiarism,
          values.is_coding_assignment,
          selectedFile || undefined,
          values.difficulty,
          handwritingAddon ? values.requires_handwriting : undefined
        );
      }

      onSuccess();
      onClose();
      setSelectedFile(null);
      setRemoveFile(false);
    } catch (err) {
      console.error("Failed to save assignment:", err);
      setSaveError(err instanceof ApiError ? err.message : "Couldn't save the assignment. Try again.");
    }
  };

  const initialValues = {
    title: assignment?.title || "",
    description: assignment?.description || "",
    deadline: assignment
      ? new Date(assignment.deadline).toISOString().slice(0, 16)
      : new Date().toISOString().slice(0, 16),
    lock_after_deadline: assignment?.lock_after_deadline ?? true,
    total_marks: assignment?.total_marks || "2.00",
    requires_typed_plagiarism: assignment?.requires_typed_plagiarism ?? false,
    is_coding_assignment: assignment?.is_coding_assignment ?? false,
    difficulty: assignment?.difficulty || "Medium",
    requires_handwriting: assignment?.requires_handwriting ?? false,
  };

  const handleFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    if (e.target.files && e.target.files[0]) {
      setSelectedFile(e.target.files[0]);
      setRemoveFile(false);
    }
  };

  const handleRemoveFile = () => {
    setSelectedFile(null);
    setRemoveFile(true);
  };

  return (
    <Formik initialValues={initialValues} onSubmit={handleSubmit}>
      {({ submitForm, values, setFieldValue }) => (
        <CardBoxModal
          title={isEdit ? "Edit Assignment" : "Create New Assignment"}
          buttonColor="info"
          buttonLabel={isEdit ? "Update Assignment" : "Create Assignment"}
          isActive={isActive}
          onConfirm={submitForm}
          onCancel={() => {
            onClose();
            setSelectedFile(null);
            setRemoveFile(false);
          }}
        >
          <div className="px-1">
          {saveError && <p role="alert" className="mb-3 rounded border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-900">{saveError}</p>}
          <FormField label="Title" labelFor="title">
            {({ className }) => (
              <Field
                name="title"
                id="title"
                placeholder="Enter assignment title"
                className={className}
                required
              />
            )}
          </FormField>

          <FormField label="Description" labelFor="description" hasTextareaHeight>
            {({ className }) => (
              <Field
                name="description"
                id="description"
                component="textarea"
                placeholder="Enter assignment description (optional)"
                className={className}
              />
            )}
          </FormField>

          <FormField label="Assignment File (Optional)" labelFor="assignment_file">
            {({ className }) => (
              <div className="space-y-2">
                <input
                  type="file"
                  id="assignment_file"
                  onChange={handleFileChange}
                  className={className}
                  accept=".pdf,.doc,.docx,.txt,.png,.jpg,.jpeg"
                />
                {selectedFile && (
                  <p className="text-sm text-gray-600 ">
                    Selected: {selectedFile.name}
                  </p>
                )}
                {isEdit && assignment?.assignment_file && !selectedFile && !removeFile && (
                  <div className="flex items-center gap-2">
                    <p className="text-sm text-gray-600 ">
                      Current file: {assignment.assignment_file.name}
                    </p>
                    <button
                      type="button"
                      onClick={handleRemoveFile}
                      className="text-xs text-red-600 hover:text-red-800  "
                    >
                      Remove
                    </button>
                  </div>
                )}
                {removeFile && (
                  <p className="text-sm text-orange-600 ">
                    File will be removed on save
                  </p>
                )}
              </div>
            )}
          </FormField>

          <FormField label="Deadline" labelFor="deadline">
            {({ className }) => (
              <Field
                name="deadline"
                id="deadline"
                type="datetime-local"
                className={className}
                required
              />
            )}
          </FormField>

          <FormField label="Total Marks" labelFor="total_marks">
            {({ className }) => (
              <Field
                name="total_marks"
                id="total_marks"
                type="number"
                step="0.1"
                min="0"
                placeholder="2.00"
                className={className}
                required
              />
            )}
          </FormField>

          <FormField label="Lock After Deadline" labelFor="lock_after_deadline">
            {({ className }) => (
              <Field name="lock_after_deadline" id="lock_after_deadline">
                {({ field }: any) => (
                  <select
                    {...field}
                    className={className}
                    value={values.lock_after_deadline ? "true" : "false"}
                    onChange={(e) => setFieldValue("lock_after_deadline", e.target.value === "true")}
                  >
                    <option value="true">Yes - Lock submissions after deadline</option>
                    <option value="false">No - Allow late submissions</option>
                  </select>
                )}
              </Field>
            )}
          </FormField>

          <FormField label="Typed Document Plagiarism Check" labelFor="requires_typed_plagiarism">
            {({ className }) => (
              <Field name="requires_typed_plagiarism" id="requires_typed_plagiarism">
                {({ field }: any) => (
                  <select
                    {...field}
                    className={className}
                    value={values.requires_typed_plagiarism ? "true" : "false"}
                    onChange={(e) => setFieldValue("requires_typed_plagiarism", e.target.value === "true")}
                  >
                    <option value="false">No - Regular assignment</option>
                    <option value="true">Yes - Check .txt / .docx / .pdf for plagiarism</option>
                  </select>
                )}
              </Field>
            )}
          </FormField>

          {handwritingAddon && (
            <FormField label="Handwriting verification" labelFor="requires_handwriting" help="Students hand in handwritten work. It is read, compared with their enrolled handwriting and checked for similarity. Students need approved handwriting samples first.">
              {({ className }) => (
                <Field name="requires_handwriting" id="requires_handwriting">
                  {({ field }: any) => (
                    <select
                      {...field}
                      className={className}
                      value={values.requires_handwriting ? "true" : "false"}
                      onChange={(e) => setFieldValue("requires_handwriting", e.target.value === "true")}
                    >
                      <option value="false">No - Regular assignment</option>
                      <option value="true">Yes - Verify the handwriting</option>
                    </select>
                  )}
                </Field>
              )}
            </FormField>
          )}

          <FormField label="Difficulty Level" labelFor="difficulty">
            {({ className }) => (
              <Field name="difficulty" id="difficulty">
                {({ field }: any) => (
                  <select
                    {...field}
                    className={className}
                    value={values.difficulty}
                    onChange={(e) => setFieldValue("difficulty", e.target.value)}
                  >
                    <option value="Easy">Easy — Recall & foundational understanding</option>
                    <option value="Medium">Medium — Application & light analysis</option>
                    <option value="Hard">Hard — Scenario-based & synthesis</option>
                  </select>
                )}
              </Field>
            )}
          </FormField>

          {values.requires_typed_plagiarism && (
            <FormField label="Coding Assignment" labelFor="is_coding_assignment">
              {({ className }) => (
                <Field name="is_coding_assignment" id="is_coding_assignment">
                  {({ field }: any) => (
                    <select
                      {...field}
                      className={className}
                      value={values.is_coding_assignment ? "true" : "false"}
                      onChange={(e) => setFieldValue("is_coding_assignment", e.target.value === "true")}
                    >
                      <option value="false">No - Typed essay / report (flag at 70% similarity)</option>
                      <option value="true">Yes - Code submission (flag only at 90%+ similarity)</option>
                    </select>
                  )}
                </Field>
              )}
            </FormField>
          )}
          </div>
        </CardBoxModal>
      )}
    </Formik>
  );
}



"use client";

import { Field, Formik } from "formik";
import CardBoxModal from "../../../_components/CardBox/Modal";
import FormField from "../../../_components/FormField";
import { CreateAssignmentRequest, createAssignment, updateAssignment, Assignment } from "@/lib/api";
import { ApiError } from "@/lib/api";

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

  const handleSubmit = async (values: {
    title: string;
    description: string;
    deadline: string;
    lock_after_deadline: boolean;
    total_marks: string;
  }) => {
    try {
      const assignmentData: CreateAssignmentRequest = {
        course_id: courseId,
        title: values.title,
        description: values.description || undefined,
        deadline: values.deadline,
        lock_after_deadline: values.lock_after_deadline,
        total_marks: values.total_marks || "2.00",
      };

      if (isEdit && assignment) {
        await updateAssignment(assignment.id, assignmentData);
      } else {
        await createAssignment(assignmentData);
      }

      onSuccess();
      onClose();
    } catch (err) {
      console.error("Failed to save assignment:", err);
      alert(err instanceof ApiError ? err.message : "Failed to save assignment");
    }
  };

  const initialValues = {
    title: assignment?.title || "",
    description: assignment?.description || "",
    deadline: assignment
      ? new Date(assignment.deadline).toISOString().slice(0, 16)
      : new Date().toISOString().slice(0, 16), // Default: today
    lock_after_deadline: assignment?.lock_after_deadline ?? true,
    total_marks: assignment?.total_marks || "2.00",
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
          onCancel={onClose}
        >
          <div className="px-1">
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
          </div>
        </CardBoxModal>
      )}
    </Formik>
  );
}


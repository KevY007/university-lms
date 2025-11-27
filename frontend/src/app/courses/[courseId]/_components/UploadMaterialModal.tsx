"use client";

import { useState } from "react";
import CardBoxModal from "../../../_components/CardBox/Modal";
import FormField from "../../../_components/FormField";
import Button from "../../../_components/Button";
import { mdiUpload, mdiFileDocument } from "@mdi/js";
import { uploadCourseFile, ApiError } from "@/lib/api";
import { Field, Formik } from "formik";

interface UploadMaterialModalProps {
  isActive: boolean;
  courseId: number;
  onClose: () => void;
  onSuccess: () => void;
}

export default function UploadMaterialModal({
  isActive,
  courseId,
  onClose,
  onSuccess,
}: UploadMaterialModalProps) {
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    if (e.target.files && e.target.files[0]) {
      setSelectedFile(e.target.files[0]);
      setError(null);
    }
  };

  const handleSubmit = async (values: { materialDate: string }) => {
    if (!selectedFile) {
      setError("Please select a file to upload");
      return;
    }

    try {
      setUploading(true);
      setError(null);

      // Upload the file as course material
      const materialDate = values.materialDate 
        ? new Date(values.materialDate).toISOString()
        : new Date().toISOString();

      await uploadCourseFile(
        courseId,
        selectedFile,
        "Student", // All students can access course materials
        true, // isCourseMaterial
        materialDate
      );

      onSuccess();
      onClose();
      setSelectedFile(null);
    } catch (err) {
      console.error("Failed to upload material:", err);
      setError(err instanceof ApiError ? err.message : "Failed to upload material");
    } finally {
      setUploading(false);
    }
  };

  const initialValues = {
    materialDate: new Date().toISOString().slice(0, 16), // Default to current date/time
  };

  return (
    <Formik initialValues={initialValues} onSubmit={handleSubmit}>
      {({ submitForm, values, setFieldValue }) => (
        <CardBoxModal
          title="Upload Course Material"
          buttonColor="purple"
          buttonLabel={uploading ? "Uploading..." : "Upload Material"}
          isActive={isActive}
          onConfirm={submitForm}
          onCancel={onClose}
        >
          {error && (
            <div className="mb-4 p-3 bg-red-100 text-red-700 rounded-md dark:bg-red-900/20 dark:text-red-400">
              {error}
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
                  disabled={uploading}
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
                        or drag and drop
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

          <FormField label="Material Date (when it appears in timeline)" labelFor="materialDate">
            {({ className }) => (
              <Field
                name="materialDate"
                id="materialDate"
                type="datetime-local"
                className={className}
                required
              />
            )}
          </FormField>

          <div className="text-xs text-gray-500 dark:text-slate-400 mt-2">
            <p>Note: The material will appear in the course timeline on the selected date.</p>
          </div>
        </CardBoxModal>
      )}
    </Formik>
  );
}


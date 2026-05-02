"use client";

import { useState } from "react";
import CardBoxModal from "../../../_components/CardBox/Modal";
import FormField from "../../../_components/FormField";
import Button from "../../../_components/Button";
import { mdiFileDocument } from "@mdi/js";
import { uploadCourseFile, ApiError, MediaType } from "@/lib/api";
import { Field, Formik } from "formik";

const EXT_TO_MEDIA: Record<string, MediaType> = {
  mp4: "video", webm: "video", mov: "video", avi: "video", mkv: "video", ogv: "video",
  mp3: "audio", wav: "audio", ogg: "audio", flac: "audio", aac: "audio", m4a: "audio",
  jpg: "image", jpeg: "image", png: "image", gif: "image", webp: "image", svg: "image", bmp: "image",
};

const MEDIA_META: Record<MediaType, { icon: string; label: string; accept: string }> = {
  video:    { icon: "🎬", label: "Video",    accept: "video/*" },
  audio:    { icon: "🎵", label: "Audio",    accept: "audio/*" },
  image:    { icon: "🖼️", label: "Image",    accept: "image/*" },
  document: { icon: "📄", label: "Document", accept: "*/*" },
};

function detectMediaType(file: File): MediaType {
  const ext = file.name.split(".").pop()?.toLowerCase() ?? "";
  return EXT_TO_MEDIA[ext] ?? "document";
}

interface UploadMaterialModalProps {
  isActive: boolean;
  courseId: number;
  onClose: () => void;
  onSuccess: () => void;
}

export default function UploadMaterialModal({ isActive, courseId, onClose, onSuccess }: UploadMaterialModalProps) {
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const detectedType: MediaType = selectedFile ? detectMediaType(selectedFile) : "document";
  const meta = MEDIA_META[detectedType];

  const handleFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    if (e.target.files?.[0]) {
      setSelectedFile(e.target.files[0]);
      setError(null);
    }
  };

  const handleSubmit = async (values: { materialDate: string }) => {
    if (!selectedFile) return setError("Please select a file to upload");

    try {
      setUploading(true);
      setError(null);
      const materialDate = values.materialDate
        ? new Date(values.materialDate).toISOString()
        : new Date().toISOString();

      await uploadCourseFile(courseId, selectedFile, "Student", true, materialDate);
      onSuccess();
      onClose();
      setSelectedFile(null);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to upload material");
    } finally {
      setUploading(false);
    }
  };

  return (
    <Formik initialValues={{ materialDate: new Date().toISOString().slice(0, 16) }} onSubmit={handleSubmit}>
      {({ submitForm }) => (
        <CardBoxModal
          title="Upload Course Material"
          buttonColor="info"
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

          {/* Accepted types guide */}
          <div className="mb-4 grid grid-cols-4 gap-2">
            {(Object.entries(MEDIA_META) as [MediaType, typeof meta][]).map(([type, m]) => (
              <div
                key={type}
                className={`flex flex-col items-center p-2 rounded-lg border text-xs text-center transition-colors ${
                  selectedFile && detectedType === type
                    ? "border-blue-500 bg-blue-50 dark:bg-blue-900/20 text-blue-700 dark:text-blue-300"
                    : "border-gray-200 dark:border-slate-700 text-gray-500 dark:text-slate-400"
                }`}
              >
                <span className="text-xl mb-1">{m.icon}</span>
                {m.label}
              </div>
            ))}
          </div>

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
                      <span className="text-xl">{meta.icon}</span>
                      <div>
                        <p className="text-sm font-medium">{selectedFile.name}</p>
                        <p className="text-xs text-gray-500">
                          {meta.label} · {(selectedFile.size / 1024 / 1024).toFixed(2)} MB
                        </p>
                      </div>
                    </div>
                  ) : (
                    <div className="flex flex-col items-center space-y-1 py-2">
                      <span className="text-gray-500 dark:text-slate-400">Click to select file</span>
                      <span className="text-xs text-gray-400 dark:text-slate-500">
                        Videos, Audio, Images, Documents — all supported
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
              <Field name="materialDate" id="materialDate" type="datetime-local" className={className} required />
            )}
          </FormField>

          <p className="text-xs text-gray-500 dark:text-slate-400 mt-2">
            File type is auto-detected. Videos and audio will be playable in-browser.
          </p>
        </CardBoxModal>
      )}
    </Formik>
  );
}

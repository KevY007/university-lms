"use client";

import { useState } from "react";
import { CourseUpload, API_BASE_URL, ApiError, deleteCourseUpload } from "@/lib/api";
import VideoPlayer from "./VideoPlayer";
import AudioPlayer from "./AudioPlayer";
import ImageSlider from "./ImageSlider";
import Button from "../../../_components/Button";
import { mdiDelete, mdiUpload } from "@mdi/js";

type Tab = "video" | "audio" | "image" | "document";

interface MediaGalleryProps {
  materials: CourseUpload[];
  userRole: "Student" | "Faculty" | "Admin";
  onUpload: () => void;
  onDelete: () => void;
}

const TABS: { key: Tab; label: string; icon: string }[] = [
  { key: "video", label: "Videos", icon: "🎬" },
  { key: "audio", label: "Audio", icon: "🎵" },
  { key: "image", label: "Images", icon: "🖼️" },
  { key: "document", label: "Documents", icon: "📄" },
];

export default function MediaGallery({ materials, userRole, onUpload, onDelete }: MediaGalleryProps) {
  const [tab, setTab] = useState<Tab>("video");

  const byType = (type: Tab) => materials.filter((m) => (m.media_type ?? "document") === type);

  const canManage = userRole === "Faculty" || userRole === "Admin";

  const videos = byType("video");
  const audios = byType("audio");
  const images = byType("image");
  const docs = byType("document");

  const counts: Record<Tab, number> = { video: videos.length, audio: audios.length, image: images.length, document: docs.length };

  const handleDelete = async (id: number, name: string) => {
    if (!confirm(`Delete "${name}"?`)) return;
    try {
      await deleteCourseUpload(id);
      onDelete();
    } catch (err) {
      alert(err instanceof ApiError ? err.message : "Failed to delete");
    }
  };

  const current = byType(tab);

  return (
    <div>
      {/* Tab bar */}
      <div className="flex items-center gap-1 border-b dark:border-slate-700 mb-4">
        {TABS.map(({ key, label, icon }) => (
          <button
            key={key}
            onClick={() => setTab(key)}
            className={`flex items-center gap-1.5 px-4 py-2.5 text-sm font-medium border-b-2 transition-colors ${
              tab === key
                ? "border-blue-500 text-blue-600 dark:text-blue-400"
                : "border-transparent text-gray-500 dark:text-slate-400 hover:text-gray-700 dark:hover:text-slate-200"
            }`}
          >
            <span>{icon}</span>
            {label}
            {counts[key] > 0 && (
              <span className="ml-1 bg-gray-100 dark:bg-slate-700 text-gray-600 dark:text-slate-300 text-xs px-1.5 py-0.5 rounded-full">
                {counts[key]}
              </span>
            )}
          </button>
        ))}

        {canManage && (
          <button
            onClick={onUpload}
            className="ml-auto flex items-center gap-1.5 px-3 py-2 text-sm font-medium text-blue-600 dark:text-blue-400 hover:bg-blue-50 dark:hover:bg-blue-900/20 rounded-lg transition-colors"
          >
            <span>+</span> Upload Media
          </button>
        )}
      </div>

      {/* Content */}
      {current.length === 0 ? (
        <div className="py-12 text-center text-gray-400 dark:text-slate-500 text-sm">
          No {TABS.find((t) => t.key === tab)?.label.toLowerCase()} uploaded yet.
          {canManage && <span className="block mt-1">Click "Upload Media" to add some.</span>}
        </div>
      ) : (
        <div className={tab === "image" ? "" : "space-y-4"}>
          {tab === "video" &&
            videos.map((v) => (
              <div key={v.id} className="space-y-1">
                <div className="flex items-center justify-between px-1">
                  <span className="text-sm font-medium dark:text-slate-200 truncate max-w-xs">{v.name}</span>
                  {canManage && (
                    <Button icon={mdiDelete} color="danger" small onClick={() => handleDelete(v.id, v.name)} />
                  )}
                </div>
                <VideoPlayer uploadId={v.id} name={v.name} />
              </div>
            ))}

          {tab === "audio" &&
            audios.map((a) => (
              <div key={a.id} className="relative">
                <AudioPlayer uploadId={a.id} name={a.name} />
                {canManage && (
                  <div className="absolute top-3 right-3">
                    <Button icon={mdiDelete} color="danger" small onClick={() => handleDelete(a.id, a.name)} />
                  </div>
                )}
              </div>
            ))}

          {tab === "image" && (
            <div>
              <ImageSlider images={images} />
              {canManage && (
                <div className="mt-3 flex flex-wrap gap-2">
                  {images.map((img) => (
                    <div key={img.id} className="flex items-center gap-1 text-xs bg-gray-100 dark:bg-slate-700 rounded px-2 py-1">
                      <span className="truncate max-w-[120px]">{img.name}</span>
                      <button
                        onClick={() => handleDelete(img.id, img.name)}
                        className="text-red-500 hover:text-red-700 ml-1 font-bold"
                        title="Delete"
                      >
                        ×
                      </button>
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}

          {tab === "document" &&
            docs.map((doc) => (
              <div key={doc.id} className="flex items-center justify-between p-3 rounded-lg border dark:border-slate-700 bg-white dark:bg-slate-800">
                <div className="flex items-center gap-2 min-w-0">
                  <span className="text-lg">📄</span>
                  <span className="text-sm font-medium truncate dark:text-slate-200">{doc.name}</span>
                </div>
                <div className="flex items-center gap-2 shrink-0 ml-3">
                  <a
                    href="#"
                    onClick={async (e) => {
                      e.preventDefault();
                      const token = localStorage.getItem("auth_token");
                      if (!token) return alert("Auth required");
                      const res = await fetch(`${API_BASE_URL}/course-uploads/${doc.id}/download/`, {
                        headers: { Authorization: `Bearer ${token}` },
                      });
                      if (!res.ok) return alert("Download failed");
                      const blob = await res.blob();
                      const url = URL.createObjectURL(blob);
                      Object.assign(document.createElement("a"), { href: url, download: doc.name }).click();
                      URL.revokeObjectURL(url);
                    }}
                    className="text-sm text-blue-600 dark:text-blue-400 hover:underline"
                  >
                    Download
                  </a>
                  {canManage && (
                    <Button icon={mdiDelete} color="danger" small onClick={() => handleDelete(doc.id, doc.name)} />
                  )}
                </div>
              </div>
            ))}
        </div>
      )}
    </div>
  );
}

"use client";

import { useState } from "react";
import { CourseUpload, API_BASE_URL, ApiError, deleteCourseUpload } from "@/lib/api";
import VideoPlayer from "./VideoPlayer";
import AudioPlayer from "./AudioPlayer";
import ImageSlider from "./ImageSlider";
import CommentsPanel from "./CommentsPanel";
import Button from "../../../_components/Button";
import { mdiDelete, mdiUpload } from "@mdi/js";

type Tab = "video" | "audio" | "image" | "document";

interface MediaGalleryProps {
  materials: CourseUpload[];
  userRole: "Student" | "Faculty" | "Admin";
  currentUserId: number;
  onUpload: () => void;
  onDelete: () => void;
}

const TABS: { key: Tab; label: string; icon: string }[] = [
  { key: "video", label: "Videos", icon: "🎬" },
  { key: "audio", label: "Audio", icon: "🎵" },
  { key: "image", label: "Images", icon: "🖼️" },
  { key: "document", label: "Documents", icon: "📄" },
];

export default function MediaGallery({ materials, userRole, currentUserId, onUpload, onDelete }: MediaGalleryProps) {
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
      {/* Tab bar — scrollable on mobile so all categories stay visible */}
      <div className="mb-4">
        <div className="flex items-center justify-between border-b dark:border-slate-700">
          <div className="flex overflow-x-auto scrollbar-none min-w-0">
            {TABS.map(({ key, label, icon }) => (
              <button
                key={key}
                onClick={() => setTab(key)}
                className={`flex items-center gap-1 sm:gap-1.5 px-2.5 sm:px-4 py-2.5 text-xs sm:text-sm font-medium border-b-2 whitespace-nowrap transition-colors shrink-0 ${
                  tab === key
                    ? "border-blue-500 text-blue-600 dark:text-blue-400"
                    : "border-transparent text-gray-500 dark:text-slate-400 hover:text-gray-700 dark:hover:text-slate-200"
                }`}
              >
                <span>{icon}</span>
                <span>{label}</span>
                {counts[key] > 0 && (
                  <span className="ml-0.5 bg-gray-100 dark:bg-slate-700 text-gray-600 dark:text-slate-300 text-xs px-1.5 py-0.5 rounded-full">
                    {counts[key]}
                  </span>
                )}
              </button>
            ))}
          </div>

          {canManage && (
            <button
              onClick={onUpload}
              className="flex items-center gap-1 px-2.5 sm:px-3 py-2 text-xs sm:text-sm font-medium text-blue-600 dark:text-blue-400 hover:bg-blue-50 dark:hover:bg-blue-900/20 rounded-lg transition-colors shrink-0 ml-2"
            >
              <span>+</span>
              <span className="hidden sm:inline">Upload Media</span>
              <span className="sm:hidden">Upload</span>
            </button>
          )}
        </div>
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
              <div key={v.id} className="space-y-1 rounded-xl border dark:border-slate-700 p-3 bg-white dark:bg-slate-800/50">
                <div className="flex items-center gap-2 px-1 min-w-0">
                  <span className="text-sm font-medium dark:text-slate-200 truncate min-w-0 flex-1">{v.name}</span>
                  {canManage && (
                    <span className="shrink-0">
                      <Button icon={mdiDelete} color="danger" small onClick={() => handleDelete(v.id, v.name)} />
                    </span>
                  )}
                </div>
                <VideoPlayer uploadId={v.id} name={v.name} />
                <CommentsPanel uploadId={v.id} currentUserId={currentUserId} userRole={userRole} />
              </div>
            ))}

          {tab === "audio" &&
            audios.map((a) => (
              <div key={a.id} className="rounded-xl border dark:border-slate-700 p-3 bg-white dark:bg-slate-800/50">
                <div className="relative">
                  <AudioPlayer uploadId={a.id} name={a.name} />
                  {canManage && (
                    <div className="absolute top-3 right-3">
                      <Button icon={mdiDelete} color="danger" small onClick={() => handleDelete(a.id, a.name)} />
                    </div>
                  )}
                </div>
                <CommentsPanel uploadId={a.id} currentUserId={currentUserId} userRole={userRole} />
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
              <div key={doc.id} className="rounded-xl border dark:border-slate-700 p-3 bg-white dark:bg-slate-800 min-w-0">
                <div className="flex items-center gap-2 min-w-0">
                  <span className="text-lg shrink-0">📄</span>
                  <span className="text-sm font-medium truncate dark:text-slate-200 min-w-0 flex-1">{doc.name}</span>
                  <div className="flex items-center gap-1.5 shrink-0">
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
                      className="text-xs sm:text-sm text-blue-600 dark:text-blue-400 hover:underline whitespace-nowrap"
                    >
                      Download
                    </a>
                    {canManage && (
                      <Button icon={mdiDelete} color="danger" small onClick={() => handleDelete(doc.id, doc.name)} />
                    )}
                  </div>
                </div>
                <CommentsPanel uploadId={doc.id} currentUserId={currentUserId} userRole={userRole} />
              </div>
            ))}
        </div>
      )}
    </div>
  );
}

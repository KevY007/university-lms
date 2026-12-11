"use client";

import { CourseUpload, User } from "@/lib/api";
import MediaGallery from "./MediaGallery";
import RoadmapPanel from "./RoadmapPanel";

type Props = {
  courseId: number;
  user: User;
  materials: CourseUpload[];
  onUpload: () => void;
  onChanged: () => void;
};

export default function MaterialsTab({ courseId, user, materials, onUpload, onChanged }: Props) {
  const isTeacher = user.role === "Faculty" || user.role === "Admin";
  const pdfs = materials.filter((m) => m.name.toLowerCase().endsWith(".pdf")).length;
  return (
    <div className="flex flex-col gap-10">
      <section aria-labelledby="media-h">
        <h2 id="media-h" className="text-xl font-semibold">Course files</h2>
        <p className="mb-4 mt-1 text-sm text-gray-700">
          {pdfs > 0
            ? `${pdfs} PDF${pdfs === 1 ? " is" : "s are"} searchable by the AI tutor. Other file types are for download or playback only.`
            : isTeacher
              ? "Upload PDFs so the AI tutor can answer from your material. Other file types are shared but not searchable."
              : "Files from your teacher appear here."}
        </p>
        <MediaGallery materials={materials} userRole={user.role} currentUserId={user.id} onUpload={onUpload} onDelete={onChanged} />
      </section>

      <section aria-labelledby="plan-h">
        <h2 id="plan-h" className="mb-3 text-xl font-semibold">Weekly plan</h2>
        <RoadmapPanel courseId={courseId} isFaculty={isTeacher} />
      </section>
    </div>
  );
}

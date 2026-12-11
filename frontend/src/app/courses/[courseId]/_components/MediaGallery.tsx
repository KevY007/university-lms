"use client";

import { useEffect, useMemo, useState } from "react";
import { CourseUpload, ApiError, deleteCourseUpload } from "@/lib/api";
import VideoPlayer from "./VideoPlayer";
import AudioPlayer from "./AudioPlayer";
import ImageSlider from "./ImageSlider";
import CommentsPanel from "./CommentsPanel";
import Button from "../../../_components/Button";
import EmptyState from "../../../_components/EmptyState";
import Tabs from "../../../_components/Tabs";
import ConfirmDialog from "./ConfirmDialog";
import StatusChip from "./StatusChip";
import { downloadUpload } from "../_lib/download";
import { formatDate } from "../_lib/format";

type Kind = "document" | "video" | "audio" | "image";

interface MediaGalleryProps {
  materials: CourseUpload[];
  userRole: "Student" | "Faculty" | "Admin";
  currentUserId: number;
  onUpload: () => void;
  onDelete: () => void;
}

const LABELS: Record<Kind, string> = { document: "Documents", video: "Videos", audio: "Audio", image: "Images" };
const ORDER: Kind[] = ["document", "video", "audio", "image"];

export default function MediaGallery({ materials, userRole, currentUserId, onUpload, onDelete }: MediaGalleryProps) {
  const canManage = userRole === "Faculty" || userRole === "Admin";
  const byKind = useMemo(() => {
    const m: Record<Kind, CourseUpload[]> = { document: [], video: [], audio: [], image: [] };
    materials.forEach((x) => m[(x.media_type ?? "document") as Kind].push(x));
    return m;
  }, [materials]);

  const firstFilled = ORDER.find((k) => byKind[k].length > 0) ?? "document";
  const [kind, setKind] = useState<Kind>(firstFilled);
  const [error, setError] = useState<string | null>(null);
  const [pendingDelete, setPendingDelete] = useState<CourseUpload | null>(null);
  const [deleting, setDeleting] = useState(false);

  // If the selected kind becomes empty (after a delete), move to one that still has files.
  useEffect(() => {
    if (byKind[kind].length === 0 && materials.length > 0) setKind(firstFilled);
  }, [byKind, kind, firstFilled, materials.length]);

  async function confirmDelete() {
    if (!pendingDelete) return;
    setDeleting(true);
    try {
      await deleteCourseUpload(pendingDelete.id);
      onDelete();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Couldn't delete the file.");
    } finally {
      setDeleting(false);
      setPendingDelete(null);
    }
  }

  const list = byKind[kind];
  const deleteBtn = (m: CourseUpload) =>
    canManage ? <Button label="Delete" color="white" small onClick={() => setPendingDelete(m)} ariaLabel={`Delete ${m.name}`} /> : null;

  return (
    <div>
      <div className="mb-3 flex flex-wrap items-end justify-between gap-2">
        <Tabs
          className="mb-0 min-w-0 flex-1"
          ariaLabel="File types"
          active={kind}
          onChange={(id) => setKind(id as Kind)}
          tabs={ORDER.map((k) => ({ id: k, label: `${LABELS[k]} (${byKind[k].length})` }))}
        />
        {canManage && <Button label="Upload" color="info" small onClick={onUpload} />}
      </div>

      {error && <p role="alert" className="mb-3 rounded border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-900">{error}</p>}

      {list.length === 0 ? (
        <EmptyState
          title={`No ${LABELS[kind].toLowerCase()} yet`}
          action={canManage ? <Button label="Upload files" color="info" onClick={onUpload} /> : undefined}
        >
          {canManage ? "Upload files for your students. PDFs are also read by the AI tutor." : "Your teacher hasn't added any here yet."}
        </EmptyState>
      ) : kind === "image" ? (
        <div>
          <ImageSlider images={list} />
          {canManage && (
            <ul className="mt-3 divide-y divide-gray-200 rounded-lg border border-gray-200 bg-white">
              {list.map((img) => (
                <li key={img.id} className="flex items-center justify-between gap-2 px-4 py-2 text-sm">
                  <span className="min-w-0 truncate">{img.name}</span>
                  {deleteBtn(img)}
                </li>
              ))}
            </ul>
          )}
        </div>
      ) : (
        <ul className="space-y-4">
          {list.map((m) => {
            const isPdf = m.name.toLowerCase().endsWith(".pdf");
            return (
              <li key={m.id} className="min-w-0 rounded-lg border border-gray-200 bg-white p-4">
                <div className="flex flex-wrap items-center gap-2">
                  <h3 className="min-w-0 flex-1 truncate font-sans text-base font-semibold" title={m.name}>{m.name}</h3>
                  {kind === "document" && (isPdf
                    ? <StatusChip tone="accent" title="The AI tutor can answer from this file">Searchable by tutor</StatusChip>
                    : <StatusChip title="Only PDF files are read by the AI tutor">Not searchable</StatusChip>)}
                  {m.material_date && <span className="text-xs text-gray-700">Posted {formatDate(m.material_date)}</span>}
                  {kind === "document" && (
                    <Button label="Download" color="white" small onClick={() => downloadUpload(m.id, m.name).catch((e: Error) => setError(e.message))} ariaLabel={`Download ${m.name}`} />
                  )}
                  {deleteBtn(m)}
                </div>
                {kind === "video" && <div className="mt-3"><VideoPlayer uploadId={m.id} name={m.name} /></div>}
                {kind === "audio" && <div className="mt-3"><AudioPlayer uploadId={m.id} name={m.name} /></div>}
                <CommentsPanel uploadId={m.id} currentUserId={currentUserId} userRole={userRole} />
              </li>
            );
          })}
        </ul>
      )}

      <ConfirmDialog
        isActive={!!pendingDelete}
        title="Delete this file?"
        message={<><strong>{pendingDelete?.name}</strong> will be removed for everyone, along with its comments. This can&rsquo;t be undone.</>}
        confirmLabel="Delete"
        danger
        busy={deleting}
        onConfirm={confirmDelete}
        onCancel={() => setPendingDelete(null)}
      />
    </div>
  );
}

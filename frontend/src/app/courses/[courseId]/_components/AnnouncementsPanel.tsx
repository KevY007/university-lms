"use client";

import { useCallback, useEffect, useState } from "react";
import Button from "../../../_components/Button";
import EmptyState from "../../../_components/EmptyState";
import { SkeletonRows } from "../../../_components/Skeleton";
import { Announcement, ApiError, createAnnouncement, deleteAnnouncement, fetchAnnouncements } from "@/lib/api";
import ConfirmDialog from "./ConfirmDialog";
import { formatDateTime, personName, relativeTime } from "../_lib/format";

type Props = { courseId: number; canPost: boolean; limit?: number };

const TITLE_MAX = 120;
const BODY_MAX = 4000;

export default function AnnouncementsPanel({ courseId, canPost, limit }: Props) {
  const [items, setItems] = useState<Announcement[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [composing, setComposing] = useState(false);
  const [title, setTitle] = useState("");
  const [body, setBody] = useState("");
  const [posting, setPosting] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);
  const [posted, setPosted] = useState(false);
  const [expanded, setExpanded] = useState<number | null>(null);
  const [pendingDelete, setPendingDelete] = useState<Announcement | null>(null);
  const [deleting, setDeleting] = useState(false);

  const load = useCallback(async () => {
    try {
      setError(null);
      setItems(await fetchAnnouncements(courseId, 1, limit ?? 20));
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Couldn't load announcements.");
      setItems([]);
    }
  }, [courseId, limit]);

  useEffect(() => { load(); }, [load]);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    const t = title.trim();
    const b = body.trim();
    if (!t) return setFormError("Add a short title so students know what this is about.");
    if (!b) return setFormError("Write the announcement text.");
    setFormError(null);
    setPosting(true);
    try {
      const created = await createAnnouncement(courseId, t, b);
      setItems((prev) => [created, ...(prev ?? [])]);
      setTitle("");
      setBody("");
      setComposing(false);
      setPosted(true);
      setTimeout(() => setPosted(false), 4000);
    } catch (err) {
      setFormError(err instanceof ApiError ? err.message : "Couldn't post the announcement. Try again.");
    } finally {
      setPosting(false);
    }
  }

  async function confirmDelete() {
    if (!pendingDelete) return;
    setDeleting(true);
    try {
      await deleteAnnouncement(pendingDelete.id);
      setItems((prev) => (prev ?? []).filter((a) => a.id !== pendingDelete.id));
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Couldn't delete the announcement.");
    } finally {
      setDeleting(false);
      setPendingDelete(null);
    }
  }

  const shown = limit && items ? items.slice(0, limit) : items;

  return (
    <section aria-labelledby="announcements-heading">
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <h2 id="announcements-heading" className="text-xl font-semibold">Announcements</h2>
        {canPost && !composing && <Button label="New announcement" color="info" small onClick={() => setComposing(true)} />}
      </div>

      {posted && <p role="status" className="mb-3 rounded border border-green-200 bg-green-50 px-3 py-2 text-sm text-green-900">Announcement posted. Enrolled students can see it now.</p>}
      {error && <p role="alert" className="mb-3 rounded border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-900">{error}</p>}

      {composing && (
        <form onSubmit={submit} className="mb-4 space-y-3 rounded-lg border border-gray-200 bg-white p-4" noValidate>
          <div>
            <label htmlFor="ann-title" className="mb-1 block text-sm font-medium">Title</label>
            <input id="ann-title" value={title} maxLength={TITLE_MAX} onChange={(e) => setTitle(e.target.value)} className="w-full rounded-md border border-gray-300 bg-white px-3 py-2" />
          </div>
          <div>
            <label htmlFor="ann-body" className="mb-1 block text-sm font-medium">Message</label>
            <textarea id="ann-body" rows={4} value={body} maxLength={BODY_MAX} onChange={(e) => setBody(e.target.value)} className="w-full rounded-md border border-gray-300 bg-white px-3 py-2" />
            <p className="mt-1 text-xs text-gray-600 tabular-nums">{body.length}/{BODY_MAX}</p>
          </div>
          {formError && <p role="alert" className="text-sm text-red-800">{formError}</p>}
          <div className="flex gap-2">
            <Button type="submit" label={posting ? "Posting…" : "Post to course"} color="info" disabled={posting} />
            <Button label="Cancel" color="white" onClick={() => { setComposing(false); setFormError(null); }} />
          </div>
        </form>
      )}

      {shown === null ? (
        <SkeletonRows rows={3} />
      ) : shown.length === 0 ? (
        <EmptyState title="No announcements yet">
          {canPost ? "Post notices about deadlines, changes to the timetable or things to prepare. Enrolled students see them here." : "Notices from your teacher will appear here."}
        </EmptyState>
      ) : (
        <ul className="divide-y divide-gray-200 rounded-lg border border-gray-200 bg-white">
          {shown.map((a) => {
            const long = a.body.length > 240;
            const open = expanded === a.id;
            return (
              <li key={a.id} className="px-4 py-3">
                <div className="flex items-start justify-between gap-3">
                  <div className="min-w-0">
                    <h3 className="font-sans text-base font-semibold">{a.title}</h3>
                    <p className="text-xs text-gray-600">
                      {personName(a.author)} · <time dateTime={a.created_at} title={formatDateTime(a.created_at)}>{relativeTime(a.created_at)}</time>
                    </p>
                  </div>
                  {canPost && (
                    <Button label="Delete" color="white" small onClick={() => setPendingDelete(a)} ariaLabel={`Delete announcement ${a.title}`} />
                  )}
                </div>
                <p className={`mt-2 whitespace-pre-wrap text-sm text-gray-900 ${long && !open ? "line-clamp-3" : ""}`}>{a.body}</p>
                {long && (
                  <button type="button" onClick={() => setExpanded(open ? null : a.id)} className="mt-1 min-h-8 text-sm font-semibold text-blue-700 underline">
                    {open ? "Show less" : "Read more"}
                  </button>
                )}
              </li>
            );
          })}
        </ul>
      )}

      <ConfirmDialog
        isActive={!!pendingDelete}
        title="Delete this announcement?"
        message={<>&ldquo;{pendingDelete?.title}&rdquo; will disappear for all students. This can&rsquo;t be undone.</>}
        confirmLabel="Delete"
        danger
        busy={deleting}
        onConfirm={confirmDelete}
        onCancel={() => setPendingDelete(null)}
      />
    </section>
  );
}

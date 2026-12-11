"use client";

import { useState } from "react";
import { ApiError, setMeetingLink } from "@/lib/api";
import Button from "../../../_components/Button";

type Props = {
  courseId: number;
  url: string | null | undefined;
  /** Teachers of this course and admins can edit. */
  canEdit: boolean;
  onChange: (url: string | null) => void;
};

/** "Join class online" for everyone who may see the link; an inline editor for the teacher and admins. */
export default function MeetingLink({ courseId, url, canEdit, onChange }: Props) {
  const [editing, setEditing] = useState(false);
  const [value, setValue] = useState(url ?? "");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const save = async (next: string | null) => {
    setSaving(true);
    setError(null);
    try {
      const res = await setMeetingLink(courseId, next);
      onChange(res.meeting_url);
      setEditing(false);
    } catch (e) {
      setError(e instanceof ApiError && e.status === 422 ? "That doesn't look right. Use a full link that starts with https://" : e instanceof ApiError ? e.message : "Couldn't save the link.");
    } finally {
      setSaving(false);
    }
  };

  if (editing) {
    return (
      <form
        className="mt-3 max-w-xl"
        onSubmit={(e) => {
          e.preventDefault();
          save(value.trim() || null);
        }}
      >
        <label htmlFor="meeting-url" className="mb-1 block text-sm font-semibold text-ink">Online class link</label>
        <div className="flex flex-wrap gap-2">
          <input
            id="meeting-url"
            type="url"
            inputMode="url"
            value={value}
            onChange={(e) => setValue(e.target.value)}
            placeholder="https://meet.jit.si/your-class"
            aria-invalid={!!error}
            aria-describedby={error ? "meeting-url-error" : "meeting-url-help"}
            className="min-h-11 min-w-0 flex-1 rounded-md border border-gray-300 px-3 sm:min-h-10"
          />
          <Button type="submit" label={saving ? "Saving…" : "Save"} color="info" disabled={saving} />
          <Button label="Cancel" color="white" onClick={() => { setEditing(false); setValue(url ?? ""); setError(null); }} />
        </div>
        {error ? (
          <p id="meeting-url-error" role="alert" className="mt-1 text-sm text-red-700">{error}</p>
        ) : (
          <p id="meeting-url-help" className="mt-1 text-sm text-gray-700">Jitsi, Zoom or Meet. Only you, admins and enrolled students can see it.</p>
        )}
      </form>
    );
  }

  return (
    <div className="mt-3 flex flex-wrap items-center gap-2">
      {url && (
        <a
          href={url}
          target="_blank"
          rel="noopener noreferrer"
          className="inline-flex min-h-11 items-center rounded-md border border-blue-600 bg-blue-600 px-4 text-sm font-medium text-white hover:bg-blue-700"
        >
          Join class online<span className="sr-only"> (opens in a new tab)</span>
        </a>
      )}
      {canEdit && (
        <>
          <Button label={url ? "Change link" : "Add online class link"} color="white" small onClick={() => { setValue(url ?? ""); setEditing(true); }} />
          {url && <Button label="Remove link" color="white" small disabled={saving} onClick={() => save(null)} />}
        </>
      )}
      {canEdit && error && <p role="alert" className="w-full text-sm text-red-700">{error}</p>}
    </div>
  );
}

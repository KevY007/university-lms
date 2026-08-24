"use client";

import { useEffect, useState } from "react";
import {
  WeeklyRoadmapResponse,
  fetchRoadmap,
  updateRoadmapWeek,
  deleteRoadmapWeek,
  ApiError,
} from "@/lib/api";

interface Props {
  courseId: number;
  isFaculty: boolean;
}

export default function RoadmapPanel({ courseId, isFaculty }: Props) {
  const [weeks, setWeeks] = useState<WeeklyRoadmapResponse[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [editingId, setEditingId] = useState<number | null>(null);
  const [editDraft, setEditDraft] = useState<{ topic: string; objectives: string; notes: string }>({
    topic: "", objectives: "", notes: "",
  });
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    fetchRoadmap(courseId)
      .then(setWeeks)
      .catch((e) => setError(e?.message ?? "Failed to load roadmap"))
      .finally(() => setLoading(false));
  }, [courseId]);

  const startEdit = (week: WeeklyRoadmapResponse) => {
    setEditingId(week.id);
    setEditDraft({ topic: week.topic, objectives: week.objectives ?? "", notes: week.notes ?? "" });
  };

  const cancelEdit = () => { setEditingId(null); };

  const saveEdit = async (weekId: number) => {
    setSaving(true);
    try {
      const updated = await updateRoadmapWeek(courseId, weekId, editDraft);
      setWeeks(prev => prev.map(w => w.id === weekId ? updated : w));
      setEditingId(null);
    } catch (e: any) {
      setError(e?.message ?? "Save failed");
    } finally {
      setSaving(false);
    }
  };

  const toggleComplete = async (week: WeeklyRoadmapResponse) => {
    try {
      const updated = await updateRoadmapWeek(courseId, week.id, { is_completed: !week.is_completed });
      setWeeks(prev => prev.map(w => w.id === week.id ? updated : w));
    } catch (e: any) {
      setError(e?.message ?? "Update failed");
    }
  };

  const handleDelete = async (weekId: number) => {
    if (!confirm("Delete this week?")) return;
    try {
      await deleteRoadmapWeek(courseId, weekId);
      setWeeks(prev => prev.filter(w => w.id !== weekId));
    } catch (e: any) {
      setError(e?.message ?? "Delete failed");
    }
  };

  if (loading) {
    return <p className="text-sm text-gray-400 dark:text-slate-500 py-4 text-center">Loading roadmap…</p>;
  }

  if (weeks.length === 0) {
    return (
      <div className="py-6 text-center text-sm text-gray-400 dark:text-slate-500">
        No weekly roadmap yet.{" "}
        {isFaculty && <span>Use AI Course Setup to generate one.</span>}
      </div>
    );
  }

  const completed = weeks.filter(w => w.is_completed).length;

  return (
    <div>
      {/* Progress bar */}
      <div className="flex items-center gap-3 mb-4">
        <div className="flex-1 h-2 rounded-full bg-gray-100 dark:bg-slate-700 overflow-hidden">
          <div
            className="h-full rounded-full bg-indigo-500 transition-all duration-500"
            style={{ width: `${weeks.length ? (completed / weeks.length) * 100 : 0}%` }}
          />
        </div>
        <span className="text-xs text-gray-500 dark:text-slate-400 shrink-0">
          {completed}/{weeks.length} weeks
        </span>
      </div>

      {error && (
        <p className="mb-3 text-sm text-red-500 dark:text-red-400">{error}</p>
      )}

      <div className="space-y-2">
        {weeks.map((week) => (
          <div
            key={week.id}
            className={`rounded-xl border transition-colors ${
              week.is_completed
                ? "border-green-200 dark:border-green-800/40 bg-green-50/50 dark:bg-green-900/10"
                : "border-gray-100 dark:border-slate-700 bg-white dark:bg-slate-800"
            }`}
          >
            {editingId === week.id ? (
              /* ── Edit mode ── */
              <div className="p-3 space-y-2">
                <div className="flex gap-2 items-center">
                  <span className="text-xs font-bold text-indigo-600 dark:text-indigo-400 w-14 shrink-0">
                    Wk {week.week_number}
                  </span>
                  <input
                    value={editDraft.topic}
                    onChange={(e) => setEditDraft(d => ({ ...d, topic: e.target.value }))}
                    className="flex-1 text-sm font-medium bg-gray-50 dark:bg-slate-700 rounded-lg px-2 py-1 border border-gray-200 dark:border-slate-600 outline-none focus:ring-1 focus:ring-indigo-400"
                    placeholder="Topic"
                  />
                </div>
                <textarea
                  value={editDraft.objectives}
                  onChange={(e) => setEditDraft(d => ({ ...d, objectives: e.target.value }))}
                  rows={3}
                  className="w-full text-xs bg-gray-50 dark:bg-slate-700 rounded-lg px-2 py-1 border border-gray-200 dark:border-slate-600 outline-none focus:ring-1 focus:ring-indigo-400 resize-none"
                  placeholder="Objectives (one per line)"
                />
                <input
                  value={editDraft.notes}
                  onChange={(e) => setEditDraft(d => ({ ...d, notes: e.target.value }))}
                  className="w-full text-xs bg-gray-50 dark:bg-slate-700 rounded-lg px-2 py-1 border border-gray-200 dark:border-slate-600 outline-none focus:ring-1 focus:ring-indigo-400"
                  placeholder="Notes (exam, quiz, lab…)"
                />
                <div className="flex gap-2 justify-end">
                  <button
                    onClick={cancelEdit}
                    className="text-xs px-3 py-1 rounded-lg border border-gray-200 dark:border-slate-600 text-gray-500 hover:bg-gray-50 dark:hover:bg-slate-700"
                  >
                    Cancel
                  </button>
                  <button
                    onClick={() => saveEdit(week.id)}
                    disabled={saving}
                    className="text-xs px-3 py-1 rounded-lg bg-indigo-600 hover:bg-indigo-700 disabled:opacity-60 text-white"
                  >
                    {saving ? "Saving…" : "Save"}
                  </button>
                </div>
              </div>
            ) : (
              /* ── View mode ── */
              <div className="p-3">
                <div className="flex items-start gap-2.5">
                  {/* Complete toggle */}
                  {isFaculty && (
                    <button
                      onClick={() => toggleComplete(week)}
                      title={week.is_completed ? "Mark incomplete" : "Mark complete"}
                      className={`mt-0.5 flex-shrink-0 w-4 h-4 rounded-full border-2 transition-colors ${
                        week.is_completed
                          ? "bg-green-500 border-green-500"
                          : "border-gray-300 dark:border-slate-500 hover:border-green-400"
                      }`}
                    >
                      {week.is_completed && (
                        <svg className="w-full h-full text-white" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                          <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={3} d="M5 13l4 4L19 7" />
                        </svg>
                      )}
                    </button>
                  )}

                  <div className="flex-1 min-w-0">
                    <div className="flex items-center gap-2">
                      <span className="text-xs font-bold text-indigo-600 dark:text-indigo-400 shrink-0 w-12">
                        Wk {week.week_number}
                      </span>
                      <p className={`text-sm font-medium truncate ${
                        week.is_completed ? "line-through text-gray-400 dark:text-slate-500" : "text-gray-800 dark:text-slate-100"
                      }`}>
                        {week.topic}
                      </p>
                    </div>

                    {week.objectives && (
                      <p className="text-xs text-gray-500 dark:text-slate-400 mt-0.5 pl-14 whitespace-pre-line leading-relaxed line-clamp-2">
                        {week.objectives}
                      </p>
                    )}

                    {week.notes && (
                      <p className="text-xs text-amber-600 dark:text-amber-400 mt-0.5 pl-14">
                        {week.notes}
                      </p>
                    )}
                  </div>

                  {/* Actions — faculty only */}
                  {isFaculty && (
                    <div className="flex gap-1 flex-shrink-0">
                      <button
                        onClick={() => startEdit(week)}
                        className="p-1 rounded text-gray-400 hover:text-indigo-500 dark:hover:text-indigo-400"
                        title="Edit week"
                      >
                        <svg className="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                          <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2}
                            d="M11 5H6a2 2 0 00-2 2v11a2 2 0 002 2h11a2 2 0 002-2v-5m-1.414-9.414a2 2 0 112.828 2.828L11.828 15H9v-2.828l8.586-8.586z" />
                        </svg>
                      </button>
                      <button
                        onClick={() => handleDelete(week.id)}
                        className="p-1 rounded text-gray-400 hover:text-red-500"
                        title="Delete week"
                      >
                        <svg className="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                          <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2}
                            d="M19 7l-.867 12.142A2 2 0 0116.138 21H7.862a2 2 0 01-1.995-1.858L5 7m5 4v6m4-6v6m1-10V4a1 1 0 00-1-1h-4a1 1 0 00-1 1v3M4 7h16" />
                        </svg>
                      </button>
                    </div>
                  )}
                </div>
              </div>
            )}
          </div>
        ))}
      </div>
    </div>
  );
}

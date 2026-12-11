"use client";

import { useCallback, useEffect, useState } from "react";
import Button from "../../../_components/Button";
import EmptyState from "../../../_components/EmptyState";
import { SkeletonRows } from "../../../_components/Skeleton";
import {
  ApiError,
  CLOAttainmentItem,
  CourseObjective,
  createCLO,
  deleteCLO,
  fetchCLOAttainment,
  fetchCourseCLOs,
  updateCLO,
} from "@/lib/api";
import ConfirmDialog from "./ConfirmDialog";

interface CLOPanelProps {
  courseId: number;
  isFaculty: boolean;
}

const EMPTY = { code: "", description: "", weight: "1.00" };

function tone(pct: number): string {
  return pct >= 70 ? "bg-green-600" : pct >= 50 ? "bg-yellow-600" : "bg-red-600";
}

/** What students should be able to do by the end of the course, with how well the class is doing on each. */
export default function CLOPanel({ courseId, isFaculty }: CLOPanelProps) {
  const [clos, setClos] = useState<CourseObjective[]>([]);
  const [attainment, setAttainment] = useState<CLOAttainmentItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [adding, setAdding] = useState(false);
  const [editingId, setEditingId] = useState<number | null>(null);
  const [form, setForm] = useState(EMPTY);
  const [error, setError] = useState<string | null>(null);
  const [formError, setFormError] = useState<string | null>(null);
  const [pendingDelete, setPendingDelete] = useState<CourseObjective | null>(null);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    try {
      const [list, att] = await Promise.all([fetchCourseCLOs(courseId), fetchCLOAttainment(courseId)]);
      setClos(list);
      setAttainment(att.clos);
      setError(null);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Couldn't load the learning objectives.");
    } finally {
      setLoading(false);
    }
  }, [courseId]);

  useEffect(() => { load(); }, [load]);

  const byId = Object.fromEntries(attainment.map((a) => [a.clo_id, a]));

  function reset() {
    setForm(EMPTY);
    setAdding(false);
    setEditingId(null);
    setFormError(null);
  }

  async function save(e: React.FormEvent) {
    e.preventDefault();
    if (!form.code.trim() || !form.description.trim()) return setFormError("Give the objective a code and a description.");
    setBusy(true);
    setFormError(null);
    try {
      if (editingId !== null) await updateCLO(editingId, { code: form.code.trim(), description: form.description.trim(), weight: form.weight });
      else await createCLO(courseId, form.code.trim(), form.description.trim(), form.weight);
      reset();
      await load();
    } catch (err) {
      setFormError(err instanceof ApiError ? err.message : "Couldn't save the objective.");
    } finally {
      setBusy(false);
    }
  }

  async function remove() {
    if (!pendingDelete) return;
    setBusy(true);
    try {
      await deleteCLO(pendingDelete.id);
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Couldn't delete the objective.");
    } finally {
      setBusy(false);
      setPendingDelete(null);
    }
  }

  if (loading) return <SkeletonRows rows={2} />;

  return (
    <div>
      {error && <p role="alert" className="mb-3 rounded border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-900">{error}</p>}

      {isFaculty && !adding && (
        <div className="mb-3">
          <Button label="Add objective" color="white" small onClick={() => setAdding(true)} />
        </div>
      )}

      {adding && (
        <form onSubmit={save} className="mb-4 rounded-lg border border-gray-200 bg-white p-4" noValidate>
          <div className="grid gap-3 sm:grid-cols-[8rem_1fr_7rem]">
            <div>
              <label htmlFor="clo-code" className="mb-1 block text-sm font-medium">Code</label>
              <input id="clo-code" value={form.code} placeholder="CLO-1" onChange={(e) => setForm((f) => ({ ...f, code: e.target.value }))} className="w-full rounded-md border border-gray-300 bg-white px-3 py-2" />
            </div>
            <div>
              <label htmlFor="clo-desc" className="mb-1 block text-sm font-medium">What students will be able to do</label>
              <input id="clo-desc" value={form.description} onChange={(e) => setForm((f) => ({ ...f, description: e.target.value }))} className="w-full rounded-md border border-gray-300 bg-white px-3 py-2" />
            </div>
            <div>
              <label htmlFor="clo-weight" className="mb-1 block text-sm font-medium">Weight</label>
              <input id="clo-weight" type="number" step="0.1" min="0.1" value={form.weight} onChange={(e) => setForm((f) => ({ ...f, weight: e.target.value }))} className="w-full rounded-md border border-gray-300 bg-white px-3 py-2" />
            </div>
          </div>
          {formError && <p role="alert" className="mt-2 text-sm text-red-800">{formError}</p>}
          <div className="mt-3 flex gap-2">
            <Button type="submit" label={busy ? "Saving…" : editingId !== null ? "Save changes" : "Add objective"} color="info" small disabled={busy} />
            <Button label="Cancel" color="white" small onClick={reset} />
          </div>
        </form>
      )}

      {clos.length === 0 ? (
        <EmptyState title="No learning objectives yet">
          {isFaculty ? "Add the outcomes for this course, then link quizzes and assignments to them to see how well the class is meeting each one." : "Your teacher hasn't listed objectives for this course yet."}
        </EmptyState>
      ) : (
        <ul className="divide-y divide-gray-200 rounded-lg border border-gray-200 bg-white">
          {clos.map((clo) => {
            const a = byId[clo.id];
            return (
              <li key={clo.id} className="grid gap-2 px-4 py-3 sm:grid-cols-[6rem_1fr_11rem] sm:items-center">
                <span className="font-mono text-sm font-semibold text-blue-800">{clo.code}</span>
                <div className="min-w-0">
                  <p className="text-sm text-gray-900">{clo.description}</p>
                  <p className="text-xs text-gray-700">Weight {clo.weight}{a ? ` · ${a.assessment_count} linked assessment${a.assessment_count === 1 ? "" : "s"}` : ""}</p>
                </div>
                <div className="flex items-center justify-between gap-3 sm:justify-end">
                  {a ? (
                    <span className="flex items-center gap-2 text-sm" aria-label={`Attainment ${a.attainment_pct} percent`}>
                      <span className="h-2 w-20 overflow-hidden rounded-full bg-gray-200" aria-hidden="true">
                        <span className={`block h-2 ${tone(a.attainment_pct)}`} style={{ width: `${Math.min(a.attainment_pct, 100)}%` }} />
                      </span>
                      <span className="w-10 text-right font-semibold tabular-nums">{a.attainment_pct}%</span>
                    </span>
                  ) : (
                    <span className="text-sm text-gray-700">Not measured</span>
                  )}
                  {isFaculty && (
                    <span className="flex gap-1">
                      <Button label="Edit" color="white" small ariaLabel={`Edit ${clo.code}`} onClick={() => { setForm({ code: clo.code, description: clo.description, weight: clo.weight }); setEditingId(clo.id); setAdding(true); }} />
                      <Button label="Delete" color="white" small ariaLabel={`Delete ${clo.code}`} onClick={() => setPendingDelete(clo)} />
                    </span>
                  )}
                </div>
              </li>
            );
          })}
        </ul>
      )}

      <ConfirmDialog
        isActive={!!pendingDelete}
        title="Delete this objective?"
        message={<><strong>{pendingDelete?.code}</strong> will be removed, along with its links to quizzes and assignments.</>}
        confirmLabel="Delete"
        danger
        busy={busy}
        onConfirm={remove}
        onCancel={() => setPendingDelete(null)}
      />
    </div>
  );
}

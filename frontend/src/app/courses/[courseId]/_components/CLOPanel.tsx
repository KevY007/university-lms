"use client";

import { useEffect, useState } from "react";
import {
  CourseObjective,
  CLOAttainmentItem,
  fetchCourseCLOs,
  createCLO,
  updateCLO,
  deleteCLO,
  fetchCLOAttainment,
} from "@/lib/api";

interface CLOPanelProps {
  courseId: number;
  isFaculty: boolean;
}

export default function CLOPanel({ courseId, isFaculty }: CLOPanelProps) {
  const [clos, setClos] = useState<CourseObjective[]>([]);
  const [attainment, setAttainment] = useState<CLOAttainmentItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [showAddForm, setShowAddForm] = useState(false);
  const [editingId, setEditingId] = useState<number | null>(null);
  const [form, setForm] = useState({ code: "", description: "", weight: "1.00" });
  const [error, setError] = useState<string | null>(null);

  const load = async () => {
    setLoading(true);
    try {
      const [cloData, attData] = await Promise.all([
        fetchCourseCLOs(courseId),
        fetchCLOAttainment(courseId),
      ]);
      setClos(cloData);
      setAttainment(attData.clos);
    } catch (e: any) {
      setError(e.message || "Failed to load CLOs");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => { load(); }, [courseId]);

  const attainmentMap: Record<number, CLOAttainmentItem> = {};
  attainment.forEach((a) => { attainmentMap[a.clo_id] = a; });

  const handleSave = async () => {
    try {
      if (editingId !== null) {
        await updateCLO(editingId, { code: form.code, description: form.description, weight: form.weight });
      } else {
        await createCLO(courseId, form.code, form.description, form.weight);
      }
      setForm({ code: "", description: "", weight: "1.00" });
      setShowAddForm(false);
      setEditingId(null);
      load();
    } catch (e: any) {
      alert(e.message || "Failed to save CLO");
    }
  };

  const handleEdit = (clo: CourseObjective) => {
    setForm({ code: clo.code, description: clo.description, weight: clo.weight });
    setEditingId(clo.id);
    setShowAddForm(true);
  };

  const handleDelete = async (id: number) => {
    if (!confirm("Delete this CLO? All links to assessments will be removed.")) return;
    try {
      await deleteCLO(id);
      load();
    } catch (e: any) {
      alert(e.message || "Failed to delete CLO");
    }
  };

  const handleCancel = () => {
    setForm({ code: "", description: "", weight: "1.00" });
    setShowAddForm(false);
    setEditingId(null);
  };

  if (loading) {
    return <div className="p-4 text-gray-500 dark:text-slate-400">Loading CLOs…</div>;
  }

  return (
    <div className="space-y-4">
      {error && (
        <div className="p-3 bg-red-50 dark:bg-red-900/20 text-red-700 dark:text-red-400 rounded">{error}</div>
      )}

      {/* Attainment Summary */}
      {attainment.length > 0 && (
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
          {attainment.map((a) => (
            <div key={a.clo_id} className="bg-white dark:bg-slate-800 border border-gray-200 dark:border-slate-700 rounded-lg p-3">
              <div className="flex items-center justify-between mb-2">
                <span className="text-xs font-bold text-blue-600 dark:text-blue-400 uppercase tracking-wide">{a.code}</span>
                <span className="text-sm font-semibold text-gray-700 dark:text-slate-300">{a.attainment_pct}%</span>
              </div>
              <div className="w-full bg-gray-200 dark:bg-slate-700 rounded-full h-2 mb-2">
                <div
                  className={`h-2 rounded-full transition-all ${
                    a.attainment_pct >= 70 ? "bg-green-500" :
                    a.attainment_pct >= 50 ? "bg-yellow-500" : "bg-red-500"
                  }`}
                  style={{ width: `${Math.min(a.attainment_pct, 100)}%` }}
                />
              </div>
              <p className="text-xs text-gray-500 dark:text-slate-400 truncate">{a.description}</p>
              <p className="text-xs text-gray-400 dark:text-slate-500 mt-1">{a.assessment_count} assessments linked</p>
            </div>
          ))}
        </div>
      )}

      {/* CLO List */}
      <div className="bg-white dark:bg-slate-800 border border-gray-200 dark:border-slate-700 rounded-lg overflow-hidden">
        <div className="flex items-center justify-between px-4 py-3 border-b border-gray-200 dark:border-slate-700">
          <h3 className="font-semibold text-gray-800 dark:text-slate-200">Course Learning Objectives</h3>
          {isFaculty && !showAddForm && (
            <button
              onClick={() => setShowAddForm(true)}
              className="text-sm bg-blue-600 text-white px-3 py-1 rounded hover:bg-blue-700"
            >
              + Add CLO
            </button>
          )}
        </div>

        {/* Add/Edit Form */}
        {showAddForm && (
          <div className="px-4 py-3 bg-blue-50 dark:bg-slate-900 border-b border-gray-200 dark:border-slate-700">
            <div className="grid grid-cols-1 sm:grid-cols-4 gap-2">
              <input
                className="border border-gray-300 dark:border-slate-600 rounded px-2 py-1 text-sm dark:bg-slate-800 dark:text-slate-200"
                placeholder="Code (e.g. CLO-1)"
                value={form.code}
                onChange={(e) => setForm((f) => ({ ...f, code: e.target.value }))}
              />
              <input
                className="sm:col-span-2 border border-gray-300 dark:border-slate-600 rounded px-2 py-1 text-sm dark:bg-slate-800 dark:text-slate-200"
                placeholder="Description"
                value={form.description}
                onChange={(e) => setForm((f) => ({ ...f, description: e.target.value }))}
              />
              <input
                className="border border-gray-300 dark:border-slate-600 rounded px-2 py-1 text-sm dark:bg-slate-800 dark:text-slate-200"
                placeholder="Weight (1.00)"
                type="number"
                step="0.1"
                min="0.1"
                value={form.weight}
                onChange={(e) => setForm((f) => ({ ...f, weight: e.target.value }))}
              />
            </div>
            <div className="flex gap-2 mt-2">
              <button onClick={handleSave} className="text-sm bg-green-600 text-white px-3 py-1 rounded hover:bg-green-700">
                {editingId ? "Update" : "Add"}
              </button>
              <button onClick={handleCancel} className="text-sm bg-gray-400 text-white px-3 py-1 rounded hover:bg-gray-500">
                Cancel
              </button>
            </div>
          </div>
        )}

        {clos.length === 0 ? (
          <div className="px-4 py-6 text-center text-gray-400 dark:text-slate-500">
            No CLOs defined yet.{isFaculty ? " Click '+ Add CLO' to get started." : ""}
          </div>
        ) : (
          <table className="w-full text-sm">
            <thead className="bg-gray-50 dark:bg-slate-900">
              <tr>
                <th className="px-4 py-2 text-left font-medium text-gray-600 dark:text-slate-400 w-24">Code</th>
                <th className="px-4 py-2 text-left font-medium text-gray-600 dark:text-slate-400">Description</th>
                <th className="px-4 py-2 text-right font-medium text-gray-600 dark:text-slate-400 w-20">Weight</th>
                <th className="px-4 py-2 text-right font-medium text-gray-600 dark:text-slate-400 w-28">Attainment</th>
                {isFaculty && <th className="px-4 py-2 w-24" />}
              </tr>
            </thead>
            <tbody className="divide-y divide-gray-100 dark:divide-slate-700">
              {clos.map((clo) => {
                const att = attainmentMap[clo.id];
                return (
                  <tr key={clo.id} className="hover:bg-gray-50 dark:hover:bg-slate-900/50">
                    <td className="px-4 py-2 font-mono text-blue-600 dark:text-blue-400 font-semibold">{clo.code}</td>
                    <td className="px-4 py-2 text-gray-700 dark:text-slate-300">{clo.description}</td>
                    <td className="px-4 py-2 text-right text-gray-500 dark:text-slate-400">{clo.weight}</td>
                    <td className="px-4 py-2 text-right">
                      {att ? (
                        <span className={`font-semibold ${att.attainment_pct >= 70 ? "text-green-600" : att.attainment_pct >= 50 ? "text-yellow-600" : "text-red-600"}`}>
                          {att.attainment_pct}%
                        </span>
                      ) : (
                        <span className="text-gray-400">—</span>
                      )}
                    </td>
                    {isFaculty && (
                      <td className="px-4 py-2 text-right">
                        <button onClick={() => handleEdit(clo)} className="text-xs text-blue-600 hover:underline mr-2">Edit</button>
                        <button onClick={() => handleDelete(clo.id)} className="text-xs text-red-600 hover:underline">Delete</button>
                      </td>
                    )}
                  </tr>
                );
              })}
            </tbody>
          </table>
        )}
      </div>
    </div>
  );
}

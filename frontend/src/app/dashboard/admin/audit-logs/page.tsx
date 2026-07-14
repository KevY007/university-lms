"use client";

import { useEffect, useState, useCallback } from "react";
import { mdiShieldAccount, mdiMagnify, mdiRefresh, mdiFilterOff } from "@mdi/js";
import SectionMain from "../../../_components/Section/Main";
import SectionTitleLineWithButton from "../../../_components/Section/TitleLineWithButton";
import CardBox from "../../../_components/CardBox";
import Button from "../../../_components/Button";
import { fetchAuditLogs, fetchAuditStats, AuditLog, AuditLogsResponse, ApiError } from "@/lib/api";

const ACTION_COLORS: Record<string, string> = {
  LOGIN: "bg-blue-100 text-blue-800 dark:bg-blue-900/40 dark:text-blue-300",
  CREATE: "bg-green-100 text-green-800 dark:bg-green-900/40 dark:text-green-300",
  UPDATE: "bg-yellow-100 text-yellow-800 dark:bg-yellow-900/40 dark:text-yellow-300",
  DELETE: "bg-red-100 text-red-800 dark:bg-red-900/40 dark:text-red-300",
  UPLOAD: "bg-purple-100 text-purple-800 dark:bg-purple-900/40 dark:text-purple-300",
  SUBMIT: "bg-indigo-100 text-indigo-800 dark:bg-indigo-900/40 dark:text-indigo-300",
  GENERATE: "bg-orange-100 text-orange-800 dark:bg-orange-900/40 dark:text-orange-300",
  CHAT: "bg-teal-100 text-teal-800 dark:bg-teal-900/40 dark:text-teal-300",
  ENROLL: "bg-cyan-100 text-cyan-800 dark:bg-cyan-900/40 dark:text-cyan-300",
  SESSION: "bg-slate-200 text-slate-700 dark:bg-slate-700 dark:text-slate-300",
};

const ROLE_COLORS: Record<string, string> = {
  Admin: "bg-red-100 text-red-700 dark:bg-red-900/40 dark:text-red-300",
  Faculty: "bg-blue-100 text-blue-700 dark:bg-blue-900/40 dark:text-blue-300",
  Student: "bg-green-100 text-green-700 dark:bg-green-900/40 dark:text-green-300",
};

const ACTIONS = ["", "LOGIN", "CREATE", "UPDATE", "DELETE", "UPLOAD", "SUBMIT", "GENERATE", "CHAT", "ENROLL", "SESSION"];
const RESOURCE_TYPES = ["", "USER", "COURSE", "ROOM", "QUIZ", "ASSIGNMENT", "UPLOAD", "EXAM", "CHAT_SESSION", "LMS"];
const PAGE_SIZE = 50;

export default function AdminAuditLogsPage() {
  const [data, setData] = useState<AuditLogsResponse | null>(null);
  const [stats, setStats] = useState<Record<string, number>>({});
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [filterAction, setFilterAction] = useState("");
  const [filterResourceType, setFilterResourceType] = useState("");
  const [filterUserId, setFilterUserId] = useState("");
  const [filterCourseId, setFilterCourseId] = useState("");
  const [filterDateFrom, setFilterDateFrom] = useState("");
  const [filterDateTo, setFilterDateTo] = useState("");
  const [page, setPage] = useState(1);

  const load = useCallback(async () => {
    try {
      setLoading(true);
      setError(null);
      const [logsRes, statsRes] = await Promise.all([
        fetchAuditLogs({
          action: filterAction || undefined,
          resource_type: filterResourceType || undefined,
          user_id: filterUserId ? Number(filterUserId) : undefined,
          course_id: filterCourseId ? Number(filterCourseId) : undefined,
          date_from: filterDateFrom || undefined,
          date_to: filterDateTo || undefined,
          page,
          size: PAGE_SIZE,
        }),
        fetchAuditStats(),
      ]);
      setData(logsRes);
      setStats(statsRes);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load audit logs");
    } finally {
      setLoading(false);
    }
  }, [filterAction, filterResourceType, filterUserId, filterCourseId, filterDateFrom, filterDateTo, page]);

  useEffect(() => { load(); }, [load]);

  const clearFilters = () => {
    setFilterAction("");
    setFilterResourceType("");
    setFilterUserId("");
    setFilterCourseId("");
    setFilterDateFrom("");
    setFilterDateTo("");
    setPage(1);
  };

  const totalPages = data ? Math.ceil(data.total / PAGE_SIZE) : 1;

  const statItems = [
    { label: "Logins", key: "LOGIN", color: "text-blue-600 dark:text-blue-400" },
    { label: "Creates", key: "CREATE", color: "text-green-600 dark:text-green-400" },
    { label: "Updates", key: "UPDATE", color: "text-yellow-600 dark:text-yellow-400" },
    { label: "Deletes", key: "DELETE", color: "text-red-600 dark:text-red-400" },
    { label: "Uploads", key: "UPLOAD", color: "text-purple-600 dark:text-purple-400" },
    { label: "Submissions", key: "SUBMIT", color: "text-indigo-600 dark:text-indigo-400" },
    { label: "AI Generations", key: "GENERATE", color: "text-orange-600 dark:text-orange-400" },
    { label: "Chats", key: "CHAT", color: "text-teal-600 dark:text-teal-400" },
    { label: "Enrollments", key: "ENROLL", color: "text-cyan-600 dark:text-cyan-400" },
    { label: "Session Pings", key: "SESSION", color: "text-slate-600 dark:text-slate-300" },
  ];

  return (
    <SectionMain>
      <SectionTitleLineWithButton icon={mdiShieldAccount} title="Audit Logs" main>
        <Button icon={mdiRefresh} label="Refresh" color="info" onClick={load} small />
      </SectionTitleLineWithButton>

      {/* Stats row — purpose-built tiles (CardBox forces p-6 + flex, too heavy here) */}
      <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-5 gap-3 mb-6">
        {statItems.map((s) => (
          <div
            key={s.key}
            className="rounded-xl bg-white dark:bg-slate-900/70 border border-gray-200 dark:border-slate-700/70 px-3 py-4 flex flex-col items-center justify-center text-center min-h-[88px]"
          >
            <div className={`text-2xl font-bold leading-none ${s.color}`}>{stats[s.key] ?? 0}</div>
            <div className="text-xs text-gray-500 dark:text-slate-400 mt-2 leading-tight">{s.label}</div>
          </div>
        ))}
      </div>

      <CardBox className="mb-4 p-4">
        <div className="flex flex-wrap gap-3 items-end">
          <div>
            <label className="block text-xs font-medium text-gray-600 dark:text-slate-300 mb-1">Action</label>
            <select
              value={filterAction}
              onChange={(e) => { setFilterAction(e.target.value); setPage(1); }}
              className="border rounded px-2 py-1.5 text-sm dark:bg-slate-800 dark:border-slate-600"
            >
              {ACTIONS.map((a) => <option key={a} value={a}>{a || "All Actions"}</option>)}
            </select>
          </div>
          <div>
            <label className="block text-xs font-medium text-gray-600 dark:text-slate-300 mb-1">Resource</label>
            <select
              value={filterResourceType}
              onChange={(e) => { setFilterResourceType(e.target.value); setPage(1); }}
              className="border rounded px-2 py-1.5 text-sm dark:bg-slate-800 dark:border-slate-600"
            >
              {RESOURCE_TYPES.map((r) => <option key={r} value={r}>{r || "All Resources"}</option>)}
            </select>
          </div>
          <div>
            <label className="block text-xs font-medium text-gray-600 dark:text-slate-300 mb-1">User ID</label>
            <input
              type="number"
              placeholder="User ID"
              value={filterUserId}
              onChange={(e) => { setFilterUserId(e.target.value); setPage(1); }}
              className="border rounded px-2 py-1.5 text-sm w-24 dark:bg-slate-800 dark:border-slate-600"
            />
          </div>
          <div>
            <label className="block text-xs font-medium text-gray-600 dark:text-slate-300 mb-1">Course ID</label>
            <input
              type="number"
              placeholder="Course ID"
              value={filterCourseId}
              onChange={(e) => { setFilterCourseId(e.target.value); setPage(1); }}
              className="border rounded px-2 py-1.5 text-sm w-24 dark:bg-slate-800 dark:border-slate-600"
            />
          </div>
          <div>
            <label className="block text-xs font-medium text-gray-600 dark:text-slate-300 mb-1">From</label>
            <input
              type="datetime-local"
              value={filterDateFrom}
              onChange={(e) => { setFilterDateFrom(e.target.value); setPage(1); }}
              className="border rounded px-2 py-1.5 text-sm dark:bg-slate-800 dark:border-slate-600"
            />
          </div>
          <div>
            <label className="block text-xs font-medium text-gray-600 dark:text-slate-300 mb-1">To</label>
            <input
              type="datetime-local"
              value={filterDateTo}
              onChange={(e) => { setFilterDateTo(e.target.value); setPage(1); }}
              className="border rounded px-2 py-1.5 text-sm dark:bg-slate-800 dark:border-slate-600"
            />
          </div>
          <Button icon={mdiFilterOff} label="Clear" color="warning" onClick={clearFilters} small />
          <Button icon={mdiMagnify} label="Search" color="success" onClick={() => { setPage(1); load(); }} small />
        </div>
      </CardBox>

      <CardBox>
        {error && (
          <div className="p-4 text-red-600 bg-red-50 dark:bg-red-900/20 dark:text-red-400 rounded mb-4">{error}</div>
        )}

        {loading ? (
          <div className="p-8 text-center text-gray-500">Loading audit logs...</div>
        ) : (
          <>
            <div className="text-sm text-gray-500 px-4 py-2">
              {data?.total ?? 0} total entries · page {page} of {totalPages}
            </div>
            <div className="overflow-x-auto">
              <table className="min-w-full text-sm">
                <thead>
                  <tr className="bg-gray-50 dark:bg-slate-800 text-left text-xs font-semibold text-gray-600 dark:text-slate-300 uppercase tracking-wider">
                    <th className="px-4 py-3">Timestamp</th>
                    <th className="px-4 py-3">User</th>
                    <th className="px-4 py-3">Role</th>
                    <th className="px-4 py-3">Action</th>
                    <th className="px-4 py-3">Resource</th>
                    <th className="px-4 py-3">Details</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-gray-100 dark:divide-slate-700">
                  {data?.logs.length === 0 && (
                    <tr>
                      <td colSpan={6} className="px-4 py-8 text-center text-gray-400">No logs found</td>
                    </tr>
                  )}
                  {data?.logs.map((log) => (
                    <AuditRow key={log.id} log={log} />
                  ))}
                </tbody>
              </table>
            </div>

            {totalPages > 1 && (
              <div className="flex gap-2 justify-center p-4">
                <button
                  disabled={page <= 1}
                  onClick={() => setPage((p) => p - 1)}
                  className="px-3 py-1 border rounded text-sm disabled:opacity-40 dark:border-slate-600"
                >
                  Previous
                </button>
                <span className="px-3 py-1 text-sm">Page {page} / {totalPages}</span>
                <button
                  disabled={page >= totalPages}
                  onClick={() => setPage((p) => p + 1)}
                  className="px-3 py-1 border rounded text-sm disabled:opacity-40 dark:border-slate-600"
                >
                  Next
                </button>
              </div>
            )}
          </>
        )}
      </CardBox>
    </SectionMain>
  );
}

// "UserRole.ADMIN" (leaked Python enum in older rows) → "Admin"
function normalizeRole(raw: string | null | undefined): string {
  if (!raw) return "";
  const tail = raw.includes(".") ? raw.split(".").pop()! : raw;
  return tail === tail.toUpperCase()
    ? tail.charAt(0) + tail.slice(1).toLowerCase()
    : tail;
}

function AuditRow({ log }: { log: AuditLog }) {
  const [expanded, setExpanded] = useState(false);
  const ts = new Date(log.created_at).toLocaleString();
  const role = normalizeRole(log.user_role);
  const actionColor = ACTION_COLORS[log.action] ?? "bg-gray-100 text-gray-700 dark:bg-slate-700 dark:text-slate-300";
  const roleColor = ROLE_COLORS[role] ?? "bg-gray-100 text-gray-600 dark:bg-slate-700 dark:text-slate-300";

  // Row hover/zebra come from the global table CSS (light+dark aware);
  // data-label drives the stacked sub-lg layout.
  return (
    <>
      <tr className="cursor-pointer" onClick={() => setExpanded((e) => !e)}>
        <td data-label="Timestamp" className="text-gray-500 dark:text-slate-400 whitespace-nowrap text-xs">{ts}</td>
        <td data-label="User">
          <div className="font-medium text-gray-800 dark:text-slate-100">{log.user_email ?? "—"}</div>
          {log.user_id && <div className="text-xs text-gray-400 dark:text-slate-500">id: {log.user_id}</div>}
        </td>
        <td data-label="Role">
          {role ? (
            <span className={`px-2 py-0.5 rounded-full text-xs font-medium ${roleColor}`}>
              {role}
            </span>
          ) : "—"}
        </td>
        <td data-label="Action">
          <span className={`px-2 py-0.5 rounded-full text-xs font-semibold ${actionColor}`}>
            {log.action}
          </span>
        </td>
        <td data-label="Resource">
          <div>
            <div className="font-medium dark:text-slate-100">{log.resource_type ?? "—"}</div>
            {log.resource_name && <div className="text-xs text-gray-400 dark:text-slate-500 truncate max-w-[160px]">{log.resource_name}</div>}
            {log.resource_id && <div className="text-xs text-gray-400 dark:text-slate-500">id: {log.resource_id}</div>}
            {log.course_id && <div className="text-xs text-gray-400 dark:text-slate-500">course: {log.course_id}</div>}
          </div>
        </td>
        <td data-label="Details" className="text-gray-400 dark:text-slate-500 text-xs">
          {log.details ? "click to expand" : "—"}
        </td>
      </tr>
      {expanded && log.details && (
        <tr className="bg-gray-50 dark:bg-slate-800/60">
          <td colSpan={6} className="!block lg:!table-cell">
            <pre className="text-xs text-left text-gray-600 dark:text-slate-300 whitespace-pre-wrap font-mono bg-white dark:bg-slate-900 border dark:border-slate-600 rounded p-3 max-h-40 overflow-auto">
              {JSON.stringify(log.details, null, 2)}
            </pre>
          </td>
        </tr>
      )}
    </>
  );
}

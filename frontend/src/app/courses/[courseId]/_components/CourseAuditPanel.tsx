"use client";

import { useEffect, useState, useCallback } from "react";
import {
  fetchCourseActivity,
  AuditLog,
  StudentActivitySummary,
  CourseActivityResponse,
  ApiError,
} from "@/lib/api";

interface Props {
  courseId: number;
}

const ACTION_COLORS: Record<string, string> = {
  LOGIN:    "bg-blue-100 text-blue-700",
  SESSION:  "bg-sky-100 text-sky-700",
  CREATE:   "bg-green-100 text-green-700",
  UPDATE:   "bg-yellow-100 text-yellow-700",
  DELETE:   "bg-red-100 text-red-700",
  UPLOAD:   "bg-purple-100 text-purple-700",
  SUBMIT:   "bg-indigo-100 text-indigo-700",
  GENERATE: "bg-orange-100 text-orange-700",
  CHAT:     "bg-teal-100 text-teal-700",
  ENROLL:   "bg-cyan-100 text-cyan-700",
};

const ACTIONS = [
  "", "LOGIN", "SESSION", "SUBMIT", "UPLOAD", "CHAT",
  "CREATE", "UPDATE", "DELETE", "GENERATE", "ENROLL",
];

const PAGE_SIZE = 30;

type Tab = "logs" | "students";

function fmt(iso: string | null) {
  if (!iso) return "—";
  return new Date(iso).toLocaleString();
}

function fmtDuration(minutes: number) {
  if (minutes < 60) return `${minutes}m`;
  const h = Math.floor(minutes / 60);
  const m = minutes % 60;
  return m ? `${h}h ${m}m` : `${h}h`;
}

export default function CourseAuditPanel({ courseId }: Props) {
  const [tab, setTab] = useState<Tab>("logs");
  const [data, setData] = useState<CourseActivityResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [page, setPage] = useState(1);
  const [filterAction, setFilterAction] = useState("");
  const [filterStudentId, setFilterStudentId] = useState("");
  const [filterDateFrom, setFilterDateFrom] = useState("");
  const [filterDateTo, setFilterDateTo] = useState("");

  const load = useCallback(async () => {
    try {
      setLoading(true);
      setError(null);
      const res = await fetchCourseActivity(courseId, {
        action: filterAction || undefined,
        student_id: filterStudentId ? Number(filterStudentId) : undefined,
        date_from: filterDateFrom || undefined,
        date_to: filterDateTo || undefined,
        page,
        size: PAGE_SIZE,
      });
      setData(res);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load activity logs");
    } finally {
      setLoading(false);
    }
  }, [courseId, filterAction, filterStudentId, filterDateFrom, filterDateTo, page]);

  useEffect(() => { load(); }, [load]);

  const totalPages = data ? Math.ceil(data.total / PAGE_SIZE) : 1;

  const clearFilters = () => {
    setFilterAction("");
    setFilterStudentId("");
    setFilterDateFrom("");
    setFilterDateTo("");
    setPage(1);
  };

  return (
    <div className="space-y-4">
      {/* Tab bar */}
      <div className="flex gap-1 border-b">
        {(["logs", "students"] as Tab[]).map((t) => (
          <button
            key={t}
            onClick={() => setTab(t)}
            className={`px-4 py-2 text-sm font-medium border-b-2 transition-colors ${
              tab === t
                ? "border-blue-600 text-blue-600"
                : "border-transparent text-gray-500 hover:text-gray-700"
            }`}
          >
            {t === "logs" ? "📋 Activity Log" : "👥 Student Summary"}
          </button>
        ))}
      </div>

      {error && (
        <div className="text-red-600 text-sm bg-red-50 p-3 rounded border border-red-200">{error}</div>
      )}

      {tab === "logs" && (
        <>
          {/* Filters */}
          <div className="flex flex-wrap gap-3 items-end">
            <div>
              <label className="block text-xs font-medium text-gray-500 mb-1">Action</label>
              <select
                value={filterAction}
                onChange={(e) => { setFilterAction(e.target.value); setPage(1); }}
                className="border rounded px-2 py-1.5 text-sm"
              >
                {ACTIONS.map((a) => (
                  <option key={a} value={a}>{a || "All Actions"}</option>
                ))}
              </select>
            </div>
            <div>
              <label className="block text-xs font-medium text-gray-500 mb-1">Student ID</label>
              <input
                type="number"
                placeholder="Student ID"
                value={filterStudentId}
                onChange={(e) => { setFilterStudentId(e.target.value); setPage(1); }}
                className="border rounded px-2 py-1.5 text-sm w-28"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-gray-500 mb-1">From</label>
              <input
                type="datetime-local"
                value={filterDateFrom}
                onChange={(e) => { setFilterDateFrom(e.target.value); setPage(1); }}
                className="border rounded px-2 py-1.5 text-sm"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-gray-500 mb-1">To</label>
              <input
                type="datetime-local"
                value={filterDateTo}
                onChange={(e) => { setFilterDateTo(e.target.value); setPage(1); }}
                className="border rounded px-2 py-1.5 text-sm"
              />
            </div>
            <button
              onClick={clearFilters}
              className="px-3 py-1.5 border rounded text-sm text-gray-600 hover:bg-gray-50"
            >
              Clear
            </button>
          </div>

          {loading ? (
            <div className="py-10 text-center text-gray-400 text-sm">Loading activity...</div>
          ) : (
            <>
              <div className="text-xs text-gray-400">{data?.total ?? 0} total entries</div>
              <div className="overflow-x-auto rounded border">
                <table className="min-w-full text-sm">
                  <thead>
                    <tr className="bg-gray-50 text-left text-xs font-semibold text-gray-500 uppercase tracking-wide">
                      <th className="px-3 py-2.5">Timestamp</th>
                      <th className="px-3 py-2.5">Student / User</th>
                      <th className="px-3 py-2.5">Action</th>
                      <th className="px-3 py-2.5">Resource</th>
                      <th className="px-3 py-2.5">Details</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-gray-100">
                    {!data?.logs.length && (
                      <tr>
                        <td colSpan={5} className="px-3 py-8 text-center text-gray-400">
                          No activity recorded yet
                        </td>
                      </tr>
                    )}
                    {data?.logs.map((log) => (
                      <LogRow key={log.id} log={log} />
                    ))}
                  </tbody>
                </table>
              </div>

              {totalPages > 1 && (
                <div className="flex gap-2 justify-center pt-2">
                  <button
                    disabled={page <= 1}
                    onClick={() => setPage((p) => p - 1)}
                    className="px-3 py-1 border rounded text-sm disabled:opacity-40"
                  >
                    Previous
                  </button>
                  <span className="px-3 py-1 text-sm text-gray-600">
                    {page} / {totalPages}
                  </span>
                  <button
                    disabled={page >= totalPages}
                    onClick={() => setPage((p) => p + 1)}
                    className="px-3 py-1 border rounded text-sm disabled:opacity-40"
                  >
                    Next
                  </button>
                </div>
              )}
            </>
          )}
        </>
      )}

      {tab === "students" && (
        <>
          {loading ? (
            <div className="py-10 text-center text-gray-400 text-sm">Loading student summaries...</div>
          ) : (
            <StudentSummaryTable summaries={data?.student_summaries ?? []} />
          )}
        </>
      )}
    </div>
  );
}

function LogRow({ log }: { log: AuditLog }) {
  const actionColor = ACTION_COLORS[log.action] ?? "bg-gray-100 text-gray-600";
  const isStudent = log.user_role === "Student";

  return (
    <tr className="hover:bg-gray-50">
      <td className="px-3 py-2 text-xs text-gray-400 whitespace-nowrap">
        {new Date(log.created_at).toLocaleString()}
      </td>
      <td className="px-3 py-2">
        <div className={`text-xs font-medium ${isStudent ? "text-indigo-700" : "text-gray-700"}`}>
          {log.user_email ?? "—"}
        </div>
        <div className="text-xs text-gray-400">{log.user_role ?? ""}</div>
      </td>
      <td className="px-3 py-2">
        <span className={`px-2 py-0.5 rounded-full text-xs font-semibold ${actionColor}`}>
          {log.action}
        </span>
      </td>
      <td className="px-3 py-2">
        <div className="text-xs font-medium text-gray-700">{log.resource_type ?? "—"}</div>
        {log.resource_name && (
          <div className="text-xs text-gray-400 truncate max-w-[140px]">{log.resource_name}</div>
        )}
      </td>
      <td className="px-3 py-2 text-xs text-gray-500 max-w-[180px]">
        {log.details
          ? Object.entries(log.details)
              .map(([k, v]) => `${k}: ${v}`)
              .join(" · ")
              .slice(0, 100)
          : "—"}
      </td>
    </tr>
  );
}

function StudentSummaryTable({ summaries }: { summaries: StudentActivitySummary[] }) {
  if (!summaries.length) {
    return (
      <div className="py-10 text-center text-gray-400 text-sm">
        No enrolled students or no activity recorded yet
      </div>
    );
  }

  return (
    <div className="overflow-x-auto rounded border">
      <table className="min-w-full text-sm">
        <thead>
          <tr className="bg-gray-50 text-left text-xs font-semibold text-gray-500 uppercase tracking-wide">
            <th className="px-3 py-2.5">Student</th>
            <th className="px-3 py-2.5 text-center">Logins</th>
            <th className="px-3 py-2.5 text-center">Submissions</th>
            <th className="px-3 py-2.5 text-center">Chats</th>
            <th className="px-3 py-2.5 text-center">Time on LMS</th>
            <th className="px-3 py-2.5">Last Seen</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-gray-100">
          {summaries.map((s) => {
            const timeColor =
              s.estimated_minutes >= 120
                ? "text-green-600"
                : s.estimated_minutes >= 30
                ? "text-yellow-600"
                : "text-red-500";

            return (
              <tr key={s.student_id} className="hover:bg-gray-50">
                <td className="px-3 py-2">
                  <div className="font-medium text-gray-800 text-xs">{s.student_email}</div>
                  <div className="text-xs text-gray-400">id: {s.student_id}</div>
                </td>
                <td className="px-3 py-2 text-center">
                  <span className="px-2 py-0.5 bg-blue-50 text-blue-700 rounded text-xs font-medium">
                    {s.logins}
                  </span>
                </td>
                <td className="px-3 py-2 text-center">
                  <span className="px-2 py-0.5 bg-indigo-50 text-indigo-700 rounded text-xs font-medium">
                    {s.submissions}
                  </span>
                </td>
                <td className="px-3 py-2 text-center">
                  <span className="px-2 py-0.5 bg-teal-50 text-teal-700 rounded text-xs font-medium">
                    {s.chat_messages}
                  </span>
                </td>
                <td className="px-3 py-2 text-center">
                  <span className={`text-xs font-bold ${timeColor}`}>
                    {fmtDuration(s.estimated_minutes)}
                  </span>
                  <div className="text-xs text-gray-400">{s.session_pings} pings</div>
                </td>
                <td className="px-3 py-2 text-xs text-gray-400">
                  {s.last_seen ? new Date(s.last_seen).toLocaleString() : "Never"}
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

"use client";

import { useEffect, useState, useCallback } from "react";
import { mdiRefresh } from "@mdi/js";
import SectionMain from "../../../_components/Section/Main";
import SectionTitleLineWithButton from "../../../_components/Section/TitleLineWithButton";
import CardBox from "../../../_components/CardBox";
import Button from "../../../_components/Button";
import EmptyState from "../../../_components/EmptyState";
import { SkeletonRows } from "../../../_components/Skeleton";
import { fetchAuditLogs, fetchAuditStats, AuditLog, AuditLogsResponse, ApiError } from "@/lib/api";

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
    { label: "Logins", key: "LOGIN" },
    { label: "Creates", key: "CREATE" },
    { label: "Updates", key: "UPDATE" },
    { label: "Deletes", key: "DELETE" },
    { label: "Uploads", key: "UPLOAD" },
    { label: "Submissions", key: "SUBMIT" },
    { label: "AI generations", key: "GENERATE" },
    { label: "Chats", key: "CHAT" },
    { label: "Enrolments", key: "ENROLL" },
    { label: "Session pings", key: "SESSION" },
  ];

  const field = "w-full rounded-md border-gray-300 px-3 py-2 text-sm";
  const label = "mb-1 block text-sm text-gray-700";

  return (
    <SectionMain>
      <SectionTitleLineWithButton title="Activity log" description="A record of who did what, and when." main>
        <Button icon={mdiRefresh} label="Refresh" onClick={load} />
      </SectionTitleLineWithButton>

      <dl className="mb-6 grid grid-cols-2 gap-px overflow-hidden rounded-xl border border-gray-200 bg-gray-200 sm:grid-cols-5">
        {statItems.map((s) => (
          <div key={s.key} className="bg-white px-4 py-3">
            <dt className="text-sm text-gray-700">{s.label}</dt>
            <dd className="font-serif text-xl font-semibold tabular-nums text-ink">{stats[s.key] ?? 0}</dd>
          </div>
        ))}
      </dl>

      <CardBox className="mb-4">
        <form
          className="grid grid-cols-1 gap-x-4 gap-y-3 sm:grid-cols-2 lg:grid-cols-4"
          onSubmit={(e) => { e.preventDefault(); setPage(1); load(); }}
        >
          <div>
            <label htmlFor="f-action" className={label}>Action</label>
            <select id="f-action" value={filterAction} onChange={(e) => { setFilterAction(e.target.value); setPage(1); }} className={field}>
              {ACTIONS.map((a) => <option key={a} value={a}>{a || "All actions"}</option>)}
            </select>
          </div>
          <div>
            <label htmlFor="f-resource" className={label}>Resource</label>
            <select id="f-resource" value={filterResourceType} onChange={(e) => { setFilterResourceType(e.target.value); setPage(1); }} className={field}>
              {RESOURCE_TYPES.map((r) => <option key={r} value={r}>{r || "All resources"}</option>)}
            </select>
          </div>
          <div>
            <label htmlFor="f-user" className={label}>User ID</label>
            <input id="f-user" type="number" value={filterUserId} onChange={(e) => { setFilterUserId(e.target.value); setPage(1); }} className={field} />
          </div>
          <div>
            <label htmlFor="f-course" className={label}>Course ID</label>
            <input id="f-course" type="number" value={filterCourseId} onChange={(e) => { setFilterCourseId(e.target.value); setPage(1); }} className={field} />
          </div>
          <div>
            <label htmlFor="f-from" className={label}>From</label>
            <input id="f-from" type="datetime-local" value={filterDateFrom} onChange={(e) => { setFilterDateFrom(e.target.value); setPage(1); }} className={field} />
          </div>
          <div>
            <label htmlFor="f-to" className={label}>To</label>
            <input id="f-to" type="datetime-local" value={filterDateTo} onChange={(e) => { setFilterDateTo(e.target.value); setPage(1); }} className={field} />
          </div>
          <div className="flex items-end gap-2 sm:col-span-2 lg:justify-end">
            <Button type="submit" label="Search" color="info" />
            <Button label="Clear filters" onClick={clearFilters} />
          </div>
        </form>
      </CardBox>

      <CardBox hasTable>
        {error && (
          <div role="alert" className="m-4 rounded-md border border-red-200 bg-red-50 p-3 text-sm text-red-800">{error}</div>
        )}

        {loading ? (
          <div className="p-6"><SkeletonRows rows={6} /></div>
        ) : (data?.logs.length ?? 0) === 0 ? (
          <div className="p-6"><EmptyState title="No entries match">Change or clear the filters to see more of the log.</EmptyState></div>
        ) : (
          <>
            <p className="px-4 py-3 text-sm text-gray-700">
              {data?.total ?? 0} entries &middot; page {page} of {totalPages}
            </p>
            <div className="overflow-x-auto">
              <table className="min-w-full text-sm">
                <thead>
                  <tr>
                    <th>Time</th>
                    <th>User</th>
                    <th>Role</th>
                    <th>Action</th>
                    <th>Resource</th>
                    <th><span className="sr-only">Details</span></th>
                  </tr>
                </thead>
                <tbody>
                  {data?.logs.map((log) => (
                    <AuditRow key={log.id} log={log} />
                  ))}
                </tbody>
              </table>
            </div>

            {totalPages > 1 && (
              <div className="flex items-center justify-center gap-3 border-t border-gray-200 p-4">
                <Button label="Previous" disabled={page <= 1} onClick={() => setPage((p) => p - 1)} small />
                <span className="text-sm text-gray-700">Page {page} of {totalPages}</span>
                <Button label="Next" disabled={page >= totalPages} onClick={() => setPage((p) => p + 1)} small />
              </div>
            )}
          </>
        )}
      </CardBox>
    </SectionMain>
  );
}

// "UserRole.ADMIN" (leaked Python enum in older rows) -> "Admin"
function normalizeRole(raw: string | null | undefined): string {
  if (!raw) return "";
  const tail = raw.includes(".") ? raw.split(".").pop()! : raw;
  return tail === tail.toUpperCase() ? tail.charAt(0) + tail.slice(1).toLowerCase() : tail;
}

function AuditRow({ log }: { log: AuditLog }) {
  const [expanded, setExpanded] = useState(false);
  const ts = new Date(log.created_at).toLocaleString("en-GB", { dateStyle: "medium", timeStyle: "short" });
  const role = normalizeRole(log.user_role);
  const destructive = log.action === "DELETE";

  return (
    <>
      <tr>
        <td data-label="Time" className="whitespace-nowrap text-gray-700">{ts}</td>
        <td data-label="User">
          <div className="font-medium text-ink">{log.user_email ?? "\u2014"}</div>
          {log.user_id && <div className="text-xs text-gray-700">ID {log.user_id}</div>}
        </td>
        <td data-label="Role">{role || "\u2014"}</td>
        <td data-label="Action">
          <span className={`text-xs font-semibold tracking-wide ${destructive ? "text-red-700" : "text-gray-800"}`}>{log.action}</span>
        </td>
        <td data-label="Resource">
          <div className="font-medium">{log.resource_type ?? "\u2014"}</div>
          {log.resource_name && <div className="max-w-[220px] truncate text-xs text-gray-700">{log.resource_name}</div>}
          {(log.resource_id || log.course_id) && (
            <div className="text-xs text-gray-700">
              {[log.resource_id && `ID ${log.resource_id}`, log.course_id && `course ${log.course_id}`].filter(Boolean).join(" \u00b7 ")}
            </div>
          )}
        </td>
        <td data-label="Details" className="lg:text-right">
          {log.details ? (
            <button
              type="button"
              aria-expanded={expanded}
              onClick={() => setExpanded((e) => !e)}
              className="min-h-9 rounded-md px-2 text-sm font-medium text-blue-700 underline hover:bg-gray-100"
            >
              {expanded ? "Hide details" : "Show details"}
            </button>
          ) : (
            <span className="text-gray-700">{"\u2014"}</span>
          )}
        </td>
      </tr>
      {expanded && log.details && (
        <tr>
          <td colSpan={6} className="!block lg:!table-cell">
            <pre className="max-h-48 overflow-auto whitespace-pre-wrap rounded-md border border-gray-200 bg-gray-100 p-3 text-left font-mono text-xs text-gray-800">
              {JSON.stringify(log.details, null, 2)}
            </pre>
          </td>
        </tr>
      )}
    </>
  );
}

"use client";

import { useEffect, useState } from "react";
import { mdiStarCircle, mdiRefresh } from "@mdi/js";
import SectionMain from "../../../_components/Section/Main";
import SectionTitleLineWithButton from "../../../_components/Section/TitleLineWithButton";
import CardBox from "../../../_components/CardBox";
import Button from "../../../_components/Button";
import {
  fetchTeacherMatrix,
  adminListReviews,
  moderateReview,
  adminListDisputes,
  resolveDispute,
  adminAiScan,
  TeacherMatrix,
  TeacherMatrixRow,
  ReviewAdminView,
  DisputeAdminView,
  CourseRatingSummary,
  ApiError,
} from "@/lib/api";

// ── helpers ──────────────────────────────────────────────────────────────────

function RatingBar({ value, max = 5 }: { value: number; max?: number }) {
  const pct = ((value - 1) / (max - 1)) * 100;
  const color = value >= 4 ? "bg-green-500" : value >= 3 ? "bg-yellow-400" : "bg-red-400";
  return (
    <div className="flex items-center gap-1.5 text-xs">
      <div className="w-24 bg-gray-200 dark:bg-slate-700 rounded-full h-1.5">
        <div className={`${color} h-1.5 rounded-full`} style={{ width: `${pct}%` }} />
      </div>
      <span className="font-semibold text-gray-700 dark:text-slate-300">{value.toFixed(1)}</span>
    </div>
  );
}

function ModerationBadge({ status }: { status: string }) {
  const cls: Record<string, string> = {
    pending:  "bg-gray-100 text-gray-700 dark:bg-slate-700 dark:text-slate-300",
    approved: "bg-green-100 text-green-700 dark:bg-green-900/30 dark:text-green-400",
    rejected: "bg-red-100 text-red-700",
    flagged:  "bg-orange-100 text-orange-700",
  };
  return (
    <span className={`text-[10px] font-bold px-2 py-0.5 rounded uppercase ${cls[status] ?? cls.pending}`}>
      {status}
    </span>
  );
}

function DisputeStatusBadge({ status }: { status: string }) {
  const cls: Record<string, string> = {
    open:             "bg-blue-100 text-blue-700",
    under_review:     "bg-yellow-100 text-yellow-700",
    resolved_kept:    "bg-green-100 text-green-700",
    resolved_removed: "bg-red-100 text-red-700",
  };
  return (
    <span className={`text-[10px] font-bold px-2 py-0.5 rounded uppercase ${cls[status] ?? "bg-gray-100 text-gray-600"}`}>
      {status.replace(/_/g, " ")}
    </span>
  );
}

function StarDisplay({ value }: { value: number }) {
  return (
    <span className="text-yellow-500 font-bold">
      {"★".repeat(Math.round(value))}{"☆".repeat(5 - Math.round(value))} {value.toFixed(1)}
    </span>
  );
}

// ── Matrix Tab ────────────────────────────────────────────────────────────────

function MatrixTab({ matrix }: { matrix: TeacherMatrix }) {
  const [expanded, setExpanded] = useState<number | null>(null);

  if (matrix.teachers.length === 0) {
    return <div className="text-gray-500 text-sm text-center py-8">No teacher reviews yet.</div>;
  }

  return (
    <div className="space-y-3">
      <div className="text-xs text-gray-400 dark:text-slate-500 mb-2">
        Generated: {new Date(matrix.generated_at).toLocaleString()}
      </div>
      {matrix.teachers.map((t) => (
        <div key={t.teacher_id} className="border dark:border-slate-700 rounded-xl overflow-hidden">
          <button
            onClick={() => setExpanded(expanded === t.teacher_id ? null : t.teacher_id)}
            className="w-full flex flex-wrap items-center gap-3 p-4 bg-white dark:bg-slate-800 hover:bg-gray-50 dark:hover:bg-slate-700 text-left"
          >
            <div className="flex-1 min-w-0">
              <div className="font-semibold text-gray-800 dark:text-slate-200">{t.teacher_name}</div>
              <div className="text-xs text-gray-500 dark:text-slate-400">{t.teacher_email}</div>
            </div>
            <div className="flex flex-wrap gap-3 items-center shrink-0">
              <div className="text-center">
                <div className="text-2xl font-bold text-yellow-500">{t.overall_rating.toFixed(1)}</div>
                <div className="text-[10px] text-gray-400">overall</div>
              </div>
              <div className="text-center">
                <div className="text-lg font-bold text-blue-600">{t.total_reviews}</div>
                <div className="text-[10px] text-gray-400">reviews</div>
              </div>
              <div className="text-center">
                <div className={`text-lg font-bold ${t.dispute_count > 0 ? "text-orange-500" : "text-gray-400"}`}>
                  {t.dispute_count}
                </div>
                <div className="text-[10px] text-gray-400">disputes</div>
              </div>
              <div className="text-center">
                <div className="text-lg font-bold text-purple-600">{t.course_count}</div>
                <div className="text-[10px] text-gray-400">courses</div>
              </div>
              <span className="text-gray-400 text-lg">{expanded === t.teacher_id ? "▲" : "▼"}</span>
            </div>
          </button>

          {expanded === t.teacher_id && (
            <div className="p-4 bg-gray-50 dark:bg-slate-900 border-t dark:border-slate-700 space-y-4">
              {t.courses.map((c) => (
                <div key={c.course_id} className="bg-white dark:bg-slate-800 rounded-lg p-3 border dark:border-slate-700">
                  <div className="flex flex-wrap items-center gap-2 mb-2">
                    <span className="font-semibold text-sm text-gray-800 dark:text-slate-200">{c.course_name}</span>
                    <span className="text-xs text-gray-500 dark:text-slate-400">{c.semester} {c.year}</span>
                    <span className="text-xs bg-blue-100 dark:bg-blue-900/30 text-blue-700 dark:text-blue-400 px-2 py-0.5 rounded">
                      {c.review_count} review{c.review_count !== 1 ? "s" : ""}
                    </span>
                  </div>
                  <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 text-xs text-gray-600 dark:text-slate-400">
                    {[
                      ["Overall", c.avg_overall],
                      ["Clarity", c.avg_clarity],
                      ["Knowledge", c.avg_knowledge],
                      ["Engagement", c.avg_engagement],
                      ["Support", c.avg_support],
                      ["Communication", c.avg_communication],
                      ["Practical", c.avg_practical],
                    ].map(([label, val]) => (
                      <div key={label as string}>
                        <span className="text-gray-500">{label}: </span>
                        <span className="font-semibold text-yellow-600">{(val as number).toFixed(1)}</span>
                      </div>
                    ))}
                  </div>
                  {(c.strengths.length > 0 || c.weaknesses.length > 0) && (
                    <div className="mt-2 flex flex-wrap gap-2">
                      {c.strengths.map((s) => (
                        <span key={s} className="text-[10px] bg-green-100 text-green-700 px-1.5 py-0.5 rounded">✓ {s}</span>
                      ))}
                      {c.weaknesses.map((w) => (
                        <span key={w} className="text-[10px] bg-red-100 text-red-700 px-1.5 py-0.5 rounded">↑ {w}</span>
                      ))}
                    </div>
                  )}
                </div>
              ))}
            </div>
          )}
        </div>
      ))}
    </div>
  );
}

// ── Reviews Tab ───────────────────────────────────────────────────────────────

function ReviewsTab({ reviews, onRefresh }: { reviews: ReviewAdminView[]; onRefresh: () => void }) {
  const [filterStatus, setFilterStatus] = useState("");
  const [filterSpam, setFilterSpam] = useState("");
  const [expandedId, setExpandedId] = useState<number | null>(null);
  const [actions, setActions] = useState<Record<number, { action: string; notes: string }>>({});
  const [saving, setSaving] = useState<number | null>(null);
  const [errors, setErrors] = useState<Record<number, string>>({});

  const filtered = reviews.filter((r) => {
    if (filterStatus && r.moderation_status !== filterStatus) return false;
    if (filterSpam === "true" && !r.is_spam) return false;
    if (filterSpam === "false" && r.is_spam) return false;
    return true;
  });

  const getAction = (id: number) => actions[id] ?? { action: "", notes: "" };
  const setAction = (id: number, field: string, val: string) =>
    setActions((prev) => ({ ...prev, [id]: { ...getAction(id), [field]: val } }));

  const applyModeration = async (id: number) => {
    const { action, notes } = getAction(id);
    if (!action) return;
    setSaving(id);
    try {
      await moderateReview(id, action, notes || undefined);
      onRefresh();
    } catch (e) {
      setErrors((prev) => ({ ...prev, [id]: e instanceof ApiError ? e.message : "Failed" }));
    } finally {
      setSaving(null);
    }
  };

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap gap-2 items-center">
        <select
          value={filterStatus}
          onChange={(e) => setFilterStatus(e.target.value)}
          className="border dark:border-slate-600 rounded px-2 py-1.5 text-sm bg-white dark:bg-slate-700 dark:text-slate-200"
        >
          <option value="">All statuses</option>
          <option value="pending">Pending</option>
          <option value="approved">Approved</option>
          <option value="rejected">Rejected</option>
          <option value="flagged">Flagged</option>
        </select>
        <select
          value={filterSpam}
          onChange={(e) => setFilterSpam(e.target.value)}
          className="border dark:border-slate-600 rounded px-2 py-1.5 text-sm bg-white dark:bg-slate-700 dark:text-slate-200"
        >
          <option value="">All reviews</option>
          <option value="true">Spam only</option>
          <option value="false">Non-spam only</option>
        </select>
        <span className="text-sm text-gray-500 dark:text-slate-400 ml-1">
          {filtered.length} of {reviews.length}
        </span>
      </div>

      {filtered.length === 0 ? (
        <div className="text-center text-gray-400 py-8 text-sm">No reviews match filter.</div>
      ) : (
        <div className="space-y-2">
          {filtered.map((r) => {
            const { action, notes } = getAction(r.id);
            const isExpanded = expandedId === r.id;
            return (
              <div key={r.id} className="border dark:border-slate-700 rounded-lg bg-white dark:bg-slate-800">
                <button
                  onClick={() => setExpandedId(isExpanded ? null : r.id)}
                  className="w-full flex flex-wrap items-center gap-2 p-3 text-left hover:bg-gray-50 dark:hover:bg-slate-700 rounded-lg"
                >
                  <div className="flex-1 min-w-0">
                    <div className="font-semibold text-sm text-gray-800 dark:text-slate-200">{r.teacher_name}</div>
                    <div className="text-xs text-gray-500 dark:text-slate-400">{r.course_name} · {r.semester} {r.year}</div>
                  </div>
                  <div className="flex flex-wrap gap-1.5 items-center shrink-0">
                    <span className="text-sm font-bold text-yellow-600">{r.rating_overall.toFixed(1)}★</span>
                    <ModerationBadge status={r.moderation_status} />
                    {r.is_spam && <span className="text-[10px] font-bold px-2 py-0.5 rounded bg-red-200 text-red-800">SPAM</span>}
                    {r.ai_anomaly_score != null && r.ai_anomaly_score >= 0.5 && (
                      <span className="text-[10px] font-bold px-2 py-0.5 rounded bg-orange-200 text-orange-800">
                        Anomaly {r.ai_anomaly_score.toFixed(1)}
                      </span>
                    )}
                    <span className="text-gray-400 text-sm">{isExpanded ? "▲" : "▼"}</span>
                  </div>
                </button>

                {isExpanded && (
                  <div className="px-3 pb-3 border-t dark:border-slate-700 pt-2 space-y-2">
                    <div className="grid grid-cols-2 sm:grid-cols-4 gap-1 text-xs text-gray-600 dark:text-slate-400">
                      {[["Clarity", r.rating_clarity], ["Knowledge", r.rating_knowledge], ["Engagement", r.rating_engagement],
                        ["Support", r.rating_support], ["Comm.", r.rating_communication], ["Practical", r.rating_practical]
                      ].map(([label, val]) => (
                        <span key={label as string}>{label}: <strong>{(val as number).toFixed(1)}</strong></span>
                      ))}
                    </div>
                    {r.review_text && (
                      <p className="text-sm italic text-gray-700 dark:text-slate-300 border-l-2 border-gray-200 dark:border-slate-600 pl-2">
                        "{r.review_text}"
                      </p>
                    )}
                    <div className="text-xs text-gray-500 dark:text-slate-400 flex flex-wrap gap-3">
                      <span>Reviewer: {r.reviewer_email ?? "—"}</span>
                      <span>Sessions: {r.sessions_at_review}</span>
                      <span>Verified: {r.is_verified_student ? "Yes" : "No"}</span>
                      <span>Disputes: {r.dispute_count}</span>
                      {r.sentiment_score != null && <span>Sentiment: {r.sentiment_score.toFixed(2)}</span>}
                    </div>
                    {r.admin_notes && (
                      <div className="text-xs text-blue-600 dark:text-blue-400">Admin notes: {r.admin_notes}</div>
                    )}
                    <div className="flex flex-wrap gap-2 items-center">
                      <select
                        value={action}
                        onChange={(e) => setAction(r.id, "action", e.target.value)}
                        className="border dark:border-slate-600 rounded px-2 py-1 text-xs bg-white dark:bg-slate-700 dark:text-slate-200"
                      >
                        <option value="">Action…</option>
                        <option value="approve">Approve</option>
                        <option value="reject">Reject</option>
                        <option value="flag">Flag</option>
                        <option value="unflag">Unflag</option>
                      </select>
                      <input
                        value={notes}
                        onChange={(e) => setAction(r.id, "notes", e.target.value)}
                        placeholder="Notes (optional)"
                        className="border dark:border-slate-600 rounded px-2 py-1 text-xs flex-1 min-w-32 bg-white dark:bg-slate-700 dark:text-slate-200"
                      />
                      <button
                        onClick={() => applyModeration(r.id)}
                        disabled={!action || saving === r.id}
                        className="px-3 py-1 text-xs font-semibold bg-blue-600 hover:bg-blue-700 disabled:bg-gray-300 text-white rounded"
                      >
                        {saving === r.id ? "Saving…" : "Apply"}
                      </button>
                    </div>
                    {errors[r.id] && <div className="text-xs text-red-500">{errors[r.id]}</div>}
                  </div>
                )}
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}

// ── Disputes Tab ──────────────────────────────────────────────────────────────

function DisputesTab({ disputes, onRefresh }: { disputes: DisputeAdminView[]; onRefresh: () => void }) {
  const [filterStatus, setFilterStatus] = useState("");
  const [resolveActions, setResolveActions] = useState<Record<number, { action: string; notes: string }>>({});
  const [saving, setSaving] = useState<number | null>(null);
  const [errors, setErrors] = useState<Record<number, string>>({});

  const filtered = filterStatus ? disputes.filter((d) => d.status === filterStatus) : disputes;
  const getRA = (id: number) => resolveActions[id] ?? { action: "", notes: "" };
  const setRA = (id: number, field: string, val: string) =>
    setResolveActions((prev) => ({ ...prev, [id]: { ...getRA(id), [field]: val } }));

  const handleResolve = async (id: number) => {
    const { action, notes } = getRA(id);
    if (!action) return;
    setSaving(id);
    try {
      await resolveDispute(id, action, notes || undefined);
      onRefresh();
    } catch (e) {
      setErrors((prev) => ({ ...prev, [id]: e instanceof ApiError ? e.message : "Failed" }));
    } finally {
      setSaving(null);
    }
  };

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap gap-2 items-center">
        <select
          value={filterStatus}
          onChange={(e) => setFilterStatus(e.target.value)}
          className="border dark:border-slate-600 rounded px-2 py-1.5 text-sm bg-white dark:bg-slate-700 dark:text-slate-200"
        >
          <option value="">All statuses</option>
          <option value="open">Open</option>
          <option value="under_review">Under Review</option>
          <option value="resolved_kept">Resolved - Kept</option>
          <option value="resolved_removed">Resolved - Removed</option>
        </select>
        <span className="text-sm text-gray-500 dark:text-slate-400">{filtered.length} dispute{filtered.length !== 1 ? "s" : ""}</span>
      </div>

      {filtered.length === 0 ? (
        <div className="text-center text-gray-400 py-8 text-sm">No disputes.</div>
      ) : (
        <div className="space-y-3">
          {filtered.map((d) => {
            const resolved = d.status.startsWith("resolved");
            const { action, notes } = getRA(d.id);
            return (
              <div key={d.id} className="border dark:border-slate-700 rounded-xl p-4 bg-white dark:bg-slate-800 space-y-2">
                <div className="flex flex-wrap items-start gap-2">
                  <div className="flex-1 min-w-0">
                    <div className="font-semibold text-sm text-gray-800 dark:text-slate-200">{d.teacher_name}</div>
                    <div className="text-xs text-gray-500 dark:text-slate-400">{d.teacher_email} · {d.course_name}</div>
                  </div>
                  <DisputeStatusBadge status={d.status} />
                </div>

                <div>
                  <div className="text-xs font-semibold text-gray-600 dark:text-slate-400 mb-0.5">Reason:</div>
                  <p className="text-sm text-gray-700 dark:text-slate-300">{d.reason}</p>
                </div>

                {d.defense_text && (
                  <div>
                    <div className="text-xs font-semibold text-gray-600 dark:text-slate-400 mb-0.5">Defense:</div>
                    <p className="text-sm italic text-gray-600 dark:text-slate-400 border-l-2 border-gray-200 dark:border-slate-600 pl-2">{d.defense_text}</p>
                  </div>
                )}

                {d.admin_notes && (
                  <div className="text-xs text-blue-600 dark:text-blue-400">Admin notes: {d.admin_notes}</div>
                )}

                <div className="text-xs text-gray-400">Filed: {new Date(d.created_at).toLocaleString()}</div>

                {!resolved && (
                  <div className="flex flex-wrap gap-2 items-center pt-1">
                    <select
                      value={action}
                      onChange={(e) => setRA(d.id, "action", e.target.value)}
                      className="border dark:border-slate-600 rounded px-2 py-1 text-xs bg-white dark:bg-slate-700 dark:text-slate-200"
                    >
                      <option value="">Resolve as…</option>
                      <option value="kept">Keep review</option>
                      <option value="removed">Remove review</option>
                    </select>
                    <input
                      value={notes}
                      onChange={(e) => setRA(d.id, "notes", e.target.value)}
                      placeholder="Admin notes (optional)"
                      className="border dark:border-slate-600 rounded px-2 py-1 text-xs flex-1 min-w-32 bg-white dark:bg-slate-700 dark:text-slate-200"
                    />
                    <button
                      onClick={() => handleResolve(d.id)}
                      disabled={!action || saving === d.id}
                      className="px-3 py-1 text-xs font-semibold bg-orange-600 hover:bg-orange-700 disabled:bg-gray-300 text-white rounded"
                    >
                      {saving === d.id ? "Saving…" : "Resolve"}
                    </button>
                    {errors[d.id] && <div className="text-xs text-red-500">{errors[d.id]}</div>}
                  </div>
                )}
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}

// ── Main Page ─────────────────────────────────────────────────────────────────

export default function AdminTeacherReviewsPage() {
  const [tab, setTab] = useState<"matrix" | "reviews" | "disputes">("matrix");
  const [matrix, setMatrix] = useState<TeacherMatrix | null>(null);
  const [reviews, setReviews] = useState<ReviewAdminView[]>([]);
  const [disputes, setDisputes] = useState<DisputeAdminView[]>([]);
  const [loading, setLoading] = useState(true);
  const [aiScanning, setAiScanning] = useState(false);
  const [aiMsg, setAiMsg] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = async () => {
    setLoading(true);
    setError(null);
    try {
      const [m, r, d] = await Promise.all([
        fetchTeacherMatrix(),
        adminListReviews(),
        adminListDisputes(),
      ]);
      setMatrix(m);
      setReviews(r);
      setDisputes(d);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Failed to load data");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => { load(); }, []);

  const runAiScan = async () => {
    setAiScanning(true);
    setAiMsg(null);
    try {
      const res = await adminAiScan();
      setAiMsg(res.detail);
      await load();
    } catch (e) {
      setAiMsg(e instanceof ApiError ? e.message : "AI scan failed");
    } finally {
      setAiScanning(false);
    }
  };

  const tabs = [
    { key: "matrix",   label: "Teacher Matrix",    count: matrix?.teachers.length ?? 0 },
    { key: "reviews",  label: "All Reviews",        count: reviews.length },
    { key: "disputes", label: "Disputes",           count: disputes.length },
  ] as const;

  // Count pending moderation
  const pendingCount = reviews.filter((r) => r.moderation_status === "pending").length;
  const openDisputeCount = disputes.filter((d) => d.status === "open").length;

  return (
    <SectionMain>
      <SectionTitleLineWithButton icon={mdiStarCircle} title="Teacher Reviews" main>
        <div className="flex gap-2">
          <Button
            icon={mdiRefresh}
            label="Refresh"
            color="info"
            outline
            small
            onClick={load}
          />
          <button
            onClick={runAiScan}
            disabled={aiScanning}
            className="px-3 py-1.5 text-sm font-medium bg-purple-600 hover:bg-purple-700 disabled:bg-gray-300 text-white rounded-lg"
          >
            {aiScanning ? "Scanning…" : "🤖 AI Scan"}
          </button>
        </div>
      </SectionTitleLineWithButton>

      {aiMsg && (
        <div className="mb-4 px-4 py-2 bg-purple-50 dark:bg-purple-900/20 border border-purple-200 dark:border-purple-800 rounded-lg text-sm text-purple-700 dark:text-purple-300">
          {aiMsg}
        </div>
      )}

      {/* Summary stats */}
      {!loading && matrix && (
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 mb-4">
          <CardBox>
            <div className="text-center p-2">
              <div className="text-2xl font-bold text-blue-600">{matrix.teachers.length}</div>
              <div className="text-xs text-gray-500 dark:text-slate-400">Teachers Reviewed</div>
            </div>
          </CardBox>
          <CardBox>
            <div className="text-center p-2">
              <div className="text-2xl font-bold text-yellow-500">{reviews.length}</div>
              <div className="text-xs text-gray-500 dark:text-slate-400">Total Reviews</div>
            </div>
          </CardBox>
          <CardBox>
            <div className="text-center p-2">
              <div className={`text-2xl font-bold ${pendingCount > 0 ? "text-orange-500" : "text-gray-400"}`}>
                {pendingCount}
              </div>
              <div className="text-xs text-gray-500 dark:text-slate-400">Pending Moderation</div>
            </div>
          </CardBox>
          <CardBox>
            <div className="text-center p-2">
              <div className={`text-2xl font-bold ${openDisputeCount > 0 ? "text-red-500" : "text-gray-400"}`}>
                {openDisputeCount}
              </div>
              <div className="text-xs text-gray-500 dark:text-slate-400">Open Disputes</div>
            </div>
          </CardBox>
        </div>
      )}

      <CardBox>
        {/* Tabs */}
        <div className="flex gap-1 border-b dark:border-slate-700 mb-4 -mx-1 px-1">
          {tabs.map(({ key, label, count }) => (
            <button
              key={key}
              onClick={() => setTab(key)}
              className={`px-4 py-2 text-sm font-medium rounded-t transition-colors ${
                tab === key
                  ? "bg-blue-600 text-white"
                  : "text-gray-600 dark:text-slate-400 hover:text-gray-800 dark:hover:text-slate-200"
              }`}
            >
              {label}
              {count > 0 && (
                <span className={`ml-1.5 text-[10px] font-bold px-1.5 py-0.5 rounded-full ${
                  tab === key ? "bg-white/30 text-white" : "bg-gray-200 dark:bg-slate-600 text-gray-600 dark:text-slate-300"
                }`}>
                  {count}
                </span>
              )}
            </button>
          ))}
        </div>

        {error && (
          <div className="text-red-500 text-sm py-4 text-center">{error}</div>
        )}

        {loading ? (
          <div className="text-center py-12 text-gray-400">Loading...</div>
        ) : (
          <>
            {tab === "matrix" && matrix && <MatrixTab matrix={matrix} />}
            {tab === "reviews" && <ReviewsTab reviews={reviews} onRefresh={load} />}
            {tab === "disputes" && <DisputesTab disputes={disputes} onRefresh={load} />}
          </>
        )}
      </CardBox>
    </SectionMain>
  );
}

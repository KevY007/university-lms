"use client";

import { useEffect, useState } from "react";
import { mdiRefresh } from "@mdi/js";
import SectionMain from "../../../_components/Section/Main";
import SectionTitleLineWithButton from "../../../_components/Section/TitleLineWithButton";
import CardBox from "../../../_components/CardBox";
import Button from "../../../_components/Button";
import Tabs from "../../../_components/Tabs";
import StatStrip from "../../../_components/StatStrip";
import EmptyState from "../../../_components/EmptyState";
import { SkeletonRows } from "../../../_components/Skeleton";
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
      <div className="w-24 bg-gray-200  rounded-full h-1.5">
        <div className={`${color} h-1.5 rounded-full`} style={{ width: `${pct}%` }} />
      </div>
      <span className="font-semibold text-gray-700 ">{value.toFixed(1)}</span>
    </div>
  );
}

function ModerationBadge({ status }: { status: string }) {
  const cls: Record<string, string> = {
    pending:  "bg-gray-100 text-gray-700  ",
    approved: "bg-green-100 text-green-700  ",
    rejected: "bg-red-100 text-red-700",
    flagged:  "bg-orange-100 text-orange-700",
  };
  return (
    <span className={`text-xs font-medium px-2 py-0.5 rounded-full ${cls[status] ?? cls.pending}`}>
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
    <span className={`text-xs font-medium px-2 py-0.5 rounded-full ${cls[status] ?? "bg-gray-100 text-gray-600"}`}>
      {status.replace(/_/g, " ")}
    </span>
  );
}

function StarDisplay({ value }: { value: number }) {
  return (
    <span className="text-yellow-700 font-bold">
      {"★".repeat(Math.round(value))}{"☆".repeat(5 - Math.round(value))} {value.toFixed(1)}
    </span>
  );
}

// ── Matrix Tab ────────────────────────────────────────────────────────────────

function MatrixTab({ matrix }: { matrix: TeacherMatrix }) {
  const [expanded, setExpanded] = useState<number | null>(null);

  if (matrix.teachers.length === 0) {
    return <EmptyState title="No teacher reviews yet">Reviews students submit about their teachers are summarised here.</EmptyState>;
  }

  return (
    <div className="space-y-3">
      <div className="text-xs text-gray-700  mb-2">
        Generated: {new Date(matrix.generated_at).toLocaleString()}
      </div>
      {matrix.teachers.map((t) => (
        <div key={t.teacher_id} className="border  rounded-xl overflow-hidden">
          <button
            aria-expanded={expanded === t.teacher_id}
            onClick={() => setExpanded(expanded === t.teacher_id ? null : t.teacher_id)}
            className="w-full flex flex-wrap items-center gap-3 p-4 bg-white  hover:bg-gray-50  text-left"
          >
            <div className="flex-1 min-w-0">
              <div className="font-semibold text-gray-800 ">{t.teacher_name}</div>
              <div className="text-xs text-gray-700 ">{t.teacher_email}</div>
            </div>
            <div className="flex flex-wrap gap-3 items-center shrink-0">
              <div className="text-center">
                <div className="text-2xl font-bold text-yellow-700">{t.overall_rating.toFixed(1)}</div>
                <div className="text-xs text-gray-700">overall</div>
              </div>
              <div className="text-center">
                <div className="text-lg font-bold text-blue-600">{t.total_reviews}</div>
                <div className="text-xs text-gray-700">reviews</div>
              </div>
              <div className="text-center">
                <div className={`text-lg font-bold ${t.dispute_count > 0 ? "text-red-700" : "text-gray-700"}`}>
                  {t.dispute_count}
                </div>
                <div className="text-xs text-gray-700">disputes</div>
              </div>
              <div className="text-center">
                <div className="text-lg font-bold text-ink">{t.course_count}</div>
                <div className="text-xs text-gray-700">courses</div>
              </div>
              <span className="text-gray-700 text-lg">{expanded === t.teacher_id ? "▲" : "▼"}</span>
            </div>
          </button>

          {expanded === t.teacher_id && (
            <div className="p-4 bg-gray-50  border-t  space-y-4">
              {t.courses.map((c) => (
                <div key={c.course_id} className="bg-white  rounded-lg p-3 border ">
                  <div className="flex flex-wrap items-center gap-2 mb-2">
                    <span className="font-semibold text-sm text-gray-800 ">{c.course_name}</span>
                    <span className="text-xs text-gray-700 ">{c.semester} {c.year}</span>
                    <span className="text-xs bg-blue-100  text-blue-700  px-2 py-0.5 rounded">
                      {c.review_count} review{c.review_count !== 1 ? "s" : ""}
                    </span>
                  </div>
                  <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 text-xs text-gray-600 ">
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
                        <span className="text-gray-700">{label}: </span>
                        <span className="font-semibold text-yellow-700">{(val as number).toFixed(1)}</span>
                      </div>
                    ))}
                  </div>
                  {(c.strengths.length > 0 || c.weaknesses.length > 0) && (
                    <div className="mt-2 flex flex-wrap gap-2">
                      {c.strengths.map((s) => (
                        <span key={s} className="text-xs bg-green-100 text-green-700 px-1.5 py-0.5 rounded">✓ {s}</span>
                      ))}
                      {c.weaknesses.map((w) => (
                        <span key={w} className="text-xs bg-red-100 text-red-700 px-1.5 py-0.5 rounded">↑ {w}</span>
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
          className="border  rounded-md border-gray-300 px-2 py-1.5 text-sm bg-white  "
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
          className="border  rounded-md border-gray-300 px-2 py-1.5 text-sm bg-white  "
        >
          <option value="">All reviews</option>
          <option value="true">Spam only</option>
          <option value="false">Non-spam only</option>
        </select>
        <span className="text-sm text-gray-700  ml-1">
          {filtered.length} of {reviews.length}
        </span>
      </div>

      {filtered.length === 0 ? (
        <EmptyState title="No reviews match these filters">Change the filters to see more.</EmptyState>
      ) : (
        <div className="space-y-2">
          {filtered.map((r) => {
            const { action, notes } = getAction(r.id);
            const isExpanded = expandedId === r.id;
            return (
              <div key={r.id} className="border  rounded-lg bg-white ">
                <button
                  aria-expanded={isExpanded}
                  onClick={() => setExpandedId(isExpanded ? null : r.id)}
                  className="w-full flex flex-wrap items-center gap-2 p-3 text-left hover:bg-gray-50  rounded-lg"
                >
                  <div className="flex-1 min-w-0">
                    <div className="font-semibold text-sm text-gray-800 ">{r.teacher_name}</div>
                    <div className="text-xs text-gray-700 ">{r.course_name} · {r.semester} {r.year}</div>
                  </div>
                  <div className="flex flex-wrap gap-1.5 items-center shrink-0">
                    <span className="text-sm font-bold text-yellow-700">{r.rating_overall.toFixed(1)}★</span>
                    <ModerationBadge status={r.moderation_status} />
                    {r.is_spam && <span className="text-xs font-bold px-2 py-0.5 rounded bg-red-200 text-red-800">SPAM</span>}
                    {r.ai_anomaly_score != null && r.ai_anomaly_score >= 0.5 && (
                      <span className="text-xs font-bold px-2 py-0.5 rounded bg-orange-200 text-orange-800">
                        Anomaly {r.ai_anomaly_score.toFixed(1)}
                      </span>
                    )}
                    <span className="text-gray-700 text-sm">{isExpanded ? "▲" : "▼"}</span>
                  </div>
                </button>

                {isExpanded && (
                  <div className="px-3 pb-3 border-t  pt-2 space-y-2">
                    <div className="grid grid-cols-2 sm:grid-cols-4 gap-1 text-xs text-gray-600 ">
                      {[["Clarity", r.rating_clarity], ["Knowledge", r.rating_knowledge], ["Engagement", r.rating_engagement],
                        ["Support", r.rating_support], ["Comm.", r.rating_communication], ["Practical", r.rating_practical]
                      ].map(([label, val]) => (
                        <span key={label as string}>{label}: <strong>{(val as number).toFixed(1)}</strong></span>
                      ))}
                    </div>
                    {r.review_text && (
                      <p className="text-sm italic text-gray-700  border-l border-gray-300 pl-3">
                        "{r.review_text}"
                      </p>
                    )}
                    <div className="text-xs text-gray-700  flex flex-wrap gap-3">
                      <span>Reviewer: {r.reviewer_email ?? "—"}</span>
                      <span>Sessions: {r.sessions_at_review}</span>
                      <span>Verified: {r.is_verified_student ? "Yes" : "No"}</span>
                      <span>Disputes: {r.dispute_count}</span>
                      {r.sentiment_score != null && <span>Sentiment: {r.sentiment_score.toFixed(2)}</span>}
                    </div>
                    {r.admin_notes && (
                      <div className="text-xs text-ink ">Admin notes: {r.admin_notes}</div>
                    )}
                    <div className="flex flex-wrap gap-2 items-center">
                      <select
                        value={action}
                        onChange={(e) => setAction(r.id, "action", e.target.value)}
                        className="border  rounded-md border-gray-300 px-2 py-1.5 text-sm bg-white  "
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
                        className="border  rounded-md border-gray-300 px-2 py-1.5 text-sm flex-1 min-w-32 bg-white  "
                      />
                      <Button small color="info" label={saving === r.id ? "Saving\u2026" : "Apply"} disabled={!action || saving === r.id} onClick={() => applyModeration(r.id)} />
                    </div>
                    {errors[r.id] && <div className="text-xs text-red-700">{errors[r.id]}</div>}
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
          className="border  rounded-md border-gray-300 px-2 py-1.5 text-sm bg-white  "
        >
          <option value="">All statuses</option>
          <option value="open">Open</option>
          <option value="under_review">Under Review</option>
          <option value="resolved_kept">Resolved - Kept</option>
          <option value="resolved_removed">Resolved - Removed</option>
        </select>
        <span className="text-sm text-gray-700 ">{filtered.length} dispute{filtered.length !== 1 ? "s" : ""}</span>
      </div>

      {filtered.length === 0 ? (
        <EmptyState title="No disputes">Teachers can dispute a review; their disputes are listed here for you to resolve.</EmptyState>
      ) : (
        <div className="space-y-3">
          {filtered.map((d) => {
            const resolved = d.status.startsWith("resolved");
            const { action, notes } = getRA(d.id);
            return (
              <div key={d.id} className="border  rounded-xl p-4 bg-white  space-y-2">
                <div className="flex flex-wrap items-start gap-2">
                  <div className="flex-1 min-w-0">
                    <div className="font-semibold text-sm text-gray-800 ">{d.teacher_name}</div>
                    <div className="text-xs text-gray-700 ">{d.teacher_email} · {d.course_name}</div>
                  </div>
                  <DisputeStatusBadge status={d.status} />
                </div>

                <div>
                  <div className="text-xs font-semibold text-gray-600  mb-0.5">Reason:</div>
                  <p className="text-sm text-gray-700 ">{d.reason}</p>
                </div>

                {d.defense_text && (
                  <div>
                    <div className="text-xs font-semibold text-gray-600  mb-0.5">Defense:</div>
                    <p className="text-sm italic text-gray-600  border-l border-gray-300 pl-3">{d.defense_text}</p>
                  </div>
                )}

                {d.admin_notes && (
                  <div className="text-xs text-ink ">Admin notes: {d.admin_notes}</div>
                )}

                <div className="text-xs text-gray-700">Filed: {new Date(d.created_at).toLocaleString()}</div>

                {!resolved && (
                  <div className="flex flex-wrap gap-2 items-center pt-1">
                    <select
                      value={action}
                      onChange={(e) => setRA(d.id, "action", e.target.value)}
                      className="border  rounded-md border-gray-300 px-2 py-1.5 text-sm bg-white  "
                    >
                      <option value="">Resolve as…</option>
                      <option value="kept">Keep review</option>
                      <option value="removed">Remove review</option>
                    </select>
                    <input
                      value={notes}
                      onChange={(e) => setRA(d.id, "notes", e.target.value)}
                      placeholder="Admin notes (optional)"
                      className="border  rounded-md border-gray-300 px-2 py-1.5 text-sm flex-1 min-w-32 bg-white  "
                    />
                    <Button small color="info" label={saving === d.id ? "Saving\u2026" : "Resolve"} disabled={!action || saving === d.id} onClick={() => handleResolve(d.id)} />
                    {errors[d.id] && <div className="text-xs text-red-700">{errors[d.id]}</div>}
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

  const pendingCount = reviews.filter((r) => r.moderation_status === "pending").length;
  const openDisputeCount = disputes.filter((d) => d.status === "open").length;

  return (
    <SectionMain>
      <SectionTitleLineWithButton title="Teacher reviews" description="Student feedback on teachers, moderation and disputes." main>
        <Button icon={mdiRefresh} label="Refresh" onClick={load} />
        <Button label={aiScanning ? "Scanning\u2026" : "AI scan"} color="contrast" disabled={aiScanning} onClick={runAiScan} />
      </SectionTitleLineWithButton>

      {aiMsg && (
        <div role="status" className="mb-4 rounded-md border border-gray-300 bg-gray-100 px-4 py-2 text-sm text-gray-800">
          {aiMsg}
        </div>
      )}

      {!loading && matrix && (
        <StatStrip
          stats={[
            { label: "Teachers reviewed", value: matrix.teachers.length },
            { label: "Total reviews", value: reviews.length },
            { label: "Awaiting moderation", value: pendingCount },
            { label: "Open disputes", value: openDisputeCount },
          ]}
        />
      )}

      <CardBox>
        <Tabs
          ariaLabel="Teacher review sections"
          active={tab}
          onChange={(id) => setTab(id as "matrix" | "reviews" | "disputes")}
          tabs={[
            { id: "matrix", label: `Teachers (${matrix?.teachers.length ?? 0})` },
            { id: "reviews", label: `All reviews (${reviews.length})` },
            { id: "disputes", label: `Disputes (${disputes.length})` },
          ]}
        />

        {error && (
          <div role="alert" className="mb-4 rounded-md border border-red-200 bg-red-50 p-3 text-sm text-red-800">{error}</div>
        )}

        {loading ? (
          <SkeletonRows rows={4} />
        ) : (
          <div role="tabpanel" id={`panel-${tab}`} aria-labelledby={`tab-${tab}`}>
            {tab === "matrix" && matrix && <MatrixTab matrix={matrix} />}
            {tab === "reviews" && <ReviewsTab reviews={reviews} onRefresh={load} />}
            {tab === "disputes" && <DisputesTab disputes={disputes} onRefresh={load} />}
          </div>
        )}
      </CardBox>
    </SectionMain>
  );
}

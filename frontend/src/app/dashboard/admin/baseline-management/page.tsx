"use client";

import { useCallback, useEffect, useState } from "react";
import SectionMain from "../../../_components/Section/Main";
import AddonGate from "../../../_components/AddonGate";
import Button from "../../../_components/Button";
import EmptyState from "../../../_components/EmptyState";
import StatStrip from "../../../_components/StatStrip";
import CardBoxModal from "../../../_components/CardBox/Modal";
import { Notice, SelectField, TextField } from "../../../_components/Fields";
import { PageSkeleton, SkeletonRows } from "../../../_components/Skeleton";
import StatusChip from "../../../courses/[courseId]/_components/StatusChip";
import ConfirmDialog from "../../../courses/[courseId]/_components/ConfirmDialog";
import { personName } from "../../../courses/[courseId]/_lib/format";
import { HANDWRITING } from "../../../_lib/addons";
import { ApiError } from "@/lib/api";
import { members, type Member } from "@/lib/tenancy";
import {
  BaselineEnrollmentStatus,
  HANDWRITING_MIN_APPROVED,
  approveBaselineSample,
  deleteBaselineSample,
  disapproveBaselineSample,
  forensicFileSrc,
  getBaselineSampleImage,
  getStudentEnrollmentStatus,
} from "@/lib/forensics";

const PAGE = 25;

type Row = { student: Member; status: BaselineEnrollmentStatus | null; loading: boolean };

function Baselines() {
  const [rows, setRows] = useState<Row[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [search, setSearch] = useState("");
  const [query, setQuery] = useState("");
  const [filter, setFilter] = useState<"all" | "enrolled" | "pending">("all");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [expanded, setExpanded] = useState<number | null>(null);
  const [busy, setBusy] = useState<number | null>(null);
  const [view, setView] = useState<{ src: string; title: string } | null>(null);
  const [reject, setReject] = useState<{ studentId: number; sampleId: number; reason: string } | null>(null);
  const [rejectError, setRejectError] = useState<string | null>(null);
  const [del, setDel] = useState<{ studentId: number; sampleId: number } | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await members.list({ role: "student", status: "active", search: query || undefined, page, size: PAGE, sort: "name", order: "asc" });
      setTotal(res.total);
      setRows(res.items.map((s) => ({ student: s, status: null, loading: true })));
      setLoading(false);
      // Enrolment state per student on this page; a student's failure doesn't block the rest.
      await Promise.all(
        res.items.map(async (s) => {
          try {
            const status = await getStudentEnrollmentStatus(s.id);
            setRows((prev) => prev.map((r) => (r.student.id === s.id ? { ...r, status, loading: false } : r)));
          } catch {
            setRows((prev) => prev.map((r) => (r.student.id === s.id ? { ...r, loading: false } : r)));
          }
        }),
      );
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Couldn't load students.");
      setLoading(false);
    }
  }, [page, query]);

  useEffect(() => {
    load();
  }, [load]);

  async function refreshOne(studentId: number) {
    try {
      const status = await getStudentEnrollmentStatus(studentId);
      setRows((prev) => prev.map((r) => (r.student.id === studentId ? { ...r, status } : r)));
    } catch { /* keep what we have */ }
  }

  async function approve(studentId: number, sampleId: number) {
    setBusy(sampleId);
    setNotice(null);
    try {
      await approveBaselineSample(sampleId);
      await refreshOne(studentId);
      setNotice("Sample approved.");
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Couldn't approve that sample.");
    } finally {
      setBusy(null);
    }
  }

  async function submitReject() {
    if (!reject) return;
    if (!reject.reason.trim()) return setRejectError("Say why, so the student knows what to fix.");
    setBusy(reject.sampleId);
    try {
      await disapproveBaselineSample(reject.sampleId, reject.reason.trim());
      await refreshOne(reject.studentId);
      setNotice("Sample rejected. The student can see your reason.");
      setReject(null);
      setRejectError(null);
    } catch (e) {
      setRejectError(e instanceof ApiError ? e.message : "Couldn't reject that sample.");
    } finally {
      setBusy(null);
    }
  }

  async function confirmDelete() {
    if (!del) return;
    setBusy(del.sampleId);
    try {
      await deleteBaselineSample(del.sampleId);
      await refreshOne(del.studentId);
      setNotice("Sample deleted.");
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Couldn't delete that sample.");
    } finally {
      setBusy(null);
      setDel(null);
    }
  }

  async function open(sampleId: number, label: string) {
    try {
      const img = await getBaselineSampleImage(sampleId);
      setView({ src: forensicFileSrc(img.image_path), title: label });
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Couldn't open the image.");
    }
  }

  const isEnrolled = (r: Row) => (r.status?.approved_samples ?? 0) >= HANDWRITING_MIN_APPROVED;
  const shown = rows.filter((r) => (filter === "all" ? true : filter === "enrolled" ? isEnrolled(r) : !isEnrolled(r)));
  const enrolledHere = rows.filter(isEnrolled).length;
  const waiting = rows.reduce((n, r) => n + (r.status?.pending_samples ?? 0), 0);
  const pages = Math.max(1, Math.ceil(total / PAGE));

  return (
    <SectionMain>
      <h1 className="text-3xl font-semibold">Handwriting baselines</h1>
      <p className="mt-1 mb-6 text-gray-800">
        Students need {HANDWRITING_MIN_APPROVED} accepted samples before work can be matched to their handwriting. A page that passes the automatic quality check is accepted straight away; look samples over and reject any that don't look right, with a reason the student can act on.
      </p>

      <StatStrip
        stats={[
          { label: "Active students", value: total },
          { label: "Enrolled on this page", value: enrolledHere, hint: `${HANDWRITING_MIN_APPROVED} approved samples each` },
          { label: "Samples waiting on this page", value: waiting },
        ]}
      />

      {error && <p role="alert" className="mb-4 rounded border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-900">{error}</p>}
      {notice && <Notice kind="success">{notice}</Notice>}

      <form className="mb-4 grid gap-3 sm:grid-cols-[1fr_14rem_auto] sm:items-end" onSubmit={(e) => { e.preventDefault(); setPage(1); setQuery(search.trim()); }}>
        <TextField label="Search name or email" value={search} onChange={setSearch} className="!mb-0" />
        <SelectField label="Show" value={filter} onChange={(v) => setFilter(v as typeof filter)} className="!mb-0" options={[{ value: "all", label: "All students" }, { value: "enrolled", label: "Enrolled" }, { value: "pending", label: "Not enrolled yet" }]} />
        <Button type="submit" label="Search" color="white" />
      </form>

      {loading ? (
        <SkeletonRows rows={6} />
      ) : shown.length === 0 ? (
        <EmptyState title="No students match">{query ? "Try a different search." : filter === "all" ? "There are no active students yet." : "No students on this page match the filter."}</EmptyState>
      ) : (
        <ul className="divide-y divide-gray-200 rounded-lg border border-gray-200 bg-white">
          {shown.map((r) => {
            const s = r.status;
            const open_ = expanded === r.student.id;
            return (
              <li key={r.student.id} className="px-4 py-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="min-w-0">
                    <p className="truncate font-semibold">{personName(r.student)}</p>
                    <p className="truncate text-xs text-gray-700">{r.student.email}</p>
                  </div>
                  <div className="flex flex-wrap items-center gap-2 text-sm">
                    {r.loading ? <StatusChip>Checking…</StatusChip> : s ? (
                      <>
                        <StatusChip tone={isEnrolled(r) ? "success" : "warning"}>{isEnrolled(r) ? "Enrolled" : `${s.approved_samples} of ${HANDWRITING_MIN_APPROVED} approved`}</StatusChip>
                        {s.pending_samples > 0 && <StatusChip tone="accent">{s.pending_samples} to review</StatusChip>}
                      </>
                    ) : <StatusChip>No data</StatusChip>}
                    <Button
                      label={open_ ? "Hide samples" : "Samples"}
                      color="white"
                      small
                      disabled={!s || s.total_samples === 0}
                      ariaLabel={`${open_ ? "Hide" : "Show"} handwriting samples for ${personName(r.student)}`}
                      onClick={() => setExpanded(open_ ? null : r.student.id)}
                    />
                  </div>
                </div>

                {open_ && s && (
                  <ul className="mt-3 divide-y divide-gray-200 border-t border-gray-200">
                    {s.samples.map((sample) => (
                      <li key={sample.id} className="flex flex-wrap items-center justify-between gap-2 py-3 text-sm">
                        <div className="min-w-0">
                          <p className="font-medium">
                            Sample {sample.sample_number}{" "}
                            <StatusChip tone={sample.is_approved ? "success" : sample.rejection_reason ? "danger" : "warning"}>{sample.is_approved ? "Approved" : sample.rejection_reason ? "Rejected" : "To review"}</StatusChip>
                          </p>
                          <p className="text-xs text-gray-700">
                            {sample.quality_score != null ? `Quality ${Number(sample.quality_score).toFixed(0)}/100` : "No quality score"}
                            {sample.dpi ? ` · ${sample.dpi} dpi` : ""}
                            {sample.rejection_reason ? ` · ${sample.rejection_reason}` : ""}
                          </p>
                        </div>
                        <div className="flex flex-wrap gap-2">
                          <Button label="View" color="white" small ariaLabel={`View sample ${sample.sample_number} for ${personName(r.student)}`} onClick={() => open(sample.id, `${personName(r.student)} · sample ${sample.sample_number}`)} />
                          {!sample.is_approved && <Button label="Approve" color="info" small disabled={busy === sample.id} ariaLabel={`Approve sample ${sample.sample_number} for ${personName(r.student)}`} onClick={() => approve(r.student.id, sample.id)} />}
                          {!sample.rejection_reason && <Button label="Reject" color="white" small ariaLabel={`Reject sample ${sample.sample_number} for ${personName(r.student)}`} onClick={() => { setRejectError(null); setReject({ studentId: r.student.id, sampleId: sample.id, reason: "" }); }} />}
                          <Button label="Delete" color="danger" outline small ariaLabel={`Delete sample ${sample.sample_number} for ${personName(r.student)}`} onClick={() => setDel({ studentId: r.student.id, sampleId: sample.id })} />
                        </div>
                      </li>
                    ))}
                  </ul>
                )}
              </li>
            );
          })}
        </ul>
      )}

      {pages > 1 && (
        <div className="mt-4 flex items-center justify-between text-sm">
          <Button label="Previous" color="white" small disabled={page <= 1} onClick={() => setPage((p) => p - 1)} />
          <span>Page {page} of {pages}</span>
          <Button label="Next" color="white" small disabled={page >= pages} onClick={() => setPage((p) => p + 1)} />
        </div>
      )}

      <CardBoxModal title={view?.title ?? "Sample"} buttonColor="info" buttonLabel="Close" isActive={!!view} onConfirm={() => setView(null)} onCancel={() => setView(null)} hideCancel size="large">
        {view && (
          // eslint-disable-next-line @next/next/no-img-element
          <img src={view.src} alt={view.title} className="max-h-[70vh] w-full object-contain" />
        )}
      </CardBoxModal>

      <CardBoxModal
        title="Reject this sample"
        buttonColor="danger"
        buttonLabel={busy ? "Working…" : "Reject sample"}
        isActive={!!reject}
        isDisabled={!!busy}
        onConfirm={submitReject}
        onCancel={() => { setReject(null); setRejectError(null); }}
      >
        <TextField label="What should the student fix?" value={reject?.reason ?? ""} onChange={(v) => setReject((p) => (p ? { ...p, reason: v } : p))} error={rejectError} help="They will see this next to the sample." />
      </CardBoxModal>

      <ConfirmDialog
        isActive={!!del}
        title="Delete this sample?"
        message="The image is removed for good. The student will need to upload another one."
        confirmLabel="Delete"
        danger
        busy={busy !== null && !!del}
        onConfirm={confirmDelete}
        onCancel={() => setDel(null)}
      />
    </SectionMain>
  );
}

export default function BaselineManagementPage() {
  return <AddonGate addon={HANDWRITING} roles={["Admin"]}>{() => <Baselines />}</AddonGate>;
}

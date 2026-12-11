"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import SectionMain from "../../../_components/Section/Main";
import AddonGate from "../../../_components/AddonGate";
import Meter from "../../../_components/Meter";
import { Notice } from "../../../_components/Fields";
import { PageSkeleton } from "../../../_components/Skeleton";
import StatusChip from "../../../courses/[courseId]/_components/StatusChip";
import ConfirmDialog from "../../../courses/[courseId]/_components/ConfirmDialog";
import { HANDWRITING } from "../../../_lib/addons";
import { ApiError } from "@/lib/api";
import {
  BaselineEnrollmentStatus,
  BaselineSampleQualityResponse,
  HANDWRITING_MAX_SAMPLES,
  HANDWRITING_MIN_APPROVED,
  deleteBaselineSample,
  getEnrollmentStatus,
  uploadBaselineSample,
} from "@/lib/forensics";

const MAX_BYTES = 10 * 1024 * 1024;

function Enrol() {
  const [status, setStatus] = useState<BaselineEnrollmentStatus | null>(null);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [uploading, setUploading] = useState<number | null>(null);
  const [results, setResults] = useState<Record<number, BaselineSampleQualityResponse>>({});
  const [errors, setErrors] = useState<Record<number, string>>({});
  const [confirm, setConfirm] = useState<{ id: number; number: number } | null>(null);
  const [deleting, setDeleting] = useState(false);
  const inputs = useRef<Record<number, HTMLInputElement | null>>({});

  const load = useCallback(async () => {
    try {
      setStatus(await getEnrollmentStatus());
      setLoadError(null);
    } catch (e) {
      setLoadError(e instanceof ApiError ? e.message : "Couldn't load your enrolment.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  async function onFile(n: number, e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    if (!file) return;
    setErrors((p) => ({ ...p, [n]: "" }));
    if (!file.type.startsWith("image/")) return setErrors((p) => ({ ...p, [n]: "Choose a photo or scan (JPG or PNG)." }));
    if (file.size > MAX_BYTES) return setErrors((p) => ({ ...p, [n]: "That file is over 10 MB. Try a smaller scan." }));
    setUploading(n);
    try {
      const r = await uploadBaselineSample(n, file);
      setResults((p) => ({ ...p, [n]: r }));
      await load();
    } catch (err) {
      setErrors((p) => ({ ...p, [n]: err instanceof ApiError ? err.message : "The upload failed. Try again." }));
    } finally {
      setUploading(null);
      if (inputs.current[n]) inputs.current[n]!.value = "";
    }
  }

  async function remove() {
    if (!confirm) return;
    setDeleting(true);
    try {
      await deleteBaselineSample(confirm.id);
      setResults((p) => {
        const next = { ...p };
        delete next[confirm.number];
        return next;
      });
      setConfirm(null);
      await load();
    } catch (err) {
      setErrors((p) => ({ ...p, [confirm.number]: err instanceof ApiError ? err.message : "Couldn't delete that sample." }));
      setConfirm(null);
    } finally {
      setDeleting(false);
    }
  }

  if (loading) return <SectionMain><PageSkeleton /></SectionMain>;

  const approved = status?.approved_samples ?? 0;
  const total = status?.total_samples ?? 0;
  const complete = approved >= HANDWRITING_MIN_APPROVED;

  return (
    <SectionMain>
      <h1 className="text-3xl font-semibold">Handwriting enrolment</h1>
      <p className="mt-1 text-gray-800">
        Add a few pages of your normal handwriting. Teachers can then check that work you hand in by hand is yours.
      </p>

      {loadError && <p role="alert" className="mt-4 rounded border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-900">{loadError}</p>}

      <section className="mt-6 rounded-lg border border-gray-200 bg-white p-5" aria-labelledby="progress-h">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 id="progress-h" className="text-xl font-semibold">Your progress</h2>
          <StatusChip tone={complete ? "success" : "warning"}>{complete ? "Enrolled" : "Not finished"}</StatusChip>
        </div>
        <p className="mt-2 text-sm text-gray-800">
          <strong className="tabular-nums">{approved}</strong> of {HANDWRITING_MIN_APPROVED} accepted samples needed · {total} of {HANDWRITING_MAX_SAMPLES} uploaded
        </p>
        <Meter className="mt-2" value={(Math.min(approved, HANDWRITING_MIN_APPROVED) / HANDWRITING_MIN_APPROVED) * 100} label="Approved samples" tone={complete ? "moss" : "accent"} />
        <p className="mt-3 text-sm text-gray-700">
          {complete
            ? "You're enrolled. You can add more samples; more of your handwriting makes the check fairer."
            : "Each page is checked automatically. A page that passes counts straight away; an administrator can still look it over and reject it."}
        </p>
      </section>

      <section className="mt-8" aria-labelledby="samples-h">
        <h2 id="samples-h" className="mb-3 text-xl font-semibold">Samples</h2>
        <ul className="divide-y divide-gray-200 rounded-lg border border-gray-200 bg-white">
          {Array.from({ length: HANDWRITING_MAX_SAMPLES }, (_, i) => i + 1).map((n) => {
            const sample = status?.samples?.find((s) => s.sample_number === n);
            const result = results[n];
            const busy = uploading === n;
            return (
              <li key={n} className="px-4 py-4">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <h3 className="font-semibold">Sample {n}</h3>
                  {sample ? (
                    <StatusChip tone={sample.is_approved ? "success" : sample.rejection_reason ? "danger" : "warning"}>
                      {sample.is_approved ? "Approved" : sample.rejection_reason ? "Rejected" : "Waiting for approval"}
                    </StatusChip>
                  ) : <StatusChip>Empty</StatusChip>}
                </div>

                {sample ? (
                  <div className="mt-2 space-y-2 text-sm">
                    {sample.quality_score != null && <p className="text-gray-800">Image quality {Number(sample.quality_score).toFixed(0)}/100{sample.dpi ? ` · ${sample.dpi} dpi` : ""}{sample.image_dimensions ? ` · ${sample.image_dimensions}` : ""}</p>}
                    {sample.rejection_reason && <Notice kind="error" className="mb-0"><strong>Rejected:</strong> {sample.rejection_reason}. Delete it and upload a new one.</Notice>}
                    {!sample.is_approved && (
                      <button type="button" className="min-h-11 rounded-md border border-red-300 bg-white px-4 font-medium text-red-800 hover:bg-red-50" onClick={() => setConfirm({ id: sample.id, number: n })}>
                        Delete this sample
                      </button>
                    )}
                  </div>
                ) : (
                  <div className="mt-2 space-y-3">
                    {result?.status === "rejected" && (
                      <Notice kind="error" className="mb-0">
                        <p className="font-semibold">That image didn&rsquo;t pass the quality check (score {Number(result.quality_score).toFixed(0)}/100):</p>
                        <ul className="mt-1 list-disc pl-5">
                          {(result.rejection_reasons?.length ? result.rejection_reasons : [result.message]).map((r) => <li key={r}>{r}</li>)}
                        </ul>
                      </Notice>
                    )}
                    {errors[n] && <Notice kind="error" className="mb-0">{errors[n]}</Notice>}
                    <div>
                      <label htmlFor={`file-${n}`} className="mb-1 block text-sm font-medium">Choose a photo or scan of a handwritten page</label>
                      <input
                        id={`file-${n}`}
                        ref={(el) => { inputs.current[n] = el; }}
                        type="file"
                        accept="image/*"
                        disabled={busy || uploading !== null}
                        onChange={(e) => onFile(n, e)}
                        className="block w-full text-sm file:mr-3 file:min-h-11 file:cursor-pointer file:rounded-md file:border file:border-gray-300 file:bg-white file:px-4 file:font-medium file:text-ink hover:file:bg-gray-100 disabled:opacity-60"
                      />
                      {busy && <p role="status" className="mt-2 text-sm text-gray-800">Uploading and checking the image…</p>}
                    </div>
                  </div>
                )}
              </li>
            );
          })}
        </ul>
      </section>

      <section className="mt-8" aria-labelledby="tips-h">
        <h2 id="tips-h" className="mb-2 text-xl font-semibold">What makes a good sample</h2>
        <ul className="list-disc space-y-1 pl-5 text-sm text-gray-800">
          <li>A whole page of your usual writing, lit evenly, with no shadows across it.</li>
          <li>At least 300 dpi (about 1240 × 1754 pixels for an A4 page).</li>
          <li>Write naturally. Neat-on-purpose handwriting won&rsquo;t match how you write for assignments.</li>
          <li>Use different pages for different samples.</li>
        </ul>
      </section>

      <ConfirmDialog
        isActive={!!confirm}
        title={`Delete sample ${confirm?.number ?? ""}?`}
        message="The image is removed and can't be recovered. You can upload a new one in its place."
        confirmLabel="Delete"
        danger
        busy={deleting}
        onConfirm={remove}
        onCancel={() => setConfirm(null)}
      />
    </SectionMain>
  );
}

export default function EnrolPage() {
  return <AddonGate addon={HANDWRITING} roles={["Student"]}>{() => <Enrol />}</AddonGate>;
}

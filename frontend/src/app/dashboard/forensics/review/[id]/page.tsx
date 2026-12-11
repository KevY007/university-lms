"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { useParams } from "next/navigation";
import SectionMain from "../../../../_components/Section/Main";
import AddonGate from "../../../../_components/AddonGate";
import Button from "../../../../_components/Button";
import EmptyState from "../../../../_components/EmptyState";
import Meter from "../../../../_components/Meter";
import { PageSkeleton } from "../../../../_components/Skeleton";
import StatusChip, { ChipTone } from "../../../../courses/[courseId]/_components/StatusChip";
import { HANDWRITING } from "../../../../_lib/addons";
import { formatDateTime } from "../../../../courses/[courseId]/_lib/format";
import { ApiError, fetchAssignmentById, getAuthToken, API_BASE_URL } from "@/lib/api";
import {
  ComparisonData,
  ForensicReport,
  analyzeSubmission,
  forensicFileSrc,
  getComparisonData,
  getForensicReport,
} from "@/lib/forensics";

const toPct = (v: number | null | undefined) => (v === null || v === undefined || Number.isNaN(Number(v)) ? null : Number(v) <= 1 ? Number(v) * 100 : Number(v));

function decisionOf(a: ForensicReport["authenticity_analysis"]): { label: string; tone: ChipTone } {
  const d = a.decision ?? (a.verified ? "VERIFIED" : "FLAGGED");
  if (d === "VERIFIED") return { label: "Verified", tone: "success" };
  if (d === "UNCERTAIN") return { label: "Needs a human look", tone: "warning" };
  if (d === "ERROR") return { label: "Could not be checked", tone: "neutral" };
  return { label: "Flagged", tone: "danger" };
}

function methodLabel(m?: string): string | null {
  if (!m) return null;
  if (m === "ensemble") return "Combined model";
  if (m === "classical_only") return "Handwriting features";
  return m.replace(/_/g, " ");
}

function Section({ title, children, aside }: { title: string; children: React.ReactNode; aside?: React.ReactNode }) {
  return (
    <section className="mt-8 border-t border-gray-200 pt-6">
      <div className="mb-3 flex flex-wrap items-baseline justify-between gap-2">
        <h2 className="text-xl font-semibold">{title}</h2>
        {aside}
      </div>
      {children}
    </section>
  );
}

function Fig({ label, value, hint }: { label: string; value: React.ReactNode; hint?: string }) {
  return (
    <div>
      <dt className="text-sm text-gray-700">{label}</dt>
      <dd className="mt-0.5 font-serif text-2xl font-semibold tabular-nums">{value}</dd>
      {hint && <dd className="text-xs text-gray-600">{hint}</dd>}
    </div>
  );
}

function Review() {
  const params = useParams();
  const submissionId = Number(params.id);
  const [report, setReport] = useState<ForensicReport | null>(null);
  const [comparison, setComparison] = useState<ComparisonData | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [unavailable, setUnavailable] = useState(false);
  const [courseId, setCourseId] = useState<number | null>(null);
  const [assignmentId, setAssignmentId] = useState<number | null>(null);
  const [baselineIndex, setBaselineIndex] = useState(0);
  const [analysing, setAnalysing] = useState(false);
  const [imageFailed, setImageFailed] = useState<Record<string, boolean>>({});

  const load = useCallback(async () => {
    setError(null);
    setUnavailable(false);
    try {
      const token = getAuthToken();
      // Where the "back to assignment" link goes.
      const subRes = await fetch(`${API_BASE_URL}/assignments/submissions/${submissionId}/`, { headers: { Authorization: `Bearer ${token}` } });
      if (subRes.ok) {
        const sub = await subRes.json();
        setAssignmentId(sub.assignment_id);
        const a = await fetchAssignmentById(sub.assignment_id).catch(() => null);
        if (a) setCourseId(a.course_id);
      }
      const r = await getForensicReport(submissionId);
      setReport(r);
      if (r) setComparison(await getComparisonData(submissionId).catch(() => null));
    } catch (e) {
      // 403/404: not a submission this person may open (someone else's course, or it doesn't exist).
      if (e instanceof ApiError && (e.status === 403 || e.status === 404)) setUnavailable(true);
      else setError(e instanceof ApiError ? e.message : "Couldn't load this report.");
    } finally {
      setLoading(false);
    }
  }, [submissionId]);

  useEffect(() => {
    if (submissionId) load();
  }, [submissionId, load]);

  async function runAnalysis() {
    setAnalysing(true);
    setError(null);
    try {
      await analyzeSubmission(submissionId);
      // The analysis runs in the background; poll until the report appears.
      for (let i = 0; i < 40; i++) {
        await new Promise((r) => setTimeout(r, 3000));
        const r = await getForensicReport(submissionId);
        if (r) {
          setReport(r);
          setComparison(await getComparisonData(submissionId).catch(() => null));
          break;
        }
      }
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "The analysis couldn't be started.");
    } finally {
      setAnalysing(false);
    }
  }

  const back = courseId && assignmentId ? `/courses/${courseId}/assignments/${assignmentId}` : "/dashboard/forensics";

  if (loading) return <SectionMain><PageSkeleton /></SectionMain>;

  if (unavailable) {
    return (
      <SectionMain>
        <Link href="/dashboard/forensics" className="text-sm font-semibold text-blue-700 underline">← Back to handwriting review</Link>
        <h1 className="mt-2 mb-4 text-3xl font-semibold">Handwriting review</h1>
        <EmptyState
          title="You can't open this review"
          action={<Button href="/dashboard/forensics" label="Back to handwriting review" color="info" />}
        >
          Reviews are only available to the teacher of the course the work was handed in to, and to administrators.
        </EmptyState>
      </SectionMain>
    );
  }

  if (!report) {
    return (
      <SectionMain>
        <Link href={back} className="text-sm font-semibold text-blue-700 underline">← Back</Link>
        <h1 className="mt-2 mb-4 text-3xl font-semibold">Handwriting review</h1>
        {error && <p role="alert" className="mb-4 rounded border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-900">{error}</p>}
        <EmptyState
          title="This submission hasn't been analysed yet"
          action={<Button label={analysing ? "Analysing…" : "Analyse now"} color="info" disabled={analysing} onClick={runAnalysis} />}
        >
          The analysis reads the writing, compares it with the student&rsquo;s approved baseline samples and checks for similar submissions. It usually takes under a minute.
        </EmptyState>
      </SectionMain>
    );
  }

  const a = report.authenticity_analysis;
  const decision = decisionOf(a);
  const score = toPct(a.similarity_score);
  const flagged = report.flagged_categories.length > 0;
  const baselines = comparison?.baseline_images ?? [];
  const current = baselines[Math.min(baselineIndex, Math.max(baselines.length - 1, 0))];
  const isPdf = comparison?.submission_image.toLowerCase().endsWith(".pdf");
  const thresholds = a.thresholds;

  return (
    <SectionMain>
      <Link href={back} className="text-sm font-semibold text-blue-700 underline">← Back to the assignment</Link>
      <div className="mt-2 flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="text-3xl font-semibold">Handwriting review</h1>
          <p className="mt-1 text-gray-800">
            Submission #{submissionId}
            {report.assignment_title && <> · <span className="font-medium">{report.assignment_title}</span></>}
          </p>
          {report.submission_time && <p className="text-sm text-gray-700">Submitted {formatDateTime(report.submission_time)}</p>}
        </div>
        <StatusChip tone={flagged ? "danger" : "success"}>{report.overall_status}</StatusChip>
      </div>

      <p className="mt-4 text-sm text-gray-700">
        These results are a prompt for a human look, not proof. Handwriting varies between days, pens and paper, so read the writing yourself before acting on a flag.
      </p>

      {flagged && (
        <div role="alert" className="mt-4 rounded-md border border-red-200 bg-red-50 p-4 text-sm text-red-900">
          <p className="font-semibold">Flagged for: {report.flagged_categories.map((c) => (c === "authenticity" ? "handwriting that doesn't match" : c === "plagiarism" ? "similarity to other work" : c)).join(" and ")}</p>
          {report.recommendation && <p className="mt-1">{report.recommendation}</p>}
        </div>
      )}
      {error && <p role="alert" className="mt-4 rounded border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-900">{error}</p>}

      {comparison && baselines.length > 0 && (
        <Section title="Side by side" aside={<span className="text-sm text-gray-700">Compare the submission with the student&rsquo;s approved samples</span>}>
          <div className="grid gap-4 md:grid-cols-2">
            <figure className="rounded-lg border border-gray-200 bg-white p-3">
              <figcaption className="mb-2 flex items-center gap-2 text-sm font-semibold">
                Submitted writing <StatusChip tone={decision.tone}>{decision.label}</StatusChip>
              </figcaption>
              {isPdf ? (
                <p className="py-10 text-center text-sm">
                  This is a PDF. <a className="font-semibold text-blue-700 underline" target="_blank" rel="noopener noreferrer" href={forensicFileSrc(comparison.submission_image)}>Open the PDF</a>
                </p>
              ) : imageFailed.submission ? (
                <p className="py-10 text-center text-sm text-gray-700">The image couldn&rsquo;t be loaded.</p>
              ) : (
                // eslint-disable-next-line @next/next/no-img-element
                <img src={forensicFileSrc(comparison.submission_image)} alt="The submitted handwriting" className="max-h-[32rem] w-full object-contain" onError={() => setImageFailed((p) => ({ ...p, submission: true }))} />
              )}
            </figure>
            <figure className="rounded-lg border border-gray-200 bg-white p-3">
              <figcaption className="mb-2 flex flex-wrap items-center justify-between gap-2 text-sm font-semibold">
                <span>Baseline sample {Math.min(baselineIndex, baselines.length - 1) + 1} of {baselines.length}</span>
                <span className="flex gap-2">
                  <Button label="Previous" color="white" small disabled={baselineIndex === 0} onClick={() => setBaselineIndex((i) => Math.max(0, i - 1))} />
                  <Button label="Next" color="white" small disabled={baselineIndex >= baselines.length - 1} onClick={() => setBaselineIndex((i) => Math.min(baselines.length - 1, i + 1))} />
                </span>
              </figcaption>
              {current && (imageFailed[`b${current.id}`] ? (
                <p className="py-10 text-center text-sm text-gray-700">The image couldn&rsquo;t be loaded.</p>
              ) : (
                // eslint-disable-next-line @next/next/no-img-element
                <img src={forensicFileSrc(current.path)} alt={`Approved baseline sample ${current.sample_number}`} className="max-h-[32rem] w-full object-contain" onError={() => setImageFailed((p) => ({ ...p, [`b${current.id}`]: true }))} />
              ))}
              {current && <p className="mt-2 text-xs text-gray-700">Sample {current.sample_number}{current.quality_score != null ? ` · image quality ${Number(current.quality_score).toFixed(0)}/100` : ""}</p>}
            </figure>
          </div>
        </Section>
      )}

      {report.requires_handwriting && (
        <Section title="Who wrote it" aside={methodLabel(a.method) ? <span className="text-sm text-gray-700">{methodLabel(a.method)}</span> : undefined}>
          <dl className="grid grid-cols-2 gap-5 md:grid-cols-4">
            <Fig label="Match with the student" value={score === null ? "—" : `${score.toFixed(1)}%`} />
            <div>
              <dt className="text-sm text-gray-700">Result</dt>
              <dd className="mt-1"><StatusChip tone={decision.tone}>{decision.label}</StatusChip></dd>
            </div>
            <Fig label="Confidence" value={typeof a.confidence === "number" ? `${a.confidence.toFixed(1)}%` : String(a.confidence)} />
            <Fig label="Samples compared" value={a.baseline_samples_compared ?? "—"} />
          </dl>

          {(a.classical_score != null || a.mobilenet_score != null) && (
            <div className="mt-5 max-w-xl space-y-3">
              <p className="text-sm font-semibold">How the score was built</p>
              {a.classical_score != null && (
                <div>
                  <p className="mb-1 flex justify-between text-sm"><span>Handwriting features</span><span className="tabular-nums">{Number(a.classical_score).toFixed(1)}%</span></p>
                  <Meter value={Number(a.classical_score)} label="Handwriting features score" />
                </div>
              )}
              {a.mobilenet_score != null && (
                <div>
                  <p className="mb-1 flex justify-between text-sm"><span>Learned image model</span><span className="tabular-nums">{Number(a.mobilenet_score).toFixed(1)}%</span></p>
                  <Meter value={Number(a.mobilenet_score)} label="Learned image model score" tone="umber" />
                </div>
              )}
            </div>
          )}

          {thresholds && (
            <p className="mt-5 text-sm text-gray-800">
              For this student, a score of <strong>{thresholds.verified}%</strong> or more counts as verified and <strong>{thresholds.flagged}%</strong> or less is flagged. In between is left to you. The lines are set from how much their own samples vary.
            </p>
          )}
        </Section>
      )}

      <Section title="Text read from the page">
        <dl className="grid grid-cols-2 gap-5 md:grid-cols-4">
          <Fig label="Reading" value={report.ocr_analysis.status} />
          <Fig label="Confidence" value={`${(Number(report.ocr_analysis.confidence) * 100).toFixed(1)}%`} />
          <Fig label="Words" value={report.ocr_analysis.word_count} />
          <Fig label="Characters" value={report.ocr_analysis.char_count} />
        </dl>
        {report.ocr_analysis.text_extracted ? (
          <div className="mt-4 max-h-72 overflow-auto rounded-md border border-gray-200 bg-white p-4">
            <p className="whitespace-pre-wrap text-sm text-gray-900">{report.ocr_analysis.text_extracted}</p>
          </div>
        ) : (
          <p className="mt-4 text-sm text-gray-700">No text could be read from this file. The writer check above doesn&rsquo;t depend on it.</p>
        )}
      </Section>

      {(report.requires_typed_plagiarism || report.requires_handwriting) && (
        <Section title="Similar submissions">
          <dl className="grid grid-cols-2 gap-5 md:grid-cols-4">
            <Fig label="Highest similarity" value={`${Number(report.plagiarism_analysis.score).toFixed(1)}%`} />
            <div>
              <dt className="text-sm text-gray-700">Result</dt>
              <dd className="mt-1"><StatusChip tone={report.plagiarism_analysis.flagged ? "danger" : "success"}>{report.plagiarism_analysis.flagged ? "Worth a look" : "Nothing found"}</StatusChip></dd>
            </div>
            <Fig label="Matches" value={report.plagiarism_analysis.match_count} />
          </dl>
          {report.plagiarism_analysis.top_matches.length > 0 && (
            <ul className="mt-4 divide-y divide-gray-200 rounded-lg border border-gray-200 bg-white">
              {report.plagiarism_analysis.top_matches.map((m) => (
                <li key={`${m.submission_id}-${m.student_id}`} className="px-4 py-3 text-sm">
                  <p className="flex flex-wrap items-center justify-between gap-2">
                    <span className="font-medium">Student #{m.student_id} · submission #{m.submission_id}{m.assignment_name ? ` · ${m.assignment_name}` : ""}</span>
                    <StatusChip tone={m.similarity_percent > 70 ? "danger" : "warning"}>{m.similarity_percent.toFixed(1)}% similar</StatusChip>
                  </p>
                  {m.matched_snippets && m.matched_snippets.length > 0 && (
                    <p className="mt-1 text-gray-800">&ldquo;{m.matched_snippets[0].slice(0, 140)}…&rdquo;</p>
                  )}
                </li>
              ))}
            </ul>
          )}
        </Section>
      )}

      {report.requires_handwriting && (
        <Section title="Image quality">
          <dl className="grid grid-cols-2 gap-5 md:grid-cols-4">
            <Fig label="Resolution" value={`${report.quality_metrics.dimensions?.[0] ?? "—"} × ${report.quality_metrics.dimensions?.[1] ?? "—"}`} />
            <Fig label="Dots per inch" value={report.quality_metrics.dpi} />
            <Fig label="Sharpness" value={report.quality_metrics.blur_score?.toFixed(0) ?? "—"} hint="Higher is sharper" />
            <Fig label="Ink coverage" value={`${report.quality_metrics.text_density?.toFixed(1) ?? "—"}%`} />
          </dl>
        </Section>
      )}

      <div className="mt-10 flex flex-wrap gap-3 border-t border-gray-200 pt-6 print:hidden">
        <Button label="Back to the assignment" color="white" href={back} />
        <Button label={analysing ? "Analysing…" : "Analyse again"} color="white" disabled={analysing} onClick={runAnalysis} />
        <Button label="Print this report" color="white" onClick={() => window.print()} />
      </div>
    </SectionMain>
  );
}

export default function ReviewPage() {
  return <AddonGate addon={HANDWRITING} roles={["Faculty", "Admin"]}>{() => <Review />}</AddonGate>;
}

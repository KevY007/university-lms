"use client";

import { useRef, useState } from "react";
import {
  ParsedCLO,
  WeeklyRoadmapItem,
  bulkSaveRoadmap,
  createCLO,
  parseOutline,
} from "@/lib/api";

// ── Types ──────────────────────────────────────────────────────────────────

interface Props {
  courseId: number;
  courseName: string;
  onDone: () => void;
  onSkip: () => void;
}

type Step = "upload" | "review" | "saving" | "done";

// ── Component ──────────────────────────────────────────────────────────────

export default function AISetupWizard({ courseId, courseName, onDone, onSkip }: Props) {
  const [step, setStep] = useState<Step>("upload");

  // Upload step
  const [inputMode, setInputMode] = useState<"file" | "text">("file");
  const [file, setFile] = useState<File | null>(null);
  const [pastedText, setPastedText] = useState("");
  const [parsing, setParsing] = useState(false);
  const [parseError, setParseError] = useState<string | null>(null);
  const fileRef = useRef<HTMLInputElement>(null);

  // Review step
  const [clos, setClos] = useState<ParsedCLO[]>([]);
  const [roadmap, setRoadmap] = useState<WeeklyRoadmapItem[]>([]);
  const [saveError, setSaveError] = useState<string | null>(null);

  // ── Handlers ─────────────────────────────────────────────────────────────

  const handleParse = async () => {
    setParseError(null);
    if (inputMode === "file" && !file) {
      setParseError("Select a PDF or DOCX file first.");
      return;
    }
    if (inputMode === "text" && !pastedText.trim()) {
      setParseError("Paste your course outline text first.");
      return;
    }
    setParsing(true);
    try {
      const result = await parseOutline(
        courseId,
        inputMode === "file" ? { file: file! } : { text: pastedText },
      );
      console.log("[AISetupWizard] parse result:", JSON.stringify(result, null, 2));
      setClos(result.clos);
      setRoadmap(result.roadmap);
      setStep("review");
    } catch (e: any) {
      setParseError(e?.message ?? "AI parsing failed. Try again.");
    } finally {
      setParsing(false);
    }
  };

  const handleSave = async () => {
    setSaveError(null);
    setStep("saving");
    try {
      // Save CLOs
      for (const clo of clos) {
        await createCLO(courseId, clo.code, clo.description, String(clo.weight));
      }
      // Save roadmap
      if (roadmap.length > 0) {
        await bulkSaveRoadmap(courseId, roadmap, true);
      }
      setStep("done");
    } catch (e: any) {
      setSaveError(e?.message ?? "Failed to save. Try again.");
      setStep("review");
    }
  };

  // ── Step: Upload ──────────────────────────────────────────────────────────

  if (step === "upload") {
    return (
      <WizardShell
        title="AI Course Setup"
        subtitle={`Set up CLOs and weekly roadmap for "${courseName}" using your course outline.`}
        onSkip={onSkip}
      >
        {/* Mode toggle */}
        <div className="flex rounded-lg overflow-hidden border border-gray-200 dark:border-slate-600 mb-5 text-sm font-medium">
          {(["file", "text"] as const).map((m) => (
            <button
              key={m}
              onClick={() => setInputMode(m)}
              className={`flex-1 py-2 transition-colors ${
                inputMode === m
                  ? "bg-indigo-600 text-white"
                  : "bg-white dark:bg-slate-800 text-gray-600 dark:text-slate-300 hover:bg-gray-50 dark:hover:bg-slate-700"
              }`}
            >
              {m === "file" ? "Upload File (PDF/DOCX)" : "Paste Text"}
            </button>
          ))}
        </div>

        {inputMode === "file" ? (
          <div
            onClick={() => fileRef.current?.click()}
            className={`relative flex flex-col items-center justify-center gap-3 rounded-xl border-2 border-dashed cursor-pointer transition-colors p-8
              ${file
                ? "border-indigo-400 bg-indigo-50 dark:bg-indigo-900/20"
                : "border-gray-300 dark:border-slate-600 hover:border-indigo-400 hover:bg-gray-50 dark:hover:bg-slate-800"
              }`}
          >
            <input
              ref={fileRef}
              type="file"
              accept=".pdf,.doc,.docx"
              className="hidden"
              onChange={(e) => { setFile(e.target.files?.[0] ?? null); setParseError(null); }}
            />
            <svg className={`w-10 h-10 ${file ? "text-indigo-500" : "text-gray-400"}`} fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.5}
                d="M9 12h6m-6 4h6m2 5H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z" />
            </svg>
            {file ? (
              <div className="text-center">
                <p className="font-medium text-indigo-700 dark:text-indigo-300 text-sm truncate max-w-xs">{file.name}</p>
                <p className="text-xs text-gray-500 mt-0.5">{(file.size / 1024).toFixed(0)} KB · click to change</p>
              </div>
            ) : (
              <div className="text-center">
                <p className="font-medium text-gray-700 dark:text-slate-200 text-sm">Drop or click to upload</p>
                <p className="text-xs text-gray-400 dark:text-slate-500 mt-0.5">PDF · DOC · DOCX</p>
              </div>
            )}
          </div>
        ) : (
          <textarea
            value={pastedText}
            onChange={(e) => setPastedText(e.target.value)}
            placeholder="Paste your full course outline here…"
            rows={10}
            className="w-full text-sm rounded-xl border border-gray-200 dark:border-slate-600 bg-white dark:bg-slate-800 p-3 resize-none focus:outline-none focus:ring-2 focus:ring-indigo-500"
          />
        )}

        {parseError && (
          <p className="mt-3 text-sm text-red-600 dark:text-red-400">{parseError}</p>
        )}

        <div className="flex gap-3 mt-5">
          <button
            onClick={handleParse}
            disabled={parsing}
            className="flex-1 flex items-center justify-center gap-2 py-2.5 rounded-xl bg-indigo-600 hover:bg-indigo-700 disabled:opacity-60 text-white font-medium text-sm transition-colors"
          >
            {parsing ? (
              <>
                <SpinnerIcon />
                Analyzing outline…
              </>
            ) : (
              <>
                <SparkleIcon />
                Extract CLOs &amp; Roadmap
              </>
            )}
          </button>
          <button
            onClick={onSkip}
            className="px-4 py-2.5 rounded-xl border border-gray-200 dark:border-slate-600 text-sm text-gray-600 dark:text-slate-300 hover:bg-gray-50 dark:hover:bg-slate-800 transition-colors"
          >
            Skip
          </button>
        </div>
      </WizardShell>
    );
  }

  // ── Step: Review ──────────────────────────────────────────────────────────

  if (step === "review") {
    return (
      <WizardShell
        title="Review &amp; Edit"
        subtitle="AI extracted these CLOs and weekly schedule. Edit before saving."
        onSkip={onSkip}
      >
        {/* CLO list */}
        <div className="mb-5">
          <div className="flex items-center justify-between mb-2">
            <h3 className="font-semibold text-sm text-gray-700 dark:text-slate-200">
              Course Learning Outcomes ({clos.length})
            </h3>
            <button
              onClick={() => setClos(prev => [...prev, { code: `CLO-${prev.length + 1}`, description: "", weight: 1.0 }])}
              className="text-xs text-indigo-600 dark:text-indigo-400 hover:underline"
            >
              + Add CLO
            </button>
          </div>
          <div className="space-y-2 max-h-52 overflow-y-auto pr-1">
            {clos.map((clo, i) => (
              <div key={i} className="flex gap-2 items-start rounded-lg border border-gray-100 dark:border-slate-700 bg-white dark:bg-slate-800 p-2.5">
                <span className="shrink-0 text-xs font-bold text-indigo-600 dark:text-indigo-400 pt-0.5 w-12">{clo.code}</span>
                <input
                  value={clo.description}
                  onChange={(e) => setClos(prev => prev.map((c, j) => j === i ? { ...c, description: e.target.value } : c))}
                  placeholder="CLO description"
                  className="flex-1 text-sm bg-transparent border-none outline-none text-gray-800 dark:text-slate-100 placeholder-gray-400"
                />
                <button
                  onClick={() => setClos(prev => prev.filter((_, j) => j !== i))}
                  className="text-gray-300 dark:text-slate-600 hover:text-red-500 text-lg leading-none"
                >
                  ×
                </button>
              </div>
            ))}
          </div>
        </div>

        {/* Roadmap preview */}
        <div className="mb-5">
          <div className="flex items-center justify-between mb-2">
            <h3 className="font-semibold text-sm text-gray-700 dark:text-slate-200">
              Weekly Roadmap ({roadmap.length} weeks)
            </h3>
            <button
              onClick={() => setRoadmap(prev => [...prev, { week_number: prev.length + 1, topic: "", objectives: "", notes: "" }])}
              className="text-xs text-indigo-600 dark:text-indigo-400 hover:underline"
            >
              + Add Week
            </button>
          </div>
          <div className="space-y-2 max-h-64 overflow-y-auto pr-1">
            {roadmap.map((week, i) => (
              <div key={i} className="rounded-lg border border-gray-100 dark:border-slate-700 bg-white dark:bg-slate-800 p-3">
                <div className="flex gap-2 items-center mb-1.5">
                  <span className="shrink-0 text-xs font-bold text-indigo-600 dark:text-indigo-400 w-14">
                    Wk {week.week_number}
                  </span>
                  <input
                    value={week.topic}
                    onChange={(e) => setRoadmap(prev => prev.map((w, j) => j === i ? { ...w, topic: e.target.value } : w))}
                    placeholder="Topic title"
                    className="flex-1 text-sm font-medium bg-transparent border-none outline-none text-gray-800 dark:text-slate-100 placeholder-gray-400"
                  />
                  <button
                    onClick={() => setRoadmap(prev => prev.filter((_, j) => j !== i))}
                    className="text-gray-300 dark:text-slate-600 hover:text-red-500 text-lg leading-none"
                  >
                    ×
                  </button>
                </div>
                {week.objectives && (
                  <p className="text-xs text-gray-500 dark:text-slate-400 whitespace-pre-line pl-14 leading-relaxed">
                    {week.objectives}
                  </p>
                )}
              </div>
            ))}
          </div>
        </div>

        {saveError && (
          <p className="mb-3 text-sm text-red-600 dark:text-red-400">{saveError}</p>
        )}

        <div className="flex gap-3">
          <button
            onClick={() => setStep("upload")}
            className="px-4 py-2.5 rounded-xl border border-gray-200 dark:border-slate-600 text-sm text-gray-600 dark:text-slate-300 hover:bg-gray-50 dark:hover:bg-slate-800 transition-colors"
          >
            ← Back
          </button>
          <button
            onClick={handleSave}
            className="flex-1 flex items-center justify-center gap-2 py-2.5 rounded-xl bg-indigo-600 hover:bg-indigo-700 text-white font-medium text-sm transition-colors"
          >
            Save CLOs &amp; Roadmap
          </button>
          <button
            onClick={onSkip}
            className="px-4 py-2.5 rounded-xl border border-gray-200 dark:border-slate-600 text-sm text-gray-600 dark:text-slate-300 hover:bg-gray-50 dark:hover:bg-slate-800 transition-colors"
          >
            Skip
          </button>
        </div>
      </WizardShell>
    );
  }

  // ── Step: Saving ──────────────────────────────────────────────────────────

  if (step === "saving") {
    return (
      <WizardShell title="Saving…" subtitle="" onSkip={undefined}>
        <div className="flex flex-col items-center justify-center py-12 gap-4">
          <SpinnerIcon className="w-10 h-10 text-indigo-500" />
          <p className="text-sm text-gray-500 dark:text-slate-400">
            Saving {clos.length} CLOs and {roadmap.length} weeks…
          </p>
        </div>
      </WizardShell>
    );
  }

  // ── Step: Done ────────────────────────────────────────────────────────────

  return (
    <WizardShell title="All set!" subtitle="" onSkip={undefined}>
      <div className="flex flex-col items-center justify-center py-10 gap-4">
        <div className="w-16 h-16 rounded-full bg-green-100 dark:bg-green-900/30 flex items-center justify-center">
          <svg className="w-8 h-8 text-green-600 dark:text-green-400" fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M5 13l4 4L19 7" />
          </svg>
        </div>
        <div className="text-center">
          <p className="font-semibold text-gray-800 dark:text-slate-100">{clos.length} CLOs saved</p>
          <p className="text-sm text-gray-500 dark:text-slate-400">{roadmap.length}-week roadmap ready for faculty</p>
        </div>
        <button
          onClick={onDone}
          className="mt-2 px-6 py-2.5 rounded-xl bg-indigo-600 hover:bg-indigo-700 text-white font-medium text-sm transition-colors"
        >
          Done
        </button>
      </div>
    </WizardShell>
  );
}

// ── Shell ──────────────────────────────────────────────────────────────────

function WizardShell({
  title,
  subtitle,
  onSkip,
  children,
}: {
  title: string;
  subtitle: string;
  onSkip?: () => void;
  children: React.ReactNode;
}) {
  return (
    <div className="fixed inset-0 z-[200] flex items-center justify-center bg-black/40 backdrop-blur-sm p-4">
      <div className="w-full max-w-xl bg-white dark:bg-slate-900 rounded-2xl shadow-2xl overflow-hidden">
        {/* Header */}
        <div className="px-6 pt-6 pb-4 border-b border-gray-100 dark:border-slate-700">
          <div className="flex items-start gap-3">
            <div className="flex-shrink-0 w-10 h-10 rounded-xl bg-indigo-100 dark:bg-indigo-900/40 flex items-center justify-center">
              <SparkleIcon className="w-5 h-5 text-indigo-600 dark:text-indigo-400" />
            </div>
            <div className="min-w-0">
              <h2
                className="text-base font-bold text-gray-900 dark:text-slate-100"
                dangerouslySetInnerHTML={{ __html: title }}
              />
              {subtitle && (
                <p
                  className="text-sm text-gray-500 dark:text-slate-400 mt-0.5 leading-snug"
                  dangerouslySetInnerHTML={{ __html: subtitle }}
                />
              )}
            </div>
            {onSkip && (
              <button
                onClick={onSkip}
                className="ml-auto text-gray-400 dark:text-slate-500 hover:text-gray-600 dark:hover:text-slate-300"
              >
                <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M6 18L18 6M6 6l12 12" />
                </svg>
              </button>
            )}
          </div>
        </div>

        {/* Body */}
        <div className="px-6 py-5">{children}</div>
      </div>
    </div>
  );
}

// ── Icons ──────────────────────────────────────────────────────────────────

function SparkleIcon({ className = "w-5 h-5" }: { className?: string }) {
  return (
    <svg className={className} fill="none" stroke="currentColor" viewBox="0 0 24 24">
      <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2}
        d="M5 3v4M3 5h4M6 17v4m-2-2h4m5-16l2.286 6.857L21 12l-5.714 2.143L13 21l-2.286-6.857L5 12l5.714-2.143L13 3z" />
    </svg>
  );
}

function SpinnerIcon({ className = "w-5 h-5" }: { className?: string }) {
  return (
    <svg className={`animate-spin ${className}`} fill="none" viewBox="0 0 24 24">
      <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
      <path className="opacity-75" fill="currentColor"
        d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4z" />
    </svg>
  );
}

"use client";

import { useEffect, useState } from "react";
import SectionMain from "../../../_components/Section/Main";
import AddonGate from "../../../_components/AddonGate";
import Button from "../../../_components/Button";
import { Notice, SwitchField, TextField } from "../../../_components/Fields";
import { PageSkeleton } from "../../../_components/Skeleton";
import ConfirmDialog from "../../../courses/[courseId]/_components/ConfirmDialog";
import { HANDWRITING } from "../../../_lib/addons";
import { ApiError } from "@/lib/api";
import { ForensicsSettings, getForensicsSettings, resetForensicsSettings, updateForensicsSettings } from "@/lib/forensics";

type Draft = {
  plagiarism: string; // percent text
  verify: string;
  flag: string;
  auto: boolean;
  require: boolean;
  min: string;
};

const toDraft = (s: ForensicsSettings): Draft => ({
  plagiarism: String(Math.round(s.plagiarism_threshold * 100)),
  verify: String(Math.round(s.writer_verification_threshold * 100)),
  flag: String(Math.round(s.writer_flag_threshold * 100)),
  auto: s.auto_analyze_on_submission,
  require: s.require_baseline_samples,
  min: String(s.min_baseline_samples),
});

function Settings() {
  const [saved, setSaved] = useState<ForensicsSettings | null>(null);
  const [draft, setDraft] = useState<Draft | null>(null);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [ok, setOk] = useState<string | null>(null);
  const [fieldErrors, setFieldErrors] = useState<Partial<Record<keyof Draft, string>>>({});
  const [resetOpen, setResetOpen] = useState(false);

  useEffect(() => {
    getForensicsSettings()
      .then((s) => { setSaved(s); setDraft(toDraft(s)); })
      .catch((e) => setError(e instanceof ApiError ? e.message : "Couldn't load the settings."))
      .finally(() => setLoading(false));
  }, []);

  if (loading) return <SectionMain><PageSkeleton /></SectionMain>;
  if (!draft || !saved) return <SectionMain><h1 className="mb-4 text-3xl font-semibold">Handwriting settings</h1><Notice kind="error">{error ?? "The settings aren't available."}</Notice></SectionMain>;

  const dirty = JSON.stringify(draft) !== JSON.stringify(toDraft(saved));
  const set = <K extends keyof Draft>(k: K, v: Draft[K]) => { setDraft({ ...draft, [k]: v }); setOk(null); };

  function validate(): boolean {
    const e: Partial<Record<keyof Draft, string>> = {};
    const pct = (k: "plagiarism" | "verify" | "flag") => {
      const n = Number(draft![k]);
      if (draft![k].trim() === "" || !Number.isFinite(n) || n < 0 || n > 100) e[k] = "Enter a number from 0 to 100.";
    };
    pct("plagiarism"); pct("verify"); pct("flag");
    const min = Number(draft!.min);
    if (!Number.isInteger(min) || min < 1 || min > 10) e.min = "Enter a whole number from 1 to 10.";
    if (!e.verify && !e.flag && Number(draft!.flag) >= Number(draft!.verify)) e.flag = "The flag line must be lower than the verify line.";
    setFieldErrors(e);
    return Object.keys(e).length === 0;
  }

  async function save() {
    setError(null); setOk(null);
    if (!validate()) return;
    setSaving(true);
    try {
      const s = await updateForensicsSettings({
        plagiarism_threshold: Number(draft!.plagiarism) / 100,
        writer_verification_threshold: Number(draft!.verify) / 100,
        writer_flag_threshold: Number(draft!.flag) / 100,
        auto_analyze_on_submission: draft!.auto,
        require_baseline_samples: draft!.require,
        min_baseline_samples: Number(draft!.min),
      });
      setSaved(s); setDraft(toDraft(s)); setOk("Settings saved.");
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Couldn't save the settings.");
    } finally {
      setSaving(false);
    }
  }

  async function reset() {
    setSaving(true); setError(null); setOk(null);
    try {
      const s = await resetForensicsSettings();
      setSaved(s); setDraft(toDraft(s)); setFieldErrors({}); setOk("Settings were reset to the defaults.");
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Couldn't reset the settings.");
    } finally {
      setSaving(false); setResetOpen(false);
    }
  }

  return (
    <SectionMain>
      <h1 className="text-3xl font-semibold">Handwriting settings</h1>
      <p className="mt-1 mb-6 text-gray-800">Lines and switches for handwriting verification at your institution.</p>

      <Notice kind="info">
        These values are stored for your institution. The writer check also sets its own lines for each student from the spread in their own samples, so changing the numbers here doesn&rsquo;t move those lines yet.
      </Notice>
      {error && <Notice kind="error">{error}</Notice>}
      {ok && <Notice kind="success">{ok}</Notice>}

      <form className="max-w-2xl" noValidate onSubmit={(e) => { e.preventDefault(); save(); }}>
        <fieldset className="mb-8">
          <legend className="mb-3 text-xl font-semibold">Thresholds</legend>
          <TextField label="Similar-submission flag (%)" type="number" inputMode="numeric" min={0} max={100} value={draft.plagiarism} onChange={(v) => set("plagiarism", v)} error={fieldErrors.plagiarism} help="Submissions at least this similar to another one are flagged for review." />
          <TextField label="Verified at or above (%)" type="number" inputMode="numeric" min={0} max={100} value={draft.verify} onChange={(v) => set("verify", v)} error={fieldErrors.verify} help="A handwriting match at or above this counts as verified." />
          <TextField label="Flagged at or below (%)" type="number" inputMode="numeric" min={0} max={100} value={draft.flag} onChange={(v) => set("flag", v)} error={fieldErrors.flag} help="A match at or below this is flagged. Scores in between are left for a person to judge." />
        </fieldset>

        <fieldset className="mb-8">
          <legend className="mb-3 text-xl font-semibold">Features</legend>
          <SwitchField label="Analyse work when it is submitted" checked={draft.auto} onChange={(v) => set("auto", v)} help="Off means teachers start each analysis themselves." />
          <SwitchField label="Require enrolled handwriting" checked={draft.require} onChange={(v) => set("require", v)} help="Students must have approved samples before they can submit handwritten work." />
          <TextField label="Approved samples needed" type="number" inputMode="numeric" min={1} max={10} value={draft.min} onChange={(v) => set("min", v)} error={fieldErrors.min} help="Between 1 and 10. Students are told to provide three." className="max-w-xs" />
        </fieldset>

        <div className="flex flex-wrap gap-3 border-t border-gray-200 pt-5">
          <Button type="submit" label={saving ? "Saving…" : "Save settings"} color="info" disabled={saving || !dirty} />
          <Button label="Reset to defaults" color="white" disabled={saving} onClick={() => setResetOpen(true)} />
        </div>
        {dirty && <p className="mt-2 text-sm text-gray-700">You have unsaved changes.</p>}
      </form>

      <ConfirmDialog
        isActive={resetOpen}
        title="Reset to the defaults?"
        message="Thresholds and switches go back to their original values. This doesn't change any past results."
        confirmLabel="Reset"
        busy={saving}
        onConfirm={reset}
        onCancel={() => setResetOpen(false)}
      />
    </SectionMain>
  );
}

export default function ForensicsSettingsPage() {
  return <AddonGate addon={HANDWRITING} roles={["Admin"]}>{() => <Settings />}</AddonGate>;
}

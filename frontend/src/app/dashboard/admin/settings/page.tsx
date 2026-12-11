"use client";

import { ADDON_LABELS } from "../../../_lib/addons";
import React, { useCallback, useEffect, useRef, useState } from "react";
import SectionMain from "../../../_components/Section/Main";
import SectionTitleLineWithButton from "../../../_components/Section/TitleLineWithButton";
import Button from "../../../_components/Button";
import EmptyState from "../../../_components/EmptyState";
import { SkeletonRows } from "../../../_components/Skeleton";
import CardBoxModal from "../../../_components/CardBox/Modal";
import { FormSection, Notice, SelectField, SwitchField, TextField } from "../../../_components/Fields";
import { ApiError, fetchUser } from "@/lib/api";
import { institution, logoSrc } from "@/lib/tenancy";
import type { ExportKind, InstitutionSettings, InstitutionUsage } from "@/lib/tenancy";
import { formatBytes } from "../../../_lib/dates";

type Msg = { kind: "success" | "error"; text: string } | null;

const TERMS = ["Spring", "Summer", "Fall", "Winter"];

function announceUserChanged() {
  window.dispatchEvent(new Event("unilms:user-changed"));
}

export default function InstitutionSettingsPage() {
  const [settings, setSettings] = useState<InstitutionSettings | null>(null);
  const [usage, setUsage] = useState<InstitutionUsage | null>(null);
  const [isAdmin, setIsAdmin] = useState<boolean | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      const [s, u] = await Promise.all([institution.settings(), institution.usage()]);
      setSettings(s);
      setUsage(u);
      setLoadError(null);
    } catch (e) {
      setLoadError(e instanceof ApiError ? e.message : "Settings could not be loaded.");
    }
  }, []);

  useEffect(() => {
    fetchUser()
      .then((u) => {
        setIsAdmin(u.role === "Admin" && !u.is_platform_admin);
        if (u.role === "Admin") load();
      })
      .catch(() => setIsAdmin(false));
  }, [load]);

  if (isAdmin === false) {
    return (
      <SectionMain>
        <SectionTitleLineWithButton title="Settings" main />
        <EmptyState title="Administrators only">These settings are managed by your institution’s administrators.</EmptyState>
      </SectionMain>
    );
  }
  if (loadError) {
    return (
      <SectionMain>
        <SectionTitleLineWithButton title="Settings" main />
        <EmptyState title="Settings could not be loaded" action={<Button label="Try again" color="info" onClick={load} />}>
          {loadError}
        </EmptyState>
      </SectionMain>
    );
  }
  if (!settings || !usage) {
    return (
      <SectionMain>
        <SectionTitleLineWithButton title="Settings" main />
        <SkeletonRows rows={5} />
      </SectionMain>
    );
  }

  return (
    <SectionMain>
      <SectionTitleLineWithButton title="Settings" description={`What defines ${settings.profile.name}.`} main />
      <ProfileSection settings={settings} onSaved={load} />
      <TermsSection settings={settings} onSaved={load} />
      <AiSection settings={settings} onSaved={load} />
      <PlanSection settings={settings} usage={usage} />
      <ExportSection />
    </SectionMain>
  );
}

function useDirtyGuard(dirty: boolean) {
  useEffect(() => {
    if (!dirty) return;
    const h = (e: BeforeUnloadEvent) => {
      e.preventDefault();
      e.returnValue = "";
    };
    window.addEventListener("beforeunload", h);
    return () => window.removeEventListener("beforeunload", h);
  }, [dirty]);
}

function ProfileSection({ settings, onSaved }: { settings: InstitutionSettings; onSaved: () => Promise<void> }) {
  const p = settings.profile;
  const [name, setName] = useState(p.name);
  const [timezone, setTimezone] = useState(p.timezone);
  const [contact, setContact] = useState(p.contact_email ?? "");
  const [msg, setMsg] = useState<Msg>(null);
  const [busy, setBusy] = useState(false);
  const [logoMsg, setLogoMsg] = useState<Msg>(null);
  const [logoBusy, setLogoBusy] = useState(false);
  const fileRef = useRef<HTMLInputElement>(null);
  const dirty = name !== p.name || timezone !== p.timezone || contact !== (p.contact_email ?? "");
  useDirtyGuard(dirty);
  const logo = logoSrc(p.logo_url);

  const save = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!name.trim()) return setMsg({ kind: "error", text: "The institution needs a name." });
    setBusy(true);
    setMsg(null);
    try {
      await institution.update({ name: name.trim(), timezone: timezone.trim(), contact_email: contact.trim() });
      await onSaved();
      announceUserChanged();
      setMsg({ kind: "success", text: "Profile saved." });
    } catch (err) {
      setMsg({ kind: "error", text: err instanceof ApiError ? err.message : "Could not save." });
    } finally {
      setBusy(false);
    }
  };

  const upload = async (file: File | undefined) => {
    if (!file) return;
    setLogoMsg(null);
    if (!["image/png", "image/jpeg", "image/webp"].includes(file.type)) return setLogoMsg({ kind: "error", text: "Use a PNG, JPEG or WebP image." });
    if (file.size > 1024 * 1024) return setLogoMsg({ kind: "error", text: "That image is over 1 MB. Use a smaller one." });
    setLogoBusy(true);
    try {
      await institution.uploadLogo(file);
      await onSaved();
      announceUserChanged();
      setLogoMsg({ kind: "success", text: "Logo updated." });
    } catch (err) {
      setLogoMsg({ kind: "error", text: err instanceof ApiError && err.status === 415 ? "That file type isn’t allowed. Use PNG, JPEG or WebP." : err instanceof ApiError && err.status === 413 ? "That image is too large (1 MB maximum)." : err instanceof ApiError ? err.message : "Upload failed." });
    } finally {
      setLogoBusy(false);
      if (fileRef.current) fileRef.current.value = "";
    }
  };

  const remove = async () => {
    setLogoBusy(true);
    setLogoMsg(null);
    try {
      await institution.removeLogo();
      await onSaved();
      announceUserChanged();
      setLogoMsg({ kind: "success", text: "Logo removed." });
    } catch (err) {
      setLogoMsg({ kind: "error", text: err instanceof ApiError ? err.message : "Could not remove." });
    } finally {
      setLogoBusy(false);
    }
  };

  return (
    <FormSection title="Profile and branding" description="Your name and logo appear in the sidebar and on your sign-in page.">
      <div className="mb-6">
        <p className="mb-2 text-sm font-medium text-ink">Logo</p>
        <div className="flex items-center gap-4">
          {logo ? (
            // eslint-disable-next-line @next/next/no-img-element
            <img src={logo} alt={`${p.name} logo`} className="h-16 w-16 rounded-md border border-gray-200 bg-white object-contain" />
          ) : (
            <span aria-hidden="true" className="flex h-16 w-16 items-center justify-center rounded-md bg-accent text-xl font-semibold text-white">
              {p.name.split(/\s+/).slice(0, 2).map((w) => w[0]).join("").toUpperCase()}
            </span>
          )}
          <div className="flex flex-wrap gap-2">
            <input ref={fileRef} id="logo-file" type="file" accept="image/png,image/jpeg,image/webp" className="sr-only" onChange={(e) => upload(e.target.files?.[0])} />
            <label htmlFor="logo-file" className={`inline-flex min-h-11 cursor-pointer items-center rounded-md border border-gray-300 bg-white px-4 text-sm font-medium hover:bg-gray-100 ${logoBusy ? "pointer-events-none opacity-60" : ""}`}>
              {logoBusy ? "Working…" : logo ? "Replace logo" : "Upload logo"}
            </label>
            {logo && <Button label="Remove" color="white" onClick={remove} disabled={logoBusy} />}
          </div>
        </div>
        <p className="mt-2 text-sm text-gray-700">Square works best. PNG, JPEG or WebP, up to 1 MB.</p>
        {logoMsg && <Notice kind={logoMsg.kind} className="mt-2 mb-0">{logoMsg.text}</Notice>}
      </div>
      <form onSubmit={save}>
        {msg && <Notice kind={msg.kind}>{msg.text}</Notice>}
        <TextField label="Institution name" required value={name} onChange={setName} />
        <TextField label="Time zone" value={timezone} onChange={setTimezone} help="For example Asia/Karachi or Europe/London. Used for deadlines and the timetable." />
        <TextField label="Contact email" type="email" value={contact} onChange={setContact} />
        <div className="flex items-center gap-3">
          <Button type="submit" label={busy ? "Saving…" : "Save profile"} color="info" disabled={busy || !dirty} />
          {dirty && <span className="text-sm text-gray-700">You have unsaved changes.</span>}
        </div>
      </form>
    </FormSection>
  );
}

function TermsSection({ settings, onSaved }: { settings: InstitutionSettings; onSaved: () => Promise<void> }) {
  const s = settings.semester;
  const [term, setTerm] = useState(s.current_semester);
  const [year, setYear] = useState(String(s.current_year));
  const [open, setOpen] = useState(s.is_self_registration_open);
  const [msg, setMsg] = useState<Msg>(null);
  const [busy, setBusy] = useState(false);
  const [advanceOpen, setAdvanceOpen] = useState(false);
  const dirty = term !== s.current_semester || year !== String(s.current_year) || open !== s.is_self_registration_open;
  useDirtyGuard(dirty);
  const termOptions = Array.from(new Set([...TERMS, s.current_semester])).map((t) => ({ value: t, label: t }));

  const save = async (e: React.FormEvent) => {
    e.preventDefault();
    const y = parseInt(year, 10);
    if (!(y >= 2000 && y <= 2100)) return setMsg({ kind: "error", text: "Enter a year between 2000 and 2100." });
    setBusy(true);
    setMsg(null);
    try {
      await institution.updateSettings({ semester: { current_semester: term, current_year: y, is_self_registration_open: open } });
      await onSaved();
      setMsg({ kind: "success", text: "Terms and registration saved." });
    } catch (err) {
      setMsg({ kind: "error", text: err instanceof ApiError ? err.message : "Could not save." });
    } finally {
      setBusy(false);
    }
  };

  const advance = async () => {
    setBusy(true);
    try {
      await institution.advanceSemester();
      setAdvanceOpen(false);
      await onSaved();
      setMsg({ kind: "success", text: "Moved to the next term. Last term’s courses are now inactive." });
    } catch (err) {
      setAdvanceOpen(false);
      setMsg({ kind: "error", text: err instanceof ApiError ? err.message : "Could not advance the term." });
    } finally {
      setBusy(false);
    }
  };

  return (
    <FormSection title="Terms and registration" description="The current term, and whether students can enrol themselves.">
      <form onSubmit={save}>
        {msg && <Notice kind={msg.kind}>{msg.text}</Notice>}
        <div className="grid gap-x-4 sm:grid-cols-2">
          <SelectField label="Current term" value={term} onChange={setTerm} options={termOptions} />
          <TextField label="Year" type="number" min={2000} max={2100} value={year} onChange={setYear} />
        </div>
        <SwitchField
          label="Students can register themselves"
          checked={open}
          onChange={setOpen}
          help="Close this once the add and drop period ends. Administrators can still enrol students by hand."
        />
        <div className="flex items-center gap-3">
          <Button type="submit" label={busy ? "Saving…" : "Save terms"} color="info" disabled={busy || !dirty} />
          {dirty && <span className="text-sm text-gray-700">You have unsaved changes.</span>}
        </div>
      </form>
      <div className="mt-6 border-t border-gray-200 pt-4">
        <h3 className="text-lg font-semibold">Move to the next term</h3>
        <p className="mt-1 text-sm text-gray-700">
          Deactivates every course that is active now and moves the current term forward. This cannot be undone.
        </p>
        <div className="mt-3">
          <Button color="danger" outline label={`Advance from ${s.current_semester} ${s.current_year}`} onClick={() => setAdvanceOpen(true)} />
        </div>
      </div>
      <CardBoxModal title="Move to the next term?" buttonColor="danger" buttonLabel={busy ? "Working…" : "Advance term"} isActive={advanceOpen} isDisabled={busy} onConfirm={advance} onCancel={() => setAdvanceOpen(false)}>
        <p>
          Every active <strong>{s.current_semester} {s.current_year}</strong> course will be deactivated right away, and the current term moves forward. This cannot be undone.
        </p>
      </CardBoxModal>
    </FormSection>
  );
}

function AiSection({ settings, onSaved }: { settings: InstitutionSettings; onSaved: () => Promise<void> }) {
  const ai = settings.ai;
  const [enabled, setEnabled] = useState(ai.enabled);
  const [msg, setMsg] = useState<Msg>(null);
  const [busy, setBusy] = useState(false);
  const dirty = enabled !== ai.enabled;
  useDirtyGuard(dirty);
  const quota = ai.daily_quota;
  const pct = quota ? Math.min(100, Math.round((ai.used_today / quota) * 100)) : null;

  const save = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setMsg(null);
    try {
      await institution.updateSettings({ ai_enabled: enabled });
      await onSaved();
      setMsg({ kind: "success", text: enabled ? "AI features are on." : "AI features are off for everyone here." });
    } catch (err) {
      setMsg({ kind: "error", text: err instanceof ApiError ? err.message : "Could not save." });
    } finally {
      setBusy(false);
    }
  };

  return (
    <FormSection title="AI features" description="The course tutor, practice quizzes and AI-drafted quizzes and assignments.">
      {!ai.allowed_by_platform && (
        <Notice kind="warning">AI is switched off for your institution by the platform owner. Ask them if you need it enabled.</Notice>
      )}
      <form onSubmit={save}>
        {msg && <Notice kind={msg.kind}>{msg.text}</Notice>}
        <SwitchField
          label="Use AI features"
          checked={enabled && ai.allowed_by_platform}
          onChange={setEnabled}
          disabled={!ai.allowed_by_platform}
          help="Turn off to hide and block AI for every teacher and student here."
        />
        <div className="mb-4">
          <p className="text-sm font-medium text-ink">Today’s use</p>
          <p className="text-sm text-gray-700">
            {ai.used_today} call{ai.used_today === 1 ? "" : "s"} used{quota ? ` of ${quota} (${ai.remaining_today ?? 0} left)` : ", no daily limit"}.
          </p>
          {pct !== null && (
            <div className="mt-2 h-2 w-full overflow-hidden rounded-full bg-gray-200" role="progressbar" aria-valuemin={0} aria-valuemax={100} aria-valuenow={pct} aria-label="AI calls used today">
              <div className={`h-full ${pct >= 90 ? "bg-red-600" : "bg-blue-600"}`} style={{ width: `${pct}%` }} />
            </div>
          )}
        </div>
        <Button type="submit" label={busy ? "Saving…" : "Save AI settings"} color="info" disabled={busy || !dirty || !ai.allowed_by_platform} />
      </form>
    </FormSection>
  );
}

function PlanSection({ settings, usage }: { settings: InstitutionSettings; usage: InstitutionUsage }) {
  const rows: [string, string][] = [
    ["Plan", settings.limits.plan.charAt(0).toUpperCase() + settings.limits.plan.slice(1)],
    ["Accounts", `${usage.users.total} active${usage.inactive_users ? ` · ${usage.inactive_users} inactive` : ""}${usage.max_users ? ` · limit ${usage.max_users}` : " · no limit"}`],
    ["People by role", `${usage.users.admins} admin${usage.users.admins === 1 ? "" : "s"} · ${usage.users.teachers} teacher${usage.users.teachers === 1 ? "" : "s"} · ${usage.users.students} student${usage.users.students === 1 ? "" : "s"}`],
    ["Courses", String(usage.courses)],
    ["Storage", formatBytes(usage.storage_bytes)],
    ["AI calls this month", String(usage.ai_calls_this_month)],
    ["Add-ons", (settings.profile.addons ?? []).length ? `${(settings.profile.addons ?? []).map((k) => ADDON_LABELS[k]?.label ?? k).join(", ")} · managed by the platform administrator` : "None enabled · managed by the platform administrator"],
  ];
  return (
    <FormSection title="Plan and usage" description="What your institution uses. Limits are set by the platform owner.">
      <dl className="divide-y divide-gray-200 rounded-lg border border-gray-200 bg-white">
        {rows.map(([k, v]) => (
          <div key={k} className="flex justify-between gap-4 px-4 py-3">
            <dt className="text-sm text-gray-700">{k}</dt>
            <dd className="text-right text-sm font-medium text-ink">{v}</dd>
          </div>
        ))}
      </dl>
    </FormSection>
  );
}

function ExportSection() {
  const [busy, setBusy] = useState<ExportKind | null>(null);
  const [msg, setMsg] = useState<Msg>(null);
  const items: { kind: ExportKind; label: string; help: string }[] = [
    { kind: "users", label: "Members", help: "Everyone with an account, their role and status." },
    { kind: "enrolments", label: "Enrolments", help: "Who is registered in which course." },
    { kind: "grades", label: "Grades", help: "Assignment and quiz marks per student." },
    { kind: "audit-log", label: "Activity log", help: "Who did what, and when." },
  ];
  const run = async (kind: ExportKind) => {
    setBusy(kind);
    setMsg(null);
    try {
      await institution.downloadExport(kind);
    } catch (err) {
      setMsg({ kind: "error", text: err instanceof ApiError ? err.message : "The export failed." });
    } finally {
      setBusy(null);
    }
  };
  return (
    <FormSection title="Data export" description="Download your institution’s data as CSV files you can open in a spreadsheet.">
      {msg && <Notice kind={msg.kind}>{msg.text}</Notice>}
      <ul className="divide-y divide-gray-200 rounded-lg border border-gray-200 bg-white">
        {items.map((it) => (
          <li key={it.kind} className="flex flex-wrap items-center justify-between gap-3 px-4 py-3">
            <div>
              <p className="font-medium text-ink">{it.label}</p>
              <p className="text-sm text-gray-700">{it.help}</p>
            </div>
            <Button label={busy === it.kind ? "Preparing…" : "Download CSV"} color="white" onClick={() => run(it.kind)} disabled={busy !== null} />
          </li>
        ))}
      </ul>
    </FormSection>
  );
}

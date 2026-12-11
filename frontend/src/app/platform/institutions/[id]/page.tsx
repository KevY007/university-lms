"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import SectionMain from "../../../_components/Section/Main";
import SectionTitleLineWithButton from "../../../_components/Section/TitleLineWithButton";
import StatStrip from "../../../_components/StatStrip";
import Button from "../../../_components/Button";
import EmptyState from "../../../_components/EmptyState";
import { SkeletonRows } from "../../../_components/Skeleton";
import CardBoxModal from "../../../_components/CardBox/Modal";
import { FormSection, Notice, SelectField, SwitchField, TextField } from "../../../_components/Fields";
import { ApiError, enterSupportMode, fetchUser, getAuthToken } from "@/lib/api";
import { platform } from "@/lib/tenancy";
import type { InstitutionWithStats } from "@/lib/tenancy";
import { formatBytes, formatDate, relativeTime } from "../../../_lib/dates";
import { plural } from "../../../_lib/schedule";
import { ADDON_LABELS } from "../../../_lib/addons";

export default function InstitutionDetailPage() {
  const { id } = useParams<{ id: string }>();
  const iid = Number(id);
  const router = useRouter();
  const [inst, setInst] = useState<InstitutionWithStats | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);

  // profile form
  const [name, setName] = useState("");
  const [slug, setSlug] = useState("");
  const [contact, setContact] = useState("");
  const [timezone, setTimezone] = useState("");
  const [plan, setPlan] = useState("free");
  // limits form
  const [unlimitedUsers, setUnlimitedUsers] = useState(true);
  const [maxUsers, setMaxUsers] = useState("");
  const [aiEnabled, setAiEnabled] = useState(true);
  const [unlimitedAi, setUnlimitedAi] = useState(true);
  const [aiQuota, setAiQuota] = useState("");
  const [addons, setAddons] = useState<string[]>([]);
  const [confirmOff, setConfirmOff] = useState(false);

  const [msg, setMsg] = useState<{ kind: "success" | "error"; text: string; where: "profile" | "limits" | "addons" | "top" } | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [suspendOpen, setSuspendOpen] = useState(false);
  const [reason, setReason] = useState("");
  const [deleteOpen, setDeleteOpen] = useState(false);
  const [confirmSlug, setConfirmSlug] = useState("");
  const [deleteError, setDeleteError] = useState<string | null>(null);

  const fill = useCallback((i: InstitutionWithStats) => {
    setInst(i);
    setName(i.name);
    setSlug(i.slug);
    setContact(i.contact_email ?? "");
    setTimezone(i.timezone);
    setPlan(i.plan);
    setUnlimitedUsers(i.max_users === null);
    setMaxUsers(i.max_users === null ? "" : String(i.max_users));
    setAiEnabled(i.ai_enabled);
    setUnlimitedAi(i.ai_daily_quota === null);
    setAiQuota(i.ai_daily_quota === null ? "" : String(i.ai_daily_quota));
    setAddons(i.addons ?? []);
    setConfirmOff(false);
  }, []);

  const load = useCallback(async () => {
    try {
      fill(await platform.getInstitution(iid));
      setLoadError(null);
    } catch (e) {
      setLoadError(e instanceof ApiError && e.status === 404 ? "This institution does not exist (it may have been deleted)." : e instanceof ApiError ? e.message : "The institution could not be loaded.");
    }
  }, [iid, fill]);

  useEffect(() => {
    load();
  }, [load]);

  const saveProfile = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy("profile");
    setMsg(null);
    try {
      await platform.updateInstitution(iid, { name: name.trim(), slug: slug.trim(), contact_email: contact.trim(), timezone: timezone.trim(), plan });
      await load();
      setMsg({ kind: "success", text: "Profile saved.", where: "profile" });
    } catch (err) {
      setMsg({ kind: "error", text: err instanceof ApiError && err.status === 409 ? "That slug is already taken." : err instanceof ApiError ? err.message : "Could not save.", where: "profile" });
    } finally {
      setBusy(null);
    }
  };

  const saveLimits = async (e: React.FormEvent) => {
    e.preventDefault();
    const mu = parseInt(maxUsers, 10);
    const aq = parseInt(aiQuota, 10);
    if (!unlimitedUsers && !(mu >= 1)) return setMsg({ kind: "error", text: "Enter a user limit of 1 or more, or choose No limit.", where: "limits" });
    if (aiEnabled && !unlimitedAi && !(aq >= 1)) return setMsg({ kind: "error", text: "Enter a daily AI quota of 1 or more, or choose No limit.", where: "limits" });
    setBusy("limits");
    setMsg(null);
    try {
      await platform.updateInstitution(iid, {
        ...(unlimitedUsers ? { clear_max_users: true } : { max_users: mu }),
        ai_enabled: aiEnabled,
        ...(unlimitedAi ? { clear_ai_daily_quota: true } : { ai_daily_quota: aq }),
      });
      await load();
      setMsg({ kind: "success", text: "Limits saved.", where: "limits" });
    } catch (err) {
      setMsg({ kind: "error", text: err instanceof ApiError ? err.message : "Could not save.", where: "limits" });
    } finally {
      setBusy(null);
    }
  };

  const saveAddons = async (e?: React.FormEvent) => {
    e?.preventDefault();
    if (!inst) return;
    const before = inst.addons ?? [];
    const removing = before.filter((k) => !addons.includes(k));
    if (removing.length > 0 && !confirmOff) {
      setConfirmOff(true);
      return;
    }
    setBusy("addons");
    setMsg(null);
    try {
      await platform.updateInstitution(iid, { addons });
      await load();
      setMsg({ kind: "success", text: "Add-ons saved.", where: "addons" });
    } catch (err) {
      setMsg({ kind: "error", text: err instanceof ApiError ? err.message : "Could not save the add-ons.", where: "addons" });
    } finally {
      setBusy(null);
      setConfirmOff(false);
    }
  };

  const enter = async () => {
    if (!inst) return;
    setBusy("enter");
    setMsg(null);
    try {
      const me = await fetchUser();
      const platformToken = getAuthToken();
      const r = await platform.enter(iid);
      if (!platformToken) throw new ApiError("You are signed out.", 401);
      enterSupportMode(
        { platformToken, platformAdminName: `${me.first_name ?? ""} ${me.last_name ?? ""}`.trim() || me.email, institutionName: inst.name },
        r.access_token,
      );
      router.push("/dashboard");
    } catch (err) {
      setMsg({
        kind: "error",
        text: err instanceof ApiError && err.status === 409 ? "This institution has no active administrator to act as. Add or reactivate one first." : err instanceof ApiError ? err.message : "Could not enter the institution.",
        where: "top",
      });
      setBusy(null);
    }
  };

  const suspend = async () => {
    setBusy("suspend");
    try {
      await platform.suspend(iid, reason.trim());
      setSuspendOpen(false);
      setReason("");
      await load();
      setMsg({ kind: "success", text: "Institution suspended. Nobody there can sign in until you reactivate it.", where: "top" });
    } catch (err) {
      setMsg({ kind: "error", text: err instanceof ApiError ? err.message : "Could not suspend.", where: "top" });
      setSuspendOpen(false);
    } finally {
      setBusy(null);
    }
  };

  const reactivate = async () => {
    setBusy("reactivate");
    try {
      await platform.reactivate(iid);
      await load();
      setMsg({ kind: "success", text: "Institution reactivated.", where: "top" });
    } catch (err) {
      setMsg({ kind: "error", text: err instanceof ApiError ? err.message : "Could not reactivate.", where: "top" });
    } finally {
      setBusy(null);
    }
  };

  const remove = async () => {
    if (!inst) return;
    setBusy("delete");
    setDeleteError(null);
    try {
      await platform.deleteInstitution(iid, confirmSlug.trim());
      router.replace("/platform/institutions");
    } catch (err) {
      setDeleteError(
        err instanceof ApiError && err.status === 422
          ? "That doesn’t match the institution’s slug."
          : err instanceof ApiError && err.status === 409
            ? "Suspend the institution first, then delete it."
            : err instanceof ApiError
              ? err.message
              : "Could not delete.",
      );
      setBusy(null);
    }
  };

  if (loadError) {
    return (
      <SectionMain>
        <SectionTitleLineWithButton title="Institution" main />
        <EmptyState title="Can’t show this institution" action={<Button href="/platform/institutions" label="Back to institutions" color="info" />}>
          {loadError}
        </EmptyState>
      </SectionMain>
    );
  }
  if (!inst) {
    return (
      <SectionMain>
        <SkeletonRows rows={4} />
      </SectionMain>
    );
  }

  const s = inst.stats;
  const here = (w: "profile" | "limits" | "addons" | "top") => (msg && msg.where === w ? <Notice kind={msg.kind}>{msg.text}</Notice> : null);

  return (
    <SectionMain>
      <p className="mb-2 text-sm">
        <Link href="/platform/institutions" className="text-accent underline">← All institutions</Link>
      </p>
      <SectionTitleLineWithButton
        title={inst.name}
        description={`/${inst.slug} · ${inst.is_active ? "Active" : "Suspended"} · created ${formatDate(inst.created_at)}`}
        main
      >
        <Button label={busy === "enter" ? "Entering…" : "Enter institution"} color="white" onClick={enter} disabled={!inst.is_active || busy === "enter"} />
        {inst.is_active ? (
          <Button label="Suspend" color="danger" outline onClick={() => setSuspendOpen(true)} />
        ) : (
          <Button label={busy === "reactivate" ? "Reactivating…" : "Reactivate"} color="info" onClick={reactivate} disabled={busy === "reactivate"} />
        )}
      </SectionTitleLineWithButton>

      {here("top")}
      {!inst.is_active && (
        <Notice kind="warning">
          Suspended{inst.suspended_reason ? `: ${inst.suspended_reason}` : "."} People there see a message when they try to sign in, and signed-in sessions are refused.
        </Notice>
      )}

      <StatStrip
        stats={[
          { label: "People", value: s.users.total, hint: `${plural(s.users.admins, "admin")} · ${plural(s.users.teachers, "teacher")} · ${plural(s.users.students, "student")}` },
          { label: "Courses", value: s.courses },
          { label: "AI calls today", value: s.ai_calls_today, hint: `${s.ai_calls_30d} in 30 days` },
          { label: "Storage", value: formatBytes(s.storage_bytes) },
          { label: "Last activity", value: relativeTime(s.last_activity) },
        ]}
      />

      <form onSubmit={saveProfile}>
        <FormSection title="Profile" description="How this institution appears across the platform.">
          {here("profile")}
          <TextField label="Name" required value={name} onChange={setName} />
          <TextField label="Slug" required value={slug} onChange={setSlug} help="Part of its sign-in address: /i/<slug>. Changing it breaks old links." />
          <TextField label="Contact email" type="email" value={contact} onChange={setContact} />
          <TextField label="Time zone" value={timezone} onChange={setTimezone} help="For example Asia/Karachi or Europe/London." />
          <SelectField label="Plan" value={plan} onChange={setPlan} options={[{ value: "free", label: "Free" }, { value: "pilot", label: "Pilot" }, { value: "standard", label: "Standard" }]} />
          <Button type="submit" label={busy === "profile" ? "Saving…" : "Save profile"} color="info" disabled={busy === "profile"} />
        </FormSection>
      </form>

      <form onSubmit={saveLimits}>
        <FormSection title="Limits and AI" description="What this institution is allowed to use.">
          {here("limits")}
          <SwitchField label="Cap the number of accounts" checked={!unlimitedUsers} onChange={(v) => setUnlimitedUsers(!v)} help="Off means no cap." />
          {!unlimitedUsers && <TextField label="Maximum users" type="number" min={1} value={maxUsers} onChange={setMaxUsers} help={`Currently ${s.users.total} accounts.`} />}
          <SwitchField label="AI features allowed" checked={aiEnabled} onChange={setAiEnabled} help="When off, the tutor and AI generation are unavailable for everyone here." />
          {aiEnabled && (
            <>
              <SwitchField label="Cap AI calls per day" checked={!unlimitedAi} onChange={(v) => setUnlimitedAi(!v)} help="Off means no daily cap." />
              {!unlimitedAi && <TextField label="AI calls per day" type="number" min={1} value={aiQuota} onChange={setAiQuota} help={`Used today: ${s.ai_calls_today}.`} />}
            </>
          )}
          <Button type="submit" label={busy === "limits" ? "Saving…" : "Save limits"} color="info" disabled={busy === "limits"} />
        </FormSection>
      </form>

      <form onSubmit={saveAddons}>
        <FormSection title="Add-ons" description="Optional features this institution has access to. Only platform administrators can change these; changes are recorded in the platform audit log.">
          {here("addons")}
          {Object.entries(ADDON_LABELS).map(([key, a]) => (
            <SwitchField
              key={key}
              label={a.label}
              checked={addons.includes(key)}
              onChange={(on) => { setConfirmOff(false); setAddons((cur) => (on ? Array.from(new Set([...cur, key])) : cur.filter((k) => k !== key))); }}
              help={a.description}
            />
          ))}
          {confirmOff && (
            <Notice kind="warning">
              Switching this off hides it from everyone at {inst.name}. Their data is kept, and it all comes back if you switch it on again. Save again to confirm.
            </Notice>
          )}
          <Button type="submit" label={busy === "addons" ? "Saving…" : confirmOff ? "Yes, switch it off" : "Save add-ons"} color={confirmOff ? "danger" : "info"} disabled={busy === "addons" || JSON.stringify([...addons].sort()) === JSON.stringify([...(inst.addons ?? [])].sort())} />
        </FormSection>
      </form>

      <FormSection title="Delete institution" description="Permanent. Removes its people, courses, files and AI index.">
        {inst.is_active ? (
          <p className="text-sm text-gray-700">An institution must be suspended before it can be deleted. Suspend it first.</p>
        ) : (
          <Button label="Delete this institution…" color="danger" outline onClick={() => { setConfirmSlug(""); setDeleteError(null); setDeleteOpen(true); }} />
        )}
      </FormSection>

      <CardBoxModal title="Suspend this institution?" buttonColor="danger" buttonLabel={busy === "suspend" ? "Suspending…" : "Suspend"} isActive={suspendOpen} isDisabled={busy === "suspend"} onConfirm={suspend} onCancel={() => setSuspendOpen(false)}>
        <p>Nobody at <strong>{inst.name}</strong> will be able to sign in, and current sessions stop working. Nothing is deleted; you can reactivate it any time.</p>
        <TextField label="Reason (for your records)" value={reason} onChange={setReason} help="Optional. Only you see this. People there get a general “access suspended” message." />
      </CardBoxModal>

      <CardBoxModal title="Delete this institution permanently?" buttonColor="danger" buttonLabel={busy === "delete" ? "Deleting…" : "Delete permanently"} isActive={deleteOpen} isDisabled={busy === "delete" || confirmSlug.trim() !== inst.slug} onConfirm={remove} onCancel={() => setDeleteOpen(false)}>
        {deleteError && <Notice kind="error">{deleteError}</Notice>}
        <p>
          This removes every person, course, upload and message at <strong>{inst.name}</strong>. It cannot be undone. To confirm, type its slug: <code className="rounded bg-gray-100 px-1">{inst.slug}</code>
        </p>
        <TextField label="Type the slug to confirm" value={confirmSlug} onChange={setConfirmSlug} autoComplete="off" />
      </CardBoxModal>
    </SectionMain>
  );
}

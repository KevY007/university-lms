"use client";

import React, { useEffect, useState } from "react";
import CardBoxModal from "../../_components/CardBox/Modal";
import Button from "../../_components/Button";
import { CopyBox, Notice, SelectField, TextField } from "../../_components/Fields";
import { ApiError } from "@/lib/api";
import { members, memberName } from "@/lib/tenancy";
import type { Member, MemberRole } from "@/lib/tenancy";
import { roleLabel } from "../../_lib/roles";
import { formatDateTime } from "../../_lib/dates";

export const ROLE_OPTIONS: { value: MemberRole; label: string }[] = [
  { value: "Student", label: "Student" },
  { value: "Faculty", label: "Teacher" },
  { value: "Admin", label: "Admin" },
];

/** Turn the server's guard messages into plain words, keeping anything specific it said. */
export function friendly(e: unknown, fallback: string): string {
  if (!(e instanceof ApiError)) return fallback;
  if (e.status === 409 && /last/i.test(e.message)) return "Every institution needs at least one active administrator. Make someone else an administrator first.";
  if (e.status === 409 && /(own|yourself|self)/i.test(e.message)) return "You can’t change your own role or deactivate your own account. Ask another administrator.";
  if (e.status === 409 && /(limit|maximum|max)/i.test(e.message)) return "Your institution has reached its user limit. Ask the platform owner to raise it, or deactivate someone first.";
  if (e.status === 409 && /(exist|already|in use|email)/i.test(e.message)) return "An account with that email already exists on UniLMS. Use a different email.";
  return e.message || fallback;
}

type Common = { active: boolean; onClose: () => void; onChanged: () => void };

// ───────────── create / edit ─────────────

export function MemberFormDialog({ active, onClose, onChanged, member, selfId }: Common & { member: Member | null; selfId: number | null }) {
  const editing = !!member;
  const [email, setEmail] = useState("");
  const [first, setFirst] = useState("");
  const [last, setLast] = useState("");
  const [role, setRole] = useState<MemberRole>("Student");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [created, setCreated] = useState<{ email: string; temp: string | null } | null>(null);

  useEffect(() => {
    if (!active) return;
    setEmail(member?.email ?? "");
    setFirst(member?.first_name ?? "");
    setLast(member?.last_name ?? "");
    setRole((member?.role as MemberRole) ?? "Student");
    setPassword("");
    setError(null);
    setCreated(null);
    setBusy(false);
  }, [active, member]);

  const finish = () => {
    onChanged();
    onClose();
  };

  const submit = async () => {
    setError(null);
    if (!editing && !email.trim()) return setError("Enter the member’s email.");
    if (!editing && password && password.length < 8) return setError("A password you set needs at least 8 characters, or leave it empty to generate one.");
    setBusy(true);
    try {
      if (editing && member) {
        await members.update(member.id, { first_name: first.trim(), last_name: last.trim(), role });
        finish();
      } else {
        const r = await members.create({ email: email.trim(), first_name: first.trim() || undefined, last_name: last.trim() || undefined, role, password: password || undefined });
        onChanged();
        setCreated({ email: r.email, temp: r.temporary_password ?? null });
      }
    } catch (e) {
      setError(friendly(e, editing ? "Could not save the changes." : "Could not add the member."));
    } finally {
      setBusy(false);
    }
  };

  if (created) {
    return (
      <CardBoxModal title="Member added" buttonColor="info" buttonLabel="Done" isActive={active} onConfirm={onClose} onCancel={onClose} hideCancel>
        <p><strong>{created.email}</strong> can sign in now.</p>
        {created.temp ? (
          <>
            <CopyBox label="Temporary password" value={created.temp} />
            <Notice kind="warning" className="mb-0">Shown once. Copy it now and pass it on securely. They will be asked to choose their own password the first time they sign in.</Notice>
          </>
        ) : (
          <Notice kind="info" className="mb-0">They sign in with the password you set.</Notice>
        )}
      </CardBoxModal>
    );
  }

  const isSelf = editing && member?.id === selfId;
  return (
    <CardBoxModal
      title={editing ? "Edit member" : "Add a member"}
      buttonColor="info"
      buttonLabel={busy ? "Saving…" : editing ? "Save changes" : "Add member"}
      isActive={active}
      isDisabled={busy}
      onConfirm={submit}
      onCancel={onClose}
    >
      {error && <Notice kind="error">{error}</Notice>}
      <TextField label="Email" type="email" required value={email} onChange={setEmail} disabled={editing} help={editing ? "An account’s email can’t be changed here." : undefined} />
      <div className="grid gap-x-4 sm:grid-cols-2">
        <TextField label="First name" value={first} onChange={setFirst} />
        <TextField label="Last name" value={last} onChange={setLast} />
      </div>
      <SelectField
        label="Role"
        value={role}
        onChange={(v) => setRole(v as MemberRole)}
        options={ROLE_OPTIONS}
        disabled={isSelf}
        help={isSelf ? "You can’t change your own role." : role === "Admin" ? "Administrators manage people, courses, rooms and settings for the whole institution." : undefined}
      />
      {!editing && (
        <TextField
          label="Password (optional)"
          type="password"
          value={password}
          onChange={setPassword}
          autoComplete="new-password"
          help="Leave empty and we generate a temporary one that they must replace at first sign-in. A password you set here is used as it is."
        />
      )}
    </CardBoxModal>
  );
}

// ───────────── activate / deactivate / delete ─────────────

export function StatusDialog({ active, onClose, onChanged, member, action }: Common & { member: Member | null; action: "deactivate" | "reactivate" | "delete" }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [offerDeactivate, setOfferDeactivate] = useState(false);

  useEffect(() => {
    if (active) {
      setBusy(false);
      setError(null);
      setOfferDeactivate(false);
    }
  }, [active, member, action]);

  if (!member) return null;
  const name = memberName(member);

  const run = async (what: typeof action) => {
    setBusy(true);
    setError(null);
    try {
      if (what === "deactivate") await members.deactivate(member.id);
      else if (what === "reactivate") await members.reactivate(member.id);
      else await members.remove(member.id);
      onChanged();
      onClose();
    } catch (e) {
      if (what === "delete" && e instanceof ApiError && e.status === 409 && !/last/i.test(e.message)) {
        setError("This person has work or activity in courses, so they can’t be deleted. Deactivating blocks sign-in and keeps their records.");
        setOfferDeactivate(true);
      } else {
        setError(friendly(e, "That didn’t work. Please try again."));
      }
    } finally {
      setBusy(false);
    }
  };

  const copy = {
    deactivate: { title: "Deactivate this member?", button: "Deactivate", color: "danger" as const, body: <>{name} will no longer be able to sign in. Their records stay, and you can reactivate them any time.</> },
    reactivate: { title: "Reactivate this member?", button: "Reactivate", color: "info" as const, body: <>{name} will be able to sign in again.</> },
    delete: { title: "Delete this member?", button: "Delete", color: "danger" as const, body: <>This permanently removes {name}. It only works for people with no course activity. Otherwise deactivate instead.</> },
  }[action];

  return (
    <CardBoxModal title={copy.title} buttonColor={copy.color} buttonLabel={busy ? "Working…" : copy.button} isActive={active} isDisabled={busy} onConfirm={() => run(action)} onCancel={onClose}>
      {error && <Notice kind="error">{error}</Notice>}
      {offerDeactivate && <Button label="Deactivate instead" color="white" onClick={() => run("deactivate")} disabled={busy} />}
      <p>{copy.body}</p>
    </CardBoxModal>
  );
}

// ───────────── reset password ─────────────

export function ResetPasswordDialog({ active, onClose, member }: { active: boolean; onClose: () => void; member: Member | null }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [temp, setTemp] = useState<string | null>(null);

  useEffect(() => {
    if (active) {
      setBusy(false);
      setError(null);
      setTemp(null);
    }
  }, [active, member]);

  if (!member) return null;

  if (temp) {
    return (
      <CardBoxModal title="New temporary password" buttonColor="info" buttonLabel="Done" isActive={active} onConfirm={onClose} onCancel={onClose} hideCancel>
        <p>{memberName(member)}’s old password no longer works.</p>
        <CopyBox label="Temporary password" value={temp} />
        <Notice kind="warning" className="mb-0">Shown once. Copy it now and pass it on securely. They must choose a new password when they sign in.</Notice>
      </CardBoxModal>
    );
  }

  const run = async () => {
    setBusy(true);
    setError(null);
    try {
      const r = await members.resetPassword(member.id);
      setTemp(r.temporary_password);
    } catch (e) {
      setError(friendly(e, "The password could not be reset."));
    } finally {
      setBusy(false);
    }
  };

  return (
    <CardBoxModal title="Reset password?" buttonColor="danger" buttonLabel={busy ? "Resetting…" : "Reset password"} isActive={active} isDisabled={busy} onConfirm={run} onCancel={onClose}>
      {error && <Notice kind="error">{error}</Notice>}
      <p>
        This replaces <strong>{memberName(member)}</strong>’s password with a temporary one that you will see once. Their current password stops working immediately.
      </p>
    </CardBoxModal>
  );
}

// ───────────── details ─────────────

export function DetailsDialog({ active, onClose, member }: { active: boolean; onClose: () => void; member: Member | null }) {
  if (!member) return null;
  const rows: [string, string][] = [
    ["Email", member.email],
    ["Role", roleLabel(member.role)],
    ["Status", member.is_active ? "Active" : "Inactive"],
    ["Member since", formatDateTime(member.created_at)],
    ["Last sign-in", member.last_login_at ? formatDateTime(member.last_login_at) : "Never"],
  ];
  return (
    <CardBoxModal title={memberName(member)} buttonColor="info" buttonLabel="Close" isActive={active} onConfirm={onClose} onCancel={onClose} hideCancel>
      <dl className="divide-y divide-gray-200">
        {rows.map(([k, v]) => (
          <div key={k} className="flex justify-between gap-4 py-2">
            <dt className="text-sm text-gray-700">{k}</dt>
            <dd className="text-right text-sm font-medium">{v}</dd>
          </div>
        ))}
      </dl>
    </CardBoxModal>
  );
}

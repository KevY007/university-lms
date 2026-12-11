"use client";

import React, { useCallback, useEffect, useState } from "react";
import Button from "../../_components/Button";
import EmptyState from "../../_components/EmptyState";
import { SkeletonRows } from "../../_components/Skeleton";
import CardBoxModal from "../../_components/CardBox/Modal";
import { CopyBox, Notice, SelectField, TextField } from "../../_components/Fields";
import { members, inviteItems, inviteLink } from "@/lib/tenancy";
import type { InviteOut, MemberRole } from "@/lib/tenancy";
import { ApiError } from "@/lib/api";
import { ROLE_OPTIONS, friendly } from "./MemberDialogs";
import { roleLabel } from "../../_lib/roles";
import { formatDate } from "../../_lib/dates";

const STATUS_LABEL: Record<InviteOut["status"], string> = {
  pending: "Waiting",
  accepted: "Accepted",
  revoked: "Withdrawn",
  expired: "Expired",
};

export function InviteDialog({ active, onClose, onChanged }: { active: boolean; onClose: () => void; onChanged: () => void }) {
  const [email, setEmail] = useState("");
  const [first, setFirst] = useState("");
  const [last, setLast] = useState("");
  const [role, setRole] = useState<MemberRole>("Student");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [link, setLink] = useState<{ email: string; url: string } | null>(null);

  useEffect(() => {
    if (active) {
      setEmail(""); setFirst(""); setLast(""); setRole("Student"); setError(null); setLink(null); setBusy(false);
    }
  }, [active]);

  const submit = async () => {
    if (!email.trim()) return setError("Enter the email of the person you’re inviting.");
    setBusy(true);
    setError(null);
    try {
      const r = await members.invites.create({ email: email.trim(), role, first_name: first.trim() || undefined, last_name: last.trim() || undefined });
      setLink({ email: r.invite.email, url: inviteLink(r.accept_path) });
      onChanged();
    } catch (e) {
      setError(friendly(e, "The invitation could not be created."));
    } finally {
      setBusy(false);
    }
  };

  if (link) {
    return (
      <CardBoxModal title="Invitation ready" buttonColor="info" buttonLabel="Done" isActive={active} onConfirm={onClose} onCancel={onClose} hideCancel>
        <p>Send this link to <strong>{link.email}</strong>. When they open it they choose a password and their account is created.</p>
        <CopyBox label="Invitation link" value={link.url} mono={false} />
        <Notice kind="warning" className="mb-0">UniLMS doesn’t email it for you, and this link is shown once. It works for 7 days and only once. You can withdraw it from the Invitations list.</Notice>
      </CardBoxModal>
    );
  }

  return (
    <CardBoxModal title="Invite someone" buttonColor="info" buttonLabel={busy ? "Creating…" : "Create invitation"} isActive={active} isDisabled={busy} onConfirm={submit} onCancel={onClose}>
      {error && <Notice kind="error">{error}</Notice>}
      <TextField label="Email" type="email" required value={email} onChange={setEmail} />
      <div className="grid gap-x-4 sm:grid-cols-2">
        <TextField label="First name" value={first} onChange={setFirst} />
        <TextField label="Last name" value={last} onChange={setLast} />
      </div>
      <SelectField label="Role" value={role} onChange={(v) => setRole(v as MemberRole)} options={ROLE_OPTIONS} />
    </CardBoxModal>
  );
}

export default function InvitesPanel({ refreshKey, onInvite }: { refreshKey: number; onInvite: () => void }) {
  const [items, setItems] = useState<InviteOut[]>([]);
  const [status, setStatus] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [revoking, setRevoking] = useState<InviteOut | null>(null);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      setItems(inviteItems(await members.invites.list(status || undefined)));
      setError(null);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Invitations could not be loaded.");
    } finally {
      setLoading(false);
    }
  }, [status]);

  useEffect(() => {
    load();
  }, [load, refreshKey]);

  const revoke = async () => {
    if (!revoking) return;
    setBusy(true);
    try {
      await members.invites.revoke(revoking.id);
      setRevoking(null);
      await load();
    } catch (e) {
      setError(friendly(e, "Could not withdraw the invitation."));
      setRevoking(null);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div>
      <div className="mb-4 flex flex-wrap items-end justify-between gap-3">
        <SelectField
          label="Show"
          value={status}
          onChange={setStatus}
          className="mb-0"
          options={[{ value: "", label: "All invitations" }, { value: "pending", label: "Waiting" }, { value: "accepted", label: "Accepted" }, { value: "revoked", label: "Withdrawn" }, { value: "expired", label: "Expired" }]}
        />
        <Button label="Invite someone" color="info" onClick={onInvite} />
      </div>
      {error && <Notice kind="error">{error}</Notice>}
      {loading ? (
        <SkeletonRows rows={3} />
      ) : items.length === 0 ? (
        <EmptyState title="No invitations here" action={<Button label="Invite someone" color="info" onClick={onInvite} />}>
          Invite a teacher or student by email. They open the link you send, choose a password, and they’re in.
        </EmptyState>
      ) : (
        <div className="overflow-hidden rounded-xl border border-gray-200 bg-white">
          <table>
            <thead>
              <tr>
                <th>Person</th>
                <th>Role</th>
                <th>Status</th>
                <th>Expires</th>
                <th><span className="sr-only">Actions</span></th>
              </tr>
            </thead>
            <tbody>
              {items.map((i) => (
                <tr key={i.id}>
                  <td data-label="Person">
                    <span className="font-medium">{`${i.first_name ?? ""} ${i.last_name ?? ""}`.trim() || i.email}</span>
                    {(i.first_name || i.last_name) && <span className="block text-sm text-gray-700">{i.email}</span>}
                  </td>
                  <td data-label="Role">{roleLabel(i.role)}</td>
                  <td data-label="Status">{STATUS_LABEL[i.status]}</td>
                  <td data-label="Expires">{i.status === "pending" ? formatDate(i.expires_at) : "—"}</td>
                  <td data-label="" className="lg:text-right">
                    {i.status === "pending" && <Button label="Withdraw" color="white" small onClick={() => setRevoking(i)} />}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <CardBoxModal title="Withdraw this invitation?" buttonColor="danger" buttonLabel={busy ? "Working…" : "Withdraw"} isActive={!!revoking} isDisabled={busy} onConfirm={revoke} onCancel={() => setRevoking(null)}>
        <p>The link sent to <strong>{revoking?.email}</strong> stops working. You can invite them again later.</p>
      </CardBoxModal>
    </div>
  );
}

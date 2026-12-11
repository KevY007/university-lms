"use client";

import RowMenu from "../_components/RowMenu";
import React, { useCallback, useEffect, useState } from "react";
import SectionMain from "../_components/Section/Main";
import SectionTitleLineWithButton from "../_components/Section/TitleLineWithButton";
import Button from "../_components/Button";
import EmptyState from "../_components/EmptyState";
import Tabs from "../_components/Tabs";
import { SkeletonRows } from "../_components/Skeleton";
import { Notice, SelectField, TextField } from "../_components/Fields";
import UserAvatar from "../dashboard/_components/UserAvatar";
import { ApiError, fetchUser } from "@/lib/api";
import type { User } from "@/lib/api";
import { members, memberName } from "@/lib/tenancy";
import type { Member, MemberQuery, MembersPage } from "@/lib/tenancy";
import { roleLabel } from "../_lib/roles";
import { relativeTime } from "../_lib/dates";
import { DetailsDialog, MemberFormDialog, ResetPasswordDialog, StatusDialog } from "./_components/MemberDialogs";
import InvitesPanel, { InviteDialog } from "./_components/InvitesPanel";
import ImportDialog from "./_components/ImportDialog";

const SIZE = 20;

type Dialog =
  | { kind: "create" }
  | { kind: "edit"; member: Member }
  | { kind: "details"; member: Member }
  | { kind: "status"; member: Member; action: "deactivate" | "reactivate" | "delete" }
  | { kind: "reset"; member: Member }
  | { kind: "invite" }
  | { kind: "import" }
  | null;

export default function MembersPage() {
  const [me, setMe] = useState<User | null>(null);
  const [tab, setTab] = useState("people");
  const [data, setData] = useState<MembersPage | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [search, setSearch] = useState("");
  const [query, setQuery] = useState<MemberQuery>({ page: 1, size: SIZE, status: "all", sort: "name", order: "asc", role: "" });
  const [dialog, setDialog] = useState<Dialog>(null);
  const [inviteRefresh, setInviteRefresh] = useState(0);

  useEffect(() => {
    fetchUser().then(setMe).catch(() => setMe(null));
  }, []);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      setData(await members.list(query));
      setError(null);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Members could not be loaded.");
    } finally {
      setLoading(false);
    }
  }, [query]);

  const isAdmin = !!me && me.role === "Admin" && !me.is_platform_admin;
  useEffect(() => {
    if (isAdmin) load();
  }, [isAdmin, load]);

  if (me && !isAdmin) {
    return (
      <SectionMain>
        <SectionTitleLineWithButton title="Members" main />
        <EmptyState title="Administrators only">This page manages accounts and is not available for your role.</EmptyState>
      </SectionMain>
    );
  }
  if (!me) {
    return (
      <SectionMain>
        <SectionTitleLineWithButton title="Members" main />
        <SkeletonRows rows={5} />
      </SectionMain>
    );
  }

  const update = (patch: Partial<MemberQuery>) => setQuery((q) => ({ ...q, page: 1, ...patch }));
  const pages = data ? Math.max(1, Math.ceil(data.total / SIZE)) : 1;
  const page = query.page ?? 1;
  const close = () => setDialog(null);
  const changed = () => {
    load();
    setInviteRefresh((n) => n + 1);
  };
  const filtered = !!(query.search || query.role || (query.status && query.status !== "all"));

  return (
    <SectionMain>
      <SectionTitleLineWithButton
        title="Members"
        description={data ? `${data.active_count} active${data.inactive_count ? ` · ${data.inactive_count} inactive` : ""}` : "People in your institution."}
        main
      >
        <Button label="Import CSV" color="white" onClick={() => setDialog({ kind: "import" })} />
        <Button label="Invite" color="white" onClick={() => setDialog({ kind: "invite" })} />
        <Button label="Add member" color="info" onClick={() => setDialog({ kind: "create" })} />
      </SectionTitleLineWithButton>

      <Tabs
        tabs={[
          { id: "people", label: "People" },
          { id: "invites", label: "Invitations" },
        ]}
        active={tab}
        onChange={setTab}
        ariaLabel="Members sections"
      />

      {tab === "invites" ? (
        <div role="tabpanel">
          <InvitesPanel refreshKey={inviteRefresh} onInvite={() => setDialog({ kind: "invite" })} />
        </div>
      ) : (
        <div role="tabpanel">
          <form
            role="search"
            className="mb-4 grid grid-cols-2 gap-x-3 gap-y-1 lg:flex lg:flex-wrap lg:items-end lg:gap-3"
            onSubmit={(e) => {
              e.preventDefault();
              update({ search: search.trim() });
            }}
          >
            <TextField label="Search name or email" type="search" value={search} onChange={setSearch} className="col-span-2 mb-0 lg:w-72" />
            <SelectField label="Role" value={query.role ?? ""} onChange={(v) => update({ role: v as MemberQuery["role"] })} className="mb-0" options={[{ value: "", label: "Everyone" }, { value: "student", label: "Students" }, { value: "teacher", label: "Teachers" }, { value: "admin", label: "Admins" }]} />
            <SelectField label="Status" value={query.status ?? "all"} onChange={(v) => update({ status: v as MemberQuery["status"] })} className="mb-0" options={[{ value: "all", label: "Active and inactive" }, { value: "active", label: "Active" }, { value: "inactive", label: "Inactive" }]} />
            <SelectField
              label="Sort by"
              value={`${query.sort}:${query.order}`}
              onChange={(v) => {
                const [sort, order] = v.split(":");
                update({ sort: sort as MemberQuery["sort"], order: order as MemberQuery["order"] });
              }}
              className="col-span-2 mb-0 sm:col-span-1"
              options={[
                { value: "name:asc", label: "Name, A to Z" },
                { value: "name:desc", label: "Name, Z to A" },
                { value: "created:desc", label: "Newest first" },
                { value: "last_login:desc", label: "Signed in recently" },
                { value: "role:asc", label: "Role" },
                { value: "email:asc", label: "Email" },
              ]}
            />
            <Button type="submit" label="Search" color="white" className="col-span-2 mt-2 sm:col-span-1 lg:mt-0" />
          </form>

          {error && <Notice kind="error">{error}</Notice>}

          {loading && !data ? (
            <SkeletonRows rows={6} />
          ) : data && data.items.length === 0 ? (
            <EmptyState
              title={filtered ? "No members match" : "No members yet"}
              action={!filtered ? <Button label="Add the first member" color="info" onClick={() => setDialog({ kind: "create" })} /> : undefined}
            >
              {filtered ? "Change the search or filters to see more." : "Add teachers and students one by one, invite them with a link, or import a CSV file."}
            </EmptyState>
          ) : (
            data && (
              <div className={`overflow-hidden rounded-xl border border-gray-200 bg-white ${loading ? "opacity-60" : ""}`} aria-busy={loading}>
                <table>
                  <thead>
                    <tr>
                      <th>Member</th>
                      <th>Role</th>
                      <th>Status</th>
                      <th>Last sign-in</th>
                      <th><span className="sr-only">Actions</span></th>
                    </tr>
                  </thead>
                  <tbody>
                    {data.items.map((m) => {
                      const self = m.id === me.id;
                      return (
                        <tr key={m.id}>
                          <td data-label="Member">
                            <div className="flex items-center gap-3 text-left">
                              <UserAvatar name={memberName(m)} size={32} />
                              <div>
                                <button type="button" onClick={() => setDialog({ kind: "details", member: m })} className="font-medium text-accent underline">
                                  {memberName(m)}
                                  {self && <span className="ml-1 font-normal text-gray-700">(you)</span>}
                                </button>
                                {memberName(m) !== m.email && <span className="block text-sm text-gray-700">{m.email}</span>}
                              </div>
                            </div>
                          </td>
                          <td data-label="Role">{roleLabel(m.role)}</td>
                          <td data-label="Status">
                            <span className="inline-flex items-center gap-2">
                              <span aria-hidden="true" className={`h-2.5 w-2.5 rounded-full ${m.is_active ? "bg-green-600" : "bg-gray-400"}`} />
                              {m.is_active ? "Active" : "Inactive"}
                            </span>
                          </td>
                          <td data-label="Last sign-in">{m.last_login_at ? relativeTime(m.last_login_at) : "Never"}</td>
                          <td data-label="" className="lg:text-right">
                            <div className="flex flex-wrap justify-end gap-2">
                              <Button label="Edit" color="white" small onClick={() => setDialog({ kind: "edit", member: m })} ariaLabel={`Edit ${memberName(m)}`} />
                              {!self && (
                                <RowMenu
                                  label={`More actions for ${memberName(m)}`}
                                  items={[
                                    { label: "Reset password", onSelect: () => setDialog({ kind: "reset", member: m }) },
                                    m.is_active
                                      ? { label: "Deactivate", onSelect: () => setDialog({ kind: "status", member: m, action: "deactivate" }) }
                                      : { label: "Reactivate", onSelect: () => setDialog({ kind: "status", member: m, action: "reactivate" }) },
                                    { label: "Delete", danger: true, onSelect: () => setDialog({ kind: "status", member: m, action: "delete" }) },
                                  ]}
                                />
                              )}
                            </div>
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            )
          )}

          {pages > 1 && (
            <nav className="mt-4 flex items-center justify-between" aria-label="Pages">
              <Button label="Previous" color="white" disabled={page <= 1} onClick={() => setQuery((q) => ({ ...q, page: page - 1 }))} />
              <span className="text-sm text-gray-700">Page {page} of {pages} · {data?.total} people</span>
              <Button label="Next" color="white" disabled={page >= pages} onClick={() => setQuery((q) => ({ ...q, page: page + 1 }))} />
            </nav>
          )}
        </div>
      )}

      <MemberFormDialog active={dialog?.kind === "create" || dialog?.kind === "edit"} member={dialog?.kind === "edit" ? dialog.member : null} selfId={me.id} onClose={close} onChanged={changed} />
      <DetailsDialog active={dialog?.kind === "details"} member={dialog?.kind === "details" ? dialog.member : null} onClose={close} />
      <StatusDialog active={dialog?.kind === "status"} member={dialog?.kind === "status" ? dialog.member : null} action={dialog?.kind === "status" ? dialog.action : "deactivate"} onClose={close} onChanged={changed} />
      <ResetPasswordDialog active={dialog?.kind === "reset"} member={dialog?.kind === "reset" ? dialog.member : null} onClose={close} />
      <InviteDialog active={dialog?.kind === "invite"} onClose={close} onChanged={changed} />
      <ImportDialog active={dialog?.kind === "import"} onClose={close} onChanged={changed} />
    </SectionMain>
  );
}

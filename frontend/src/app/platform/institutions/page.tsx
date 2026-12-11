"use client";

import { ADDON_LABELS } from "../../_lib/addons";
import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import SectionMain from "../../_components/Section/Main";
import SectionTitleLineWithButton from "../../_components/Section/TitleLineWithButton";
import Button from "../../_components/Button";
import EmptyState from "../../_components/EmptyState";
import { SkeletonRows } from "../../_components/Skeleton";
import CardBoxModal from "../../_components/CardBox/Modal";
import { CopyBox, Notice, SelectField, TextField } from "../../_components/Fields";
import { platform } from "@/lib/tenancy";
import type { CreateInstitutionResult, InstitutionWithStats } from "@/lib/tenancy";
import { ApiError } from "@/lib/api";
import { relativeTime } from "../../_lib/dates";
import { plural } from "../../_lib/schedule";

const SIZE = 15;

export default function InstitutionsPage() {
  const [items, setItems] = useState<InstitutionWithStats[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [search, setSearch] = useState("");
  const [query, setQuery] = useState("");
  const [status, setStatus] = useState<"" | "active" | "suspended">("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [creating, setCreating] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const r = await platform.listInstitutions({ search: query, status, page, size: SIZE });
      setItems(r.items);
      setTotal(r.total);
      setError(null);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "The institutions could not be loaded.");
    } finally {
      setLoading(false);
    }
  }, [query, status, page]);

  useEffect(() => {
    load();
  }, [load]);

  const pages = Math.max(1, Math.ceil(total / SIZE));

  return (
    <SectionMain>
      <SectionTitleLineWithButton title="Institutions" description={`${total} on this deployment.`} main>
        <Button label="New institution" color="info" onClick={() => setCreating(true)} />
      </SectionTitleLineWithButton>

      <form
        role="search"
        className="mb-4 flex flex-wrap items-end gap-3"
        onSubmit={(e) => {
          e.preventDefault();
          setPage(1);
          setQuery(search.trim());
        }}
      >
        <TextField label="Search by name or slug" type="search" value={search} onChange={setSearch} className="mb-0 w-full sm:w-72" />
        <SelectField
          label="Status"
          value={status}
          onChange={(v) => {
            setPage(1);
            setStatus(v as typeof status);
          }}
          options={[
            { value: "", label: "All" },
            { value: "active", label: "Active" },
            { value: "suspended", label: "Suspended" },
          ]}
          className="mb-0"
        />
        <Button type="submit" label="Search" color="white" />
      </form>

      {error && <Notice kind="error">{error}</Notice>}

      {loading ? (
        <SkeletonRows rows={5} />
      ) : items.length === 0 ? (
        <EmptyState
          title={query || status ? "No institutions match" : "No institutions yet"}
          action={!query && !status ? <Button label="New institution" color="info" onClick={() => setCreating(true)} /> : undefined}
        >
          {query || status ? "Change the search or filter to see more." : "Add one here, or turn on signup in Platform settings so schools can register themselves."}
        </EmptyState>
      ) : (
        <div className="overflow-hidden rounded-xl border border-gray-200 bg-white">
          <table>
            <thead>
              <tr>
                <th>Institution</th>
                <th>Plan</th>
                <th>Status</th>
                <th>People</th>
                <th>Courses</th>
                <th>AI, 30 days</th>
                <th>Last activity</th>
              </tr>
            </thead>
            <tbody>
              {items.map((i) => (
                <tr key={i.id}>
                  <td data-label="Institution">
                    <Link href={`/platform/institutions/${i.id}`} className="font-medium text-accent underline">
                      {i.name}
                    </Link>
                    <span className="block text-sm text-gray-700">/{i.slug}</span>
                    {(i.addons ?? []).length > 0 && (
                      <span className="mt-1 flex flex-wrap gap-1.5">
                        {(i.addons ?? []).map((k) => (
                          <span key={k} className="rounded border border-blue-200 bg-blue-50 px-1.5 py-0.5 text-xs font-medium text-blue-800">{ADDON_LABELS[k]?.label ?? k}</span>
                        ))}
                      </span>
                    )}
                  </td>
                  <td data-label="Plan" className="capitalize">{i.plan}</td>
                  <td data-label="Status">
                    <span className="inline-flex items-center gap-2">
                      <span aria-hidden="true" className={`h-2.5 w-2.5 rounded-full ${i.is_active ? "bg-green-600" : "bg-red-600"}`} />
                      {i.is_active ? "Active" : "Suspended"}
                    </span>
                  </td>
                  <td data-label="People">
                    {i.stats.users.total}
                    <span className="block text-xs text-gray-700">
                      {plural(i.stats.users.teachers, "teacher")} · {plural(i.stats.users.students, "student")}
                    </span>
                  </td>
                  <td data-label="Courses">{i.stats.courses}</td>
                  <td data-label="AI, 30 days">{i.stats.ai_calls_30d}</td>
                  <td data-label="Last activity">{relativeTime(i.stats.last_activity)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {pages > 1 && (
        <nav className="mt-4 flex items-center justify-between" aria-label="Pages">
          <Button label="Previous" color="white" disabled={page <= 1} onClick={() => setPage(page - 1)} />
          <span className="text-sm text-gray-700">Page {page} of {pages}</span>
          <Button label="Next" color="white" disabled={page >= pages} onClick={() => setPage(page + 1)} />
        </nav>
      )}

      <CreateInstitutionDialog
        active={creating}
        onClose={() => {
          setCreating(false);
          load();
        }}
      />
    </SectionMain>
  );
}

function CreateInstitutionDialog({ active, onClose }: { active: boolean; onClose: () => void }) {
  const [name, setName] = useState("");
  const [slug, setSlug] = useState("");
  const [contact, setContact] = useState("");
  const [plan, setPlan] = useState("free");
  const [adminEmail, setAdminEmail] = useState("");
  const [adminFirst, setAdminFirst] = useState("");
  const [adminLast, setAdminLast] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<CreateInstitutionResult | null>(null);

  const reset = () => {
    setName(""); setSlug(""); setContact(""); setPlan("free"); setAdminEmail(""); setAdminFirst(""); setAdminLast("");
    setError(null); setResult(null); setBusy(false);
  };
  const close = () => {
    const created = !!result;
    reset();
    if (created) onClose();
    else onClose();
  };

  const submit = async () => {
    if (!name.trim() || !adminEmail.trim()) return setError("Enter the institution’s name and its first administrator’s email.");
    setBusy(true);
    setError(null);
    try {
      const r = await platform.createInstitution({
        name: name.trim(),
        slug: slug.trim() || undefined,
        contact_email: contact.trim() || undefined,
        plan,
        admin: { email: adminEmail.trim(), first_name: adminFirst.trim() || undefined, last_name: adminLast.trim() || undefined },
      });
      setResult(r);
    } catch (e) {
      if (e instanceof ApiError && e.status === 409) setError("That slug or administrator email is already in use. Change it and try again.");
      else setError(e instanceof ApiError ? e.message : "The institution could not be created.");
    } finally {
      setBusy(false);
    }
  };

  if (result) {
    return (
      <CardBoxModal title="Institution created" buttonColor="info" buttonLabel="Done" isActive={active} onConfirm={close} onCancel={close} hideCancel>
        <p>
          <strong>{result.institution.name}</strong> is ready. Its administrator signs in at{" "}
          <code className="rounded bg-gray-100 px-1">/i/{result.institution.slug}</code> with the email below.
        </p>
        <CopyBox label="Administrator email" value={result.admin.email} mono={false} />
        {result.admin.temp_password ? (
          <>
            <CopyBox label="Temporary password" value={result.admin.temp_password} />
            <Notice kind="warning" className="mb-0">
              This password is shown once and is not stored anywhere you can read it later. Copy it now and pass it on securely. They will be asked to choose their own at first sign-in.
            </Notice>
          </>
        ) : (
          <Notice kind="info" className="mb-0">No temporary password was generated.</Notice>
        )}
      </CardBoxModal>
    );
  }

  return (
    <CardBoxModal title="New institution" buttonColor="info" buttonLabel={busy ? "Creating…" : "Create institution"} isActive={active} isDisabled={busy} onConfirm={submit} onCancel={close}>
      {error && <Notice kind="error">{error}</Notice>}
      <TextField label="Institution name" required value={name} onChange={setName} />
      <div className="grid gap-x-4 sm:grid-cols-2">
        <TextField label="Web address name (slug)" value={slug} onChange={setSlug} help="Optional. Letters, numbers and hyphens. Made from the name if empty." />
        <SelectField label="Plan" value={plan} onChange={setPlan} options={[{ value: "free", label: "Free" }, { value: "pilot", label: "Pilot" }, { value: "standard", label: "Standard" }]} />
      </div>
      <TextField label="Contact email" type="email" value={contact} onChange={setContact} />
      <h3 className="mt-2 mb-2 text-lg font-semibold">First administrator</h3>
      <TextField label="Email" type="email" required value={adminEmail} onChange={setAdminEmail} />
      <div className="grid gap-x-4 sm:grid-cols-2">
        <TextField label="First name" value={adminFirst} onChange={setAdminFirst} />
        <TextField label="Last name" value={adminLast} onChange={setAdminLast} />
      </div>
      <p className="text-sm text-gray-700">A temporary password is generated and shown once after you create it.</p>
    </CardBoxModal>
  );
}

"use client";

import React, { useCallback, useEffect, useState } from "react";
import SectionMain from "../../_components/Section/Main";
import SectionTitleLineWithButton from "../../_components/Section/TitleLineWithButton";
import Button from "../../_components/Button";
import EmptyState from "../../_components/EmptyState";
import { SkeletonRows } from "../../_components/Skeleton";
import { Notice, SelectField, TextField } from "../../_components/Fields";
import { platform } from "@/lib/tenancy";
import type { PlatformAuditEntry } from "@/lib/tenancy";
import { ApiError } from "@/lib/api";
import { formatDateTime } from "../../_lib/dates";

const SIZE = 25;

export default function PlatformAuditLogPage() {
  const [items, setItems] = useState<PlatformAuditEntry[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [actionInput, setActionInput] = useState("");
  const [action, setAction] = useState("");
  const [institutionId, setInstitutionId] = useState("");
  const [institutions, setInstitutions] = useState<{ id: number; name: string }[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [open, setOpen] = useState<number | null>(null);

  useEffect(() => {
    platform.listInstitutions({ page: 1, size: 100 }).then((r) => setInstitutions(r.items.map((i) => ({ id: i.id, name: i.name })))).catch(() => undefined);
  }, []);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const r = await platform.auditLogs({ page, size: SIZE, action: action || undefined, institution_id: institutionId ? Number(institutionId) : "" });
      setItems(r.items);
      setTotal(r.total);
      setError(null);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "The audit log could not be loaded.");
    } finally {
      setLoading(false);
    }
  }, [page, action, institutionId]);

  useEffect(() => {
    load();
  }, [load]);

  const pages = Math.max(1, Math.ceil(total / SIZE));

  return (
    <SectionMain>
      <SectionTitleLineWithButton title="Audit log" description="Platform-level actions: institutions created, suspended, entered or deleted, and settings changed." main />
      <form
        className="mb-4 flex flex-wrap items-end gap-3"
        onSubmit={(e) => {
          e.preventDefault();
          setPage(1);
          setAction(actionInput.trim());
        }}
      >
        <TextField label="Action contains" value={actionInput} onChange={setActionInput} className="mb-0 w-full sm:w-56" placeholder="e.g. SUSPEND" />
        <SelectField
          label="Institution"
          value={institutionId}
          onChange={(v) => {
            setPage(1);
            setInstitutionId(v);
          }}
          options={[{ value: "", label: "All" }, ...institutions.map((i) => ({ value: String(i.id), label: i.name }))]}
          className="mb-0"
        />
        <Button type="submit" label="Apply" color="white" />
      </form>
      {error && <Notice kind="error">{error}</Notice>}
      {loading ? (
        <SkeletonRows rows={6} />
      ) : items.length === 0 ? (
        <EmptyState title="No entries match">Change or clear the filters to see more.</EmptyState>
      ) : (
        <div className="overflow-hidden rounded-xl border border-gray-200 bg-white">
          <table>
            <thead>
              <tr>
                <th>When</th>
                <th>Who</th>
                <th>Action</th>
                <th>Target</th>
                <th>Details</th>
              </tr>
            </thead>
            <tbody>
              {items.map((e) => (
                <tr key={e.id}>
                  <td data-label="When" className="whitespace-nowrap">{formatDateTime(e.created_at)}</td>
                  <td data-label="Who">{e.user_email ?? "—"}</td>
                  <td data-label="Action"><span className="font-medium">{e.action}</span></td>
                  <td data-label="Target">
                    {e.resource_type ?? "—"}
                    {e.resource_name ? <span className="block text-sm text-gray-700">{e.resource_name}</span> : null}
                  </td>
                  <td data-label="Details">
                    {e.details ? (
                      <>
                        <button type="button" className="text-sm font-medium text-accent underline" aria-expanded={open === e.id} onClick={() => setOpen(open === e.id ? null : e.id)}>
                          {open === e.id ? "Hide details" : "Show details"}
                        </button>
                        {open === e.id && <pre className="mt-2 max-w-md overflow-x-auto rounded bg-gray-100 p-2 text-xs whitespace-pre-wrap">{JSON.stringify(e.details, null, 2)}</pre>}
                      </>
                    ) : (
                      "—"
                    )}
                  </td>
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
    </SectionMain>
  );
}

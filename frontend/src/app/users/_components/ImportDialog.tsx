"use client";

import React, { useEffect, useRef, useState } from "react";
import CardBoxModal from "../../_components/CardBox/Modal";
import Button from "../../_components/Button";
import { Notice } from "../../_components/Fields";
import { members, saveBlob } from "@/lib/tenancy";
import type { ImportResult } from "@/lib/tenancy";
import { ApiError } from "@/lib/api";
import { friendly } from "./MemberDialogs";

const TEMPLATE = "email,first_name,last_name,role,courses\nada.lovelace@example.edu,Ada,Lovelace,student,Mathematics 101;Physics 101\ngrace.hopper@example.edu,Grace,Hopper,teacher,\n";

const STATUS_TEXT = { created: "Will be added", skipped: "Skipped", error: "Problem" } as const;
const DONE_TEXT = { created: "Added", skipped: "Skipped", error: "Problem" } as const;

function csvCell(v: string | number | null | undefined): string {
  let s = String(v ?? "");
  if (/^[=+\-@]/.test(s)) s = `'${s}`;
  return /[",\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
}

export default function ImportDialog({ active, onClose, onChanged }: { active: boolean; onClose: () => void; onChanged: () => void }) {
  const [file, setFile] = useState<File | null>(null);
  const [preview, setPreview] = useState<ImportResult | null>(null);
  const [done, setDone] = useState<ImportResult | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const input = useRef<HTMLInputElement>(null);

  useEffect(() => {
    if (active) {
      setFile(null); setPreview(null); setDone(null); setBusy(false); setError(null);
    }
  }, [active]);

  const run = async (dry: boolean) => {
    if (!file) return;
    setBusy(true);
    setError(null);
    try {
      const r = await members.import(file, dry);
      if (dry) setPreview(r);
      else {
        setDone(r);
        onChanged();
      }
    } catch (e) {
      if (e instanceof ApiError && e.status === 413) setError("That file is too large. Keep it under 1 MB and 1000 rows.");
      else if (e instanceof ApiError && e.status === 422) setError(`The file can’t be read: ${e.message}`);
      else setError(friendly(e, "The import failed."));
    } finally {
      setBusy(false);
    }
  };

  const downloadTemplate = () => saveBlob(new Blob([TEMPLATE], { type: "text/csv" }), "members-template.csv");
  const downloadResults = (r: ImportResult) => {
    const lines = ["row,email,result,problems,courses_enrolled,temporary_password"];
    for (const x of r.rows) lines.push([x.row, x.email, x.status, x.errors.join("; "), x.enrolled.join("; "), x.temporary_password ?? ""].map(csvCell).join(","));
    saveBlob(new Blob([lines.join("\n")], { type: "text/csv" }), "import-results.csv");
  };

  const table = (r: ImportResult, text: typeof STATUS_TEXT | typeof DONE_TEXT, showPasswords: boolean) => (
    <div className="max-h-72 overflow-auto rounded-lg border border-gray-200">
      <table>
        <thead>
          <tr>
            <th>Row</th>
            <th>Email</th>
            <th>Result</th>
            {showPasswords && <th>Temporary password</th>}
          </tr>
        </thead>
        <tbody>
          {r.rows.map((x) => (
            <tr key={x.row}>
              <td data-label="Row">{x.row}</td>
              <td data-label="Email">{x.email || "—"}</td>
              <td data-label="Result">
                <span className={x.status === "error" ? "font-medium text-red-700" : x.status === "created" ? "font-medium text-green-700" : "text-gray-700"}>{text[x.status]}</span>
                {x.errors.length > 0 && <span className="block text-sm text-red-700">{x.errors.join(" ")}</span>}
                {x.enrolled.length > 0 && <span className="block text-sm text-gray-700">Enrolled in {x.enrolled.join(", ")}</span>}
              </td>
              {showPasswords && <td data-label="Temporary password" className="font-mono text-sm">{x.temporary_password ?? "—"}</td>}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );

  if (done) {
    return (
      <CardBoxModal title="Import finished" size="large" buttonColor="info" buttonLabel="Done" isActive={active} onConfirm={onClose} onCancel={onClose} hideCancel>
        <p>
          <strong>{done.created}</strong> added · <strong>{done.skipped}</strong> skipped · <strong>{done.errors}</strong> with problems.
        </p>
        {done.rows.some((x) => x.temporary_password) && (
          <Notice kind="warning">Temporary passwords are shown once, here and in the results file. Save the results file now and pass the passwords on securely; each person must choose their own at first sign-in.</Notice>
        )}
        {table(done, DONE_TEXT, done.rows.some((x) => x.temporary_password))}
        <Button label="Download results (CSV)" color="white" onClick={() => downloadResults(done)} />
      </CardBoxModal>
    );
  }

  const canImport = !!preview && preview.errors === 0 && preview.created > 0;
  return (
    <CardBoxModal
      title="Import members from a CSV file"
      size="large"
      buttonColor="info"
      buttonLabel={busy ? "Working…" : preview ? `Add ${preview.created} member${preview.created === 1 ? "" : "s"}` : "Check the file"}
      isActive={active}
      isDisabled={busy || !file || (!!preview && !canImport)}
      onConfirm={() => run(!preview)}
      onCancel={onClose}
    >
      {error && <Notice kind="error">{error}</Notice>}
      {!preview ? (
        <>
          <p>
            Add many people at once. The file needs an <code className="rounded bg-gray-100 px-1">email</code> column and may have{" "}
            <code className="rounded bg-gray-100 px-1">first_name</code>, <code className="rounded bg-gray-100 px-1">last_name</code>,{" "}
            <code className="rounded bg-gray-100 px-1">role</code> (student, teacher or admin) and <code className="rounded bg-gray-100 px-1">courses</code> (names separated by semicolons). Up to 1000 rows.
          </p>
          <Button label="Download a template" color="white" onClick={downloadTemplate} />
          <div className="mt-2">
            <label htmlFor="import-file" className="mb-1 block text-sm font-medium">CSV file</label>
            <input
              ref={input}
              id="import-file"
              type="file"
              accept=".csv,text/csv"
              onChange={(e) => {
                setFile(e.target.files?.[0] ?? null);
                setError(null);
              }}
              className="block min-h-11 w-full rounded-md border border-gray-400 bg-white p-2 text-sm"
            />
          </div>
          <p className="text-sm text-gray-700">First we check the file and show you what would happen. Nothing is added until you confirm.</p>
        </>
      ) : (
        <>
          <p>
            <strong>{preview.total_rows}</strong> rows checked: <strong>{preview.created}</strong> would be added, <strong>{preview.skipped}</strong> skipped, <strong>{preview.errors}</strong> with problems.
          </p>
          {preview.errors > 0 ? (
            <Notice kind="error">Fix the rows with problems in your file, then choose it again. Nothing has been added.</Notice>
          ) : preview.created === 0 ? (
            <Notice kind="info">Nothing new to add. Everyone in the file already has an account.</Notice>
          ) : (
            <Notice kind="success">Looks good. Check the list, then confirm.</Notice>
          )}
          {table(preview, STATUS_TEXT, false)}
          <Button label="Choose a different file" color="white" onClick={() => { setPreview(null); setFile(null); if (input.current) input.current.value = ""; }} />
        </>
      )}
    </CardBoxModal>
  );
}

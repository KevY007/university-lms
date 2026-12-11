"use client";

import React, { Suspense, useState } from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import AuthCard from "../_components/AuthCard";
import { Notice, TextField } from "../_components/Fields";
import { ApiError } from "@/lib/api";
import { acceptInvite } from "@/lib/tenancy";

function AcceptInner() {
  const router = useRouter();
  const token = useSearchParams().get("token") ?? "";
  const [firstName, setFirstName] = useState("");
  const [lastName, setLastName] = useState("");
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  if (!token) {
    return (
      <AuthCard title="This invitation link is incomplete" footer={<Link href="/login" className="font-medium text-accent underline">Go to sign in</Link>}>
        <p className="text-sm text-gray-700">Open the full link you were sent, or ask your administrator for a new invitation.</p>
      </AuthCard>
    );
  }

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (password.length < 8) return setError("Use at least 8 characters for your password.");
    if (password !== confirm) return setError("The two passwords don’t match.");
    setError(null);
    setBusy(true);
    try {
      await acceptInvite({ token, password, first_name: firstName.trim() || undefined, last_name: lastName.trim() || undefined });
      router.push("/dashboard");
    } catch (err) {
      if (err instanceof ApiError && err.status === 400) setError("This invitation is no longer valid. It may have been used, withdrawn or expired. Ask your administrator for a new one.");
      else if (err instanceof ApiError && err.status === 409) setError("An account with this email already exists. Try signing in instead.");
      else setError(err instanceof ApiError ? err.message : "We could not accept the invitation. Please try again.");
      setBusy(false);
    }
  };

  return (
    <AuthCard title="Accept your invitation" intro="Choose a password to finish setting up your account.">
      {error && <Notice kind="error">{error}</Notice>}
      <form onSubmit={submit}>
        <div className="grid gap-x-3 sm:grid-cols-2">
          <TextField label="First name" value={firstName} onChange={setFirstName} autoComplete="given-name" />
          <TextField label="Last name" value={lastName} onChange={setLastName} autoComplete="family-name" />
        </div>
        <TextField label="Password" type="password" required value={password} onChange={setPassword} autoComplete="new-password" help="At least 8 characters." />
        <TextField label="Confirm password" type="password" required value={confirm} onChange={setConfirm} autoComplete="new-password" />
        <button type="submit" disabled={busy} className="mt-2 min-h-11 w-full rounded-md bg-blue-600 px-6 py-2.5 font-semibold text-white hover:bg-blue-700 disabled:cursor-not-allowed disabled:opacity-70">
          {busy ? "Saving…" : "Create my account"}
        </button>
      </form>
    </AuthCard>
  );
}

export default function AcceptInvitePage() {
  return (
    <Suspense fallback={null}>
      <AcceptInner />
    </Suspense>
  );
}

"use client";

import React, { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import AuthCard from "../_components/AuthCard";
import { Notice, SelectField, TextField } from "../_components/Fields";
import { ApiError } from "@/lib/api";
import { getPublicConfig, registerInstitution } from "@/lib/tenancy";

export default function SignupPage() {
  const router = useRouter();
  const [enabled, setEnabled] = useState<boolean | null>(null);
  const [institutionName, setInstitutionName] = useState("");
  const [firstName, setFirstName] = useState("");
  const [lastName, setLastName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [timezone, setTimezone] = useState("UTC");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const zones = useMemo(() => {
    try {
      const list = (Intl as unknown as { supportedValuesOf?: (k: string) => string[] }).supportedValuesOf?.("timeZone") ?? [];
      return list.length ? ["UTC", ...list.filter((z) => z !== "UTC")] : ["UTC"];
    } catch {
      return ["UTC"];
    }
  }, []);

  useEffect(() => {
    getPublicConfig()
      .then((c) => setEnabled(c.signup_enabled))
      .catch(() => setEnabled(false));
    try {
      const tz = Intl.DateTimeFormat().resolvedOptions().timeZone;
      if (tz) setTimezone(tz);
    } catch {
      /* keep UTC */
    }
  }, []);

  const passwordProblem =
    password && password.length < 8 ? "Use at least 8 characters." : confirm && confirm !== password ? "The two passwords don’t match." : null;

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (passwordProblem || !password || !confirm) {
      setError(passwordProblem ?? "Enter and confirm a password.");
      return;
    }
    setError(null);
    setBusy(true);
    try {
      await registerInstitution({
        institution_name: institutionName.trim(),
        admin_email: email.trim(),
        admin_password: password,
        admin_first_name: firstName.trim() || undefined,
        admin_last_name: lastName.trim() || undefined,
        timezone,
      });
      router.push("/dashboard");
    } catch (err) {
      if (err instanceof ApiError && err.status === 409) setError("That email is already used by another account. Sign in instead, or use a different email.");
      else if (err instanceof ApiError && err.status === 403) setError("Registration is closed right now. Ask the platform owner to add your institution.");
      else if (err instanceof ApiError && err.status === 429) setError("Too many attempts from this network. Please wait a while and try again.");
      else setError(err instanceof ApiError ? err.message : "We could not create your institution. Please try again.");
      setBusy(false);
    }
  };

  if (enabled === null) return null;

  if (!enabled) {
    return (
      <AuthCard
        title="Registration is closed"
        footer={
          <Link href="/login" className="font-medium text-accent underline">
            Back to sign in
          </Link>
        }
      >
        <p className="text-sm text-gray-700">
          New institutions are added by invitation at the moment. If you already have an account, sign in. Otherwise ask the person who runs this service to set your institution up.
        </p>
      </AuthCard>
    );
  }

  return (
    <AuthCard
      title="Register your institution"
      intro="You become its first administrator. You can add teachers and students once you’re in."
      footer={
        <p>
          Already registered?{" "}
          <Link href="/login" className="font-medium text-accent underline">
            Sign in
          </Link>
        </p>
      }
    >
      {error && <Notice kind="error">{error}</Notice>}
      <form onSubmit={submit}>
        <TextField label="Institution name" required value={institutionName} onChange={setInstitutionName} autoComplete="organization" />
        <div className="grid gap-x-3 sm:grid-cols-2">
          <TextField label="Your first name" value={firstName} onChange={setFirstName} autoComplete="given-name" />
          <TextField label="Your last name" value={lastName} onChange={setLastName} autoComplete="family-name" />
        </div>
        <TextField label="Your email" type="email" required value={email} onChange={setEmail} autoComplete="email" help="This becomes your sign-in." />
        <TextField label="Password" type="password" required value={password} onChange={setPassword} autoComplete="new-password" help="At least 8 characters." />
        <TextField
          label="Confirm password"
          type="password"
          required
          value={confirm}
          onChange={setConfirm}
          autoComplete="new-password"
          error={confirm && confirm !== password ? "The two passwords don’t match." : null}
        />
        <SelectField
          label="Time zone"
          value={timezone}
          onChange={setTimezone}
          options={zones.map((z) => ({ value: z, label: z }))}
          help="Used for deadlines and the timetable."
        />
        <button
          type="submit"
          disabled={busy}
          className="mt-2 min-h-11 w-full rounded-md bg-blue-600 px-6 py-2.5 font-semibold text-white hover:bg-blue-700 disabled:cursor-not-allowed disabled:opacity-70"
        >
          {busy ? "Creating…" : "Create institution"}
        </button>
      </form>
    </AuthCard>
  );
}

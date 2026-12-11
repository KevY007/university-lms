"use client";

import React, { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import AuthCard from "../_components/AuthCard";
import { Notice, TextField } from "../_components/Fields";
import { ApiError, fetchUser, isAuthenticated, logout } from "@/lib/api";
import type { User } from "@/lib/api";
import { changePassword } from "@/lib/tenancy";
import { homePathFor } from "../_lib/session";

export default function ForcedPasswordChangePage() {
  const router = useRouter();
  const [user, setUser] = useState<User | null>(null);
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [confirm, setConfirm] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (!isAuthenticated()) {
      router.replace("/login");
      return;
    }
    fetchUser()
      .then((u) => {
        if (!u.must_change_password) router.replace(homePathFor(u));
        else setUser(u);
      })
      .catch(() => router.replace("/login"));
  }, [router]);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (next.length < 8) return setError("Use at least 8 characters for the new password.");
    if (next === current) return setError("The new password must be different from the temporary one.");
    if (next !== confirm) return setError("The two new passwords don’t match.");
    setError(null);
    setBusy(true);
    try {
      await changePassword(current, next);
      router.replace(user ? homePathFor(user) : "/dashboard");
    } catch (err) {
      if (err instanceof ApiError && err.status === 400) setError("The current password is not right. Use the temporary password you were given.");
      else setError(err instanceof ApiError ? err.message : "We could not change the password. Please try again.");
      setBusy(false);
    }
  };

  if (!user) return null;

  return (
    <AuthCard
      title="Choose a new password"
      intro="Your administrator gave you a temporary password. Replace it with one only you know before you continue."
      footer={
        <button
          type="button"
          onClick={() => {
            logout();
            router.replace("/login");
          }}
          className="font-medium text-accent underline"
        >
          Sign out instead
        </button>
      }
    >
      {error && <Notice kind="error">{error}</Notice>}
      <form onSubmit={submit}>
        <TextField label="Temporary password" type="password" required value={current} onChange={setCurrent} autoComplete="current-password" />
        <TextField label="New password" type="password" required value={next} onChange={setNext} autoComplete="new-password" help="At least 8 characters." />
        <TextField label="Confirm new password" type="password" required value={confirm} onChange={setConfirm} autoComplete="new-password" />
        <button type="submit" disabled={busy} className="mt-2 min-h-11 w-full rounded-md bg-blue-600 px-6 py-2.5 font-semibold text-white hover:bg-blue-700 disabled:cursor-not-allowed disabled:opacity-70">
          {busy ? "Saving…" : "Save and continue"}
        </button>
      </form>
    </AuthCard>
  );
}

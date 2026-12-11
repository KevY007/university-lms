"use client";

import React, { Suspense, useEffect, useState } from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import AuthCard, { AuthBrand } from "../../_components/AuthCard";
import { Notice, TextField } from "../../_components/Fields";
import { login, ApiError, isAuthenticated } from "@/lib/api";
import { getPublicConfig, getPublicInstitution, logoSrc } from "@/lib/tenancy";
import { takeLoginNotice } from "../../_lib/session";

function LoginInner({ slug: slugProp }: { slug?: string }) {
  const router = useRouter();
  const params = useSearchParams();
  const slug = slugProp ?? params.get("institution") ?? undefined;

  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [brand, setBrand] = useState<AuthBrand>(null);
  const [unknownSlug, setUnknownSlug] = useState(false);
  const [signupEnabled, setSignupEnabled] = useState(false);

  useEffect(() => {
    setNotice(takeLoginNotice());
    getPublicConfig().then((c) => setSignupEnabled(c.signup_enabled)).catch(() => undefined);
  }, []);

  useEffect(() => {
    if (!slug) {
      setBrand(null);
      return;
    }
    getPublicInstitution(slug)
      .then((i) => {
        setBrand({ name: i.name, logoUrl: logoSrc(i.logo_url) });
        setUnknownSlug(false);
      })
      .catch(() => {
        setBrand(null);
        setUnknownSlug(true);
      });
  }, [slug]);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setBusy(true);
    try {
      const r = await login({ username: email.trim(), password }, slug);
      if (r.must_change_password) router.push("/change-password");
      else router.push(r.is_platform_admin ? "/platform" : "/dashboard");
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) setError("The email or password is not right. Check both and try again.");
      else if (err instanceof ApiError && err.status === 403) setError(err.message);
      else setError("We could not sign you in just now. Please try again in a moment.");
      setBusy(false);
    }
  };

  return (
    <AuthCard
      title="Sign in"
      intro={brand ? "Use the account your institution gave you." : "Sign in to your institution’s workspace."}
      brand={brand}
      footer={
        signupEnabled ? (
          <p>
            Running a school or academy?{" "}
            <Link href="/signup" className="font-medium text-accent underline">
              Register your institution
            </Link>
          </p>
        ) : null
      }
    >
      {unknownSlug && (
        <Notice kind="warning">We couldn’t find an institution called “{slug}”. You can still sign in below.</Notice>
      )}
      {notice && <Notice kind="warning">{notice}</Notice>}
      {error && <Notice kind="error">{error}</Notice>}
      <form onSubmit={submit} noValidate={false}>
        <TextField label="Email" type="email" autoComplete="username" required value={email} onChange={setEmail} />
        <TextField
          label="Password"
          type="password"
          autoComplete="current-password"
          required
          value={password}
          onChange={setPassword}
        />
        <button
          type="submit"
          disabled={busy}
          className="mt-2 min-h-11 w-full rounded-md bg-blue-600 px-6 py-2.5 font-semibold text-white transition-colors duration-150 hover:bg-blue-700 disabled:cursor-not-allowed disabled:opacity-70"
        >
          {busy ? "Signing in…" : "Sign in"}
        </button>
      </form>
    </AuthCard>
  );
}

export default function LoginScreen({ slug }: { slug?: string }) {
  // Already signed in? Go straight to the app.
  const router = useRouter();
  useEffect(() => {
    if (isAuthenticated()) router.replace("/dashboard");
  }, [router]);
  return (
    <Suspense fallback={null}>
      <LoginInner slug={slug} />
    </Suspense>
  );
}

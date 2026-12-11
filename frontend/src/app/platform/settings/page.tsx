"use client";

import React, { useEffect, useState } from "react";
import SectionMain from "../../_components/Section/Main";
import SectionTitleLineWithButton from "../../_components/Section/TitleLineWithButton";
import Button from "../../_components/Button";
import { SkeletonRows } from "../../_components/Skeleton";
import { FormSection, Notice, SwitchField } from "../../_components/Fields";
import { platform } from "@/lib/tenancy";
import { ApiError } from "@/lib/api";

export default function PlatformSettingsPage() {
  const [saved, setSaved] = useState<boolean | null>(null);
  const [signup, setSignup] = useState(false);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<{ kind: "success" | "error"; text: string } | null>(null);

  useEffect(() => {
    platform
      .getSettings()
      .then((s) => {
        setSaved(s.signup_enabled);
        setSignup(s.signup_enabled);
      })
      .catch((e) => setMsg({ kind: "error", text: e instanceof ApiError ? e.message : "Settings could not be loaded." }));
  }, []);

  const save = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setMsg(null);
    try {
      const s = await platform.updateSettings({ signup_enabled: signup });
      setSaved(s.signup_enabled);
      setMsg({ kind: "success", text: "Saved." });
    } catch (err) {
      setMsg({ kind: "error", text: err instanceof ApiError ? err.message : "Could not save." });
    } finally {
      setBusy(false);
    }
  };

  return (
    <SectionMain>
      <SectionTitleLineWithButton title="Platform settings" description="Rules for the whole deployment." main />
      {saved === null && !msg ? (
        <SkeletonRows rows={2} />
      ) : (
        <form onSubmit={save}>
          {msg && <Notice kind={msg.kind}>{msg.text}</Notice>}
          <FormSection title="Institution signup" description="Whether schools can create their own institution from the sign-in page.">
            <SwitchField
              label="Allow institutions to register themselves"
              checked={signup}
              onChange={setSignup}
              help="When on, anyone can create an institution and becomes its administrator. When off, only you can add institutions."
            />
            <Button type="submit" label={busy ? "Saving…" : "Save settings"} color="info" disabled={busy || signup === saved} />
          </FormSection>
        </form>
      )}
    </SectionMain>
  );
}

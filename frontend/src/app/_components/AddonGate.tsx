"use client";

import React, { ReactNode } from "react";
import SectionMain from "./Section/Main";
import EmptyState from "./EmptyState";
import { PageSkeleton } from "./Skeleton";
import { ADDON_LABELS, useAddons } from "../_lib/addons";
import type { User } from "@/lib/api";

type Role = User["role"];

type Props = {
  addon: string;
  /** Roles allowed on the page; others see a plain "not available for your role" message. */
  roles?: Role[];
  children: (user: User) => ReactNode;
};

/** Shows its content only when the institution has the add-on, and a friendly message otherwise. */
export default function AddonGate({ addon, roles, children }: Props) {
  const { user, loading, has } = useAddons();
  const label = ADDON_LABELS[addon]?.label ?? "This feature";

  if (loading) return <SectionMain><PageSkeleton /></SectionMain>;
  if (!user) return null;

  if (!has(addon)) {
    return (
      <SectionMain>
        <h1 className="mb-4 text-3xl font-semibold">{label}</h1>
        <EmptyState title={`${label} isn't enabled for your institution`}>
          It&rsquo;s an optional add-on managed by the platform administrator. Ask them to switch it on if you need it.
        </EmptyState>
      </SectionMain>
    );
  }
  if (roles && !roles.includes(user.role)) {
    return (
      <SectionMain>
        <h1 className="mb-4 text-3xl font-semibold">{label}</h1>
        <EmptyState title="Not available for your role">This page is for {roles.map((r) => (r === "Faculty" ? "teachers" : r.toLowerCase() + "s")).join(" and ")}.</EmptyState>
      </SectionMain>
    );
  }
  return <>{children(user)}</>;
}

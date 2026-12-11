"use client";

import React, { ReactNode } from "react";
import AppShell from "../_components/AppShell";

export default function PlatformLayout({ children }: { children: ReactNode }) {
  return <AppShell area="platform">{children}</AppShell>;
}

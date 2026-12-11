"use client";

import React, { ReactNode } from "react";
import AppShell from "../_components/AppShell";

export default function LayoutAuthenticated({ children }: { children: ReactNode }) {
  return <AppShell showChatWidget>{children}</AppShell>;
}

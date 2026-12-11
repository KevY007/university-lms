"use client";

import React, { ReactNode } from "react";
import { usePathname } from "next/navigation";
import AppShell from "../_components/AppShell";

export default function CoursesLayout({ children }: { children: ReactNode }) {
  const pathname = usePathname();
  const isChatroom = pathname?.endsWith("/chatroom");
  return <AppShell showFooter={!isChatroom}>{children}</AppShell>;
}

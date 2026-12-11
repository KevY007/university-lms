import React, { ReactNode } from "react";

type Props = {
  name: string;
  /** Kept for call-site compatibility; the avatar is always initials on kraft paper. */
  variant?: string;
  size?: number;
  className?: string;
  children?: ReactNode;
};

function initials(name: string): string {
  const parts = name.trim().split(/\s+/).filter(Boolean);
  if (parts.length === 0) return "?";
  const first = parts[0][0] ?? "";
  const last = parts.length > 1 ? parts[parts.length - 1][0] : "";
  return (first + last).toUpperCase();
}

export default function UserAvatar({ name, size = 40, className = "", children }: Props) {
  return (
    <div className={className}>
      <div
        aria-hidden="true"
        className="flex items-center justify-center rounded-full border border-kraft-deep bg-kraft font-semibold text-ink select-none"
        style={{ width: size, height: size, fontSize: Math.max(11, Math.round(size * 0.38)) }}
      >
        {initials(name)}
      </div>
      {children}
    </div>
  );
}

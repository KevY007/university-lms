import React, { ReactNode } from "react";

type Props = {
  children: ReactNode;
  className?: string;
};

/** Full-height centred section on the paper background (login, error screens). */
export default function SectionFullScreen({ children, className = "" }: Props) {
  return (
    <div className={`flex min-h-screen items-center justify-center bg-paper px-4 ${className}`}>
      {children}
    </div>
  );
}

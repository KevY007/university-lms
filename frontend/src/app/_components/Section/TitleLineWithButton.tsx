import React, { ReactNode } from "react";

type Props = {
  /** Kept so existing call sites compile; page titles carry no decorative icon. */
  icon?: string;
  title: string;
  description?: string;
  main?: boolean;
  children?: ReactNode;
};

export default function SectionTitleLineWithButton({ title, description, main = false, children }: Props) {
  return (
    <section className={`${main ? "" : "pt-6"} mb-6 flex flex-wrap items-end justify-between gap-3`}>
      <div className="min-w-0">
        <h1 className={`leading-tight text-ink ${main ? "text-3xl" : "text-2xl"}`}>{title}</h1>
        {description && <p className="mt-1 text-sm text-gray-700">{description}</p>}
      </div>
      {children && <div className="flex flex-wrap items-center gap-2">{children}</div>}
    </section>
  );
}

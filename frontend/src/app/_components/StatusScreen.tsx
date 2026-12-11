import React, { ReactNode } from "react";
import SectionFullScreen from "./Section/FullScreen";

type Props = { title: string; children: ReactNode; actions?: ReactNode };

/** Centred message used by the 404, error and "something went wrong" screens. */
export default function StatusScreen({ title, children, actions }: Props) {
  return (
    <SectionFullScreen>
      <main className="w-full max-w-md rounded-xl border border-gray-200 bg-white p-8 text-center">
        {/* eslint-disable-next-line @next/next/no-img-element */}
        <img src="/logo.svg" alt="" width={48} height={48} className="mx-auto mb-5 h-12 w-12" />
        <h1 className="text-2xl font-semibold text-ink">{title}</h1>
        <p className="mt-2 text-gray-700">{children}</p>
        {actions && <div className="mt-6 flex flex-wrap justify-center gap-3">{actions}</div>}
      </main>
    </SectionFullScreen>
  );
}

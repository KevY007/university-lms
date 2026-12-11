import React, { ReactNode } from "react";

export type AuthBrand = { name: string; logoUrl?: string | null } | null;

function initials(name: string) {
  return (
    name
      .split(/\s+/)
      .filter(Boolean)
      .slice(0, 2)
      .map((w) => w[0])
      .join("")
      .toUpperCase() || "U"
  );
}

/** The paper card used by sign-in, sign-up, invite and password screens. */
export default function AuthCard({
  title,
  intro,
  brand,
  children,
  footer,
}: {
  title: string;
  intro?: ReactNode;
  brand?: AuthBrand;
  children: ReactNode;
  footer?: ReactNode;
}) {
  return (
    <div className="flex min-h-screen items-center justify-center bg-paper px-4 py-10">
      <main className="w-full max-w-md">
        <div className="rounded-xl border border-gray-200 bg-white p-6 sm:p-8">
          <div className="mb-6 flex flex-col items-center text-center">
            {brand ? (
              brand.logoUrl ? (
                // eslint-disable-next-line @next/next/no-img-element
                <img src={brand.logoUrl} alt="" width={56} height={56} className="mb-3 h-14 w-14 rounded-md object-contain" />
              ) : (
                <span
                  aria-hidden="true"
                  className="mb-3 flex h-14 w-14 items-center justify-center rounded-md bg-accent text-xl font-semibold text-white"
                >
                  {initials(brand.name)}
                </span>
              )
            ) : (
              // eslint-disable-next-line @next/next/no-img-element
              <img src="/logo.svg" alt="" width={56} height={56} className="mb-3 h-14 w-14" />
            )}
            {brand && <p className="mb-1 font-serif text-lg font-semibold text-ink">{brand.name}</p>}
            <h1 className="text-2xl font-semibold text-ink">{title}</h1>
            {intro && <p className="mt-1 text-sm text-gray-700">{intro}</p>}
          </div>
          {children}
        </div>
        <div className="mt-4 text-center text-sm text-gray-700">
          {footer}
          <p className="mt-2 text-xs">Powered by UniLMS</p>
        </div>
      </main>
    </div>
  );
}

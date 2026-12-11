import React from "react";
import { mdiLogout, mdiClose } from "@mdi/js";
import Icon from "../../../_components/Icon";
import AsideMenuItem from "./Item";
import AsideMenuList from "./List";
import type { ShellBrand } from "../../../_components/AppShell";
import { MenuAsideItem } from "../../../_interfaces";

type Props = {
  brand?: ShellBrand;
  menu: MenuAsideItem[];
  className?: string;
  onAsideLgCloseClick: () => void;
  onRouteChange: () => void;
};

export default function AsideMenuLayer({ menu, brand, className = "", ...props }: Props) {
  const logoutItem: MenuAsideItem = {
    label: "Logout",
    icon: mdiLogout,
    isLogout: true,
  };

  const handleAsideLgCloseClick = (e: React.MouseEvent) => {
    e.preventDefault();
    props.onAsideLgCloseClick();
  };

  return (
    <aside
      className={`${className} fixed top-[var(--banner-h,0px)] z-40 flex h-[calc(100vh-var(--banner-h,0px))] w-60 overflow-hidden transition-(--transition-position) `}
    >
      <div
        className="aside flex flex-1 flex-col overflow-hidden"
      >
        <div
          className="aside-brand flex h-16 flex-row items-center justify-between px-5"
        >
          <div className="flex min-w-0 flex-1 items-center gap-3">
            <BrandMark brand={brand} />
            <div className="min-w-0">
              <span className="line-clamp-2 font-serif text-base leading-tight font-semibold tracking-tight text-ink">
                {brand?.name ?? "UniLMS"}
              </span>
              {brand?.platform && <span className="block text-xs text-gray-700">Platform console</span>}
            </div>
          </div>
          <button
            className="hidden p-3 lg:inline-block xl:hidden"
            onClick={handleAsideLgCloseClick}
          >
            <Icon path={mdiClose} />
          </button>
        </div>
        <div
          className="aside-scrollbar flex-1 overflow-x-hidden overflow-y-auto py-2"
        >
          <AsideMenuList menu={menu} onRouteChange={props.onRouteChange} />
        </div>
        <ul>
          <AsideMenuItem item={logoutItem} onRouteChange={props.onRouteChange} />
        </ul>
        {brand && !brand.platform && (
          <p className="border-t border-kraft-deep px-5 py-3 text-xs text-gray-700">Powered by UniLMS</p>
        )}
      </div>
    </aside>
  );
}

function BrandMark({ brand }: { brand?: ShellBrand }) {
  if (!brand || brand.platform) {
    // eslint-disable-next-line @next/next/no-img-element
    return <img src="/logo.svg" alt="" width={32} height={32} className="h-8 w-8 shrink-0" />;
  }
  if (brand.logoUrl) {
    // eslint-disable-next-line @next/next/no-img-element
    return <img src={brand.logoUrl} alt="" width={32} height={32} className="h-8 w-8 shrink-0 rounded-md bg-white object-contain" />;
  }
  const initials = brand.name
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((w) => w[0])
    .join("")
    .toUpperCase();
  return (
    <span
      aria-hidden="true"
      className="flex h-8 w-8 shrink-0 items-center justify-center rounded-md bg-accent text-sm font-semibold text-white"
    >
      {initials || "U"}
    </span>
  );
}

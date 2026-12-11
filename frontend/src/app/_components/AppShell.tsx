"use client";

import React, { ReactNode, useCallback, useEffect, useRef, useState } from "react";
import { usePathname, useRouter } from "next/navigation";
import { mdiBackburger, mdiForwardburger, mdiMenu } from "@mdi/js";
import Icon from "./Icon";
import Button from "./Button";
import StatusScreen from "./StatusScreen";
import FloatingChatWidget from "./FloatingChatWidget";
import NavBar from "../dashboard/_components/NavBar";
import NavBarItemPlain from "../dashboard/_components/NavBar/Item/Plain";
import SearchPalette from "../dashboard/_components/SearchPalette";
import NotificationBell from "../dashboard/_components/NotificationBell";
import AsideMenu from "../dashboard/_components/AsideMenu";
import FooterBar from "../dashboard/_components/FooterBar";
import { getMenuAside, getMenuNavBar, getPlatformMenu } from "../dashboard/_lib/menuConfig";
import { useAppDispatch } from "../_stores/hooks";
import { setUser as setReduxUser } from "../_stores/mainSlice";
import { exitSupportMode, fetchUser, getSupportMode, isAuthenticated, logout, sessionPing, ApiError } from "@/lib/api";
import type { User } from "@/lib/api";
import { homePathFor, setLoginNotice } from "../_lib/session";
import { logoSrc } from "@/lib/tenancy";

type Props = {
  children: ReactNode;
  /** `platform` is the operator console; `app` is everything inside an institution. */
  area?: "app" | "platform";
  showChatWidget?: boolean;
  showFooter?: boolean;
};

export type ShellBrand = { name: string; logoUrl: string | null; platform: boolean };

const BANNER_H = "2.5rem";

export default function AppShell({ children, area = "app", showChatWidget = false, showFooter = true }: Props) {
  const [isAsideMobileExpanded, setIsAsideMobileExpanded] = useState(false);
  const [isAsideLgActive, setIsAsideLgActive] = useState(false);
  const [user, setUser] = useState<User | null>(null);
  const [wrongArea, setWrongArea] = useState(false);
  const [support, setSupport] = useState<ReturnType<typeof getSupportMode>>(null);
  const router = useRouter();
  const pathname = usePathname();
  const dispatch = useAppDispatch();
  const onProfile = pathname === "/profile";
  const titleParts = useRef<{ menuLabel?: string; brand: string } | null>(null);
  // A page can supply its own name (e.g. the course) through <html data-page-title>.
  const computeTitle = () => {
    const parts = titleParts.current;
    const brand = parts?.brand ?? "UniLMS";
    const label = document.documentElement.dataset.pageTitle || parts?.menuLabel;
    return label ? `${label} — ${brand}` : brand;
  };

  // Browser tab title: the active menu entry (or a page-supplied name, e.g. a course) plus the institution.
  // Runs after every render because Next resets the title on client-side navigation.
  useEffect(() => {
    if (!user) return;
    const inPlatform = area === "platform" || !!user.is_platform_admin;
    const items = (inPlatform ? getPlatformMenu() : getMenuAside(user.role, user.institution?.addons ?? [])).filter(
      (i) => !!i.href,
    );
    const match = items
      .filter((i) => pathname === i.href || pathname.startsWith(`${i.href}/`))
      .sort((a, b) => (b.href?.length ?? 0) - (a.href?.length ?? 0))[0];
    const menuLabel = pathname === "/profile" ? "Profile" : match?.label;
    const brand = inPlatform ? "UniLMS" : (user.institution?.name ?? "UniLMS");
    titleParts.current = { menuLabel, brand };
    const next = computeTitle();
    if (document.title !== next) document.title = next;
  });

  // Next re-applies its default <title> after hydration and on client navigation; put ours back.
  useEffect(() => {
    const fix = () => {
      if (!titleParts.current) return;
      const want = computeTitle();
      if (document.title !== want) document.title = want;
    };
    const observer = new MutationObserver(fix);
    // Next streams its <title> into <body> on some loads, so watch the whole document (the callback is a cheap string compare).
    observer.observe(document.documentElement, { childList: true, subtree: true, characterData: true });
    return () => observer.disconnect();
  }, []);

  useEffect(() => {
    let cancelled = false;
    const check = async () => {
      if (!isAuthenticated()) {
        router.replace("/login");
        return;
      }
      try {
        const u = await fetchUser();
        if (cancelled) return;
        if (u.must_change_password) {
          router.replace("/change-password");
          return;
        }
        if (area === "app" && u.is_platform_admin && !onProfile) {
          router.replace("/platform");
          return;
        }
        if (area === "platform" && !u.is_platform_admin) {
          setUser(u);
          setWrongArea(true);
          return;
        }
        const displayName = `${u.first_name ?? ""} ${u.last_name ?? ""}`.trim() || u.email;
        dispatch(setReduxUser({ name: displayName, email: u.email }));
        setSupport(u.impersonated_by ? getSupportMode() : null);
        setUser(u);
      } catch (e) {
        if (cancelled) return;
        if (e instanceof ApiError && e.status === 403) {
          setLoginNotice(e.message);
        } else if (e instanceof ApiError && e.status === 401) {
          setLoginNotice("Your session ended. Please sign in again.");
        }
        logout();
        router.replace("/login");
      }
    };
    check();
    return () => {
      cancelled = true;
    };
  }, [router, dispatch, area, onProfile]);

  // Settings and Profile announce when the signed-in person or institution changed (name, logo).
  useEffect(() => {
    const refresh = () => {
      fetchUser().then(setUser).catch(() => undefined);
    };
    window.addEventListener("unilms:user-changed", refresh);
    return () => window.removeEventListener("unilms:user-changed", refresh);
  }, []);

  // Presence heartbeat for course activity (institution members only)
  useEffect(() => {
    if (!user || area !== "app" || user.is_platform_admin) return;
    const ping = () => {
      if (document.visibilityState === "visible") sessionPing();
    };
    ping();
    const id = setInterval(ping, 5 * 60 * 1000);
    return () => clearInterval(id);
  }, [user, area]);

  const handleRouteChange = useCallback(() => {
    setIsAsideMobileExpanded(false);
    setIsAsideLgActive(false);
  }, []);

  if (!user) return null;

  if (wrongArea) {
    return (
      <div className="p-6">
        <StatusScreen
          title="This area is not available for your role"
          actions={<Button href={homePathFor(user)} label="Go to your home page" color="info" />}
        >
          The platform console is for the people who run UniLMS itself.
        </StatusScreen>
      </div>
    );
  }

  const platform = area === "platform" || !!user.is_platform_admin;
  const brand: ShellBrand = platform
    ? { name: "UniLMS", logoUrl: null, platform: true }
    : { name: user.institution?.name ?? "UniLMS", logoUrl: logoSrc(user.institution?.logo_url), platform: false };
  const menuAside = platform ? getPlatformMenu() : getMenuAside(user.role, user.institution?.addons ?? []);
  const menuNavBar = getMenuNavBar(user.role);
  const layoutAsidePadding = "xl:pl-60";
  const inSupport = !!user.impersonated_by;

  const leaveSupport = () => {
    if (exitSupportMode()) {
      router.replace("/platform");
    } else {
      logout();
      router.replace("/login");
    }
  };

  return (
    <div
      className="overflow-hidden lg:overflow-visible"
      style={inSupport ? ({ "--banner-h": BANNER_H } as React.CSSProperties) : undefined}
    >
      {inSupport && (
        <div
          role="status"
          className="fixed inset-x-0 top-0 z-[60] flex min-h-10 flex-wrap items-center justify-center gap-x-3 gap-y-1 bg-ink px-4 py-1.5 text-sm text-white"
        >
          <span>
            <strong className="font-semibold">Support mode:</strong> you are acting inside{" "}
            <strong className="font-semibold">{user.institution?.name ?? support?.institutionName ?? "an institution"}</strong>
            {support?.platformAdminName ? ` as ${support.platformAdminName}` : " as a platform administrator"}. Changes are recorded.
          </span>
          <button
            type="button"
            onClick={leaveSupport}
            className="min-h-8 rounded-md border border-white/60 px-3 font-medium hover:bg-white hover:text-ink"
          >
            Exit support mode
          </button>
        </div>
      )}
      <div
        className={`${layoutAsidePadding} ${
          isAsideMobileExpanded ? "ml-60 lg:ml-0" : ""
        } min-h-screen w-screen bg-paper pt-[calc(3.5rem+var(--banner-h,0px))] transition-(--transition-position) lg:w-auto`}
      >
        <NavBar
          menu={menuNavBar}
          className={`${layoutAsidePadding} ${isAsideMobileExpanded ? "ml-60 lg:ml-0" : ""}`}
        >
          <NavBarItemPlain
            display="flex lg:hidden"
            ariaLabel={isAsideMobileExpanded ? "Close navigation" : "Open navigation"}
            onClick={() => setIsAsideMobileExpanded(!isAsideMobileExpanded)}
          >
            <Icon path={isAsideMobileExpanded ? mdiBackburger : mdiForwardburger} size="24" />
          </NavBarItemPlain>
          <NavBarItemPlain
            display="hidden lg:flex xl:hidden"
            ariaLabel="Open navigation"
            onClick={() => setIsAsideLgActive(true)}
          >
            <Icon path={mdiMenu} size="24" />
          </NavBarItemPlain>
          {!platform && (
            <>
              <SearchPalette />
              <div className="flex-1" />
              <NotificationBell />
            </>
          )}
        </NavBar>
        <AsideMenu
          brand={brand}
          isAsideMobileExpanded={isAsideMobileExpanded}
          isAsideLgActive={isAsideLgActive}
          menu={menuAside}
          onAsideLgClose={() => setIsAsideLgActive(false)}
          onRouteChange={handleRouteChange}
        />
        {children}
        {showChatWidget && !platform && <FloatingChatWidget />}
        {showFooter && <FooterBar />}
      </div>
    </div>
  );
}

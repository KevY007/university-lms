/** A one-shot message shown on the login screen after a forced sign-out. */
const NOTICE_KEY = "unilms_login_notice";

export function setLoginNotice(message: string): void {
  if (typeof window !== "undefined") sessionStorage.setItem(NOTICE_KEY, message);
}

export function takeLoginNotice(): string | null {
  if (typeof window === "undefined") return null;
  const m = sessionStorage.getItem(NOTICE_KEY);
  if (m) sessionStorage.removeItem(NOTICE_KEY);
  return m;
}

/** Where a signed-in person starts. */
export function homePathFor(user: { is_platform_admin?: boolean }): string {
  return user.is_platform_admin ? "/platform" : "/dashboard";
}

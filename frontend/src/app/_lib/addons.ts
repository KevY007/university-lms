"use client";

import { useEffect, useState } from "react";
import { fetchUser, type User } from "@/lib/api";

/** Add-on keys, as sent by the API in `institution.addons`. */
export const HANDWRITING = "handwriting_verification";

export const ADDON_LABELS: Record<string, { label: string; description: string }> = {
  [HANDWRITING]: {
    label: "Handwriting verification",
    description:
      "Students enrol samples of their handwriting; submitted handwritten work is compared with them and checked for plagiarism, with a review page for teachers.",
  },
};

type WithAddons = { institution?: { addons?: string[] } | null; addons?: string[] } | null | undefined;

/** True when the institution (or a user belonging to one) has the add-on switched on. */
export function hasAddon(who: WithAddons, key: string): boolean {
  if (!who) return false;
  const list = "institution" in who && who.institution ? who.institution.addons : (who as { addons?: string[] }).addons;
  return Array.isArray(list) && list.includes(key);
}

/** The signed-in user plus a quick add-on check; refreshes when the user changes (e.g. after a settings save). */
export function useAddons(): { user: User | null; loading: boolean; has: (key: string) => boolean } {
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let alive = true;
    const load = () =>
      fetchUser()
        .then((u) => alive && setUser(u))
        .catch(() => undefined)
        .finally(() => alive && setLoading(false));
    load();
    window.addEventListener("unilms:user-changed", load);
    return () => {
      alive = false;
      window.removeEventListener("unilms:user-changed", load);
    };
  }, []);

  return { user, loading, has: (key: string) => !user?.is_platform_admin && hasAddon(user, key) };
}

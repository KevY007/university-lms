"use client";

import Link from "next/link";
import { roleLabel } from "../_lib/roles";
import SectionMain from "../_components/Section/Main";
import SectionTitleLineWithButton from "../_components/Section/TitleLineWithButton";
import CardBox from "../_components/CardBox";
import StatStrip from "../_components/StatStrip";
import EmptyState from "../_components/EmptyState";
import { SkeletonRows } from "../_components/Skeleton";
import { weekdayCounts } from "../_lib/schedule";
import { useEffect, useState } from "react";
import {
  fetchCourses,
  fetchMyCourses,
  fetchUser,
  User,
} from "@/lib/api";
import UserAvatarCurrentUser from "../dashboard/_components/UserAvatar/CurrentUser";
import Button from "../_components/Button";
import { FormSection, Notice, TextField } from "../_components/Fields";
import { ApiError } from "@/lib/api";
import { changePassword, updateMe } from "@/lib/tenancy";
import { HANDWRITING, hasAddon } from "../_lib/addons";
import { HANDWRITING_MIN_APPROVED, getEnrollmentStatus, type BaselineEnrollmentStatus } from "@/lib/forensics";
import { useAppDispatch } from "../_stores/hooks";
import { setUser as setReduxUser } from "../_stores/mainSlice";

type AcademicStats = {
  enrolledCourses?: number;
  weeklySessions?: number;
  teachingCourses?: number;
  activeTeaching?: number;
};

export default function ProfilePage() {
  const [user, setUser] = useState<User | null>(null);
  const [stats, setStats] = useState<AcademicStats | null>(null);
  const [handwriting, setHandwriting] = useState<BaselineEnrollmentStatus | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    const loadData = async () => {
      try {
        const userData = await fetchUser();
        setUser(userData);

        // Handwriting enrolment is an add-on and only students enrol.
        if (userData.role === "Student" && hasAddon(userData, HANDWRITING)) {
          getEnrollmentStatus().then(setHandwriting).catch(() => undefined);
        }

        // Role-aware academic summary — best-effort, never blocks the page.
        try {
          if (userData.role === "Student") {
            const my = await fetchMyCourses(1, 100);
            const active = my.filter((rc) => rc.course?.is_active);
            const weekly = weekdayCounts(active.map((rc) => rc.course!)).reduce((a, d) => a + d.count, 0);
            setStats({
              enrolledCourses: active.length,
              weeklySessions: weekly,
            });
          } else if (userData.role === "Faculty") {
            const resp = await fetchCourses(1, 200);
            const all = Array.isArray(resp) ? resp : resp.items ?? [];
            const mine = all.filter((c) => c.instructor_id === userData.id);
            setStats({
              teachingCourses: mine.length,
              activeTeaching: mine.filter((c) => c.is_active).length,
            });
          }
        } catch {
          // stats are optional — profile renders without them
        }
      } catch (error) {
        console.error("Failed to load profile:", error);
      } finally {
        setLoading(false);
      }
    };

    loadData();
  }, []);

  if (loading) {
    return (
      <SectionMain>
        <SectionTitleLineWithButton title="Profile" main />
        <CardBox>
          <SkeletonRows rows={5} />
        </CardBox>
      </SectionMain>
    );
  }

  if (!user) {
    return (
      <SectionMain>
        <SectionTitleLineWithButton title="Profile" main />
        <EmptyState title="Your profile could not be loaded">Refresh the page, or sign in again if this keeps happening.</EmptyState>
      </SectionMain>
    );
  }

  const getDisplayName = (u: User): string =>
    u.first_name || u.last_name ? `${u.first_name || ""} ${u.last_name || ""}`.trim() : u.email;

  const date = (iso: string) => new Date(iso).toLocaleDateString("en-GB", { day: "numeric", month: "long", year: "numeric" });

  const rows: [string, React.ReactNode][] = [
    ["Email", user.email],
    ...(user.institution ? ([["Institution", user.institution.name]] as [string, React.ReactNode][]) : []),
    ["Role", roleLabel(user.role)],
    [
      "Account status",
      <span key="status" className={`inline-flex items-center gap-2 ${user.is_active ? "text-green-700" : "text-gray-700"}`}>
        <span aria-hidden="true" className={`h-2 w-2 rounded-full ${user.is_active ? "bg-green-600" : "bg-gray-400"}`} />
        {user.is_active ? "Active" : "Inactive"}
      </span>,
    ],
    ...(handwriting
      ? ([[
          "Handwriting enrolment",
          <span key="hw">
            {handwriting.approved_samples >= HANDWRITING_MIN_APPROVED ? "Enrolled" : `${handwriting.approved_samples} of ${HANDWRITING_MIN_APPROVED} samples approved`}
            {" · "}
            <Link href="/dashboard/handwriting/enroll" className="font-semibold text-blue-700 underline">Manage</Link>
          </span>,
        ]] as [string, React.ReactNode][])
      : []),
    ["Member since", date(user.created_at)],
    ["Last updated", new Date(user.updated_at).toLocaleString("en-GB", { dateStyle: "medium", timeStyle: "short" })],
  ];

  const summary = [
    stats?.enrolledCourses !== undefined && { label: "Enrolled courses", value: stats.enrolledCourses },
    stats?.weeklySessions !== undefined && { label: "Classes each week", value: stats.weeklySessions },
    stats?.teachingCourses !== undefined && { label: "Courses you teach", value: stats.teachingCourses },
    stats?.activeTeaching !== undefined && { label: "Active this semester", value: stats.activeTeaching },
  ].filter(Boolean) as { label: string; value: number }[];

  return (
    <SectionMain>
      <SectionTitleLineWithButton title="Profile and password" main />

      <CardBox className="mb-6">
        <div className="flex items-center gap-5">
          <UserAvatarCurrentUser size={72} className="shrink-0" />
          <div className="min-w-0">
            <h2 className="truncate text-2xl font-semibold">{getDisplayName(user)}</h2>
            <p className="truncate text-gray-700">{user.email}</p>
          </div>
        </div>
      </CardBox>

      {summary.length > 0 && <StatStrip stats={summary} />}

      <CardBox>
        <h2 className="mb-2 text-xl font-semibold">Account details</h2>
        <dl className="divide-y divide-gray-200">
          {rows.map(([label, value]) => (
            <div key={label} className="grid grid-cols-1 gap-1 py-3 sm:grid-cols-[12rem_1fr] sm:gap-4">
              <dt className="text-sm text-gray-700">{label}</dt>
              <dd className="font-medium text-ink">{value}</dd>
            </div>
          ))}
        </dl>
      </CardBox>

      <div className="mt-8">
        <NameSection user={user} onSaved={setUser} />
        <PasswordSection />
      </div>
    </SectionMain>
  );
}

function NameSection({ user, onSaved }: { user: User; onSaved: (u: User) => void }) {
  const dispatch = useAppDispatch();
  const [first, setFirst] = useState(user.first_name ?? "");
  const [last, setLast] = useState(user.last_name ?? "");
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<{ kind: "success" | "error"; text: string } | null>(null);
  const dirty = first !== (user.first_name ?? "") || last !== (user.last_name ?? "");

  const save = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setMsg(null);
    try {
      const u = await updateMe({ first_name: first.trim(), last_name: last.trim() });
      onSaved(u);
      const display = `${u.first_name ?? ""} ${u.last_name ?? ""}`.trim() || u.email;
      dispatch(setReduxUser({ name: display, email: u.email }));
      setMsg({ kind: "success", text: "Name saved." });
    } catch (err) {
      setMsg({ kind: "error", text: err instanceof ApiError ? err.message : "Could not save your name." });
    } finally {
      setBusy(false);
    }
  };

  return (
    <form onSubmit={save}>
      <FormSection title="Your name" description="Shown to teachers, classmates and in the course chat.">
        {msg && <Notice kind={msg.kind}>{msg.text}</Notice>}
        <div className="grid gap-x-4 sm:grid-cols-2">
          <TextField label="First name" value={first} onChange={setFirst} autoComplete="given-name" />
          <TextField label="Last name" value={last} onChange={setLast} autoComplete="family-name" />
        </div>
        <Button type="submit" label={busy ? "Saving…" : "Save name"} color="info" disabled={busy || !dirty} />
      </FormSection>
    </form>
  );
}

function PasswordSection() {
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [confirm, setConfirm] = useState("");
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<{ kind: "success" | "error"; text: string } | null>(null);

  const save = async (e: React.FormEvent) => {
    e.preventDefault();
    if (next.length < 8) return setMsg({ kind: "error", text: "Use at least 8 characters for the new password." });
    if (next === current) return setMsg({ kind: "error", text: "The new password must be different from the current one." });
    if (next !== confirm) return setMsg({ kind: "error", text: "The two new passwords don’t match." });
    setBusy(true);
    setMsg(null);
    try {
      await changePassword(current, next);
      setCurrent("");
      setNext("");
      setConfirm("");
      setMsg({ kind: "success", text: "Password changed. Use the new one next time you sign in." });
    } catch (err) {
      setMsg({
        kind: "error",
        text: err instanceof ApiError && err.status === 400 ? "The current password is not right." : err instanceof ApiError ? err.message : "Could not change the password.",
      });
    } finally {
      setBusy(false);
    }
  };

  return (
    <form onSubmit={save}>
      <FormSection title="Password" description="Choose something only you know. At least 8 characters.">
        {msg && <Notice kind={msg.kind}>{msg.text}</Notice>}
        <TextField label="Current password" type="password" required value={current} onChange={setCurrent} autoComplete="current-password" />
        <TextField label="New password" type="password" required value={next} onChange={setNext} autoComplete="new-password" />
        <TextField label="Confirm new password" type="password" required value={confirm} onChange={setConfirm} autoComplete="new-password" />
        <Button type="submit" label={busy ? "Saving…" : "Change password"} color="info" disabled={busy} />
      </FormSection>
    </form>
  );
}

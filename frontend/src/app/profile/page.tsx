"use client";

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

type AcademicStats = {
  enrolledCourses?: number;
  weeklySessions?: number;
  teachingCourses?: number;
  activeTeaching?: number;
};

export default function ProfilePage() {
  const [user, setUser] = useState<User | null>(null);
  const [stats, setStats] = useState<AcademicStats | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    const loadData = async () => {
      try {
        const userData = await fetchUser();
        setUser(userData);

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
    ["First name", user.first_name || "Not set"],
    ["Last name", user.last_name || "Not set"],
    ["Email", user.email],
    ["Role", roleLabel(user.role)],
    [
      "Account status",
      <span key="status" className={`inline-flex items-center gap-2 ${user.is_active ? "text-green-700" : "text-gray-700"}`}>
        <span aria-hidden="true" className={`h-2 w-2 rounded-full ${user.is_active ? "bg-green-600" : "bg-gray-400"}`} />
        {user.is_active ? "Active" : "Inactive"}
      </span>,
    ],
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
      <SectionTitleLineWithButton title="Profile" main />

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
    </SectionMain>
  );
}

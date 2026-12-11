"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { useDispatch } from "react-redux";
import SectionMain from "../_components/Section/Main";
import SectionTitleLineWithButton from "../_components/Section/TitleLineWithButton";
import EmptyState from "../_components/EmptyState";
import { PageSkeleton } from "../_components/Skeleton";
import { fetchUser, type User } from "@/lib/api";
import { setUser } from "../_stores/mainSlice";
import AdminHome from "./_components/home/AdminHome";
import TeacherHome from "./_components/home/TeacherHome";
import StudentHome from "./_components/home/StudentHome";

/** Role-specific Home: what each person needs first thing, driven by the insight endpoints. */
export default function DashboardPage() {
  const [user, setUserState] = useState<User | null>(null);
  const router = useRouter();
  const dispatch = useDispatch();

  useEffect(() => {
    fetchUser()
      .then((u) => {
        setUserState(u);
        dispatch(setUser({ name: `${u.first_name ?? ""} ${u.last_name ?? ""}`.trim() || u.email, email: u.email }));
      })
      .catch(() => router.push("/login"));
  }, [router, dispatch]);

  if (!user) return <PageSkeleton />;
  if (user.role === "Admin") return <AdminHome user={user} />;
  if (user.role === "Faculty") return <TeacherHome user={user} />;
  if (user.role === "Student") return <StudentHome user={user} />;

  return (
    <SectionMain>
      <SectionTitleLineWithButton title="Home" main />
      <EmptyState title={`Unknown role: ${user.role}`}>Ask an administrator to check your account.</EmptyState>
    </SectionMain>
  );
}

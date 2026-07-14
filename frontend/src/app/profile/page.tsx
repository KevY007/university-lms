"use client";

import { mdiAccountCircle } from "@mdi/js";
import SectionMain from "../_components/Section/Main";
import SectionTitleLineWithButton from "../_components/Section/TitleLineWithButton";
import CardBox from "../_components/CardBox";
import { useEffect, useState } from "react";
import {
  BaselineEnrollmentStatus,
  fetchCourses,
  fetchMyCourses,
  fetchUser,
  getEnrollmentStatus,
  User,
} from "@/lib/api";
import UserAvatarCurrentUser from "../dashboard/_components/UserAvatar/CurrentUser";

type AcademicStats = {
  enrolledCourses?: number;
  weeklySessions?: number;
  handwriting?: BaselineEnrollmentStatus;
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
            const [my, hw] = await Promise.all([
              fetchMyCourses(1, 100),
              getEnrollmentStatus().catch(() => null),
            ]);
            const active = my.filter((rc) => rc.course?.is_active);
            const weekly = active.reduce((acc, rc) => {
              const c = rc.course!;
              if (c.schedules && c.schedules.length > 0) return acc + c.schedules.length;
              try {
                const d = JSON.parse(c.schedule_days || "[]");
                return acc + (Array.isArray(d) ? d.length : 0);
              } catch {
                return acc;
              }
            }, 0);
            setStats({
              enrolledCourses: active.length,
              weeklySessions: weekly,
              handwriting: hw ?? undefined,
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
        <div className="flex items-center justify-center h-64">
          <div className="text-lg">Loading...</div>
        </div>
      </SectionMain>
    );
  }

  if (!user) {
    return (
      <SectionMain>
        <div className="flex items-center justify-center h-64">
          <div className="text-lg text-red-600">Failed to load profile</div>
        </div>
      </SectionMain>
    );
  }

  const getDisplayName = (user: User): string => {
    if (user.first_name || user.last_name) {
      return `${user.first_name || ''} ${user.last_name || ''}`.trim();
    }
    return user.email;
  };

  return (
    <SectionMain>
      <SectionTitleLineWithButton icon={mdiAccountCircle} title="My Profile" main />

      <CardBox>
        <div className="space-y-6">
          <div className="flex items-center space-x-6 pb-6 border-b dark:border-slate-700">
            {/* <div className="w-24 h-24 rounded-full bg-blue-500 flex items-center justify-center text-white text-3xl font-bold"> */}
              {/* {getDisplayName(user).charAt(0).toUpperCase()} */}
              <UserAvatarCurrentUser className="mr-3 inline-flex h-24 w-24" />
            {/* </div> */}
            <div>
              <h2 className="text-2xl font-bold">{getDisplayName(user)}</h2>
              <p className="text-gray-600 dark:text-slate-400">{user.email}</p>
            </div>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
            <div>
              <label className="block text-sm font-medium text-gray-700 dark:text-slate-300 mb-2">
                First Name
              </label>
              <div className="p-3 bg-gray-50 dark:bg-slate-700 rounded-lg">
                {user.first_name || "Not set"}
              </div>
            </div>

            <div>
              <label className="block text-sm font-medium text-gray-700 dark:text-slate-300 mb-2">
                Last Name
              </label>
              <div className="p-3 bg-gray-50 dark:bg-slate-700 rounded-lg">
                {user.last_name || "Not set"}
              </div>
            </div>

            <div>
              <label className="block text-sm font-medium text-gray-700 dark:text-slate-300 mb-2">
                Email
              </label>
              <div className="p-3 bg-gray-50 dark:bg-slate-700 rounded-lg">
                {user.email}
              </div>
            </div>

            <div>
              <label className="block text-sm font-medium text-gray-700 dark:text-slate-300 mb-2">
                Role
              </label>
              <div className="p-3 bg-gray-50 dark:bg-slate-700 rounded-lg">
                <span className={`px-3 py-1 rounded-full text-xs font-semibold ${
                  user.role === "Admin" 
                    ? "bg-purple-100 text-purple-800 dark:bg-purple-900 dark:text-purple-200"
                    : user.role === "Faculty"
                    ? "bg-blue-100 text-blue-800 dark:bg-blue-900 dark:text-blue-200"
                    : "bg-green-100 text-green-800 dark:bg-green-900 dark:text-green-200"
                }`}>
                  {user.role}
                </span>
              </div>
            </div>

            <div>
              <label className="block text-sm font-medium text-gray-700 dark:text-slate-300 mb-2">
                Account Status
              </label>
              <div className="p-3 bg-gray-50 dark:bg-slate-700 rounded-lg">
                <span className={`px-3 py-1 rounded-full text-xs font-semibold ${
                  user.is_active
                    ? "bg-green-100 text-green-800 dark:bg-green-900 dark:text-green-200"
                    : "bg-red-100 text-red-800 dark:bg-red-900 dark:text-red-200"
                }`}>
                  {user.is_active ? "Active" : "Inactive"}
                </span>
              </div>
            </div>

            <div>
              <label className="block text-sm font-medium text-gray-700 dark:text-slate-300 mb-2">
                Member Since
              </label>
              <div className="p-3 bg-gray-50 dark:bg-slate-700 rounded-lg">
                {new Date(user.created_at).toLocaleDateString()}
              </div>
            </div>
          </div>

          {stats && (
            <div className="pt-6 border-t dark:border-slate-700">
              <h3 className="text-lg font-semibold mb-4">Academic Summary</h3>
              <div className="grid grid-cols-2 md:grid-cols-3 gap-4">
                {stats.enrolledCourses !== undefined && (
                  <div className="p-4 bg-gray-50 dark:bg-slate-700 rounded-lg text-center">
                    <div className="text-2xl font-bold">{stats.enrolledCourses}</div>
                    <div className="text-xs text-gray-500 dark:text-slate-400 mt-1">Enrolled Courses</div>
                  </div>
                )}
                {stats.weeklySessions !== undefined && (
                  <div className="p-4 bg-gray-50 dark:bg-slate-700 rounded-lg text-center">
                    <div className="text-2xl font-bold">{stats.weeklySessions}</div>
                    <div className="text-xs text-gray-500 dark:text-slate-400 mt-1">Classes / Week</div>
                  </div>
                )}
                {stats.handwriting && (
                  <div className="p-4 bg-gray-50 dark:bg-slate-700 rounded-lg text-center">
                    <div className={`text-2xl font-bold ${stats.handwriting.is_enrollment_complete ? "text-green-600 dark:text-green-400" : "text-amber-600 dark:text-amber-400"}`}>
                      {stats.handwriting.approved_samples}/3
                    </div>
                    <div className="text-xs text-gray-500 dark:text-slate-400 mt-1">
                      Handwriting Enrollment {stats.handwriting.is_enrollment_complete ? "(complete)" : "(incomplete)"}
                    </div>
                  </div>
                )}
                {stats.teachingCourses !== undefined && (
                  <div className="p-4 bg-gray-50 dark:bg-slate-700 rounded-lg text-center">
                    <div className="text-2xl font-bold">{stats.teachingCourses}</div>
                    <div className="text-xs text-gray-500 dark:text-slate-400 mt-1">Courses Teaching</div>
                  </div>
                )}
                {stats.activeTeaching !== undefined && (
                  <div className="p-4 bg-gray-50 dark:bg-slate-700 rounded-lg text-center">
                    <div className="text-2xl font-bold">{stats.activeTeaching}</div>
                    <div className="text-xs text-gray-500 dark:text-slate-400 mt-1">Active This Semester</div>
                  </div>
                )}
              </div>
            </div>
          )}

          <div className="pt-6 border-t dark:border-slate-700">
            <h3 className="text-lg font-semibold mb-4">Account Information</h3>
            <div className="space-y-2 text-sm text-gray-600 dark:text-slate-400">
              <p>Account ID: {user.id}</p>
              <p>Member Since: {new Date(user.created_at).toLocaleDateString()}</p>
              <p>Last Updated: {new Date(user.updated_at).toLocaleString()}</p>
            </div>
          </div>
        </div>
      </CardBox>
    </SectionMain>
  );
}


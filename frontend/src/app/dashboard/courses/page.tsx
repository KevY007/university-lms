"use client";

import { mdiSchool, mdiBookEducation } from "@mdi/js";
import SectionMain from "../../_components/Section/Main";
import SectionTitleLineWithButton from "../../_components/Section/TitleLineWithButton";
import CardBox from "../../_components/CardBox";
import { useEffect, useState } from "react";
import { fetchCourses, fetchActiveCourses, Course, User, fetchUser } from "@/lib/api";

export default function CoursesPage() {
  const [courses, setCourses] = useState<Course[]>([]);
  const [loading, setLoading] = useState(true);
  const [user, setUser] = useState<User | null>(null);

  useEffect(() => {
    const loadData = async () => {
      try {
        const userData = await fetchUser();
        setUser(userData);

        if (userData.role === "Admin") {
          const allCourses = await fetchCourses(1, 100);
          setCourses(allCourses);
        } else {
          const activeCourses = await fetchActiveCourses(1, 100);
          setCourses(activeCourses);
        }
      } catch (error) {
        console.error("Failed to load courses:", error);
      } finally {
        setLoading(false);
      }
    };

    loadData();
  }, []);

  const getIcon = () => {
    if (!user) return mdiSchool;
    return user.role === "Admin" ? mdiSchool : mdiBookEducation;
  };

  const getTitle = () => {
    if (!user) return "Courses";
    return user.role === "Admin" ? "Courses Management" : "Courses";
  };

  if (loading) {
    return (
      <SectionMain>
        <div className="flex items-center justify-center h-64">
          <div className="text-lg">Loading...</div>
        </div>
      </SectionMain>
    );
  }

  return (
    <SectionMain>
      <SectionTitleLineWithButton icon={getIcon()} title={getTitle()} main />

      <CardBox>
        <div className="space-y-4">
          <h2 className="text-xl font-semibold mb-4">Courses</h2>
          {courses.length === 0 ? (
            <p className="text-gray-600 dark:text-slate-400">No courses available.</p>
          ) : (
            <div className="space-y-3">
              {courses.map((course) => (
                <div
                  key={course.id}
                  className="p-4 border rounded-lg dark:border-slate-700 hover:bg-gray-50 dark:hover:bg-slate-700"
                >
                  <div className="flex justify-between items-start">
                    <div className="flex-1">
                      <h3 className="font-semibold text-lg">{course.name}</h3>
                      {course.instructor && (
                        <p className="text-sm text-gray-500 dark:text-slate-400 mt-1">
                          Instructor: {course.instructor.first_name} {course.instructor.last_name} ({course.instructor.email})
                        </p>
                      )}
                      <p className="text-sm text-gray-500 dark:text-slate-400">
                        Status:{" "}
                        <span className={course.is_active ? "text-green-600" : "text-red-600"}>
                          {course.is_active ? "Active" : "Inactive"}
                        </span>
                      </p>
                    </div>
                    <div className="text-right ml-4">
                      <span
                        className={`px-3 py-1 rounded-full text-xs font-semibold ${
                          course.is_active
                            ? "bg-green-100 text-green-800 dark:bg-green-900 dark:text-green-200"
                            : "bg-red-100 text-red-800 dark:bg-red-900 dark:text-red-200"
                        }`}
                      >
                        {course.is_active ? "Active" : "Inactive"}
                      </span>
                    </div>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      </CardBox>
    </SectionMain>
  );
}


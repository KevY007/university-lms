"use client";

import {
  mdiAccountMultiple,
  mdiBookEducation,
  mdiChartTimelineVariant,
  mdiSchool,
  mdiAccountGroup,
  mdiFileDocument,
  mdiCalendarClock,
} from "@mdi/js";
import SectionMain from "../_components/Section/Main";
import SectionTitleLineWithButton from "../_components/Section/TitleLineWithButton";
import CardBoxWidget from "../_components/CardBox/Widget";
import CardBox from "../_components/CardBox";
import { useEffect, useState } from "react";
import { fetchUser, User, fetchMyCourses, fetchCourses, fetchActiveCourses, Course, RegisteredCourse } from "@/lib/api";
import { useRouter } from "next/navigation";
import { useDispatch } from "react-redux";
import { setUser } from "../_stores/mainSlice";

export default function DashboardPage() {
  const [user, setUserState] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);
  const [courses, setCourses] = useState<Course[]>([]);
  const [myCourses, setMyCourses] = useState<RegisteredCourse[]>([]);
  const [coursesLoading, setCoursesLoading] = useState(false);
  const router = useRouter();
  const dispatch = useDispatch();

  useEffect(() => {
    const getUser = async () => {
      try {
        const userData = await fetchUser();
        setUserState(userData);
        
        // Update Redux store with user data
        const displayName = userData.first_name || userData.last_name
          ? `${userData.first_name || ''} ${userData.last_name || ''}`.trim()
          : userData.email;
        dispatch(setUser({ name: displayName, email: userData.email }));

        // Fetch role-specific data
        setCoursesLoading(true);
        try {
          if (userData.role === "Student") {
            const registeredCourses = await fetchMyCourses(1, 10);
            setMyCourses(registeredCourses);
            // Also fetch active courses for students to see available courses
            const activeCourses = await fetchActiveCourses(1, 10);
            setCourses(activeCourses);
          } else if (userData.role === "Faculty") {
            // For faculty, fetch courses they teach
            const allCourses = await fetchCourses(1, 100);
            const myTeachingCourses = allCourses.filter(c => c.instructor_id === userData.id);
            setCourses(myTeachingCourses);
            // Also fetch registered courses for their classes
            const registeredCourses = await fetchMyCourses(1, 10);
            setMyCourses(registeredCourses);
          } else if (userData.role === "Admin") {
            // For admin, fetch all courses
            const allCourses = await fetchCourses(1, 100);
            setCourses(allCourses);
            const activeCourses = await fetchActiveCourses(1, 100);
            // Count registered courses (this would need a separate API call in a real app)
            setMyCourses([]);
          }
        } catch (error) {
          console.error("Failed to fetch courses:", error);
        } finally {
          setCoursesLoading(false);
        }
      } catch (error) {
        console.error("Failed to fetch user:", error);
        router.push("/login");
      } finally {
        setLoading(false);
      }
    };

    getUser();
  }, [router, dispatch]);

  if (loading) {
    return (
      <SectionMain>
        <div className="flex items-center justify-center h-64">
          <div className="text-lg">Loading...</div>
        </div>
      </SectionMain>
    );
  }

  if (!user) return null;

  const getDisplayName = (user: User): string => {
    if (user.first_name || user.last_name) {
      return `${user.first_name || ''} ${user.last_name || ''}`.trim();
    }
    return user.email;
  };

  const getRoleColor = (role: string) => {
    switch (role) {
      case "Student":
        return "success";
      case "Faculty":
        return "info";
      case "Admin":
        return "danger";
      default:
        return "contrast";
    }
  };

  const getInstructorName = (course: Course): string => {
    if (course.instructor) {
      const firstName = course.instructor.first_name || "";
      const lastName = course.instructor.last_name || "";
      return `${firstName} ${lastName}`.trim() || course.instructor.email;
    }
    return "Unknown Instructor";
  };

  // Student Dashboard
  if (user.role === "Student") {
    return (
      <SectionMain>
        <SectionTitleLineWithButton icon={mdiChartTimelineVariant} title="Student Dashboard" main />

        <div className="mb-6 grid grid-cols-1 gap-6 lg:grid-cols-3">
          <CardBoxWidget
            trendLabel="Enrolled"
            trendType="up"
            trendColor="success"
            icon={mdiBookEducation}
            iconColor="success"
            number={myCourses.length}
            label="My Courses"
          />
          <CardBoxWidget
            trendLabel="Available"
            trendType="info"
            trendColor="info"
            icon={mdiSchool}
            iconColor="info"
            number={courses.length}
            label="Available Courses"
          />
          <CardBoxWidget
            trendLabel={user.is_active ? "Active" : "Inactive"}
            trendType={user.is_active ? "up" : "down"}
            trendColor={user.is_active ? "success" : "danger"}
            icon={mdiAccountMultiple}
            iconColor={user.is_active ? "success" : "danger"}
            number={1}
            label="Account Status"
          />
        </div>

        <div className="mb-6 grid grid-cols-1 gap-6 lg:grid-cols-2">
          <CardBox>
            <div className="space-y-4">
              <h2 className="text-xl font-semibold mb-4">My Enrolled Courses</h2>
              {coursesLoading ? (
                <div className="text-center py-4">Loading courses...</div>
              ) : myCourses.length === 0 ? (
                <div className="text-center py-4 text-gray-500">No enrolled courses yet</div>
              ) : (
                <div className="space-y-3">
                  {myCourses.slice(0, 5).map((registeredCourse) => (
                    <div key={registeredCourse.id} className="p-4 border rounded-lg dark:border-slate-700">
                      <div className="flex justify-between items-start">
                        <div>
                          <h3 className="font-semibold text-lg">{registeredCourse.course?.name || "Unknown Course"}</h3>
                          <p className="text-sm text-gray-500 dark:text-slate-400">
                            Status: {registeredCourse.is_active ? "Active" : "Inactive"}
                          </p>
                          <p className="text-sm text-gray-500 dark:text-slate-400">
                            Enrolled: {new Date(registeredCourse.created_at).toLocaleDateString()}
                          </p>
                        </div>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </CardBox>

          <CardBox>
            <div className="space-y-4">
              <h2 className="text-xl font-semibold mb-4">Available Courses</h2>
              {coursesLoading ? (
                <div className="text-center py-4">Loading courses...</div>
              ) : courses.length === 0 ? (
                <div className="text-center py-4 text-gray-500">No available courses</div>
              ) : (
                <div className="space-y-3">
                  {courses.slice(0, 5).map((course) => (
                    <div key={course.id} className="p-4 border rounded-lg dark:border-slate-700">
                      <div className="flex justify-between items-start">
                        <div>
                          <h3 className="font-semibold text-lg">{course.name}</h3>
                          <p className="text-sm text-gray-500 dark:text-slate-400">
                            Instructor: {getInstructorName(course)}
                          </p>
                          <p className="text-sm text-gray-500 dark:text-slate-400">
                            Status: {course.is_active ? "Active" : "Inactive"}
                          </p>
                        </div>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </CardBox>
        </div>

        <CardBox>
          <div className="space-y-4">
            <h2 className="text-xl font-semibold mb-2">Student Information</h2>
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              <div>
                <p className="text-sm text-gray-500 dark:text-slate-400">Name</p>
                <p className="font-semibold">{getDisplayName(user)}</p>
              </div>
              <div>
                <p className="text-sm text-gray-500 dark:text-slate-400">Email</p>
                <p className="font-semibold">{user.email}</p>
              </div>
              <div>
                <p className="text-sm text-gray-500 dark:text-slate-400">Role</p>
                <p className="font-semibold">{user.role}</p>
              </div>
              <div>
                <p className="text-sm text-gray-500 dark:text-slate-400">Status</p>
                <p className="font-semibold">{user.is_active ? "Active" : "Inactive"}</p>
              </div>
            </div>
          </div>
        </CardBox>
      </SectionMain>
    );
  }

  // Faculty Dashboard
  if (user.role === "Faculty") {
    const activeCoursesCount = courses.filter(c => c.is_active).length;
    const totalStudents = myCourses.length; // This would be better with a dedicated API

    return (
      <SectionMain>
        <SectionTitleLineWithButton icon={mdiChartTimelineVariant} title="Faculty Dashboard" main />

        <div className="mb-6 grid grid-cols-1 gap-6 lg:grid-cols-3">
          <CardBoxWidget
            trendLabel="Teaching"
            trendType="up"
            trendColor="info"
            icon={mdiSchool}
            iconColor="info"
            number={courses.length}
            label="My Courses"
          />
          <CardBoxWidget
            trendLabel="Active"
            trendType="success"
            trendColor="success"
            icon={mdiBookEducation}
            iconColor="success"
            number={activeCoursesCount}
            label="Active Courses"
          />
          <CardBoxWidget
            trendLabel="Students"
            trendType="info"
            trendColor="info"
            icon={mdiAccountGroup}
            iconColor="info"
            number={totalStudents}
            label="Total Students"
          />
        </div>

        <div className="mb-6">
          <CardBox>
            <div className="space-y-4">
              <h2 className="text-xl font-semibold mb-4">My Teaching Courses</h2>
              {coursesLoading ? (
                <div className="text-center py-4">Loading courses...</div>
              ) : courses.length === 0 ? (
                <div className="text-center py-4 text-gray-500">No courses assigned</div>
              ) : (
                <div className="space-y-3">
                  {courses.map((course) => (
                    <div key={course.id} className="p-4 border rounded-lg dark:border-slate-700">
                      <div className="flex justify-between items-start">
                        <div className="flex-1">
                          <h3 className="font-semibold text-lg">{course.name}</h3>
                          <p className="text-sm text-gray-500 dark:text-slate-400 mt-1">
                            Status: <span className={course.is_active ? "text-green-600" : "text-red-600"}>
                              {course.is_active ? "Active" : "Inactive"}
                            </span>
                          </p>
                          <p className="text-sm text-gray-500 dark:text-slate-400">
                            Created: {new Date(course.created_at).toLocaleDateString()}
                          </p>
                        </div>
                        <div className="text-right">
                          <span className={`px-3 py-1 rounded-full text-xs font-semibold ${
                            course.is_active 
                              ? "bg-green-100 text-green-800 dark:bg-green-900 dark:text-green-200" 
                              : "bg-red-100 text-red-800 dark:bg-red-900 dark:text-red-200"
                          }`}>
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
        </div>

        <CardBox>
          <div className="space-y-4">
            <h2 className="text-xl font-semibold mb-2">Faculty Information</h2>
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              <div>
                <p className="text-sm text-gray-500 dark:text-slate-400">Name</p>
                <p className="font-semibold">{getDisplayName(user)}</p>
              </div>
              <div>
                <p className="text-sm text-gray-500 dark:text-slate-400">Email</p>
                <p className="font-semibold">{user.email}</p>
              </div>
              <div>
                <p className="text-sm text-gray-500 dark:text-slate-400">Role</p>
                <p className="font-semibold">{user.role}</p>
              </div>
              <div>
                <p className="text-sm text-gray-500 dark:text-slate-400">Status</p>
                <p className="font-semibold">{user.is_active ? "Active" : "Inactive"}</p>
              </div>
            </div>
          </div>
        </CardBox>
      </SectionMain>
    );
  }

  // Admin Dashboard
  if (user.role === "Admin") {
    const activeCoursesCount = courses.filter(c => c.is_active).length;
    const inactiveCoursesCount = courses.length - activeCoursesCount;

    return (
      <SectionMain>
        <SectionTitleLineWithButton icon={mdiChartTimelineVariant} title="Admin Dashboard" main />

        <div className="mb-6 grid grid-cols-1 gap-6 lg:grid-cols-3">
          <CardBoxWidget
            trendLabel="Total"
            trendType="up"
            trendColor="danger"
            icon={mdiSchool}
            iconColor="danger"
            number={courses.length}
            label="All Courses"
          />
          <CardBoxWidget
            trendLabel="Active"
            trendType="success"
            trendColor="success"
            icon={mdiBookEducation}
            iconColor="success"
            number={activeCoursesCount}
            label="Active Courses"
          />
          <CardBoxWidget
            trendLabel="Inactive"
            trendType="warning"
            trendColor="warning"
            icon={mdiFileDocument}
            iconColor="warning"
            number={inactiveCoursesCount}
            label="Inactive Courses"
          />
        </div>

        <div className="mb-6">
          <CardBox>
            <div className="space-y-4">
              <h2 className="text-xl font-semibold mb-4">All Courses</h2>
              {coursesLoading ? (
                <div className="text-center py-4">Loading courses...</div>
              ) : courses.length === 0 ? (
                <div className="text-center py-4 text-gray-500">No courses found</div>
              ) : (
                <div className="space-y-3">
                  {courses.slice(0, 10).map((course) => (
                    <div key={course.id} className="p-4 border rounded-lg dark:border-slate-700">
                      <div className="flex justify-between items-start">
                        <div className="flex-1">
                          <h3 className="font-semibold text-lg">{course.name}</h3>
                          <p className="text-sm text-gray-500 dark:text-slate-400 mt-1">
                            Instructor: {getInstructorName(course)}
                          </p>
                          <p className="text-sm text-gray-500 dark:text-slate-400">
                            Created: {new Date(course.created_at).toLocaleDateString()}
                          </p>
                        </div>
                        <div className="text-right ml-4">
                          <span className={`px-3 py-1 rounded-full text-xs font-semibold ${
                            course.is_active 
                              ? "bg-green-100 text-green-800 dark:bg-green-900 dark:text-green-200" 
                              : "bg-red-100 text-red-800 dark:bg-red-900 dark:text-red-200"
                          }`}>
                            {course.is_active ? "Active" : "Inactive"}
                          </span>
                        </div>
                      </div>
                    </div>
                  ))}
                  {courses.length > 10 && (
                    <div className="text-center text-sm text-gray-500 dark:text-slate-400 pt-2">
                      Showing 10 of {courses.length} courses
                    </div>
                  )}
                </div>
              )}
            </div>
          </CardBox>
        </div>

        <div className="mb-6 grid grid-cols-1 gap-6 lg:grid-cols-2">
          <CardBox>
            <div className="space-y-4">
              <h2 className="text-xl font-semibold mb-4">System Statistics</h2>
              <div className="space-y-3">
                <div className="flex justify-between items-center p-3 bg-gray-50 dark:bg-slate-800 rounded-lg">
                  <span className="text-gray-600 dark:text-slate-300">Total Courses</span>
                  <span className="font-semibold">{courses.length}</span>
                </div>
                <div className="flex justify-between items-center p-3 bg-gray-50 dark:bg-slate-800 rounded-lg">
                  <span className="text-gray-600 dark:text-slate-300">Active Courses</span>
                  <span className="font-semibold text-green-600">{activeCoursesCount}</span>
                </div>
                <div className="flex justify-between items-center p-3 bg-gray-50 dark:bg-slate-800 rounded-lg">
                  <span className="text-gray-600 dark:text-slate-300">Inactive Courses</span>
                  <span className="font-semibold text-red-600">{inactiveCoursesCount}</span>
                </div>
              </div>
            </div>
          </CardBox>

          <CardBox>
            <div className="space-y-4">
              <h2 className="text-xl font-semibold mb-2">Admin Information</h2>
              <div className="space-y-3">
                <div>
                  <p className="text-sm text-gray-500 dark:text-slate-400">Name</p>
                  <p className="font-semibold">{getDisplayName(user)}</p>
                </div>
                <div>
                  <p className="text-sm text-gray-500 dark:text-slate-400">Email</p>
                  <p className="font-semibold">{user.email}</p>
                </div>
                <div>
                  <p className="text-sm text-gray-500 dark:text-slate-400">Role</p>
                  <p className="font-semibold">{user.role}</p>
                </div>
                <div>
                  <p className="text-sm text-gray-500 dark:text-slate-400">Status</p>
                  <p className="font-semibold">{user.is_active ? "Active" : "Inactive"}</p>
                </div>
              </div>
            </div>
          </CardBox>
        </div>
      </SectionMain>
    );
  }

  // Fallback for unknown roles
  return (
    <SectionMain>
      <SectionTitleLineWithButton icon={mdiChartTimelineVariant} title="Dashboard" main />
      <CardBox>
        <div className="text-center py-8">
          <p className="text-lg text-gray-500">Unknown role: {user.role}</p>
        </div>
      </CardBox>
    </SectionMain>
  );
}

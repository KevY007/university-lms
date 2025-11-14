"use client";

import { mdiSchool, mdiBookEducation, mdiPlus, mdiDelete, mdiPencil } from "@mdi/js";
import SectionMain from "../_components/Section/Main";
import SectionTitleLineWithButton from "../_components/Section/TitleLineWithButton";
import CardBox from "../_components/CardBox";
import CardBoxModal from "../_components/CardBox/Modal";
import Button from "../_components/Button";
import FormField from "../_components/FormField";
import { useEffect, useState } from "react";
import { 
  fetchCourses, 
  fetchActiveCourses, 
  Course, 
  User, 
  fetchUser, 
  fetchMyCourses, 
  RegisteredCourse,
  createCourse,
  deleteCourse,
  updateCourse,
  fetchUsers,
  CreateCourseRequest,
  ApiError
} from "@/lib/api";
import { Field, Formik } from "formik";

export default function CoursesPage() {
  const [courses, setCourses] = useState<Course[]>([]);
  const [myCourses, setMyCourses] = useState<RegisteredCourse[]>([]);
  const [availableCourses, setAvailableCourses] = useState<Course[]>([]);
  const [loading, setLoading] = useState(true);
  const [user, setUser] = useState<User | null>(null);
  const [facultyUsers, setFacultyUsers] = useState<User[]>([]);
  const [activeTab, setActiveTab] = useState<"available" | "my-courses" | "teaching" | "students">("available");
  
  // Modal states
  const [isAddModalActive, setIsAddModalActive] = useState(false);
  const [isDeleteModalActive, setIsDeleteModalActive] = useState(false);
  const [isEditModalActive, setIsEditModalActive] = useState(false);
  const [selectedCourse, setSelectedCourse] = useState<Course | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const loadData = async () => {
      try {
        const userData = await fetchUser();
        setUser(userData);

        if (userData.role === "Admin") {
          // Admin sees all courses
          const allCourses = await fetchCourses(1, 100);
          setCourses(allCourses);
          
          // Fetch faculty users for instructor selection
          try {
            const users = await fetchUsers(1, 100);
            const faculty = users.filter(u => u.role === "Faculty");
            setFacultyUsers(faculty);
          } catch (err) {
            console.error("Failed to fetch faculty users:", err);
          }
        } else if (userData.role === "Student") {
          // Student sees available courses and their registered courses
          const activeCourses = await fetchActiveCourses(1, 100);
          setAvailableCourses(activeCourses);
          
          const registeredCourses = await fetchMyCourses(1, 100);
          setMyCourses(registeredCourses);
        } else if (userData.role === "Faculty") {
          // Faculty sees courses they teach and students registered in their courses
          const allCourses = await fetchCourses(1, 100);
          const teachingCourses = allCourses.filter(c => c.instructor_id === userData.id);
          setCourses(teachingCourses);
          
          const registeredCourses = await fetchMyCourses(1, 100);
          const relevantRegistrations = registeredCourses.filter(rc => 
            teachingCourses.some(tc => tc.id === rc.course_id)
          );
          setMyCourses(relevantRegistrations);
        }
      } catch (error) {
        console.error("Failed to load courses:", error);
        setError(error instanceof ApiError ? error.message : "Failed to load courses");
      } finally {
        setLoading(false);
      }
    };

    loadData();
  }, []);

  const handleAddCourse = async (values: CreateCourseRequest) => {
    try {
      setError(null);
      const newCourse = await createCourse(values);
      // Reload courses
      const allCourses = await fetchCourses(1, 100);
      setCourses(allCourses);
      setIsAddModalActive(false);
    } catch (err) {
      const errorMessage = err instanceof ApiError ? err.message : "Failed to create course";
      setError(errorMessage);
      console.error("Create course error:", err);
    }
  };

  const handleDeleteCourse = async () => {
    if (!selectedCourse) return;
    
    try {
      setError(null);
      await deleteCourse(selectedCourse.id);
      // Reload courses
      const allCourses = await fetchCourses(1, 100);
      setCourses(allCourses);
      setIsDeleteModalActive(false);
      setSelectedCourse(null);
    } catch (err) {
      const errorMessage = err instanceof ApiError ? err.message : "Failed to delete course";
      setError(errorMessage);
      console.error("Delete course error:", err);
    }
  };

  const handleEditCourse = async (values: { name: string; instructor_id: number }) => {
    if (!selectedCourse) return;
    
    try {
      setError(null);
      await updateCourse(selectedCourse.id, values);
      // Reload courses
      const allCourses = await fetchCourses(1, 100);
      setCourses(allCourses);
      setIsEditModalActive(false);
      setSelectedCourse(null);
    } catch (err) {
      const errorMessage = err instanceof ApiError ? err.message : "Failed to update course";
      setError(errorMessage);
      console.error("Update course error:", err);
    }
  };

  const getIcon = () => {
    if (!user) return mdiSchool;
    return user.role === "Admin" ? mdiSchool : mdiBookEducation;
  };

  const getTitle = () => {
    if (!user) return "Courses";
    if (user.role === "Admin") return "Courses Management";
    if (user.role === "Faculty") return "My Courses";
    return "Courses";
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

  if (!user) {
    return (
      <SectionMain>
        <div className="flex items-center justify-center h-64">
          <div className="text-lg text-red-600">Failed to load user data</div>
        </div>
      </SectionMain>
    );
  }

  // Admin View
  if (user.role === "Admin") {
    return (
      <SectionMain>
        <SectionTitleLineWithButton icon={getIcon()} title={getTitle()} main>
          <Button
            icon={mdiPlus}
            label="Add Course"
            color="info"
            roundedFull
            small
            onClick={() => setIsAddModalActive(true)}
          />
        </SectionTitleLineWithButton>

        {error && (
          <div className="mb-4 p-3 bg-red-100 text-red-700 rounded-md dark:bg-red-900/20 dark:text-red-400">
            {error}
          </div>
        )}

        <CardBox>
          <div className="space-y-4">
            <h2 className="text-xl font-semibold mb-4">All Courses</h2>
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
                      <div className="flex items-center space-x-2 ml-4">
                        <Button
                          icon={mdiPencil}
                          color="info"
                          small
                          onClick={() => {
                            setSelectedCourse(course);
                            setIsEditModalActive(true);
                          }}
                        />
                        <Button
                          icon={mdiDelete}
                          color="danger"
                          small
                          onClick={() => {
                            setSelectedCourse(course);
                            setIsDeleteModalActive(true);
                          }}
                        />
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

        {/* Add Course Modal */}
        {isAddModalActive && (
          <Formik
            initialValues={{
              name: "",
              instructor_id: facultyUsers.length > 0 ? facultyUsers[0].id : 0,
            }}
            onSubmit={handleAddCourse}
          >
            {({ submitForm }) => (
              <CardBoxModal
                title="Add New Course"
                buttonColor="info"
                buttonLabel="Create Course"
                isActive={isAddModalActive}
                onConfirm={submitForm}
                onCancel={() => {
                  setIsAddModalActive(false);
                  setError(null);
                }}
              >
                {error && (
                  <div className="mb-4 p-3 bg-red-100 text-red-700 rounded-md dark:bg-red-900/20 dark:text-red-400">
                    {error}
                  </div>
                )}
                <FormField label="Course Name" labelFor="name">
                  {({ className }) => (
                    <Field
                      name="name"
                      id="name"
                      placeholder="Enter course name"
                      className={className}
                      required
                    />
                  )}
                </FormField>
                <FormField label="Instructor" labelFor="instructor_id">
                  {({ className }) => (
                    <Field name="instructor_id" id="instructor_id" component="select" className={className}>
                      {facultyUsers.length === 0 ? (
                        <option value={0}>No faculty available</option>
                      ) : (
                        facultyUsers.map((faculty) => (
                          <option key={faculty.id} value={faculty.id}>
                            {faculty.first_name} {faculty.last_name} ({faculty.email})
                          </option>
                        ))
                      )}
                    </Field>
                  )}
                </FormField>
              </CardBoxModal>
            )}
          </Formik>
        )}

        {/* Edit Course Modal */}
        {isEditModalActive && selectedCourse && (
          <Formik
            initialValues={{
              name: selectedCourse.name,
              instructor_id: selectedCourse.instructor_id,
            }}
            onSubmit={handleEditCourse}
          >
            {({ submitForm }) => (
              <CardBoxModal
                title="Edit Course"
                buttonColor="info"
                buttonLabel="Update Course"
                isActive={isEditModalActive}
                onConfirm={submitForm}
                onCancel={() => {
                  setIsEditModalActive(false);
                  setSelectedCourse(null);
                  setError(null);
                }}
              >
                {error && (
                  <div className="mb-4 p-3 bg-red-100 text-red-700 rounded-md dark:bg-red-900/20 dark:text-red-400">
                    {error}
                  </div>
                )}
                <FormField label="Course Name" labelFor="name">
                  {({ className }) => (
                    <Field
                      name="name"
                      id="name"
                      placeholder="Enter course name"
                      className={className}
                      required
                    />
                  )}
                </FormField>
                <FormField label="Instructor" labelFor="instructor_id">
                  {({ className }) => (
                    <Field name="instructor_id" id="instructor_id" component="select" className={className}>
                      {facultyUsers.map((faculty) => (
                        <option key={faculty.id} value={faculty.id}>
                          {faculty.first_name} {faculty.last_name} ({faculty.email})
                        </option>
                      ))}
                    </Field>
                  )}
                </FormField>
              </CardBoxModal>
            )}
          </Formik>
        )}

        {/* Delete Course Modal */}
        {isDeleteModalActive && selectedCourse && (
          <CardBoxModal
            title="Delete Course"
            buttonColor="danger"
            buttonLabel="Delete"
            isActive={isDeleteModalActive}
            onConfirm={handleDeleteCourse}
            onCancel={() => {
              setIsDeleteModalActive(false);
              setSelectedCourse(null);
              setError(null);
            }}
          >
            {error && (
              <div className="mb-4 p-3 bg-red-100 text-red-700 rounded-md dark:bg-red-900/20 dark:text-red-400">
                {error}
              </div>
            )}
            <p className="mb-4">
              Are you sure you want to delete the course <strong>{selectedCourse.name}</strong>? This action cannot be undone.
            </p>
          </CardBoxModal>
        )}
      </SectionMain>
    );
  }

  // Student View
  if (user.role === "Student") {
    return (
      <SectionMain>
        <SectionTitleLineWithButton icon={getIcon()} title={getTitle()} main />

        <CardBox>
          <div className="space-y-4">
            <div className="flex border-b dark:border-slate-700 mb-4">
              <button
                onClick={() => setActiveTab("available")}
                className={`px-4 py-2 font-semibold ${
                  activeTab === "available"
                    ? "border-b-2 border-blue-500 text-blue-600 dark:text-blue-400"
                    : "text-gray-600 dark:text-slate-400 hover:text-gray-800 dark:hover:text-slate-200"
                }`}
              >
                Available Courses
              </button>
              <button
                onClick={() => setActiveTab("my-courses")}
                className={`px-4 py-2 font-semibold ${
                  activeTab === "my-courses"
                    ? "border-b-2 border-blue-500 text-blue-600 dark:text-blue-400"
                    : "text-gray-600 dark:text-slate-400 hover:text-gray-800 dark:hover:text-slate-200"
                }`}
              >
                My Courses ({myCourses.length})
              </button>
            </div>

            {activeTab === "available" ? (
              <>
                <h2 className="text-xl font-semibold mb-4">Available Courses</h2>
                {availableCourses.length === 0 ? (
                  <p className="text-gray-600 dark:text-slate-400">No courses available.</p>
                ) : (
                  <div className="space-y-3">
                    {availableCourses.map((course) => (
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
                          </div>
                          <div className="text-right ml-4">
                            <span className="px-3 py-1 rounded-full text-xs font-semibold bg-green-100 text-green-800 dark:bg-green-900 dark:text-green-200">
                              Active
                            </span>
                          </div>
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </>
            ) : (
              <>
                <h2 className="text-xl font-semibold mb-4">My Registered Courses</h2>
                {myCourses.length === 0 ? (
                  <p className="text-gray-600 dark:text-slate-400">You haven't registered for any courses yet.</p>
                ) : (
                  <div className="space-y-3">
                    {myCourses.map((registeredCourse) => (
                      <div
                        key={registeredCourse.id}
                        className="p-4 border rounded-lg dark:border-slate-700 hover:bg-gray-50 dark:hover:bg-slate-700"
                      >
                        <div className="flex justify-between items-start">
                          <div className="flex-1">
                            <h3 className="font-semibold text-lg">{registeredCourse.course?.name || "Unknown Course"}</h3>
                            {registeredCourse.course?.instructor && (
                              <p className="text-sm text-gray-500 dark:text-slate-400 mt-1">
                                Instructor: {registeredCourse.course.instructor.first_name} {registeredCourse.course.instructor.last_name}
                              </p>
                            )}
                            <p className="text-sm text-gray-500 dark:text-slate-400 mt-1">
                              Registered: {new Date(registeredCourse.created_at).toLocaleDateString()}
                            </p>
                          </div>
                          <div className="text-right ml-4">
                            <span
                              className={`px-3 py-1 rounded-full text-xs font-semibold ${
                                registeredCourse.is_active
                                  ? "bg-green-100 text-green-800 dark:bg-green-900 dark:text-green-200"
                                  : "bg-gray-100 text-gray-800 dark:bg-gray-900 dark:text-gray-200"
                              }`}
                            >
                              {registeredCourse.is_active ? "Active" : "Inactive"}
                            </span>
                          </div>
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </>
            )}
          </div>
        </CardBox>
      </SectionMain>
    );
  }

  // Faculty View
  if (user.role === "Faculty") {
    return (
      <SectionMain>
        <SectionTitleLineWithButton icon={getIcon()} title={getTitle()} main />

        <CardBox>
          <div className="space-y-4">
            <div className="flex border-b dark:border-slate-700 mb-4">
              <button
                onClick={() => setActiveTab("teaching")}
                className={`px-4 py-2 font-semibold ${
                  activeTab === "teaching"
                    ? "border-b-2 border-blue-500 text-blue-600 dark:text-blue-400"
                    : "text-gray-600 dark:text-slate-400 hover:text-gray-800 dark:hover:text-slate-200"
                }`}
              >
                My Teaching Courses ({courses.length})
              </button>
              <button
                onClick={() => setActiveTab("students")}
                className={`px-4 py-2 font-semibold ${
                  activeTab === "students"
                    ? "border-b-2 border-blue-500 text-blue-600 dark:text-blue-400"
                    : "text-gray-600 dark:text-slate-400 hover:text-gray-800 dark:hover:text-slate-200"
                }`}
              >
                Registered Students ({myCourses.length})
              </button>
            </div>

            {activeTab === "teaching" ? (
              <>
                <h2 className="text-xl font-semibold mb-4">Courses I Teach</h2>
                {courses.length === 0 ? (
                  <p className="text-gray-600 dark:text-slate-400">You are not assigned to any courses.</p>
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
                            <p className="text-sm text-gray-500 dark:text-slate-400 mt-1">
                              Course ID: {course.id}
                            </p>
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
              </>
            ) : (
              <>
                <h2 className="text-xl font-semibold mb-4">Students Registered in My Courses</h2>
                {myCourses.length === 0 ? (
                  <p className="text-gray-600 dark:text-slate-400">No students registered in your courses yet.</p>
                ) : (
                  <div className="space-y-3">
                    {myCourses.map((registration) => (
                      <div
                        key={registration.id}
                        className="p-4 border rounded-lg dark:border-slate-700 hover:bg-gray-50 dark:hover:bg-slate-700"
                      >
                        <div className="flex justify-between items-start">
                          <div className="flex-1">
                            <h3 className="font-semibold text-lg">
                              {registration.user?.first_name} {registration.user?.last_name} ({registration.user?.email})
                            </h3>
                            <p className="text-sm text-gray-500 dark:text-slate-400 mt-1">
                              Course: {registration.course?.name || "Unknown"}
                            </p>
                            <p className="text-sm text-gray-500 dark:text-slate-400 mt-1">
                              Registered: {new Date(registration.created_at).toLocaleDateString()}
                            </p>
                          </div>
                          <div className="text-right ml-4">
                            <span
                              className={`px-3 py-1 rounded-full text-xs font-semibold ${
                                registration.is_active
                                  ? "bg-green-100 text-green-800 dark:bg-green-900 dark:text-green-200"
                                  : "bg-gray-100 text-gray-800 dark:bg-gray-900 dark:text-gray-200"
                              }`}
                            >
                              {registration.is_active ? "Active" : "Inactive"}
                            </span>
                          </div>
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </>
            )}
          </div>
        </CardBox>
      </SectionMain>
    );
  }

  return null;
}


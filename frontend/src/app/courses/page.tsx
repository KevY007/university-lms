"use client";

import { mdiSchool, mdiBookEducation, mdiPlus, mdiDelete, mdiPencil, mdiAccountPlus, mdiAccountMinus, mdiAccountGroup } from "@mdi/js";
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
  ApiError,
  enrollUserToCourse,
  unenrollUserFromCourse,
  fetchAllRegisteredCourses,
  fetchCourseStudents
} from "@/lib/api";
import { Field, Formik } from "formik";

export default function CoursesPage() {
  const [courses, setCourses] = useState<Course[]>([]);
  const [myCourses, setMyCourses] = useState<RegisteredCourse[]>([]);
  const [allMyCourses, setAllMyCourses] = useState<RegisteredCourse[]>([]); // All registrations for filtering
  const [availableCourses, setAvailableCourses] = useState<Course[]>([]);
  const [loading, setLoading] = useState(true);
  const [user, setUser] = useState<User | null>(null);
  const [facultyUsers, setFacultyUsers] = useState<User[]>([]);
  const [allUsers, setAllUsers] = useState<User[]>([]);
  const [courseStudents, setCourseStudents] = useState<{ [courseId: number]: RegisteredCourse[] }>({});
  const [activeTab, setActiveTab] = useState<"available" | "my-courses" | "past-courses" | "teaching" | "taught" | "active" | "inactive">("active");
  const [enrollModalActive, setEnrollModalActive] = useState(false);
  const [unenrollModalActive, setUnenrollModalActive] = useState(false);
  const [selectedCourseForEnroll, setSelectedCourseForEnroll] = useState<Course | null>(null);
  const [showStudents, setShowStudents] = useState<{ [courseId: number]: boolean }>({});
  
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
          // Admin sees all courses, default to active tab
          setActiveTab("active");
          const coursesResponse = await fetchCourses(1, 100);
          setCourses(coursesResponse.items);
          
          // Fetch users for instructor selection and enrollment
          try {
            const usersResponse = await fetchUsers(1, 100);
            const faculty = usersResponse.items.filter(u => u.role === "Faculty");
            setFacultyUsers(faculty);
            setAllUsers(usersResponse.items);
          } catch (err) {
            console.error("Failed to fetch users:", err);
          }
        } else if (userData.role === "Student") {
          // Student sees available courses and their registered courses
          // Default tab is "my-courses"
          setActiveTab("my-courses");
          const registeredCourses = await fetchMyCourses(1, 100);
          setAllMyCourses(registeredCourses);
          // Current courses: course.is_active = true (past courses: course.is_active = false)
          const currentCourses = registeredCourses.filter(rc => 
            rc.course?.is_active === true
          );
          setMyCourses(currentCourses);
          // Fetch active courses and filter out courses the student is already enrolled in
          const activeCourses = await fetchActiveCourses(1, 100);
          const enrolledCourseIds = registeredCourses.map(rc => rc.course_id);
          const availableCourses = activeCourses.filter(course => !enrolledCourseIds.includes(course.id));
          setAvailableCourses(availableCourses);
        } else if (userData.role === "Faculty") {
          // Faculty sees courses they teach and students registered in their courses
          // Default tab is "teaching" (active courses)
          setActiveTab("teaching");
          const coursesResponse = await fetchCourses(1, 100);
          const allTeachingCourses = coursesResponse.items.filter(c => c.instructor_id === userData.id);
          // Store all courses, we'll filter by active/inactive in the UI
          setCourses(allTeachingCourses);
          
          // Fetch students for all courses that faculty teaches
          const allRegistrations: RegisteredCourse[] = [];
          for (const course of allTeachingCourses) {
            try {
              const students = await fetchCourseStudents(course.id, 1, 100);
              allRegistrations.push(...students);
            } catch (err) {
              console.error(`Failed to fetch students for course ${course.id}:`, err);
            }
          }
          setMyCourses(allRegistrations);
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
      const coursesResponse = await fetchCourses(1, 100);
      setCourses(coursesResponse.items);
      setIsAddModalActive(false);
    } catch (err) {
      const errorMessage = err instanceof ApiError ? err.message : "Failed to create course";
      setError(errorMessage);
      console.error("Create course error:", err);
    }
  };

  const handleSetInactiveCourse = async () => {
    if (!selectedCourse) return;
    
    try {
      setError(null);
      await updateCourse(selectedCourse.id, { is_active: false });
      // Reload courses
      const coursesResponse = await fetchCourses(1, 100);
      setCourses(coursesResponse.items);
      setIsDeleteModalActive(false);
      setSelectedCourse(null);
    } catch (err) {
      const errorMessage = err instanceof ApiError ? err.message : "Failed to set course inactive";
      setError(errorMessage);
      console.error("Set course inactive error:", err);
    }
  };

  const handleEditCourse = async (values: { name: string; instructor_id: number; is_active?: boolean | string }) => {
    if (!selectedCourse) return;
    
    // Convert string to boolean if needed
    const updateData: { name: string; instructor_id: number; is_active?: boolean } = {
      name: values.name,
      instructor_id: values.instructor_id,
    };
    if (values.is_active !== undefined) {
      updateData.is_active = typeof values.is_active === 'string' ? values.is_active === 'true' : values.is_active;
    }
    
    try {
      setError(null);
      await updateCourse(selectedCourse.id, updateData);
      // Reload courses
      const coursesResponse = await fetchCourses(1, 100);
      setCourses(coursesResponse.items);
      setIsEditModalActive(false);
      setSelectedCourse(null);
    } catch (err) {
      const errorMessage = err instanceof ApiError ? err.message : "Failed to update course";
      setError(errorMessage);
      console.error("Update course error:", err);
    }
  };

  const loadCourseStudents = async (courseId: number) => {
    try {
      // Use the course-specific endpoint which works for both Admin and Faculty
      const students = await fetchCourseStudents(courseId, 1, 100);
      // Filter for active registrations only
      const activeStudents = students; // All registrations are active (no inactive registrations)
      setCourseStudents(prev => ({ ...prev, [courseId]: activeStudents }));
    } catch (err) {
      console.error("Failed to load course students:", err);
    }
  };

  const handleEnrollUser = async (courseId: number, userIdentifier: string) => {
    try {
      setError(null);
      // Find user by ID or email
      let userId: number | null = null;
      
      // Try to parse as number (account ID)
      const parsedId = parseInt(userIdentifier.trim());
      if (!isNaN(parsedId)) {
        const userById = allUsers.find(u => u.id === parsedId);
        if (userById) {
          userId = userById.id;
        } else {
          throw new Error("User with this Account ID not found");
        }
      } else {
        // Try to find by email
        const userByEmail = allUsers.find(u => u.email.toLowerCase() === userIdentifier.toLowerCase().trim());
        if (userByEmail) {
          userId = userByEmail.id;
        } else {
          throw new Error("User with this email not found");
        }
      }
      
      if (!userId) {
        throw new Error("User not found");
      }
      
      await enrollUserToCourse(courseId, userId);
      // Reload course students
      await loadCourseStudents(courseId);
      setEnrollModalActive(false);
      setShowStudents(prev => ({ ...prev, [courseId]: true }));
    } catch (err) {
      const errorMessage = err instanceof ApiError ? err.message : (err instanceof Error ? err.message : "Failed to enroll user");
      setError(errorMessage);
      console.error("Enroll user error:", err);
    }
  };

  const handleUnenrollUserByIdentifier = async (courseId: number, userIdentifier: string) => {
    try {
      setError(null);
      // Find user by ID or email
      let userId: number | null = null;
      
      // Try to parse as number (account ID)
      const parsedId = parseInt(userIdentifier.trim());
      if (!isNaN(parsedId)) {
        const userById = allUsers.find(u => u.id === parsedId);
        if (userById) {
          userId = userById.id;
        } else {
          throw new Error("User with this Account ID not found");
        }
      } else {
        // Try to find by email
        const userByEmail = allUsers.find(u => u.email.toLowerCase() === userIdentifier.toLowerCase().trim());
        if (userByEmail) {
          userId = userByEmail.id;
        } else {
          throw new Error("User with this email not found");
        }
      }
      
      if (!userId) {
        throw new Error("User not found");
      }
      
      await unenrollUserFromCourse(courseId, userId);
      // Reload course students
      await loadCourseStudents(courseId);
      setUnenrollModalActive(false);
    } catch (err) {
      const errorMessage = err instanceof ApiError ? err.message : (err instanceof Error ? err.message : "Failed to unenroll user");
      setError(errorMessage);
      console.error("Unenroll user error:", err);
    }
  };

  const handleUnenrollUser = async (courseId: number, userId: number) => {
    try {
      setError(null);
      await unenrollUserFromCourse(courseId, userId);
      // Reload course students
      await loadCourseStudents(courseId);
    } catch (err) {
      const errorMessage = err instanceof ApiError ? err.message : "Failed to unenroll user";
      setError(errorMessage);
      console.error("Unenroll user error:", err);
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
            <div className="flex border-b dark:border-slate-700 mb-4">
              <button
                onClick={() => setActiveTab("active")}
                className={`px-4 py-2 font-semibold ${
                  activeTab === "active"
                    ? "border-b-2 border-blue-500 text-blue-600 dark:text-blue-400"
                    : "text-gray-600 dark:text-slate-400 hover:text-gray-800 dark:hover:text-slate-200"
                }`}
              >
                Active Courses ({courses.filter(c => c.is_active).length})
              </button>
              <button
                onClick={() => setActiveTab("inactive")}
                className={`px-4 py-2 font-semibold ${
                  activeTab === "inactive"
                    ? "border-b-2 border-blue-500 text-blue-600 dark:text-blue-400"
                    : "text-gray-600 dark:text-slate-400 hover:text-gray-800 dark:hover:text-slate-200"
                }`}
              >
                Inactive Courses ({courses.filter(c => !c.is_active).length})
              </button>
            </div>

            {activeTab === "active" ? (
              <>
                <h2 className="text-xl font-semibold mb-4">Active Courses</h2>
                {courses.filter(c => c.is_active).length === 0 ? (
                  <p className="text-gray-600 dark:text-slate-400">No active courses available.</p>
                ) : (
                  <div className="space-y-3">
                    {courses.filter(c => c.is_active).map((course) => (
                      <div
                        key={course.id}
                        className="p-4 border rounded-lg dark:border-slate-700 hover:bg-gray-50 dark:hover:bg-slate-700"
                      >
                        <div className="flex justify-between items-start">
                          <div className="flex-1 cursor-pointer" onClick={() => window.location.href = `/courses/${course.id}`}>
                            <h3 className="font-semibold text-lg hover:text-blue-600 dark:hover:text-blue-400">{course.name}</h3>
                            {course.instructor && (
                              <p className="text-sm text-gray-500 dark:text-slate-400 mt-1">
                                Instructor: {course.instructor.first_name} {course.instructor.last_name} ({course.instructor.email})
                              </p>
                            )}
                            <p className="text-sm text-gray-500 dark:text-slate-400">
                              Status: <span className="text-green-600">Active</span>
                            </p>
                          </div>
                          <div className="flex items-center space-x-2 ml-4" onClick={(e) => e.stopPropagation()}>
                            <Button
                              icon={mdiAccountPlus}
                              color="success"
                              small
                              label="Enroll"
                              onClick={() => {
                                setSelectedCourseForEnroll(course);
                                setEnrollModalActive(true);
                              }}
                            />
                            <Button
                              icon={mdiAccountMinus}
                              color="warning"
                              small
                              label="Unenroll"
                              onClick={() => {
                                setSelectedCourseForEnroll(course);
                                setUnenrollModalActive(true);
                                loadCourseStudents(course.id);
                              }}
                            />
                            <Button
                              icon={mdiAccountGroup}
                              color="info"
                              small
                              label={showStudents[course.id] ? "Hide Students" : "Show Students"}
                              onClick={async () => {
                                if (!showStudents[course.id]) {
                                  await loadCourseStudents(course.id);
                                }
                                setShowStudents(prev => ({ ...prev, [course.id]: !prev[course.id] }));
                              }}
                            />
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
                            <span className="px-3 py-1 rounded-full text-xs font-semibold bg-green-100 text-green-800 dark:bg-green-900 dark:text-green-200">
                              Active
                            </span>
                          </div>
                        </div>
                        {/* Show enrolled students */}
                        {showStudents[course.id] && courseStudents[course.id] && courseStudents[course.id].length > 0 && (
                          <div className="mt-3 pt-3 border-t dark:border-slate-700">
                            <p className="text-sm font-semibold mb-2">Enrolled Students ({courseStudents[course.id].length}):</p>
                            <div className="space-y-2">
                              {courseStudents[course.id].map((reg) => (
                                <div key={reg.id} className="flex items-center justify-between text-sm">
                                  <span>
                                    {reg.user?.first_name} {reg.user?.last_name} ({reg.user?.email}) - ID: {reg.user_id}
                                  </span>
                                  <Button
                                    icon={mdiAccountMinus}
                                    color="danger"
                                    small
                                    label="Unenroll"
                                    onClick={() => handleUnenrollUser(course.id, reg.user_id)}
                                  />
                                </div>
                              ))}
                            </div>
                          </div>
                        )}
                        {showStudents[course.id] && courseStudents[course.id] && courseStudents[course.id].length === 0 && (
                          <div className="mt-3 pt-3 border-t dark:border-slate-700">
                            <p className="text-sm text-gray-500 dark:text-slate-400">No enrolled students.</p>
                          </div>
                        )}
                      </div>
                    ))}
                  </div>
                )}
              </>
            ) : activeTab === "inactive" ? (
              <>
                <h2 className="text-xl font-semibold mb-4">Inactive Courses</h2>
                {courses.filter(c => !c.is_active).length === 0 ? (
                  <p className="text-gray-600 dark:text-slate-400">No inactive courses available.</p>
                ) : (
                  <div className="space-y-3">
                    {courses.filter(c => !c.is_active).map((course) => (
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
                              Status: <span className="text-red-600">Inactive</span>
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
                              color="success"
                              small
                              label="Active"
                              onClick={async () => {
                                try {
                                  setError(null);
                                  await updateCourse(course.id, { is_active: true });
                                  // Reload courses
                                  const coursesResponse = await fetchCourses(1, 100);
                                  setCourses(coursesResponse.items);
                                } catch (err) {
                                  const errorMessage = err instanceof ApiError ? err.message : "Failed to set course active";
                                  setError(errorMessage);
                                  console.error("Set course active error:", err);
                                }
                              }}
                            />
                            <span className="px-3 py-1 rounded-full text-xs font-semibold bg-red-100 text-red-800 dark:bg-red-900 dark:text-red-200">
                              Inactive
                            </span>
                          </div>
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </>
            ) : null}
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
              is_active: selectedCourse.is_active ?? true,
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
                <FormField label="Status" labelFor="is_active">
                  {({ className }) => (
                    <Field name="is_active" id="is_active" component="select" className={className}>
                      <option value="true">Active</option>
                      <option value="false">Inactive</option>
                    </Field>
                  )}
                </FormField>
              </CardBoxModal>
            )}
          </Formik>
        )}

        {/* Set Inactive Course Modal */}
        {isDeleteModalActive && selectedCourse && (
          <CardBoxModal
            title="Set Course Inactive"
            buttonColor="danger"
            buttonLabel="Inactive"
            isActive={isDeleteModalActive}
            onConfirm={handleSetInactiveCourse}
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
              Are you sure you want to set the course <strong>{selectedCourse.name}</strong> as inactive? This will hide it from active course listings.
            </p>
          </CardBoxModal>
        )}

        {/* Enroll User Modal */}
        {enrollModalActive && selectedCourseForEnroll && (
          <Formik
            initialValues={{
              user_identifier: "",
            }}
            onSubmit={async (values) => {
              if (values.user_identifier) {
                await handleEnrollUser(selectedCourseForEnroll.id, values.user_identifier);
              }
            }}
          >
            {({ submitForm }) => (
              <CardBoxModal
                title={`Enroll User to ${selectedCourseForEnroll.name}`}
                buttonColor="success"
                buttonLabel="Enroll"
                isActive={enrollModalActive}
                onConfirm={submitForm}
                onCancel={() => {
                  setEnrollModalActive(false);
                  setSelectedCourseForEnroll(null);
                  setError(null);
                }}
              >
                {error && (
                  <div className="mb-4 p-3 bg-red-100 text-red-700 rounded-md dark:bg-red-900/20 dark:text-red-400">
                    {error}
                  </div>
                )}
                <FormField label="Account ID or Email" labelFor="user_identifier">
                  {({ className }) => (
                    <Field
                      name="user_identifier"
                      id="user_identifier"
                      placeholder="Enter Account ID (e.g., 123) or Email (e.g., user@example.com)"
                      className={className}
                      required
                    />
                  )}
                </FormField>
                <p className="text-sm text-gray-500 dark:text-slate-400 mt-2">
                  Enter the user's Account ID (numeric) or email address to enroll them in this course.
                </p>
              </CardBoxModal>
            )}
          </Formik>
        )}

        {/* Unenroll User Modal */}
        {unenrollModalActive && selectedCourseForEnroll && (
          <Formik
            initialValues={{
              user_identifier: "",
            }}
            onSubmit={async (values) => {
              if (values.user_identifier) {
                await handleUnenrollUserByIdentifier(selectedCourseForEnroll.id, values.user_identifier);
              }
            }}
          >
            {({ submitForm }) => (
              <CardBoxModal
                title={`Unenroll User from ${selectedCourseForEnroll.name}`}
                buttonColor="danger"
                buttonLabel="Unenroll"
                isActive={unenrollModalActive}
                onConfirm={submitForm}
                onCancel={() => {
                  setUnenrollModalActive(false);
                  setSelectedCourseForEnroll(null);
                  setError(null);
                }}
              >
                {error && (
                  <div className="mb-4 p-3 bg-red-100 text-red-700 rounded-md dark:bg-red-900/20 dark:text-red-400">
                    {error}
                  </div>
                )}
                <FormField label="Account ID or Email" labelFor="user_identifier">
                  {({ className }) => (
                    <Field
                      name="user_identifier"
                      id="user_identifier"
                      placeholder="Enter Account ID (e.g., 123) or Email (e.g., user@example.com)"
                      className={className}
                      required
                    />
                  )}
                </FormField>
                <p className="text-sm text-gray-500 dark:text-slate-400 mt-2">
                  Enter the user's Account ID (numeric) or email address to unenroll them from this course.
                </p>
              </CardBoxModal>
            )}
          </Formik>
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
                onClick={() => setActiveTab("my-courses")}
                className={`px-4 py-2 font-semibold ${
                  activeTab === "my-courses"
                    ? "border-b-2 border-blue-500 text-blue-600 dark:text-blue-400"
                    : "text-gray-600 dark:text-slate-400 hover:text-gray-800 dark:hover:text-slate-200"
                }`}
              >
                Current Courses ({myCourses.length})
              </button>
              <button
                onClick={() => setActiveTab("past-courses")}
                className={`px-4 py-2 font-semibold ${
                  activeTab === "past-courses"
                    ? "border-b-2 border-blue-500 text-blue-600 dark:text-blue-400"
                    : "text-gray-600 dark:text-slate-400 hover:text-gray-800 dark:hover:text-slate-200"
                }`}
              >
                Past Courses ({allMyCourses.filter(rc => rc.course?.is_active === false).length})
              </button>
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
            </div>

            {activeTab === "my-courses" ? (
              <>
                <h2 className="text-xl font-semibold mb-4">Current Courses</h2>
                {myCourses.length === 0 ? (
                  <p className="text-gray-600 dark:text-slate-400">You are not currently enrolled in any active courses.</p>
                ) : (
                  <div className="space-y-3">
                    {myCourses.map((registeredCourse) => (
                      <div
                        key={registeredCourse.id}
                        className="p-4 border rounded-lg dark:border-slate-700 hover:bg-gray-50 dark:hover:bg-slate-700"
                      >
                        <div className="flex justify-between items-start">
                          <div className="flex-1 cursor-pointer" onClick={() => registeredCourse.course && (window.location.href = `/courses/${registeredCourse.course.id}`)}>
                            <h3 className="font-semibold text-lg hover:text-blue-600 dark:hover:text-blue-400">{registeredCourse.course?.name || "Unknown Course"}</h3>
                            {registeredCourse.course?.instructor && (
                              <p className="text-sm text-gray-500 dark:text-slate-400 mt-1">
                                Instructor: {registeredCourse.course.instructor.first_name} {registeredCourse.course.instructor.last_name}
                              </p>
                            )}
                            <p className="text-sm text-gray-500 dark:text-slate-400 mt-1">
                              Enrolled: {new Date(registeredCourse.created_at).toLocaleDateString()}
                            </p>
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
            ) : activeTab === "past-courses" ? (
              <>
                <h2 className="text-xl font-semibold mb-4">Past Courses</h2>
                {allMyCourses.filter(rc => rc.course?.is_active === false).length === 0 ? (
                  <p className="text-gray-600 dark:text-slate-400">You have no past course registrations.</p>
                ) : (
                  <div className="space-y-3">
                    {allMyCourses
                      .filter(rc => rc.course?.is_active === false)
                      .map((registeredCourse) => (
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
                                Enrolled: {new Date(registeredCourse.created_at).toLocaleDateString()}
                              </p>
                              <p className="text-sm text-orange-500 dark:text-orange-400 mt-1">
                                Course is no longer active
                              </p>
                            </div>
                            <div className="text-right ml-4">
                              <span className="px-3 py-1 rounded-full text-xs font-semibold bg-gray-100 text-gray-800 dark:bg-gray-900 dark:text-gray-200">
                                Inactive
                              </span>
                            </div>
                          </div>
                        </div>
                      ))}
                  </div>
                )}
              </>
            ) : activeTab === "available" ? (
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
            ) : null}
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
                Current Courses ({courses.filter(c => c.is_active).length})
              </button>
              <button
                onClick={() => setActiveTab("taught")}
                className={`px-4 py-2 font-semibold ${
                  activeTab === "taught"
                    ? "border-b-2 border-blue-500 text-blue-600 dark:text-blue-400"
                    : "text-gray-600 dark:text-slate-400 hover:text-gray-800 dark:hover:text-slate-200"
                }`}
              >
                Past Courses ({courses.filter(c => !c.is_active).length})
              </button>
            </div>

            {activeTab === "teaching" ? (
              <>
                <h2 className="text-xl font-semibold mb-4">Courses Currently Teaching</h2>
                {courses.filter(c => c.is_active).length === 0 ? (
                  <p className="text-gray-600 dark:text-slate-400">You are not assigned to any active courses.</p>
                ) : (
                  <div className="space-y-3">
                    {courses.filter(c => c.is_active).map((course) => {
                      const registrationCount = myCourses.filter(reg => 
                        reg.course_id === course.id && reg.course?.is_active === true
                      ).length;
                      return (
                        <div
                          key={course.id}
                          className="p-4 border rounded-lg dark:border-slate-700 hover:bg-gray-50 dark:hover:bg-slate-700"
                        >
                          <div className="flex justify-between items-start">
                            <div className="flex-1 cursor-pointer" onClick={() => window.location.href = `/courses/${course.id}`}>
                              <h3 className="font-semibold text-lg hover:text-blue-600 dark:hover:text-blue-400">{course.name}</h3>
                              <p className="text-sm text-gray-500 dark:text-slate-400 mt-1">
                                Course ID: {course.id}
                              </p>
                              <p className="text-sm text-gray-500 dark:text-slate-400">
                                Created: {new Date(course.created_at).toLocaleDateString()}
                              </p>
                              <p className="text-sm text-gray-500 dark:text-slate-400">
                                Registrations: {registrationCount}
                              </p>
                            </div>
                            <div className="text-right ml-4">
                              <span className="px-3 py-1 rounded-full text-xs font-semibold bg-green-100 text-green-800 dark:bg-green-900 dark:text-green-200">
                                Active
                              </span>
                            </div>
                          </div>
                        </div>
                      );
                    })}
                  </div>
                )}
              </>
            ) : activeTab === "taught" ? (
              <>
                <h2 className="text-xl font-semibold mb-4">Courses I Taught</h2>
                {courses.filter(c => !c.is_active).length === 0 ? (
                  <p className="text-gray-600 dark:text-slate-400">You don't have any inactive courses.</p>
                ) : (
                  <div className="space-y-3">
                    {courses.filter(c => !c.is_active).map((course) => {
                      const registrationCount = myCourses.filter(reg => 
                        reg.course_id === course.id
                      ).length;
                      return (
                        <div
                          key={course.id}
                          className="p-4 border rounded-lg dark:border-slate-700 hover:bg-gray-50 dark:hover:bg-slate-700"
                        >
                          <div className="flex justify-between items-start">
                            <div className="flex-1 cursor-pointer" onClick={() => window.location.href = `/courses/${course.id}`}>
                              <h3 className="font-semibold text-lg hover:text-blue-600 dark:hover:text-blue-400">{course.name}</h3>
                              <p className="text-sm text-gray-500 dark:text-slate-400 mt-1">
                                Course ID: {course.id}
                              </p>
                              <p className="text-sm text-gray-500 dark:text-slate-400">
                                Created: {new Date(course.created_at).toLocaleDateString()}
                              </p>
                              <p className="text-sm text-gray-500 dark:text-slate-400">
                                Registrations: {registrationCount}
                              </p>
                            </div>
                            <div className="text-right ml-4">
                              <span className="px-3 py-1 rounded-full text-xs font-semibold bg-red-100 text-red-800 dark:bg-red-900 dark:text-red-200">
                                Inactive
                              </span>
                            </div>
                          </div>
                        </div>
                      );
                    })}
                  </div>
                )}
              </>
            ) : null}
          </div>
        </CardBox>
      </SectionMain>
    );
  }

  return null;
}


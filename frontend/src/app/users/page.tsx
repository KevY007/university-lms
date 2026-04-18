"use client";

import {
  mdiAccountGroup,
  mdiPlus,
  mdiDelete,
  mdiPencil,
  mdiEye,
} from "@mdi/js";
import SectionMain from "../_components/Section/Main";
import SectionTitleLineWithButton from "../_components/Section/TitleLineWithButton";
import CardBox from "../_components/CardBox";
import CardBoxModal from "../_components/CardBox/Modal";
import Button from "../_components/Button";
import Buttons from "../_components/Buttons";
import FormField from "../_components/FormField";
import FormCheckRadio from "../_components/FormField/CheckRadio";
import FormCheckRadioGroup from "../_components/FormField/CheckRadioGroup";
import UserAvatar from "../dashboard/_components/UserAvatar";
import { useEffect, useState } from "react";
import {
  fetchUsers,
  User,
  fetchUser,
  createUser,
  updateUser,
  deleteUser,
  CreateUserRequest,
  UpdateUserRequest,
  ApiError,
} from "@/lib/api";
import { Field, Formik } from "formik";

export default function UsersPage() {
  const [users, setUsers] = useState<User[]>([]);
  const [allUsers, setAllUsers] = useState<User[]>([]);
  const [loading, setLoading] = useState(true);
  const [currentUser, setCurrentUser] = useState<User | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [roleFilter, setRoleFilter] = useState<string>("all");

  // Modal states
  const [isAddModalActive, setIsAddModalActive] = useState(false);
  const [isEditModalActive, setIsEditModalActive] = useState(false);
  const [isViewModalActive, setIsViewModalActive] = useState(false);
  const [isDeleteModalActive, setIsDeleteModalActive] = useState(false);
  const [selectedUser, setSelectedUser] = useState<User | null>(null);

  // Pagination
  const [currentPage, setCurrentPage] = useState(0);
  const perPage = 10;

  // Filter users by role
  const filteredUsers =
    roleFilter === "all"
      ? users
      : users.filter((user) => user.role === roleFilter);

  const numPages = Math.ceil(filteredUsers.length / perPage);
  const pagesList: number[] = [];
  for (let i = 0; i < numPages; i++) {
    pagesList.push(i);
  }
  const usersPaginated = filteredUsers.slice(
    perPage * currentPage,
    perPage * (currentPage + 1),
  );

  // Reset to first page when filter changes
  useEffect(() => {
    setCurrentPage(0);
  }, [roleFilter]);

  useEffect(() => {
    const loadData = async () => {
      try {
        const userData = await fetchUser();
        setCurrentUser(userData);

        if (userData.role === "Admin") {
          // Fetch users with max page size of 100 (API limit)
          const usersResponse = await fetchUsers(1, 100);
          setAllUsers(usersResponse.items);
          setUsers(usersResponse.items);
        } else {
          setError("Unauthorized: Only admins can access this page");
        }
      } catch (error) {
        console.error("Failed to load users:", error);
        setError(
          error instanceof ApiError ? error.message : "Failed to load users",
        );
      } finally {
        setLoading(false);
      }
    };

    loadData();
  }, []);

  const handleAddUser = async (values: CreateUserRequest) => {
    try {
      setError(null);
      const newUser = await createUser(values);
      // Reload users
      const usersResponse = await fetchUsers(1, 100);
      setAllUsers(usersResponse.items);
      setUsers(usersResponse.items);
      setIsAddModalActive(false);
    } catch (err) {
      // Prevent unhandled promise rejection popup
      const errorMessage =
        err instanceof ApiError
          ? err.message || "Failed to create user"
          : err instanceof Error
            ? err.message
            : "Failed to create user";
      setError(errorMessage);
      console.error("Create user error:", err);
      // Don't rethrow - error is handled and displayed in modal
    }
  };

  const handleUpdateUser = async (values: UpdateUserRequest) => {
    if (!selectedUser) return;

    try {
      setError(null);
      await updateUser(selectedUser.id as number, values);
      // Reload users
      const usersResponse = await fetchUsers(1, 100);
      setAllUsers(usersResponse.items);
      setUsers(usersResponse.items);
      setIsEditModalActive(false);
      setSelectedUser(null);
    } catch (err) {
      // Prevent unhandled promise rejection popup
      const errorMessage =
        err instanceof ApiError
          ? err.message || "Failed to update user"
          : err instanceof Error
            ? err.message
            : "Failed to update user";
      setError(errorMessage);
      console.error("Update user error:", err);
      // Don't rethrow - error is handled and displayed in modal
    }
  };

  const handleSetInactiveUser = async () => {
    if (!selectedUser) return;

    try {
      setError(null);
      await updateUser(selectedUser.id as number, { is_active: false });
      // Reload users
      const usersResponse = await fetchUsers(1, 100);
      setAllUsers(usersResponse.items);
      setUsers(usersResponse.items);
      setIsDeleteModalActive(false);
      setSelectedUser(null);
    } catch (err) {
      const errorMessage =
        err instanceof ApiError ? err.message : "Failed to set user inactive";
      setError(errorMessage);
      console.error("Set user inactive error:", err);
    }
  };

  const getDisplayName = (user: User): string => {
    if (user.first_name || user.last_name) {
      return `${user.first_name || ""} ${user.last_name || ""}`.trim();
    }
    return user.email;
  };

  const getRoleColor = (role: string) => {
    switch (role) {
      case "Admin":
        return "bg-purple-100 text-purple-800 dark:bg-purple-900 dark:text-purple-200";
      case "Faculty":
        return "bg-blue-100 text-blue-800 dark:bg-blue-900 dark:text-blue-200";
      case "Student":
        return "bg-green-100 text-green-800 dark:bg-green-900 dark:text-green-200";
      default:
        return "bg-gray-100 text-gray-800 dark:bg-gray-900 dark:text-gray-200";
    }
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

  if (currentUser?.role !== "Admin") {
    return (
      <SectionMain>
        <div className="flex items-center justify-center h-64">
          <div className="text-lg text-red-600">
            Unauthorized: Only admins can access this page
          </div>
        </div>
      </SectionMain>
    );
  }

  return (
    <SectionMain>
      <SectionTitleLineWithButton
        icon={mdiAccountGroup}
        title="Users Management"
        main
      >
        <Button
          icon={mdiPlus}
          label="Add User"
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

      <CardBox className="mb-6">
        <div className="pt-2 pb-1 flex items-center justify-between">
          <div className="flex items-center space-x-4">
            <label
              htmlFor="roleFilter"
              className="text-sm font-medium text-gray-700 dark:text-slate-300"
            >
              Filter by Role:
            </label>
            <select
              id="roleFilter"
              value={roleFilter}
              onChange={(e) => setRoleFilter(e.target.value)}
              className="pr-8 py-1.5 text-sm border border-gray-300 rounded-md dark:border-slate-600 dark:bg-slate-700 dark:text-slate-200 focus:outline-none focus:ring-2 focus:ring-blue-500"
            >
              <option value="all">All Roles</option>
              <option value="Admin">Admin</option>
              <option value="Faculty">Faculty</option>
              <option value="Student">Student</option>
            </select>
          </div>
        </div>
      </CardBox>

      <CardBox hasTable>
        <table>
          <thead>
            <tr>
              <th />
              <th>Account ID</th>
              <th>Name</th>
              <th>Email</th>
              <th>Role</th>
              <th>Status</th>
              <th>Created</th>
              <th />
            </tr>
          </thead>
          <tbody>
            {usersPaginated.length === 0 ? (
              <tr>
                <td
                  colSpan={8}
                  className="text-center py-8 text-gray-500 dark:text-slate-400"
                >
                  No users found
                </td>
              </tr>
            ) : (
              usersPaginated.map((user) => (
                <tr key={user.id}>
                  <td className="border-b-0 before:hidden lg:w-6">
                    {/* <UserAvatar username={getDisplayName(user)} className="" /> */}
                    {/* <UserAvatarCurrentUser size={30} className="" /> */}
                    <UserAvatar name={user ? `${user.first_name} ${user.last_name}` : "User"} variant="beam" size={30} className={"mx-auto h-24 w-24 lg:h-6 lg:w-6"} />
                  </td>
                  <td data-label="Account ID" className="font-mono text-sm">
                    {user.id}
                  </td>
                  <td data-label="Name" className="font-semibold">
                    {getDisplayName(user)}
                  </td>
                  <td data-label="Email">{user.email}</td>
                  <td data-label="Role">
                    <span
                      className={`px-2 py-1 rounded-full text-xs font-semibold ${getRoleColor(user.role || "")}`}
                    >
                      {user.role || "N/A"}
                    </span>
                  </td>
                  <td data-label="Status">
                    <span
                      className={`px-2 py-1 rounded-full text-xs font-semibold ${
                        user.is_active
                          ? "bg-green-100 text-green-800 dark:bg-green-900 dark:text-green-200"
                          : "bg-red-100 text-red-800 dark:bg-red-900 dark:text-red-200"
                      }`}
                    >
                      {user.is_active ? "Active" : "Inactive"}
                    </span>
                  </td>
                  <td data-label="Created" className="whitespace-nowrap lg:w-1">
                    <small className="text-gray-500 dark:text-slate-400">
                      {new Date(user.created_at).toLocaleDateString()}
                    </small>
                  </td>
                  <td className="whitespace-nowrap before:hidden lg:w-1">
                    <Buttons type="justify-start lg:justify-end" noWrap>
                      <Button
                        color="info"
                        icon={mdiEye}
                        onClick={() => {
                          setSelectedUser(user);
                          setIsViewModalActive(true);
                        }}
                        small
                        isGrouped
                      />
                      <Button
                        color="info"
                        icon={mdiPencil}
                        onClick={() => {
                          setSelectedUser(user);
                          setIsEditModalActive(true);
                        }}
                        small
                        isGrouped
                      />
                      <Button
                        color="danger"
                        icon={mdiDelete}
                        onClick={() => {
                          setSelectedUser(user);
                          setIsDeleteModalActive(true);
                        }}
                        small
                        isGrouped
                      />
                    </Buttons>
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
        {numPages > 1 && (
          <div className="border-t border-gray-100 p-3 lg:px-6 dark:border-slate-800">
            <div className="flex flex-col items-center justify-between py-3 md:flex-row md:py-0">
              <Buttons>
                {pagesList.map((page) => (
                  <Button
                    key={page}
                    active={page === currentPage}
                    label={(page + 1).toString()}
                    color={page === currentPage ? "lightDark" : "whiteDark"}
                    small
                    onClick={() => setCurrentPage(page)}
                    isGrouped
                  />
                ))}
              </Buttons>
              <small className="mt-6 md:mt-0">
                Page {currentPage + 1} of {numPages}
              </small>
            </div>
          </div>
        )}
      </CardBox>

      {/* Add User Modal */}
      {isAddModalActive && (
        <Formik
          initialValues={{
            email: "",
            password: "",
            first_name: "",
            last_name: "",
            role: "Student" as "Student" | "Faculty" | "Admin",
          }}
          onSubmit={handleAddUser}
        >
          {({ submitForm }) => (
            <CardBoxModal
              title="Add New User"
              buttonColor="info"
              buttonLabel="Create User"
              isActive={isAddModalActive}
              onConfirm={async () => {
                try {
                  await submitForm();
                } catch (err) {
                  // Error is already handled in handleAddUser, just prevent popup
                  console.error("Form submission error:", err);
                }
              }}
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
              <FormField label="Email" labelFor="email">
                {({ className }) => (
                  <Field
                    type="email"
                    name="email"
                    id="email"
                    placeholder="user@example.com"
                    className={className}
                    required
                  />
                )}
              </FormField>
              <FormField label="Password" labelFor="password">
                {({ className }) => (
                  <Field
                    type="password"
                    name="password"
                    id="password"
                    placeholder="Enter password"
                    className={className}
                    required
                  />
                )}
              </FormField>
              <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
                <FormField label="First Name" labelFor="first_name">
                  {({ className }) => (
                    <Field
                      name="first_name"
                      id="first_name"
                      placeholder="First name"
                      className={className}
                    />
                  )}
                </FormField>
                <FormField label="Last Name" labelFor="last_name">
                  {({ className }) => (
                    <Field
                      name="last_name"
                      id="last_name"
                      placeholder="Last name"
                      className={className}
                    />
                  )}
                </FormField>
              </div>
              <FormField label="Role" labelFor="role">
                {({ className }) => (
                  <Field
                    name="role"
                    id="role"
                    component="select"
                    className={className}
                  >
                    <option value="Student">Student</option>
                    <option value="Faculty">Faculty</option>
                    <option value="Admin">Admin</option>
                  </Field>
                )}
              </FormField>
            </CardBoxModal>
          )}
        </Formik>
      )}

      {/* Edit User Modal */}
      {isEditModalActive && selectedUser && (
        <Formik
          initialValues={{
            first_name: selectedUser.first_name || "",
            last_name: selectedUser.last_name || "",
            is_active: selectedUser.is_active,
            role: (selectedUser.role || "Student") as
              | "Student"
              | "Faculty"
              | "Admin",
          }}
          onSubmit={handleUpdateUser}
        >
          {({ submitForm }) => (
            <CardBoxModal
              title="Edit User"
              buttonColor="info"
              buttonLabel="Update User"
              isActive={isEditModalActive}
              onConfirm={async () => {
                try {
                  await submitForm();
                } catch (err) {
                  // Error is already handled in handleUpdateUser, just prevent popup
                  console.error("Form submission error:", err);
                }
              }}
              onCancel={() => {
                setIsEditModalActive(false);
                setSelectedUser(null);
                setError(null);
              }}
            >
              {error && (
                <div className="mb-4 p-3 bg-red-100 text-red-700 rounded-md dark:bg-red-900/20 dark:text-red-400">
                  {error}
                </div>
              )}
              <div className="mb-4 p-3 bg-gray-50 dark:bg-slate-700 rounded-lg">
                <p className="text-sm text-gray-600 dark:text-slate-400">
                  Email
                </p>
                <p className="font-semibold">{selectedUser.email}</p>
              </div>
              <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
                <FormField label="First Name" labelFor="first_name">
                  {({ className }) => (
                    <Field
                      name="first_name"
                      id="first_name"
                      placeholder="First name"
                      className={className}
                    />
                  )}
                </FormField>
                <FormField label="Last Name" labelFor="last_name">
                  {({ className }) => (
                    <Field
                      name="last_name"
                      id="last_name"
                      placeholder="Last name"
                      className={className}
                    />
                  )}
                </FormField>
              </div>
              <FormField label="Role" labelFor="role">
                {({ className }) => (
                  <Field
                    name="role"
                    id="role"
                    component="select"
                    className={className}
                  >
                    <option value="Student">Student</option>
                    <option value="Faculty">Faculty</option>
                    <option value="Admin">Admin</option>
                  </Field>
                )}
              </FormField>
              <div className="mt-4">
                <FormCheckRadioGroup>
                  <FormCheckRadio
                    type="switch"
                    label="Active Account"
                    isGrouped
                  >
                    <Field type="checkbox" name="is_active" />
                  </FormCheckRadio>
                </FormCheckRadioGroup>
              </div>
            </CardBoxModal>
          )}
        </Formik>
      )}

      {/* View User Modal */}
      {isViewModalActive && selectedUser && (
        <CardBoxModal
          title="User Details"
          buttonColor="info"
          buttonLabel="Close"
          isActive={isViewModalActive}
          onConfirm={() => {
            setIsViewModalActive(false);
            setSelectedUser(null);
          }}
        >
          <div className="space-y-4">
            <div className="flex items-center space-x-4 pb-4 border-b dark:border-slate-700">
              <UserAvatar
                username={getDisplayName(selectedUser)}
                className="h-16 w-16"
              />
              <div>
                <h3 className="text-xl font-bold">
                  {getDisplayName(selectedUser)}
                </h3>
                <p className="text-gray-600 dark:text-slate-400">
                  {selectedUser.email}
                </p>
              </div>
            </div>
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              <div>
                <p className="text-sm text-gray-600 dark:text-slate-400 mb-1">
                  User ID
                </p>
                <p className="font-semibold">{selectedUser.id}</p>
              </div>
              <div>
                <p className="text-sm text-gray-600 dark:text-slate-400 mb-1">
                  Role
                </p>
                <span
                  className={`px-3 py-1 rounded-full text-xs font-semibold ${getRoleColor(selectedUser.role || "")}`}
                >
                  {selectedUser.role || "N/A"}
                </span>
              </div>
              <div>
                <p className="text-sm text-gray-600 dark:text-slate-400 mb-1">
                  First Name
                </p>
                <p className="font-semibold">
                  {selectedUser.first_name || "Not set"}
                </p>
              </div>
              <div>
                <p className="text-sm text-gray-600 dark:text-slate-400 mb-1">
                  Last Name
                </p>
                <p className="font-semibold">
                  {selectedUser.last_name || "Not set"}
                </p>
              </div>
              <div>
                <p className="text-sm text-gray-600 dark:text-slate-400 mb-1">
                  Account Status
                </p>
                <span
                  className={`px-3 py-1 rounded-full text-xs font-semibold ${
                    selectedUser.is_active
                      ? "bg-green-100 text-green-800 dark:bg-green-900 dark:text-green-200"
                      : "bg-red-100 text-red-800 dark:bg-red-900 dark:text-red-200"
                  }`}
                >
                  {selectedUser.is_active ? "Active" : "Inactive"}
                </span>
              </div>
              <div>
                <p className="text-sm text-gray-600 dark:text-slate-400 mb-1">
                  Member Since
                </p>
                <p className="font-semibold">
                  {new Date(selectedUser.created_at).toLocaleDateString()}
                </p>
              </div>
              <div>
                <p className="text-sm text-gray-600 dark:text-slate-400 mb-1">
                  Last Updated
                </p>
                <p className="font-semibold">
                  {new Date(selectedUser.updated_at).toLocaleString()}
                </p>
              </div>
            </div>
          </div>
        </CardBoxModal>
      )}

      {/* Set Inactive User Modal */}
      {isDeleteModalActive && selectedUser && (
        <CardBoxModal
          title="Set User Inactive"
          buttonColor="danger"
          buttonLabel="Inactive"
          isActive={isDeleteModalActive}
          onConfirm={handleSetInactiveUser}
          onCancel={() => {
            setIsDeleteModalActive(false);
            setSelectedUser(null);
            setError(null);
          }}
        >
          {error && (
            <div className="mb-4 p-3 bg-red-100 text-red-700 rounded-md dark:bg-red-900/20 dark:text-red-400">
              {error}
            </div>
          )}
          <p className="mb-4">
            Are you sure you want to set the user{" "}
            <strong>{getDisplayName(selectedUser)}</strong> (
            {selectedUser.email}) as inactive? This will disable their account
            access.
          </p>
        </CardBoxModal>
      )}
    </SectionMain>
  );
}

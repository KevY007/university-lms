"use client";

import { roleLabel } from "../_lib/roles";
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
import EmptyState from "../_components/EmptyState";
import { SkeletonRows } from "../_components/Skeleton";
import { plural } from "../_lib/schedule";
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

  if (loading) {
    return (
      <SectionMain>
        <SectionTitleLineWithButton title="Members" main />
        <CardBox>
          <SkeletonRows rows={6} />
        </CardBox>
      </SectionMain>
    );
  }

  if (currentUser?.role !== "Admin") {
    return (
      <SectionMain>
        <SectionTitleLineWithButton title="Members" main />
        <EmptyState title="Administrators only">This page manages accounts and is not available for your role.</EmptyState>
      </SectionMain>
    );
  }

  return (
    <SectionMain>
      <SectionTitleLineWithButton
        title="Members"
        description={`${plural(filteredUsers.length, "account")}${roleFilter === "all" ? "" : ` with the role ${roleLabel(roleFilter)}`}`}
        main
      >
        <label htmlFor="roleFilter" className="sr-only">Filter by role</label>
        <select
          id="roleFilter"
          value={roleFilter}
          onChange={(e) => setRoleFilter(e.target.value)}
          className="rounded-md border-gray-300 py-2 pr-8 text-sm"
        >
          <option value="all">All roles</option>
          <option value="Admin">Admin</option>
          <option value="Faculty">Teacher</option>
          <option value="Student">Student</option>
        </select>
        <Button icon={mdiPlus} label="Add user" color="info" onClick={() => setIsAddModalActive(true)} />
      </SectionTitleLineWithButton>

      {error && (
        <div role="alert" className="mb-4 rounded-md border border-red-200 bg-red-50 p-3 text-sm text-red-800">
          {error}
        </div>
      )}

      <CardBox hasTable>
        <table>
          <thead>
            <tr>
              <th><span className="sr-only">Avatar</span></th>
              <th>Account ID</th>
              <th>Name</th>
              <th>Email</th>
              <th>Role</th>
              <th>Status</th>
              <th>Created</th>
              <th><span className="sr-only">Actions</span></th>
            </tr>
          </thead>
          <tbody>
            {usersPaginated.length === 0 ? (
              <tr>
                <td colSpan={8} className="py-8 text-center text-gray-700">
                  No users match this filter.
                </td>
              </tr>
            ) : (
              usersPaginated.map((user) => (
                <tr key={user.id}>
                  <td className="border-b-0 before:hidden lg:w-6">
                    {/* <UserAvatar username={getDisplayName(user)} className="" /> */}
                    {/* <UserAvatarCurrentUser size={30} className="" /> */}
                    <UserAvatar name={user ? `${user.first_name} ${user.last_name}` : "User"} size={30} className="mx-auto lg:mx-0" />
                  </td>
                  <td data-label="Account ID" className="text-sm text-gray-700">
                    {user.id}
                  </td>
                  <td data-label="Name" className="font-semibold">
                    {getDisplayName(user)}
                  </td>
                  <td data-label="Email">{user.email}</td>
                  <td data-label="Role">
                    <span className="rounded-full border border-gray-300 px-2.5 py-0.5 text-xs font-medium text-gray-800">
                      {roleLabel(user.role) || "N/A"}
                    </span>
                  </td>
                  <td data-label="Status">
                    <span className={`inline-flex items-center gap-2 text-sm ${user.is_active ? "text-green-700" : "text-gray-700"}`}>
                      <span aria-hidden="true" className={`h-2 w-2 rounded-full ${user.is_active ? "bg-green-600" : "bg-gray-400"}`} />
                      {user.is_active ? "Active" : "Inactive"}
                    </span>
                  </td>
                  <td data-label="Created" className="whitespace-nowrap lg:w-1">
                    <span className="text-sm text-gray-700">
                      {new Date(user.created_at).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" })}
                    </span>
                  </td>
                  <td className="whitespace-nowrap before:hidden lg:w-1">
                    <Buttons type="justify-start lg:justify-end" noWrap mb="mb-0">
                      <Button
                        icon={mdiEye}
                        ariaLabel={`View ${getDisplayName(user)}`}
                        title="View"
                        onClick={() => {
                          setSelectedUser(user);
                          setIsViewModalActive(true);
                        }}
                        small
                        isGrouped
                      />
                      <Button
                        icon={mdiPencil}
                        ariaLabel={`Edit ${getDisplayName(user)}`}
                        title="Edit"
                        onClick={() => {
                          setSelectedUser(user);
                          setIsEditModalActive(true);
                        }}
                        small
                        isGrouped
                      />
                      <Button
                        color="danger"
                        outline
                        icon={mdiDelete}
                        ariaLabel={`Delete ${getDisplayName(user)}`}
                        title="Delete"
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
          <div className="border-t border-gray-100 p-3 lg:px-6 ">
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
                <div className="mb-4 p-3 bg-red-100 text-red-700 rounded-md  ">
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
                    <option value="Faculty">Teacher</option>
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
                <div className="mb-4 p-3 bg-red-100 text-red-700 rounded-md  ">
                  {error}
                </div>
              )}
              <div className="mb-4 p-3 bg-gray-50  rounded-lg">
                <p className="text-sm text-gray-600 ">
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
                    <option value="Faculty">Teacher</option>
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
            <div className="flex items-center space-x-4 pb-4 border-b ">
              <UserAvatar
                name={getDisplayName(selectedUser)}
                className="h-16 w-16"
              />
              <div>
                <h3 className="text-xl font-bold">
                  {getDisplayName(selectedUser)}
                </h3>
                <p className="text-gray-600 ">
                  {selectedUser.email}
                </p>
              </div>
            </div>
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              <div>
                <p className="text-sm text-gray-600  mb-1">
                  User ID
                </p>
                <p className="font-semibold">{selectedUser.id}</p>
              </div>
              <div>
                <p className="text-sm text-gray-600  mb-1">
                  Role
                </p>
                <span className="rounded-full border border-gray-300 px-2.5 py-0.5 text-xs font-medium text-gray-800">
                  {selectedUser.role || "N/A"}
                </span>
              </div>
              <div>
                <p className="text-sm text-gray-600  mb-1">
                  First Name
                </p>
                <p className="font-semibold">
                  {selectedUser.first_name || "Not set"}
                </p>
              </div>
              <div>
                <p className="text-sm text-gray-600  mb-1">
                  Last Name
                </p>
                <p className="font-semibold">
                  {selectedUser.last_name || "Not set"}
                </p>
              </div>
              <div>
                <p className="text-sm text-gray-600  mb-1">
                  Account Status
                </p>
                <span
                  className={`px-3 py-1 rounded-full text-xs font-semibold ${
                    selectedUser.is_active
                      ? "bg-green-100 text-green-800  "
                      : "bg-red-100 text-red-800  "
                  }`}
                >
                  {selectedUser.is_active ? "Active" : "Inactive"}
                </span>
              </div>
              <div>
                <p className="text-sm text-gray-600  mb-1">
                  Member Since
                </p>
                <p className="font-semibold">
                  {new Date(selectedUser.created_at).toLocaleDateString()}
                </p>
              </div>
              <div>
                <p className="text-sm text-gray-600  mb-1">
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
            <div className="mb-4 p-3 bg-red-100 text-red-700 rounded-md  ">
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

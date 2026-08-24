"use client";

import { useState, useCallback } from "react";
import CardBoxModal from "../_components/CardBox/Modal";
import FormField from "../_components/FormField";
import { Field } from "formik";
import { User } from "@/lib/api";
import { mdiAccount, mdiDragVertical, mdiClose } from "@mdi/js";
import Icon from "../_components/Icon";

interface EnrollModalWithDragProps {
  isActive: boolean;
  courseName: string;
  allUsers: User[];
  enrolledStudents?: User[];
  onEnroll: (userIds: number[]) => Promise<void>;
  onCancel: () => void;
  error?: string | null;
}

export default function EnrollModalWithDrag({
  isActive,
  courseName,
  allUsers,
  enrolledStudents = [],
  onEnroll,
  onCancel,
  error,
}: EnrollModalWithDragProps) {
  const [selectedUsers, setSelectedUsers] = useState<User[]>([]);
  const [draggedUser, setDraggedUser] = useState<User | null>(null);
  const [filterText, setFilterText] = useState("");
  const [manualInput, setManualInput] = useState("");
  const [showManualInput, setShowManualInput] = useState(true);

  // Filter students only and exclude already enrolled students
  const enrolledStudentIds = enrolledStudents.map(s => s.id);
  const studentUsers = allUsers.filter(u => u.role === "Student" && !enrolledStudentIds.includes(u.id));
  
  // Filter by search text
  const filteredUsers = studentUsers.filter(
    (u) =>
      !selectedUsers.find(su => su.id === u.id) &&
      (u.email.toLowerCase().includes(filterText.toLowerCase()) ||
        u.first_name?.toLowerCase().includes(filterText.toLowerCase()) ||
        u.last_name?.toLowerCase().includes(filterText.toLowerCase()) ||
        u.id.toString().includes(filterText))
  );

  const handleDragStart = useCallback((user: User) => {
    setDraggedUser(user);
  }, []);

  const handleDragOver = useCallback((e: React.DragEvent) => {
    e.preventDefault();
    e.currentTarget.classList.add("bg-blue-100", "dark:bg-blue-900/20");
  }, []);

  const handleDragLeave = useCallback((e: React.DragEvent) => {
    e.currentTarget.classList.remove("bg-blue-100", "dark:bg-blue-900/20");
  }, []);

  const handleDrop = useCallback(
    (e: React.DragEvent) => {
      e.preventDefault();
      e.currentTarget.classList.remove("bg-blue-100", "dark:bg-blue-900/20");
      
      if (draggedUser && !selectedUsers.find(u => u.id === draggedUser.id)) {
        setSelectedUsers([...selectedUsers, draggedUser]);
      }
      setDraggedUser(null);
    },
    [draggedUser, selectedUsers]
  );

  const handleAddUser = (user: User) => {
    if (!selectedUsers.find(u => u.id === user.id)) {
      setSelectedUsers([...selectedUsers, user]);
    }
  };

  const handleRemoveUser = (userId: number) => {
    setSelectedUsers(selectedUsers.filter(u => u.id !== userId));
  };

  const handleManualAdd = () => {
    const identifier = manualInput.trim();
    if (!identifier) return;

    let user: User | undefined;
    
    // Check if numeric (ID)
    if (/^\d+$/.test(identifier)) {
      const userId = parseInt(identifier);
      user = studentUsers.find(u => u.id === userId);
    } else {
      // Try email
      user = studentUsers.find(u => u.email.toLowerCase() === identifier.toLowerCase());
    }

    if (user && !selectedUsers.find(u => u.id === user!.id)) {
      setSelectedUsers([...selectedUsers, user]);
      setManualInput("");
    }
  };

  const handleSubmit = async () => {
    if (selectedUsers.length > 0) {
      await onEnroll(selectedUsers.map(u => u.id));
      setSelectedUsers([]);
      setFilterText("");
      setManualInput("");
    }
  };

  return (
    <CardBoxModal
      title={`Enroll Students to ${courseName}`}
      buttonColor="success"
      buttonLabel={`Enroll ${selectedUsers.length > 0 ? `(${selectedUsers.length})` : ""}`}
      isActive={isActive}
      onConfirm={handleSubmit}
      onCancel={() => {
        onCancel();
        setSelectedUsers([]);
        setFilterText("");
        setManualInput("");
      }}
      size="large"
    >
      {error && (
        <div className="mb-4 p-3 bg-red-100 text-red-700 rounded-md dark:bg-red-900/20 dark:text-red-400">
          {error}
        </div>
      )}

      <div className="space-y-4">
        {/* Manual Input Section */}
        <div>
          <button
            type="button"
            onClick={() => setShowManualInput(!showManualInput)}
            className="text-sm font-semibold text-blue-600 dark:text-blue-400 hover:underline mb-2"
          >
            {showManualInput ? "Hide" : "Show"} Manual Input
          </button>
          
          {showManualInput && (
            <div className="flex gap-2">
              <input
                type="text"
                value={manualInput}
                onChange={(e) => setManualInput(e.target.value)}
                onKeyPress={(e) => {
                  if (e.key === "Enter") {
                    e.preventDefault();
                    handleManualAdd();
                  }
                }}
                placeholder="Enter Account ID or Email"
                className="flex-1 min-w-0 px-3 py-2 border rounded-md text-sm dark:bg-slate-800 dark:border-slate-700"
              />
              <button
                type="button"
                onClick={handleManualAdd}
                className="shrink-0 px-4 py-2 bg-blue-600 text-white text-sm rounded-md hover:bg-blue-700"
              >
                Add
              </button>
            </div>
          )}
        </div>

        {/* Drag and Drop Area */}
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
          {/* Available Students */}
          <div>
            <h3 className="font-semibold mb-2 text-sm sm:text-base">Available Students</h3>
            <input
              type="text"
              value={filterText}
              onChange={(e) => setFilterText(e.target.value)}
              placeholder="Search students..."
              className="w-full px-3 py-2 border rounded-md mb-2 dark:bg-slate-800 dark:border-slate-700 text-sm"
            />
            <div className="border rounded-lg p-3 h-44 sm:h-80 overflow-y-auto dark:border-slate-700 bg-gray-50 dark:bg-slate-800/50">
              {filteredUsers.length === 0 ? (
                <p className="text-sm text-gray-500 dark:text-slate-400 text-center py-4">
                  {filterText ? "No students match your search" : "No available students"}
                </p>
              ) : (
                <div className="space-y-2">
                  {filteredUsers.map((user) => (
                    <div
                      key={user.id}
                      draggable
                      onDragStart={() => handleDragStart(user)}
                      onClick={() => handleAddUser(user)}
                      className="flex items-center gap-2 p-2 bg-white dark:bg-slate-700 rounded-md shadow-sm cursor-move hover:shadow-md transition-shadow border border-gray-200 dark:border-slate-600"
                    >
                      <Icon path={mdiDragVertical} size={0.8} className="text-gray-400" />
                      <Icon path={mdiAccount} size={0.8} className="text-blue-600 dark:text-blue-400" />
                      <div className="flex-1 min-w-0">
                        <p className="text-sm font-medium truncate">
                          {user.first_name} {user.last_name}
                        </p>
                        <p className="text-xs text-gray-500 dark:text-slate-400 truncate">
                          {user.email} • ID: {user.id}
                        </p>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>
            <p className="text-xs text-gray-500 dark:text-slate-400 mt-2">
              Drag or click students to enroll
            </p>
          </div>

          {/* Drop Zone - Selected Students */}
          <div>
            <h3 className="font-semibold mb-2 text-sm sm:text-base">
              Students to Enroll ({selectedUsers.length})
            </h3>
            <div
              onDragOver={handleDragOver}
              onDragLeave={handleDragLeave}
              onDrop={handleDrop}
              className="border-2 border-dashed rounded-lg p-3 h-44 sm:h-96 overflow-y-auto dark:border-slate-600 transition-colors"
            >
              {selectedUsers.length === 0 ? (
                <div className="flex items-center justify-center h-full text-center">
                  <div>
                    <Icon path={mdiAccount} size={2} className="text-gray-300 dark:text-slate-600 mx-auto mb-2" />
                    <p className="text-sm text-gray-500 dark:text-slate-400">
                      Drag students here or click to add
                    </p>
                    <p className="text-xs text-gray-400 dark:text-slate-500 mt-1">
                      You can also use manual input above
                    </p>
                  </div>
                </div>
              ) : (
                <div className="space-y-2">
                  {selectedUsers.map((user) => (
                    <div
                      key={user.id}
                      className="flex items-center gap-2 p-2 bg-green-50 dark:bg-green-900/20 rounded-md border border-green-200 dark:border-green-800"
                    >
                      <Icon path={mdiAccount} size={0.8} className="text-green-600 dark:text-green-400" />
                      <div className="flex-1 min-w-0">
                        <p className="text-sm font-medium truncate">
                          {user.first_name} {user.last_name}
                        </p>
                        <p className="text-xs text-gray-500 dark:text-slate-400 truncate">
                          {user.email} • ID: {user.id}
                        </p>
                      </div>
                      <button
                        type="button"
                        onClick={() => handleRemoveUser(user.id)}
                        className="p-1 hover:bg-red-100 dark:hover:bg-red-900/20 rounded transition-colors"
                      >
                        <Icon path={mdiClose} size={0.7} className="text-red-600 dark:text-red-400" />
                      </button>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>
        </div>
      </div>
    </CardBoxModal>
  );
}

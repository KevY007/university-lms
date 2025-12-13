'use client';

import { useState, useMemo } from 'react';
import CardBoxModal from '../_components/CardBox/Modal';
import Button from '../_components/Button';
import Icon from '../_components/Icon';
import { mdiClose, mdiCheck, mdiMagnify, mdiAccountMinus, mdiDragVertical } from '@mdi/js';

interface User {
  id: number;
  first_name: string | null;
  last_name: string | null;
  email: string;
  role: string;
}

interface UnenrollModalWithDragProps {
  isActive: boolean;
  courseName: string;
  enrolledStudents: User[];
  onUnenroll: (userIds: number[]) => Promise<void>;
  onCancel: () => void;
  error: string | null;
}

export default function UnenrollModalWithDrag({
  isActive,
  courseName,
  enrolledStudents,
  onUnenroll,
  onCancel,
  error,
}: UnenrollModalWithDragProps) {
  const [selectedUsers, setSelectedUsers] = useState<number[]>([]);
  const [searchQuery, setSearchQuery] = useState('');
  const [draggedUser, setDraggedUser] = useState<User | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);

  // Filter enrolled students by search query
  const filteredEnrolled = useMemo(() => {
    if (!searchQuery) return enrolledStudents;
    const query = searchQuery.toLowerCase();
    return enrolledStudents.filter(
      (user) =>
        user.email.toLowerCase().includes(query) ||
        user.first_name?.toLowerCase().includes(query) ||
        user.last_name?.toLowerCase().includes(query)
    );
  }, [enrolledStudents, searchQuery]);

  const handleDragStart = (user: User) => {
    setDraggedUser(user);
  };

  const handleDragEnd = () => {
    setDraggedUser(null);
  };

  const handleDragOver = (e: React.DragEvent) => {
    e.preventDefault();
  };

  const handleDropToRemove = (e: React.DragEvent) => {
    e.preventDefault();
    if (draggedUser && !selectedUsers.includes(draggedUser.id)) {
      setSelectedUsers([...selectedUsers, draggedUser.id]);
    }
    setDraggedUser(null);
  };

  const handleDropToEnrolled = (e: React.DragEvent) => {
    e.preventDefault();
    if (draggedUser && selectedUsers.includes(draggedUser.id)) {
      setSelectedUsers(selectedUsers.filter((id) => id !== draggedUser.id));
    }
    setDraggedUser(null);
  };

  const toggleUserSelection = (userId: number) => {
    if (selectedUsers.includes(userId)) {
      setSelectedUsers(selectedUsers.filter((id) => id !== userId));
    } else {
      setSelectedUsers([...selectedUsers, userId]);
    }
  };

  const handleSubmit = async () => {
    if (selectedUsers.length === 0) return;

    setIsSubmitting(true);
    try {
      await onUnenroll(selectedUsers);
      setSelectedUsers([]);
      setSearchQuery('');
    } catch (err) {
      console.error('Unenroll error:', err);
    } finally {
      setIsSubmitting(false);
    }
  };

  const getUserDisplayName = (user: User) => {
    if (user.first_name && user.last_name) {
      return `${user.first_name} ${user.last_name}`;
    }
    return user.email;
  };

  return (
    <CardBoxModal
      title={`Unenroll Students from ${courseName}`}
      buttonColor="warning"
      buttonLabel={isSubmitting ? 'Unenrolling...' : 'Unenroll Selected'}
      isActive={isActive}
      onConfirm={handleSubmit}
      onCancel={onCancel}
      isDisabled={selectedUsers.length === 0 || isSubmitting}
      size="large"
    >
      {error && (
        <div className="mb-4 p-3 bg-red-50 dark:bg-red-900/20 border border-red-200 dark:border-red-800 rounded text-red-800 dark:text-red-200">
          {error}
        </div>
      )}

      <div className="mb-4 text-sm text-gray-600 dark:text-gray-400">
        Select students to unenroll by dragging them to the "To Remove" panel or clicking the remove icon.
      </div>

      {/* Search Bar */}
      <div className="mb-4">
        <div className="relative">
          <input
            type="text"
            placeholder="Search enrolled students..."
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            className="w-full px-4 py-2 pl-10 border border-gray-300 dark:border-gray-600 rounded-lg bg-white dark:bg-gray-800 text-gray-900 dark:text-white focus:ring-2 focus:ring-blue-500 focus:border-transparent"
          />
          <div className="absolute left-3 top-1/2 transform -translate-y-1/2">
            <Icon path={mdiMagnify} size={0.8} className="text-gray-400" />
          </div>
        </div>
      </div>

      {/* Two-Panel Layout */}
      <div className="grid grid-cols-2 gap-4 mb-4">
        {/* Left Panel: Enrolled Students */}
        <div>
          <h3 className="text-sm font-semibold mb-2 text-gray-700 dark:text-gray-300 flex items-center gap-2">
            <Icon path={mdiAccountMinus} size={0.7} />
            Currently Enrolled ({filteredEnrolled.length})
          </h3>
          <div
            className="border-2 border-gray-300 dark:border-gray-600 rounded-lg p-3 min-h-[300px] max-h-[400px] overflow-y-auto bg-gray-50 dark:bg-gray-800"
            onDragOver={handleDragOver}
            onDrop={handleDropToEnrolled}
          >
            {filteredEnrolled.length === 0 ? (
              <p className="text-gray-500 dark:text-gray-400 text-center py-8">
                No enrolled students found
              </p>
            ) : (
              <div className="space-y-2">
                {filteredEnrolled.map((user) => (
                  <div
                    key={user.id}
                    draggable
                    onDragStart={() => handleDragStart(user)}
                    onDragEnd={handleDragEnd}
                    className={`flex items-center justify-between p-3 rounded-lg cursor-move transition-all ${
                      selectedUsers.includes(user.id)
                        ? 'bg-red-100 dark:bg-red-900/30 border-2 border-red-400 dark:border-red-600'
                        : 'bg-white dark:bg-gray-700 border border-gray-200 dark:border-gray-600 hover:border-red-300 dark:hover:border-red-700'
                    } ${draggedUser?.id === user.id ? 'opacity-50' : ''}`}
                  >
                    <div className="flex items-center gap-3 flex-1 min-w-0">
                      <Icon path={mdiDragVertical} size={0.8} className="text-gray-400 flex-shrink-0" />
                      <div className="min-w-0 flex-1">
                        <div className="font-medium text-gray-900 dark:text-white truncate">
                          {getUserDisplayName(user)}
                        </div>
                        <div className="text-xs text-gray-500 dark:text-gray-400 truncate">
                          {user.email}
                        </div>
                      </div>
                    </div>
                    <button
                      onClick={(e) => {
                        e.stopPropagation();
                        toggleUserSelection(user.id);
                      }}
                      className={`flex-shrink-0 p-1 rounded transition-colors ${
                        selectedUsers.includes(user.id)
                          ? 'text-red-600 dark:text-red-400 hover:bg-red-200 dark:hover:bg-red-800'
                          : 'text-gray-400 hover:text-red-600 dark:hover:text-red-400 hover:bg-gray-100 dark:hover:bg-gray-600'
                      }`}
                      title={selectedUsers.includes(user.id) ? 'Cancel removal' : 'Select to remove'}
                    >
                      <Icon path={selectedUsers.includes(user.id) ? mdiClose : mdiAccountMinus} size={0.9} />
                    </button>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>

        {/* Right Panel: To Remove */}
        <div>
          <h3 className="text-sm font-semibold mb-2 text-gray-700 dark:text-gray-300 flex items-center gap-2">
            <Icon path={mdiAccountMinus} size={0.7} />
            To Remove ({selectedUsers.length})
          </h3>
          <div
            className="border-2 border-dashed border-red-400 dark:border-red-600 rounded-lg p-3 min-h-[300px] max-h-[400px] overflow-y-auto bg-red-50 dark:bg-red-900/10"
            onDragOver={handleDragOver}
            onDrop={handleDropToRemove}
          >
            {selectedUsers.length === 0 ? (
              <p className="text-gray-500 dark:text-gray-400 text-center py-8">
                Drag students here or click the remove icon to unenroll them
              </p>
            ) : (
              <div className="space-y-2">
                {selectedUsers.map((userId) => {
                  const user = enrolledStudents.find((u) => u.id === userId);
                  if (!user) return null;
                  return (
                    <div
                      key={user.id}
                      draggable
                      onDragStart={() => handleDragStart(user)}
                      onDragEnd={handleDragEnd}
                      className="flex items-center justify-between p-3 bg-white dark:bg-gray-700 border-2 border-red-400 dark:border-red-600 rounded-lg cursor-move"
                    >
                      <div className="flex items-center gap-3 flex-1 min-w-0">
                        <Icon path={mdiDragVertical} size={0.8} className="text-gray-400 flex-shrink-0" />
                        <div className="min-w-0 flex-1">
                          <div className="font-medium text-gray-900 dark:text-white truncate">
                            {getUserDisplayName(user)}
                          </div>
                          <div className="text-xs text-gray-500 dark:text-gray-400 truncate">
                            {user.email}
                          </div>
                        </div>
                      </div>
                      <button
                        onClick={(e) => {
                          e.stopPropagation();
                          toggleUserSelection(user.id);
                        }}
                        className="flex-shrink-0 p-1 rounded text-red-600 dark:text-red-400 hover:bg-red-100 dark:hover:bg-red-800 transition-colors"
                        title="Cancel removal"
                      >
                        <Icon path={mdiClose} size={0.9} />
                      </button>
                    </div>
                  );
                })}
              </div>
            )}
          </div>
        </div>
      </div>

      <div className="text-xs text-gray-500 dark:text-gray-400 text-center">
        Tip: You can drag students between panels or use the icons to select/deselect
      </div>
    </CardBoxModal>
  );
}

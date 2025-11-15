// API functions for communicating with the backend
const API_BASE_URL = process.env.NEXT_PUBLIC_API_URL || 'http://127.0.0.1:8000';

interface LoginCredentials {
  username: string;
  password: string;
}

interface LoginResponse {
  access_token: string;
  token_type: string;
}

// Enhanced error class with detailed information
export class ApiError extends Error {
  status?: number;
  statusText?: string;
  responseBody?: any;
  url?: string;

  constructor(message: string, status?: number, statusText?: string, responseBody?: any, url?: string) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.statusText = statusText;
    this.responseBody = responseBody;
    this.url = url;
  }
}

// Helper function to extract error details from response
async function getErrorDetails(response: Response, url: string): Promise<{ message: string; body?: any }> {
  let errorMessage = `Request failed: ${response.status} ${response.statusText}`;
  let errorBody: any = null;

  try {
    const contentType = response.headers.get('content-type');
    if (contentType && contentType.includes('application/json')) {
      errorBody = await response.json();
      if (errorBody.detail) {
        // Handle both string and array detail formats
        if (typeof errorBody.detail === 'string') {
          errorMessage = errorBody.detail;
        } else if (Array.isArray(errorBody.detail) && errorBody.detail.length > 0) {
          // Extract message from validation error array
          const firstError = errorBody.detail[0];
          errorMessage = firstError.msg || firstError.message || JSON.stringify(firstError);
        } else {
          errorMessage = JSON.stringify(errorBody.detail);
        }
      } else if (errorBody.message) {
        errorMessage = errorBody.message;
      } else if (typeof errorBody === 'string') {
        errorMessage = errorBody;
      }
    } else {
      const text = await response.text();
      if (text) {
        errorBody = text;
        errorMessage = text.length > 200 ? text.substring(0, 200) + '...' : text;
      }
    }
  } catch (parseError) {
    // If we can't parse the error, use the status text
    console.warn('Failed to parse error response:', parseError);
  }

  // Log detailed error information for debugging (especially helpful for Safari)
  // Only log to console, don't show popup
  console.error('API Error Details:', {
    url,
    status: response.status,
    statusText: response.statusText,
    headers: Object.fromEntries(response.headers.entries()),
    body: errorBody,
    message: errorMessage,
  });

  return { message: errorMessage, body: errorBody };
}

export interface User {
  id: number;
  first_name: string | null;
  last_name: string | null;
  email: string;
  role: 'Student' | 'Faculty' | 'Admin';
  is_active: boolean;
  created_at: string;
  updated_at: string;
}

function getAuthToken(): string | null {
  if (typeof window === 'undefined') return null;
  
  const localToken = localStorage.getItem('auth_token');
  if (localToken) return localToken;

  const cookies = document.cookie.split(';');
  const tokenCookie = cookies.find(cookie => cookie.trim().startsWith('token='));
  return tokenCookie ? tokenCookie.split('=')[1] : null;
}

function setAuthToken(token: string): void {
  if (typeof window === 'undefined') return;
  
  localStorage.setItem('auth_token', token);
  
  const expires = new Date();
  expires.setDate(expires.getDate() + 7);
  document.cookie = `token=${token}; expires=${expires.toUTCString()}; path=/`;
}

function removeAuthToken(): void {
  if (typeof window === 'undefined') return;
  
  localStorage.removeItem('auth_token');
  document.cookie = 'token=; expires=Thu, 01 Jan 1970 00:00:00 UTC; path=/';
}

export async function login(credentials: LoginCredentials): Promise<void> {
  const url = `${API_BASE_URL}/auth/login`;
  try {
    const formData = new URLSearchParams();
    formData.append('grant_type', 'password');
    formData.append('username', credentials.username);
    formData.append('password', credentials.password);
    formData.append('scope', '');
    formData.append('client_id', '');
    formData.append('client_secret', '');

    const response = await fetch(url, {
      method: 'POST',
      headers: {
        'accept': 'application/json',
        'Content-Type': 'application/x-www-form-urlencoded',
      },
      body: formData,
    });

    if (!response.ok) {
      const { message, body } = await getErrorDetails(response, url);
      throw new ApiError(message || 'Login failed', response.status, response.statusText, body, url);
    }

    const data: LoginResponse = await response.json();
    setAuthToken(data.access_token);
  } catch (error) {
    if (error instanceof ApiError) {
      throw error;
    }
    // Handle network errors or other exceptions
    const errorMessage = error instanceof Error ? error.message : 'Unknown error occurred';
    console.error('Login error:', {
      message: errorMessage,
      error,
      url,
    });
    throw new ApiError(`Login failed: ${errorMessage}`, undefined, undefined, undefined, url);
  }
}

export async function fetchUser(): Promise<User> {
  const url = `${API_BASE_URL}/users/me/`;
  try {
    const token = getAuthToken();
    if (!token) {
      throw new ApiError('No authentication token found', undefined, undefined, undefined, url);
    }

    const response = await fetch(url, {
      method: 'GET',
      headers: {
        'accept': 'application/json',
        'Authorization': `Bearer ${token}`,
      },
    });

    if (!response.ok) {
      if (response.status === 401) {
        removeAuthToken();
        const { message, body } = await getErrorDetails(response, url);
        throw new ApiError(message || 'Unauthorized', response.status, response.statusText, body, url);
      }
      const { message, body } = await getErrorDetails(response, url);
      throw new ApiError(message || 'Failed to fetch user', response.status, response.statusText, body, url);
    }

    const user: User = await response.json();
    return user;
  } catch (error) {
    if (error instanceof ApiError) {
      throw error;
    }
    const errorMessage = error instanceof Error ? error.message : 'Unknown error occurred';
    console.error('Fetch user error:', {
      message: errorMessage,
      error,
      url,
    });
    throw new ApiError(`Failed to fetch user: ${errorMessage}`, undefined, undefined, undefined, url);
  }
}

export function logout(): void {
  removeAuthToken();
}

export function isAuthenticated(): boolean {
  return getAuthToken() !== null;
}

export interface CreateUserRequest {
  email: string;
  password: string;
  first_name?: string;
  last_name?: string;
  role?: 'Student' | 'Faculty' | 'Admin';
}

export async function createUser(userData: CreateUserRequest): Promise<User> {
  const url = `${API_BASE_URL}/users/`;
  try {
    const token = getAuthToken();
    if (!token) {
      throw new ApiError('No authentication token found', undefined, undefined, undefined, url);
    }

    const response = await fetch(url, {
      method: 'POST',
      headers: {
        'accept': 'application/json',
        'Content-Type': 'application/json',
        'Authorization': `Bearer ${token}`,
      },
      body: JSON.stringify(userData),
    });

    if (!response.ok) {
      if (response.status === 401) {
        removeAuthToken();
        const { message, body } = await getErrorDetails(response, url);
        throw new ApiError(message || 'Unauthorized', response.status, response.statusText, body, url);
      }
      const { message, body } = await getErrorDetails(response, url);
      throw new ApiError(message || 'Failed to create user', response.status, response.statusText, body, url);
    }

    const user: User = await response.json();
    return user;
  } catch (error) {
    if (error instanceof ApiError) {
      throw error;
    }
    const errorMessage = error instanceof Error ? error.message : 'Unknown error occurred';
    console.error('Create user error:', {
      message: errorMessage,
      error,
      url,
    });
    throw new ApiError(`Failed to create user: ${errorMessage}`, undefined, undefined, undefined, url);
  }
}

// Course-related interfaces and functions
export interface Course {
  id: number;
  name: string;
  instructor_id: number;
  is_active: boolean;
  created_at: string;
  updated_at: string;
  instructor?: {
    id: number;
    email: string;
    first_name: string | null;
    last_name: string | null;
  };
}

export interface RegisteredCourse {
  id: number;
  user_id: number;
  course_id: number;
  is_active: boolean;
  created_at: string;
  updated_at: string;
  user?: User;
  course?: Course;
}

export interface CoursesResponse {
  items: Course[];
  total: number;
  active_count: number;
  inactive_count: number;
}

export async function fetchCourses(page: number = 1, size: number = 10): Promise<CoursesResponse> {
  const url = `${API_BASE_URL}/courses/?page=${page}&size=${size}`;
  try {
    const token = getAuthToken();
    if (!token) {
      throw new ApiError('No authentication token found', undefined, undefined, undefined, url);
    }

    const response = await fetch(url, {
      method: 'GET',
      headers: {
        'accept': 'application/json',
        'Authorization': `Bearer ${token}`,
      },
    });

    if (!response.ok) {
      if (response.status === 401) {
        removeAuthToken();
        const { message, body } = await getErrorDetails(response, url);
        throw new ApiError(message || 'Unauthorized', response.status, response.statusText, body, url);
      }
      const { message, body } = await getErrorDetails(response, url);
      throw new ApiError(message || 'Failed to fetch courses', response.status, response.statusText, body, url);
    }

    const coursesResponse: CoursesResponse = await response.json();
    return coursesResponse;
  } catch (error) {
    if (error instanceof ApiError) {
      throw error;
    }
    const errorMessage = error instanceof Error ? error.message : 'Unknown error occurred';
    console.error('Fetch courses error:', {
      message: errorMessage,
      error,
      url,
    });
    throw new ApiError(`Failed to fetch courses: ${errorMessage}`, undefined, undefined, undefined, url);
  }
}

export async function fetchMyCourses(page: number = 1, size: number = 10): Promise<RegisteredCourse[]> {
  const url = `${API_BASE_URL}/courses/my-courses/?page=${page}&size=${size}`;
  try {
    const token = getAuthToken();
    if (!token) {
      throw new ApiError('No authentication token found', undefined, undefined, undefined, url);
    }

    const response = await fetch(url, {
      method: 'GET',
      headers: {
        'accept': 'application/json',
        'Authorization': `Bearer ${token}`,
      },
    });

    if (!response.ok) {
      if (response.status === 401) {
        removeAuthToken();
        const { message, body } = await getErrorDetails(response, url);
        throw new ApiError(message || 'Unauthorized', response.status, response.statusText, body, url);
      }
      const { message, body } = await getErrorDetails(response, url);
      throw new ApiError(message || 'Failed to fetch my courses', response.status, response.statusText, body, url);
    }

    const courses: RegisteredCourse[] = await response.json();
    return courses;
  } catch (error) {
    if (error instanceof ApiError) {
      throw error;
    }
    const errorMessage = error instanceof Error ? error.message : 'Unknown error occurred';
    console.error('Fetch my courses error:', {
      message: errorMessage,
      error,
      url,
    });
    throw new ApiError(`Failed to fetch my courses: ${errorMessage}`, undefined, undefined, undefined, url);
  }
}

// Deprecated: Use fetchCourses and filter for active courses
// Kept for backward compatibility but now uses unified endpoint
export async function fetchActiveCourses(page: number = 1, size: number = 10): Promise<Course[]> {
  const response = await fetchCourses(page, size);
  return response.items.filter(course => course.is_active);
}

// Course management functions
export interface CreateCourseRequest {
  name: string;
  instructor_id: number;
}

export async function createCourse(courseData: CreateCourseRequest): Promise<Course> {
  const url = `${API_BASE_URL}/courses/`;
  try {
    const token = getAuthToken();
    if (!token) {
      throw new ApiError('No authentication token found', undefined, undefined, undefined, url);
    }

    const response = await fetch(url, {
      method: 'POST',
      headers: {
        'accept': 'application/json',
        'Content-Type': 'application/json',
        'Authorization': `Bearer ${token}`,
      },
      body: JSON.stringify(courseData),
    });

    if (!response.ok) {
      if (response.status === 401) {
        removeAuthToken();
        const { message, body } = await getErrorDetails(response, url);
        throw new ApiError(message || 'Unauthorized', response.status, response.statusText, body, url);
      }
      const { message, body } = await getErrorDetails(response, url);
      throw new ApiError(message || 'Failed to create course', response.status, response.statusText, body, url);
    }

    const course: Course = await response.json();
    return course;
  } catch (error) {
    if (error instanceof ApiError) {
      throw error;
    }
    const errorMessage = error instanceof Error ? error.message : 'Unknown error occurred';
    console.error('Create course error:', {
      message: errorMessage,
      error,
      url,
    });
    throw new ApiError(`Failed to create course: ${errorMessage}`, undefined, undefined, undefined, url);
  }
}

export async function deleteCourse(courseId: number): Promise<void> {
  const url = `${API_BASE_URL}/courses/${courseId}/`;
  try {
    const token = getAuthToken();
    if (!token) {
      throw new ApiError('No authentication token found', undefined, undefined, undefined, url);
    }

    const response = await fetch(url, {
      method: 'DELETE',
      headers: {
        'accept': 'application/json',
        'Authorization': `Bearer ${token}`,
      },
    });

    if (!response.ok) {
      if (response.status === 401) {
        removeAuthToken();
        const { message, body } = await getErrorDetails(response, url);
        throw new ApiError(message || 'Unauthorized', response.status, response.statusText, body, url);
      }
      const { message, body } = await getErrorDetails(response, url);
      throw new ApiError(message || 'Failed to delete course', response.status, response.statusText, body, url);
    }
  } catch (error) {
    if (error instanceof ApiError) {
      throw error;
    }
    const errorMessage = error instanceof Error ? error.message : 'Unknown error occurred';
    console.error('Delete course error:', {
      message: errorMessage,
      error,
      url,
    });
    throw new ApiError(`Failed to delete course: ${errorMessage}`, undefined, undefined, undefined, url);
  }
}

export interface UpdateCourseRequest {
  name?: string;
  instructor_id?: number;
  is_active?: boolean;
}

export async function updateCourse(courseId: number, courseData: UpdateCourseRequest): Promise<Course> {
  const url = `${API_BASE_URL}/courses/${courseId}/`;
  try {
    const token = getAuthToken();
    if (!token) {
      throw new ApiError('No authentication token found', undefined, undefined, undefined, url);
    }

    const response = await fetch(url, {
      method: 'PATCH',
      headers: {
        'accept': 'application/json',
        'Content-Type': 'application/json',
        'Authorization': `Bearer ${token}`,
      },
      body: JSON.stringify(courseData),
    });

    if (!response.ok) {
      if (response.status === 401) {
        removeAuthToken();
        const { message, body } = await getErrorDetails(response, url);
        throw new ApiError(message || 'Unauthorized', response.status, response.statusText, body, url);
      }
      const { message, body } = await getErrorDetails(response, url);
      throw new ApiError(message || 'Failed to update course', response.status, response.statusText, body, url);
    }

    const course: Course = await response.json();
    return course;
  } catch (error) {
    if (error instanceof ApiError) {
      throw error;
    }
    const errorMessage = error instanceof Error ? error.message : 'Unknown error occurred';
    console.error('Update course error:', {
      message: errorMessage,
      error,
      url,
    });
    throw new ApiError(`Failed to update course: ${errorMessage}`, undefined, undefined, undefined, url);
  }
}

export interface UsersResponse {
  items: User[];
  total: number;
  active_count: number;
  inactive_count: number;
}

export interface RegisteredCoursesResponse {
  items: RegisteredCourse[];
  total: number;
  active_count: number;
  inactive_count: number;
}

// Fetch all users (for admin to select instructors)
// Note: API has a maximum page size of 100
export async function fetchUsers(page: number = 1, size: number = 100): Promise<UsersResponse> {
  // Enforce API limit
  if (size > 100) {
    size = 100;
  }
  const url = `${API_BASE_URL}/users/?page=${page}&size=${size}`;
  try {
    const token = getAuthToken();
    if (!token) {
      throw new ApiError('No authentication token found', undefined, undefined, undefined, url);
    }

    const response = await fetch(url, {
      method: 'GET',
      headers: {
        'accept': 'application/json',
        'Authorization': `Bearer ${token}`,
      },
    });

    if (!response.ok) {
      if (response.status === 401) {
        removeAuthToken();
        const { message, body } = await getErrorDetails(response, url);
        throw new ApiError(message || 'Unauthorized', response.status, response.statusText, body, url);
      }
      const { message, body } = await getErrorDetails(response, url);
      throw new ApiError(message || 'Failed to fetch users', response.status, response.statusText, body, url);
    }

    const usersResponse: UsersResponse = await response.json();
    return usersResponse;
  } catch (error) {
    if (error instanceof ApiError) {
      throw error;
    }
    const errorMessage = error instanceof Error ? error.message : 'Unknown error occurred';
    console.error('Fetch users error:', {
      message: errorMessage,
      error,
      url,
    });
    throw new ApiError(`Failed to fetch users: ${errorMessage}`, undefined, undefined, undefined, url);
  }
}

// Update user
export interface UpdateUserRequest {
  first_name?: string;
  last_name?: string;
  is_active?: boolean;
  role?: 'Student' | 'Faculty' | 'Admin';
}

export async function updateUser(userId: number, userData: UpdateUserRequest): Promise<User> {
  const url = `${API_BASE_URL}/users/${userId}/`;
  try {
    const token = getAuthToken();
    if (!token) {
      throw new ApiError('No authentication token found', undefined, undefined, undefined, url);
    }

    const response = await fetch(url, {
      method: 'PATCH',
      headers: {
        'accept': 'application/json',
        'Content-Type': 'application/json',
        'Authorization': `Bearer ${token}`,
      },
      body: JSON.stringify(userData),
    });

    if (!response.ok) {
      if (response.status === 401) {
        removeAuthToken();
        const { message, body } = await getErrorDetails(response, url);
        throw new ApiError(message || 'Unauthorized', response.status, response.statusText, body, url);
      }
      const { message, body } = await getErrorDetails(response, url);
      throw new ApiError(message || 'Failed to update user', response.status, response.statusText, body, url);
    }

    const user: User = await response.json();
    return user;
  } catch (error) {
    if (error instanceof ApiError) {
      throw error;
    }
    const errorMessage = error instanceof Error ? error.message : 'Unknown error occurred';
    console.error('Update user error:', {
      message: errorMessage,
      error,
      url,
    });
    throw new ApiError(`Failed to update user: ${errorMessage}`, undefined, undefined, undefined, url);
  }
}

// Fetch students for a specific course (Admin/Faculty - Faculty can only see their own courses)
export async function fetchCourseStudents(courseId: number, page: number = 1, size: number = 100): Promise<RegisteredCourse[]> {
  const url = `${API_BASE_URL}/courses/${courseId}/students/?page=${page}&size=${size}`;
  try {
    const token = getAuthToken();
    if (!token) {
      throw new ApiError('No authentication token found', undefined, undefined, undefined, url);
    }

    const response = await fetch(url, {
      method: 'GET',
      headers: {
        'accept': 'application/json',
        'Authorization': `Bearer ${token}`,
      },
    });

    if (!response.ok) {
      if (response.status === 401) {
        removeAuthToken();
        const { message, body } = await getErrorDetails(response, url);
        throw new ApiError(message || 'Unauthorized', response.status, response.statusText, body, url);
      }
      const { message, body } = await getErrorDetails(response, url);
      throw new ApiError(message || 'Failed to fetch course students', response.status, response.statusText, body, url);
    }

    const students: RegisteredCourse[] = await response.json();
    return students;
  } catch (error) {
    if (error instanceof ApiError) {
      throw error;
    }
    const errorMessage = error instanceof Error ? error.message : 'Unknown error occurred';
    console.error('Fetch course students error:', {
      message: errorMessage,
      error,
      url,
    });
    throw new ApiError(`Failed to fetch course students: ${errorMessage}`, undefined, undefined, undefined, url);
  }
}

// Fetch all course registrations (Admin only)
export async function fetchAllRegisteredCourses(page: number = 1, size: number = 100): Promise<RegisteredCoursesResponse> {
  const url = `${API_BASE_URL}/courses/registrations/?page=${page}&size=${size}`;
  try {
    const token = getAuthToken();
    if (!token) {
      throw new ApiError('No authentication token found', undefined, undefined, undefined, url);
    }

    const response = await fetch(url, {
      method: 'GET',
      headers: {
        'accept': 'application/json',
        'Authorization': `Bearer ${token}`,
      },
    });

    if (!response.ok) {
      if (response.status === 401) {
        removeAuthToken();
        const { message, body } = await getErrorDetails(response, url);
        throw new ApiError(message || 'Unauthorized', response.status, response.statusText, body, url);
      }
      const { message, body } = await getErrorDetails(response, url);
      throw new ApiError(message || 'Failed to fetch course registrations', response.status, response.statusText, body, url);
    }

    const registrationsResponse: RegisteredCoursesResponse = await response.json();
    return registrationsResponse;
  } catch (error) {
    if (error instanceof ApiError) {
      throw error;
    }
    const errorMessage = error instanceof Error ? error.message : 'Unknown error occurred';
    console.error('Fetch course registrations error:', {
      message: errorMessage,
      error,
      url,
    });
    throw new ApiError(`Failed to fetch course registrations: ${errorMessage}`, undefined, undefined, undefined, url);
  }
}

// Enroll user to course (Admin only)
export async function enrollUserToCourse(courseId: number, userId: number): Promise<void> {
  const url = `${API_BASE_URL}/courses/${courseId}/enroll/${userId}/`;
  try {
    const token = getAuthToken();
    if (!token) {
      throw new ApiError('No authentication token found', undefined, undefined, undefined, url);
    }

    const response = await fetch(url, {
      method: 'POST',
      headers: {
        'accept': 'application/json',
        'Authorization': `Bearer ${token}`,
      },
    });

    if (!response.ok) {
      if (response.status === 401) {
        removeAuthToken();
        const { message, body } = await getErrorDetails(response, url);
        throw new ApiError(message || 'Unauthorized', response.status, response.statusText, body, url);
      }
      const { message, body } = await getErrorDetails(response, url);
      throw new ApiError(message || 'Failed to enroll user to course', response.status, response.statusText, body, url);
    }
  } catch (error) {
    if (error instanceof ApiError) {
      throw error;
    }
    const errorMessage = error instanceof Error ? error.message : 'Unknown error occurred';
    console.error('Enroll user to course error:', {
      message: errorMessage,
      error,
      url,
    });
    throw new ApiError(`Failed to enroll user to course: ${errorMessage}`, undefined, undefined, undefined, url);
  }
}

// Unenroll user from course (Admin only)
export async function unenrollUserFromCourse(courseId: number, userId: number): Promise<void> {
  const url = `${API_BASE_URL}/courses/${courseId}/enroll/${userId}/`;
  try {
    const token = getAuthToken();
    if (!token) {
      throw new ApiError('No authentication token found', undefined, undefined, undefined, url);
    }

    const response = await fetch(url, {
      method: 'DELETE',
      headers: {
        'accept': 'application/json',
        'Authorization': `Bearer ${token}`,
      },
    });

    if (!response.ok) {
      if (response.status === 401) {
        removeAuthToken();
        const { message, body } = await getErrorDetails(response, url);
        throw new ApiError(message || 'Unauthorized', response.status, response.statusText, body, url);
      }
      const { message, body } = await getErrorDetails(response, url);
      throw new ApiError(message || 'Failed to unenroll user from course', response.status, response.statusText, body, url);
    }
  } catch (error) {
    if (error instanceof ApiError) {
      throw error;
    }
    const errorMessage = error instanceof Error ? error.message : 'Unknown error occurred';
    console.error('Unenroll user from course error:', {
      message: errorMessage,
      error,
      url,
    });
    throw new ApiError(`Failed to unenroll user from course: ${errorMessage}`, undefined, undefined, undefined, url);
  }
}

// Delete user
export async function deleteUser(userId: number): Promise<void> {
  const url = `${API_BASE_URL}/users/${userId}/`;
  try {
    const token = getAuthToken();
    if (!token) {
      throw new ApiError('No authentication token found', undefined, undefined, undefined, url);
    }

    const response = await fetch(url, {
      method: 'DELETE',
      headers: {
        'accept': 'application/json',
        'Authorization': `Bearer ${token}`,
      },
    });

    if (!response.ok) {
      if (response.status === 401) {
        removeAuthToken();
        const { message, body } = await getErrorDetails(response, url);
        throw new ApiError(message || 'Unauthorized', response.status, response.statusText, body, url);
      }
      const { message, body } = await getErrorDetails(response, url);
      throw new ApiError(message || 'Failed to delete user', response.status, response.statusText, body, url);
    }
  } catch (error) {
    if (error instanceof ApiError) {
      throw error;
    }
    const errorMessage = error instanceof Error ? error.message : 'Unknown error occurred';
    console.error('Delete user error:', {
      message: errorMessage,
      error,
      url,
    });
    throw new ApiError(`Failed to delete user: ${errorMessage}`, undefined, undefined, undefined, url);
  }
}
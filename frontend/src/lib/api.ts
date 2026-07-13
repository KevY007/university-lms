// API functions for communicating with the backend
export const API_BASE_URL = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000';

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
      } else if (errorBody.error) {
        // Backend exception handler returns { detail: "...", error: "actual error" }
        errorMessage = `${errorBody.detail || 'Internal server error'}: ${errorBody.error}`;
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

// Export getAuthToken for use in components that need direct access
export { getAuthToken };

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

export async function toggleSelfRegistration(targetState?: boolean): Promise<SemesterConfig> {
  const url = `${API_BASE_URL}/courses/semester/toggle-registration/?${targetState !== undefined ? `target_state=${targetState}` : ''}`;
  const token = getAuthToken();
  const response = await fetch(url, {
    method: 'POST',
    headers: { 'Authorization': `Bearer ${token}` }
  });
  if (!response.ok) throw new ApiError('Failed to toggle registration');
  return response.json();
}

export async function fetchUniqueSemesters(): Promise<{semester: string, year: number}[]> {
  const url = `${API_BASE_URL}/courses/semester/unique/`;
  const token = getAuthToken();
  const response = await fetch(url, {
    method: 'GET',
    headers: { 'Authorization': `Bearer ${token}` }
  });
  if (!response.ok) throw new ApiError('Failed to fetch unqiue semesters');
  return response.json();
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
export interface CourseScheduleSlot {
  day: string;                 // "Mon".."Sat"
  room_id?: number | null;     // registry room (preferred; room_number mirrors its name)
  room_number: string | null;
  schedule_time: string;       // "HH:MM-HH:MM"
}

export interface Course {
  id: number;
  name: string;
  instructor_id: number;
  is_active: boolean;
  semester: string | null;
  year: number | null;
  // Legacy denormalized summary (kept in sync from `schedules` server-side)
  room_number: string | null;
  schedule_days: string | null;
  schedule_time: string | null;
  // Per-day schedule (source of truth)
  schedules: CourseScheduleSlot[];
  max_seats: number;
  prerequisite_names: string | null;
  enrolled_count: number;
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
  created_at: string;
  updated_at: string;
  is_active: boolean;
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

export async function fetchCourseById(courseId: number): Promise<Course> {
  const url = `${API_BASE_URL}/courses/${courseId}/`;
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
      throw new ApiError(message || 'Failed to fetch course', response.status, response.statusText, body, url);
    }

    const course: Course = await response.json();
    return course;
  } catch (error) {
    if (error instanceof ApiError) {
      throw error;
    }
    const errorMessage = error instanceof Error ? error.message : 'Unknown error occurred';
    console.error('Fetch course error:', {
      message: errorMessage,
      error,
      url,
    });
    throw new ApiError(`Failed to fetch course: ${errorMessage}`, undefined, undefined, undefined, url);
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
  semester?: string;
  year?: number;
  room_number?: string;
  schedule_days?: string;
  schedule_time?: string;
  schedules?: CourseScheduleSlot[];
  max_seats?: number;
  prerequisite_names?: string;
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
  semester?: string;
  year?: number;
  room_number?: string;
  schedule_days?: string;
  schedule_time?: string;
  schedules?: CourseScheduleSlot[];
  max_seats?: number;
  prerequisite_names?: string;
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
  // Enforce API limit
  if (size > 100) {
    size = 100;
  }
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

// Fetch student count for a course (accessible to all enrolled users)
export async function fetchCourseStudentCount(courseId: number): Promise<number> {
  const url = `${API_BASE_URL}/courses/${courseId}/students/count/`;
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
      throw new ApiError(message || 'Failed to fetch course student count', response.status, response.statusText, body, url);
    }

    const data: { count: number } = await response.json();
    return data.count;
  } catch (error) {
    if (error instanceof ApiError) {
      throw error;
    }
    const errorMessage = error instanceof Error ? error.message : 'Unknown error occurred';
    console.error('Fetch course student count error:', {
      message: errorMessage,
      error,
      url,
    });
    throw new ApiError(`Failed to fetch course student count: ${errorMessage}`, undefined, undefined, undefined, url);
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

// ── Self-Registration (Student) ──────────────────────────────────
export async function selfRegisterForCourse(courseId: number): Promise<{ msg: string; registration_id: number }> {
  const url = `${API_BASE_URL}/courses/${courseId}/self-register/`;
  const token = getAuthToken();
  if (!token) throw new ApiError('No authentication token found', undefined, undefined, undefined, url);

  const response = await fetch(url, {
    method: 'POST',
    headers: { 'accept': 'application/json', 'Authorization': `Bearer ${token}` },
  });
  if (!response.ok) {
    const { message, body } = await getErrorDetails(response, url);
    throw new ApiError(message || 'Failed to self-register', response.status, response.statusText, body, url);
  }
  return response.json();
}

// ── Semester Config ──────────────────────────────────────────────
export interface SemesterConfig {
  current_semester: string;
  current_year: number;
  is_self_registration_open: boolean;
}

export async function fetchCurrentSemester(): Promise<SemesterConfig> {
  const url = `${API_BASE_URL}/courses/semester/current/`;
  const token = getAuthToken();
  if (!token) throw new ApiError('No authentication token found', undefined, undefined, undefined, url);

  const response = await fetch(url, {
    method: 'GET',
    headers: { 'accept': 'application/json', 'Authorization': `Bearer ${token}` },
  });
  if (!response.ok) {
    const { message, body } = await getErrorDetails(response, url);
    throw new ApiError(message || 'Failed to fetch semester config', response.status, response.statusText, body, url);
  }
  return response.json();
}

export interface SemesterAdvanceResponse {
  previous_semester: string;
  previous_year: number;
  new_semester: string;
  new_year: number;
  courses_deactivated: number;
}

export async function advanceSemester(): Promise<SemesterAdvanceResponse> {
  const url = `${API_BASE_URL}/courses/semester/advance/`;
  const token = getAuthToken();
  if (!token) throw new ApiError('No authentication token found', undefined, undefined, undefined, url);

  const response = await fetch(url, {
    method: 'POST',
    headers: { 'accept': 'application/json', 'Authorization': `Bearer ${token}` },
  });
  if (!response.ok) {
    const { message, body } = await getErrorDetails(response, url);
    throw new ApiError(message || 'Failed to advance semester', response.status, response.statusText, body, url);
  }
  return response.json();
}

// ── Current Semester Courses (for students) ─────────────────────
export async function fetchCurrentSemesterCourses(page: number = 1, size: number = 100): Promise<CoursesResponse> {
  const url = `${API_BASE_URL}/courses/current-semester/?page=${page}&size=${size}`;
  const token = getAuthToken();
  if (!token) throw new ApiError('No authentication token found', undefined, undefined, undefined, url);

  const response = await fetch(url, {
    method: 'GET',
    headers: { 'accept': 'application/json', 'Authorization': `Bearer ${token}` },
  });
  if (!response.ok) {
    const { message, body } = await getErrorDetails(response, url);
    throw new ApiError(message || 'Failed to fetch current semester courses', response.status, response.statusText, body, url);
  }
  return response.json();
}

// ── Courses By Name (history or alternate sections) ─────────────
export async function fetchCoursesByName(courseName: string, currentSemesterOnly: boolean = false): Promise<Course[]> {
  const url = `${API_BASE_URL}/courses/by-name/${encodeURIComponent(courseName)}/?current_semester_only=${currentSemesterOnly}`;
  const token = getAuthToken();
  if (!token) throw new ApiError('No authentication token found', undefined, undefined, undefined, url);

  const response = await fetch(url, {
    method: 'GET',
    headers: { 'accept': 'application/json', 'Authorization': `Bearer ${token}` },
  });
  if (!response.ok) {
    const { message, body } = await getErrorDetails(response, url);
    throw new ApiError(message || 'Failed to fetch courses by name', response.status, response.statusText, body, url);
  }
  return response.json();
}// Delete user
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

// Assignment-related interfaces and functions
export interface Assignment {
  id: number;
  course_id: number;
  created_by_id: number;
  title: string;
  description: string | null;
  deadline: string;
  lock_after_deadline: boolean;
  total_marks: string;
  assignment_file_id: number | null;
  requires_handwriting: boolean;
  requires_typed_plagiarism: boolean;
  is_coding_assignment: boolean;
  difficulty: string | null;
  is_active: boolean;
  created_at: string;
  updated_at: string;
  course?: Course;
  created_by?: User;
  submission_count?: number;
  graded_count?: number;
  assignment_file?: CourseUpload;
}

export interface AssignmentSubmission {
  id: number;
  assignment_id: number;
  student_id: number;
  upload_id: number;
  submission_time: string;
  grade: string | null;
  graded_by_id: number | null;
  graded_at: string | null;
  feedback: string | null;
  is_active: boolean;
  created_at: string;
  updated_at: string;
  assignment?: Assignment;
  student?: User;
  graded_by?: User;
  upload?: CourseUpload;
  
  // Handwriting forensics fields
  ocr_text?: string | null;
  ocr_confidence?: string | null;
  ocr_status?: string;
  preprocessing_metadata?: string | null;
  forensic_analysis_completed?: boolean;
  forensic_analysis_at?: string | null;
  writer_verification_status?: string | null;
  forensic_progress?: number;  // 0-100 percentage
  // Quick-overview forensic scores
  writer_similarity_score?: number | null;  // 0-100 percentage
  plagiarism_score?: number | null;         // 0-100 percentage (highest match)
}

export interface CreateAssignmentRequest {
  course_id: number;
  title: string;
  description?: string;
  deadline: string;
  lock_after_deadline?: boolean;
  total_marks?: string;
  assignment_file_id?: number;
}

export interface UpdateAssignmentRequest {
  title?: string;
  description?: string;
  deadline?: string;
  lock_after_deadline?: boolean;
  total_marks?: string;
  assignment_file_id?: number;
}

export interface CreateAssignmentSubmissionRequest {
  assignment_id: number;
  upload_id: number;
}

export interface GradeAssignmentSubmissionRequest {
  grade: string;
  feedback?: string;
}

export type MediaType = 'document' | 'video' | 'audio' | 'image';

export interface CourseUpload {
  id: number;
  course_id: number;
  uploader_id: number;
  upload_time: string;
  access_role: 'Student' | 'Faculty' | 'Admin';
  name: string;
  location: string;
  is_course_material: boolean;
  material_date: string | null;
  media_type: MediaType;
  is_active: boolean;
  created_at: string;
  updated_at: string;
}

export function getMediaStreamUrl(uploadId: number): string {
  const token = localStorage.getItem('auth_token') ?? '';
  return `${API_BASE_URL}/course-uploads/${uploadId}/stream/?token=${encodeURIComponent(token)}`;
}

export async function uploadCourseFile(
  courseId: number, 
  file: File, 
  accessRole: 'Student' | 'Faculty' | 'Admin' = 'Student',
  isCourseMaterial: boolean = false,
  materialDate?: string
): Promise<CourseUpload> {
  const url = `${API_BASE_URL}/course-uploads/`;
  try {
    const token = getAuthToken();
    if (!token) {
      throw new ApiError('No authentication token found', undefined, undefined, undefined, url);
    }

    const formData = new FormData();
    formData.append('course_id', courseId.toString());
    formData.append('access_role', accessRole);
    formData.append('file', file);
    formData.append('is_course_material', isCourseMaterial.toString());
    if (materialDate) {
      formData.append('material_date', materialDate);
    }

    const response = await fetch(url, {
      method: 'POST',
      headers: {
        'accept': 'application/json',
        'Authorization': `Bearer ${token}`,
      },
      body: formData,
    });

    if (!response.ok) {
      if (response.status === 401) {
        removeAuthToken();
        const { message, body } = await getErrorDetails(response, url);
        throw new ApiError(message || 'Unauthorized', response.status, response.statusText, body, url);
      }
      const { message, body } = await getErrorDetails(response, url);
      throw new ApiError(message || 'Failed to upload file', response.status, response.statusText, body, url);
    }

    const upload: CourseUpload = await response.json();
    return upload;
  } catch (error) {
    if (error instanceof ApiError) {
      throw error;
    }
    const errorMessage = error instanceof Error ? error.message : 'Unknown error occurred';
    console.error('Upload file error:', {
      message: errorMessage,
      error,
      url,
    });
    throw new ApiError(`Failed to upload file: ${errorMessage}`, undefined, undefined, undefined, url);
  }
}

export async function fetchCourseMaterials(courseId: number, page: number = 1, size: number = 100): Promise<CourseUpload[]> {
  // Enforce API limit
  if (size > 100) {
    size = 100;
  }
  const url = `${API_BASE_URL}/course-uploads/course/${courseId}/materials/?page=${page}&size=${size}`;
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
      throw new ApiError(message || 'Failed to fetch course materials', response.status, response.statusText, body, url);
    }

    const uploads: CourseUpload[] = await response.json();
    return uploads;
  } catch (error) {
    if (error instanceof ApiError) {
      throw error;
    }
    const errorMessage = error instanceof Error ? error.message : 'Unknown error occurred';
    console.error('Fetch course materials error:', {
      message: errorMessage,
      error,
      url,
    });
    throw new ApiError(`Failed to fetch course materials: ${errorMessage}`, undefined, undefined, undefined, url);
  }
}

export async function deleteCourseUpload(uploadId: number): Promise<void> {
  const url = `${API_BASE_URL}/course-uploads/${uploadId}/`;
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
      throw new ApiError(message || 'Failed to delete course upload', response.status, response.statusText, body, url);
    }
  } catch (error) {
    if (error instanceof ApiError) {
      throw error;
    }
    const errorMessage = error instanceof Error ? error.message : 'Unknown error occurred';
    console.error('Delete course upload error:', {
      message: errorMessage,
      error,
      url,
    });
    throw new ApiError(`Failed to delete course upload: ${errorMessage}`, undefined, undefined, undefined, url);
  }
}

export async function fetchAssignmentsByCourse(courseId: number, page: number = 1, size: number = 100): Promise<Assignment[]> {
  // Enforce API limit
  if (size > 100) {
    size = 100;
  }
  const url = `${API_BASE_URL}/assignments/course/${courseId}/?page=${page}&size=${size}`;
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
      throw new ApiError(message || 'Failed to fetch assignments', response.status, response.statusText, body, url);
    }

    const assignments: Assignment[] = await response.json();
    return assignments;
  } catch (error) {
    if (error instanceof ApiError) {
      throw error;
    }
    const errorMessage = error instanceof Error ? error.message : 'Unknown error occurred';
    console.error('Fetch assignments error:', {
      message: errorMessage,
      error,
      url,
    });
    throw new ApiError(`Failed to fetch assignments: ${errorMessage}`, undefined, undefined, undefined, url);
  }
}

// Helper function to fetch all assignments for a course (handles pagination automatically)
export async function fetchAllAssignmentsByCourse(courseId: number): Promise<Assignment[]> {
  const allAssignments: Assignment[] = [];
  let page = 1;
  const size = 100; // Max allowed by API
  
  while (true) {
    const assignments = await fetchAssignmentsByCourse(courseId, page, size);
    if (assignments.length === 0) {
      break;
    }
    allAssignments.push(...assignments);
    if (assignments.length < size) {
      break; // Last page
    }
    page++;
  }
  
  return allAssignments;
}

export async function fetchAssignmentById(assignmentId: number): Promise<Assignment> {
  const url = `${API_BASE_URL}/assignments/${assignmentId}/`;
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
      throw new ApiError(message || 'Failed to fetch assignment', response.status, response.statusText, body, url);
    }

    const assignment: Assignment = await response.json();
    return assignment;
  } catch (error) {
    if (error instanceof ApiError) {
      throw error;
    }
    const errorMessage = error instanceof Error ? error.message : 'Unknown error occurred';
    console.error('Fetch assignment error:', {
      message: errorMessage,
      error,
      url,
    });
    throw new ApiError(`Failed to fetch assignment: ${errorMessage}`, undefined, undefined, undefined, url);
  }
}

export async function createAssignment(assignmentData: CreateAssignmentRequest): Promise<Assignment> {
  const url = `${API_BASE_URL}/assignments/`;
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
      body: JSON.stringify(assignmentData),
    });

    if (!response.ok) {
      if (response.status === 401) {
        removeAuthToken();
        const { message, body } = await getErrorDetails(response, url);
        throw new ApiError(message || 'Unauthorized', response.status, response.statusText, body, url);
      }
      const { message, body } = await getErrorDetails(response, url);
      throw new ApiError(message || 'Failed to create assignment', response.status, response.statusText, body, url);
    }

    const assignment: Assignment = await response.json();
    return assignment;
  } catch (error) {
    if (error instanceof ApiError) {
      throw error;
    }
    const errorMessage = error instanceof Error ? error.message : 'Unknown error occurred';
    console.error('Create assignment error:', {
      message: errorMessage,
      error,
      url,
    });
    throw new ApiError(`Failed to create assignment: ${errorMessage}`, undefined, undefined, undefined, url);
  }
}

export async function updateAssignment(assignmentId: number, assignmentData: UpdateAssignmentRequest): Promise<Assignment> {
  const url = `${API_BASE_URL}/assignments/${assignmentId}/`;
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
      body: JSON.stringify(assignmentData),
    });

    if (!response.ok) {
      if (response.status === 401) {
        removeAuthToken();
        const { message, body } = await getErrorDetails(response, url);
        throw new ApiError(message || 'Unauthorized', response.status, response.statusText, body, url);
      }
      const { message, body } = await getErrorDetails(response, url);
      throw new ApiError(message || 'Failed to update assignment', response.status, response.statusText, body, url);
    }

    const assignment: Assignment = await response.json();
    return assignment;
  } catch (error) {
    if (error instanceof ApiError) {
      throw error;
    }
    const errorMessage = error instanceof Error ? error.message : 'Unknown error occurred';
    console.error('Update assignment error:', {
      message: errorMessage,
      error,
      url,
    });
    throw new ApiError(`Failed to update assignment: ${errorMessage}`, undefined, undefined, undefined, url);
  }
}

export async function createAssignmentWithFile(
  courseId: number,
  title: string,
  description: string,
  deadline: string,
  lockAfterDeadline: boolean,
  totalMarks: string,
  requiresHandwriting: boolean,
  requiresTypedPlagiarism: boolean,
  isCodingAssignment: boolean,
  file?: File,
  difficulty?: string
): Promise<Assignment> {
  const url = `${API_BASE_URL}/assignments/`;
  try {
    const token = getAuthToken();
    if (!token) {
      throw new ApiError('No authentication token found', undefined, undefined, undefined, url);
    }

    const formData = new FormData();
    formData.append('course_id', courseId.toString());
    formData.append('title', title);
    if (description) {
      formData.append('description', description);
    }
    formData.append('deadline', deadline);
    formData.append('lock_after_deadline', lockAfterDeadline.toString());
    formData.append('total_marks', totalMarks);
    formData.append('requires_handwriting', requiresHandwriting.toString());
    formData.append('requires_typed_plagiarism', requiresTypedPlagiarism.toString());
    formData.append('is_coding_assignment', isCodingAssignment.toString());
    formData.append('difficulty', difficulty || 'Medium');
    if (file) {
      formData.append('file', file);
    }

    const response = await fetch(url, {
      method: 'POST',
      headers: {
        'accept': 'application/json',
        'Authorization': `Bearer ${token}`,
      },
      body: formData,
    });

    if (!response.ok) {
      if (response.status === 401) {
        removeAuthToken();
        const { message, body } = await getErrorDetails(response, url);
        throw new ApiError(message || 'Unauthorized', response.status, response.statusText, body, url);
      }
      const { message, body } = await getErrorDetails(response, url);
      throw new ApiError(message || 'Failed to create assignment', response.status, response.statusText, body, url);
    }

    const assignment: Assignment = await response.json();
    return assignment;
  } catch (error) {
    if (error instanceof ApiError) {
      throw error;
    }
    const errorMessage = error instanceof Error ? error.message : 'Unknown error occurred';
    console.error('Create assignment with file error:', {
      message: errorMessage,
      error,
      url,
    });
    throw new ApiError(`Failed to create assignment with file: ${errorMessage}`, undefined, undefined, undefined, url);
  }
}

export async function updateAssignmentWithFile(
  assignmentId: number,
  title?: string,
  description?: string,
  deadline?: string,
  lockAfterDeadline?: boolean,
  totalMarks?: string,
  requiresHandwriting?: boolean,
  requiresTypedPlagiarism?: boolean,
  isCodingAssignment?: boolean,
  file?: File,
  removeFile?: boolean,
  difficulty?: string
): Promise<Assignment> {
  const url = `${API_BASE_URL}/assignments/${assignmentId}/`;
  try {
    const token = getAuthToken();
    if (!token) {
      throw new ApiError('No authentication token found', undefined, undefined, undefined, url);
    }

    const formData = new FormData();
    if (title !== undefined) {
      formData.append('title', title);
    }
    if (description !== undefined) {
      formData.append('description', description);
    }
    if (deadline !== undefined) {
      formData.append('deadline', deadline);
    }
    if (lockAfterDeadline !== undefined) {
      formData.append('lock_after_deadline', lockAfterDeadline.toString());
    }
    if (totalMarks !== undefined) {
      formData.append('total_marks', totalMarks);
    }
    if (requiresHandwriting !== undefined) {
      formData.append('requires_handwriting', requiresHandwriting.toString());
    }
    if (requiresTypedPlagiarism !== undefined) {
      formData.append('requires_typed_plagiarism', requiresTypedPlagiarism.toString());
    }
    if (isCodingAssignment !== undefined) {
      formData.append('is_coding_assignment', isCodingAssignment.toString());
    }
    if (difficulty !== undefined) {
      formData.append('difficulty', difficulty);
    }
    if (file) {
      formData.append('file', file);
    }
    if (removeFile) {
      formData.append('remove_file', 'true');
    }

    const response = await fetch(url, {
      method: 'PATCH',
      headers: {
        'accept': 'application/json',
        'Authorization': `Bearer ${token}`,
      },
      body: formData,
    });

    if (!response.ok) {
      if (response.status === 401) {
        removeAuthToken();
        const { message, body } = await getErrorDetails(response, url);
        throw new ApiError(message || 'Unauthorized', response.status, response.statusText, body, url);
      }
      const { message, body } = await getErrorDetails(response, url);
      throw new ApiError(message || 'Failed to update assignment', response.status, response.statusText, body, url);
    }

    const assignment: Assignment = await response.json();
    return assignment;
  } catch (error) {
    if (error instanceof ApiError) {
      throw error;
    }
    const errorMessage = error instanceof Error ? error.message : 'Unknown error occurred';
    console.error('Update assignment with file error:', {
      message: errorMessage,
      error,
      url,
    });
    throw new ApiError(`Failed to update assignment with file: ${errorMessage}`, undefined, undefined, undefined, url);
  }
}

export async function deleteAssignment(assignmentId: number): Promise<void> {
  const url = `${API_BASE_URL}/assignments/${assignmentId}/`;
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
      throw new ApiError(message || 'Failed to delete assignment', response.status, response.statusText, body, url);
    }
  } catch (error) {
    if (error instanceof ApiError) {
      throw error;
    }
    const errorMessage = error instanceof Error ? error.message : 'Unknown error occurred';
    console.error('Delete assignment error:', {
      message: errorMessage,
      error,
      url,
    });
    throw new ApiError(`Failed to delete assignment: ${errorMessage}`, undefined, undefined, undefined, url);
  }
}

export async function submitAssignment(submissionData: CreateAssignmentSubmissionRequest): Promise<AssignmentSubmission> {
  const url = `${API_BASE_URL}/assignments/submissions/`;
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
      body: JSON.stringify(submissionData),
    });

    if (!response.ok) {
      if (response.status === 401) {
        removeAuthToken();
        const { message, body } = await getErrorDetails(response, url);
        throw new ApiError(message || 'Unauthorized', response.status, response.statusText, body, url);
      }
      const { message, body } = await getErrorDetails(response, url);
      throw new ApiError(message || 'Failed to submit assignment', response.status, response.statusText, body, url);
    }

    const submission: AssignmentSubmission = await response.json();
    return submission;
  } catch (error) {
    if (error instanceof ApiError) {
      throw error;
    }
    const errorMessage = error instanceof Error ? error.message : 'Unknown error occurred';
    console.error('Submit assignment error:', {
      message: errorMessage,
      error,
      url,
    });
    throw new ApiError(`Failed to submit assignment: ${errorMessage}`, undefined, undefined, undefined, url);
  }
}

export async function fetchAssignmentSubmissions(assignmentId: number, page: number = 1, size: number = 100): Promise<AssignmentSubmission[]> {
  // Enforce API limit
  if (size > 100) {
    size = 100;
  }
  const url = `${API_BASE_URL}/assignments/submissions/assignment/${assignmentId}/?page=${page}&size=${size}`;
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
      throw new ApiError(message || 'Failed to fetch submissions', response.status, response.statusText, body, url);
    }

    const submissions: AssignmentSubmission[] = await response.json();
    return submissions;
  } catch (error) {
    if (error instanceof ApiError) {
      throw error;
    }
    const errorMessage = error instanceof Error ? error.message : 'Unknown error occurred';
    console.error('Fetch assignment submissions error:', {
      message: errorMessage,
      error,
      url,
    });
    throw new ApiError(`Failed to fetch submissions: ${errorMessage}`, undefined, undefined, undefined, url);
  }
}

export async function gradeAssignmentSubmission(submissionId: number, gradeData: GradeAssignmentSubmissionRequest): Promise<AssignmentSubmission> {
  const url = `${API_BASE_URL}/assignments/submissions/${submissionId}/grade/`;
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
      body: JSON.stringify(gradeData),
    });

    if (!response.ok) {
      if (response.status === 401) {
        removeAuthToken();
        const { message, body } = await getErrorDetails(response, url);
        throw new ApiError(message || 'Unauthorized', response.status, response.statusText, body, url);
      }
      const { message, body } = await getErrorDetails(response, url);
      throw new ApiError(message || 'Failed to grade submission', response.status, response.statusText, body, url);
    }

    const submission: AssignmentSubmission = await response.json();
    return submission;
  } catch (error) {
    if (error instanceof ApiError) {
      throw error;
    }
    const errorMessage = error instanceof Error ? error.message : 'Unknown error occurred';
    console.error('Grade assignment submission error:', {
      message: errorMessage,
      error,
      url,
    });
    throw new ApiError(`Failed to grade submission: ${errorMessage}`, undefined, undefined, undefined, url);
  }
}

export async function getStudentSubmissionForAssignment(assignmentId: number, studentId: number): Promise<AssignmentSubmission | null> {
  const url = `${API_BASE_URL}/assignments/submissions/assignment/${assignmentId}/student/${studentId}/`;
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
      if (response.status === 404) {
        return null;
      }
      if (response.status === 401) {
        removeAuthToken();
        const { message, body } = await getErrorDetails(response, url);
        throw new ApiError(message || 'Unauthorized', response.status, response.statusText, body, url);
      }
      const { message, body } = await getErrorDetails(response, url);
      throw new ApiError(message || 'Failed to fetch submission', response.status, response.statusText, body, url);
    }

    const data = await response.json();
    return data ?? null; // backend returns null (200) when no submission exists
  } catch (error) {
    if (error instanceof ApiError) {
      throw error;
    }
    const errorMessage = error instanceof Error ? error.message : 'Unknown error occurred';
    console.error('Get student submission error:', {
      message: errorMessage,
      error,
      url,
    });
    throw new ApiError(`Failed to fetch submission: ${errorMessage}`, undefined, undefined, undefined, url);
  }
}

export async function deleteAssignmentSubmission(submissionId: number): Promise<{ message: string }> {
  const url = `${API_BASE_URL}/assignments/submissions/${submissionId}/`;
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
      throw new ApiError(message || 'Failed to delete submission', response.status, response.statusText, body, url);
    }

    return await response.json();
  } catch (error) {
    if (error instanceof ApiError) {
      throw error;
    }
    const errorMessage = error instanceof Error ? error.message : 'Unknown error occurred';
    throw new ApiError(`Failed to delete submission: ${errorMessage}`, undefined, undefined, undefined, url);
  }
}

// Quiz-related interfaces and functions
export interface QuizOption {
  id: number;
  question_id: number;
  option_text: string;
  is_correct: boolean | null; // null when hidden from students
  order: number;
  is_active: boolean;
  created_at: string;
  updated_at: string;
}

export interface QuizQuestion {
  id: number;
  quiz_id: number;
  question_text: string;
  marks: string;
  order: number;
  is_active: boolean;
  created_at: string;
  updated_at: string;
  options?: QuizOption[];
}

export interface Quiz {
  id: number;
  course_id: number;
  created_by_id: number;
  title: string;
  description: string | null;
  deadline: string;
  lock_after_deadline: boolean;
  total_marks: string;
  time_limit_minutes: number | null;
  difficulty: string | null;
  is_active: boolean;
  created_at: string;
  updated_at: string;
  course?: Course;
  created_by?: User;
  questions?: QuizQuestion[];
  submission_count?: number;
  graded_count?: number;
}

export interface QuizSubmissionAnswer {
  id: number;
  submission_id: number;
  question_id: number;
  selected_option_id: number;
  is_correct: boolean | null;
  marks_earned: string | null;
  is_active: boolean;
  created_at: string;
  updated_at: string;
  question?: QuizQuestion;
  selected_option?: QuizOption;
}

export interface QuizSubmission {
  id: number;
  quiz_id: number;
  student_id: number;
  submission_time: string;
  total_score: string | null;
  graded_by_id: number | null;
  graded_at: string | null;
  feedback: string | null;
  time_taken_minutes: number | null;
  is_active: boolean;
  created_at: string;
  updated_at: string;
  quiz?: Quiz;
  student?: User;
  graded_by?: User;
  answers?: QuizSubmissionAnswer[];
}

export interface CreateQuizRequest {
  course_id: number;
  title: string;
  description?: string;
  deadline: string;
  lock_after_deadline?: boolean;
  total_marks?: string;
  time_limit_minutes?: number;
  difficulty?: string;
  questions: Array<{
    question_text: string;
    marks?: string;
    order?: number;
    options: Array<{
      option_text: string;
      is_correct: boolean;
      order?: number;
    }>;
  }>;
}

export interface UpdateQuizRequest {
  title?: string;
  description?: string;
  deadline?: string;
  lock_after_deadline?: boolean;
  total_marks?: string;
  time_limit_minutes?: number;
  difficulty?: string;
}

export interface CreateQuizSubmissionRequest {
  quiz_id: number;
  answers: Array<{
    question_id: number;
    selected_option_id: number;
  }>;
  time_taken_minutes?: number;
}

export interface GradeQuizSubmissionRequest {
  total_score: string;
  feedback?: string;
}

export async function fetchQuizzesByCourse(courseId: number, page: number = 1, size: number = 100): Promise<Quiz[]> {
  // Enforce API limit
  if (size > 100) {
    size = 100;
  }
  const url = `${API_BASE_URL}/quizzes/course/${courseId}/?page=${page}&size=${size}`;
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
      throw new ApiError(message || 'Failed to fetch quizzes', response.status, response.statusText, body, url);
    }

    const quizzes: Quiz[] = await response.json();
    return quizzes;
  } catch (error) {
    if (error instanceof ApiError) {
      throw error;
    }
    const errorMessage = error instanceof Error ? error.message : 'Unknown error occurred';
    console.error('Fetch quizzes error:', {
      message: errorMessage,
      error,
      url,
    });
    throw new ApiError(`Failed to fetch quizzes: ${errorMessage}`, undefined, undefined, undefined, url);
  }
}

// Helper function to fetch all quizzes for a course (handles pagination automatically)
export async function fetchAllQuizzesByCourse(courseId: number): Promise<Quiz[]> {
  const allQuizzes: Quiz[] = [];
  let page = 1;
  const size = 100; // Max allowed by API
  
  while (true) {
    const quizzes = await fetchQuizzesByCourse(courseId, page, size);
    if (quizzes.length === 0) {
      break;
    }
    allQuizzes.push(...quizzes);
    if (quizzes.length < size) {
      break; // Last page
    }
    page++;
  }
  
  return allQuizzes;
}

export async function fetchQuizById(quizId: number, includeCorrectAnswers: boolean = false): Promise<Quiz> {
  const url = `${API_BASE_URL}/quizzes/${quizId}/?include_correct_answers=${includeCorrectAnswers}`;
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
      throw new ApiError(message || 'Failed to fetch quiz', response.status, response.statusText, body, url);
    }

    const quiz: Quiz = await response.json();
    return quiz;
  } catch (error) {
    if (error instanceof ApiError) {
      throw error;
    }
    const errorMessage = error instanceof Error ? error.message : 'Unknown error occurred';
    console.error('Fetch quiz error:', {
      message: errorMessage,
      error,
      url,
    });
    throw new ApiError(`Failed to fetch quiz: ${errorMessage}`, undefined, undefined, undefined, url);
  }
}

export async function createQuiz(quizData: CreateQuizRequest): Promise<Quiz> {
  const url = `${API_BASE_URL}/quizzes/`;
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
      body: JSON.stringify(quizData),
    });

    if (!response.ok) {
      if (response.status === 401) {
        removeAuthToken();
        const { message, body } = await getErrorDetails(response, url);
        throw new ApiError(message || 'Unauthorized', response.status, response.statusText, body, url);
      }
      const { message, body } = await getErrorDetails(response, url);
      throw new ApiError(message || 'Failed to create quiz', response.status, response.statusText, body, url);
    }

    const quiz: Quiz = await response.json();
    return quiz;
  } catch (error) {
    if (error instanceof ApiError) {
      throw error;
    }
    const errorMessage = error instanceof Error ? error.message : 'Unknown error occurred';
    console.error('Create quiz error:', {
      message: errorMessage,
      error,
      url,
    });
    throw new ApiError(`Failed to create quiz: ${errorMessage}`, undefined, undefined, undefined, url);
  }
}

export async function updateQuiz(quizId: number, quizData: UpdateQuizRequest): Promise<Quiz> {
  const url = `${API_BASE_URL}/quizzes/${quizId}/`;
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
      body: JSON.stringify(quizData),
    });

    if (!response.ok) {
      if (response.status === 401) {
        removeAuthToken();
        const { message, body } = await getErrorDetails(response, url);
        throw new ApiError(message || 'Unauthorized', response.status, response.statusText, body, url);
      }
      const { message, body } = await getErrorDetails(response, url);
      throw new ApiError(message || 'Failed to update quiz', response.status, response.statusText, body, url);
    }

    const quiz: Quiz = await response.json();
    return quiz;
  } catch (error) {
    if (error instanceof ApiError) {
      throw error;
    }
    const errorMessage = error instanceof Error ? error.message : 'Unknown error occurred';
    console.error('Update quiz error:', {
      message: errorMessage,
      error,
      url,
    });
    throw new ApiError(`Failed to update quiz: ${errorMessage}`, undefined, undefined, undefined, url);
  }
}

export async function deleteQuiz(quizId: number): Promise<void> {
  const url = `${API_BASE_URL}/quizzes/${quizId}/`;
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
      throw new ApiError(message || 'Failed to delete quiz', response.status, response.statusText, body, url);
    }
  } catch (error) {
    if (error instanceof ApiError) {
      throw error;
    }
    const errorMessage = error instanceof Error ? error.message : 'Unknown error occurred';
    console.error('Delete quiz error:', {
      message: errorMessage,
      error,
      url,
    });
    throw new ApiError(`Failed to delete quiz: ${errorMessage}`, undefined, undefined, undefined, url);
  }
}

export async function submitQuiz(submissionData: CreateQuizSubmissionRequest): Promise<QuizSubmission> {
  const url = `${API_BASE_URL}/quizzes/submissions/`;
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
      body: JSON.stringify(submissionData),
    });

    if (!response.ok) {
      if (response.status === 401) {
        removeAuthToken();
        const { message, body } = await getErrorDetails(response, url);
        throw new ApiError(message || 'Unauthorized', response.status, response.statusText, body, url);
      }
      const { message, body } = await getErrorDetails(response, url);
      throw new ApiError(message || 'Failed to submit quiz', response.status, response.statusText, body, url);
    }

    const submission: QuizSubmission = await response.json();
    return submission;
  } catch (error) {
    if (error instanceof ApiError) {
      throw error;
    }
    const errorMessage = error instanceof Error ? error.message : 'Unknown error occurred';
    console.error('Submit quiz error:', {
      message: errorMessage,
      error,
      url,
    });
    throw new ApiError(`Failed to submit quiz: ${errorMessage}`, undefined, undefined, undefined, url);
  }
}

export async function fetchQuizSubmissions(quizId: number, page: number = 1, size: number = 100): Promise<QuizSubmission[]> {
  // Enforce API limit
  if (size > 100) {
    size = 100;
  }
  const url = `${API_BASE_URL}/quizzes/submissions/quiz/${quizId}/?page=${page}&size=${size}`;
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
      throw new ApiError(message || 'Failed to fetch submissions', response.status, response.statusText, body, url);
    }

    const submissions: QuizSubmission[] = await response.json();
    return submissions;
  } catch (error) {
    if (error instanceof ApiError) {
      throw error;
    }
    const errorMessage = error instanceof Error ? error.message : 'Unknown error occurred';
    console.error('Fetch quiz submissions error:', {
      message: errorMessage,
      error,
      url,
    });
    throw new ApiError(`Failed to fetch submissions: ${errorMessage}`, undefined, undefined, undefined, url);
  }
}

export async function gradeQuizSubmission(submissionId: number, gradeData: GradeQuizSubmissionRequest): Promise<QuizSubmission> {
  const url = `${API_BASE_URL}/quizzes/submissions/${submissionId}/grade/`;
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
      body: JSON.stringify(gradeData),
    });

    if (!response.ok) {
      if (response.status === 401) {
        removeAuthToken();
        const { message, body } = await getErrorDetails(response, url);
        throw new ApiError(message || 'Unauthorized', response.status, response.statusText, body, url);
      }
      const { message, body } = await getErrorDetails(response, url);
      throw new ApiError(message || 'Failed to grade submission', response.status, response.statusText, body, url);
    }

    const submission: QuizSubmission = await response.json();
    return submission;
  } catch (error) {
    if (error instanceof ApiError) {
      throw error;
    }
    const errorMessage = error instanceof Error ? error.message : 'Unknown error occurred';
    console.error('Grade quiz submission error:', {
      message: errorMessage,
      error,
      url,
    });
    throw new ApiError(`Failed to grade submission: ${errorMessage}`, undefined, undefined, undefined, url);
  }
}

export async function getStudentSubmissionForQuiz(quizId: number, studentId: number): Promise<QuizSubmission | null> {
  const url = `${API_BASE_URL}/quizzes/submissions/quiz/${quizId}/student/${studentId}/`;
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
      if (response.status === 404) {
        return null;
      }
      if (response.status === 401) {
        removeAuthToken();
        const { message, body } = await getErrorDetails(response, url);
        throw new ApiError(message || 'Unauthorized', response.status, response.statusText, body, url);
      }
      const { message, body } = await getErrorDetails(response, url);
      throw new ApiError(message || 'Failed to fetch submission', response.status, response.statusText, body, url);
    }

    const data = await response.json();
    return data ?? null; // backend returns null (200) when no submission exists
  } catch (error) {
    if (error instanceof ApiError) {
      throw error;
    }
    const errorMessage = error instanceof Error ? error.message : 'Unknown error occurred';
    console.error('Get student quiz submission error:', {
      message: errorMessage,
      error,
      url,
    });
    throw new ApiError(`Failed to fetch submission: ${errorMessage}`, undefined, undefined, undefined, url);
  }
}

// ==================== HANDWRITING FORENSICS ====================

export interface HandwritingBaselineSample {
  id: number;
  student_id: number;
  sample_number: number;
  upload_id: number;
  quality_score: number | null;
  preprocessing_status: string;
  image_dimensions: string | null;
  dpi: number | null;
  embedding_vector_json: string | null;
  is_approved: boolean;
  rejection_reason: string | null;
  created_at: string;
  updated_at: string;
  quality_details?: {
    dpi: number;
    dimensions?: number[];
    blur_score?: number;
  };
}

export interface BaselineEnrollmentStatus {
  student_id: number;
  total_samples: number;
  approved_samples: number;
  pending_samples: number;
  rejected_samples: number;
  is_enrollment_complete: boolean;
  samples: HandwritingBaselineSample[];
}

export interface BaselineSampleQualityResponse {
  status: string; // 'accepted' or 'rejected'
  sample_number: number;
  quality_score: number;
  quality_details: {
    dpi: number;
    dimensions: number[];
    file_size_mb: number;
    brightness_mean: number;
    contrast_std: number;
    blur_score: number;
    text_density: number;
    skew_angle: number;
    quality_score: number;
    is_acceptable: boolean;
    rejection_reasons: string[];
  };
  rejection_reasons: string[];
  message: string;
}

export interface PlagiarismMatch {
  submission_id: number;
  student_id: number;
  similarity: number;
  similarity_percent: number;
  matched_text_sample: string;
  matched_snippets?: string[];
  assignment_name?: string | null;
}

export interface OCRAnalysis {
  text_extracted: string;
  confidence: number;
  word_count: number;
  char_count: number;
  status: string;
}

export interface PlagiarismAnalysis {
  score: number;
  flagged: boolean;
  match_count: number;
  top_matches: PlagiarismMatch[];
  method: string;
}

export interface AuthenticityAnalysis {
  verified: boolean;
  confidence: string | number;  // Can be string ('verified', 'flagged') or percentage
  similarity_score: number;
  flagged: boolean;
  baseline_samples_compared?: number;
  // New ensemble fields
  decision?: 'VERIFIED' | 'UNCERTAIN' | 'FLAGGED' | 'ERROR';
  method?: string;  // 'ensemble', 'classical_only', 'histogram_fallback'
  classical_score?: number;
  mobilenet_score?: number;
  thresholds?: {
    verified: number;
    flagged: number;
  };
  feature_details?: {
    edge_hinge?: number;
    angular?: number;
    connected?: number;
    run_length?: number;
  };
  weights?: {
    classical: number;
    mobilenet: number;
  };
}

export interface QualityMetrics {
  dpi: number;
  dimensions: number[];
  file_size_mb: number;
  brightness_mean: number;
  contrast_std: number;
  blur_score: number;
  text_density: number;
  skew_angle: number;
  quality_score: number;
  is_acceptable: boolean;
  rejection_reasons: string[];
}

export interface ForensicReport {
  overall_status: string;
  flagged_categories: string[];
  ocr_analysis: OCRAnalysis;
  plagiarism_analysis: PlagiarismAnalysis;
  authenticity_analysis: AuthenticityAnalysis;
  quality_metrics: QualityMetrics;
  recommendation: string;
  // Contextual metadata
  assignment_title: string | null;
  submission_time: string | null;
  requires_handwriting: boolean | null;
  requires_typed_plagiarism: boolean | null;
}

export interface AnalyzeSubmissionResponse {
  submission_id: number;
  status: string;
  message: string;
  analysis_started_at: string | null;
}

export interface CourseForensicsStatistics {
  course_id: number;
  total_assignments: number;
  total_submissions: number;
  analyzed_submissions: number;
  pending_analysis: number;
  plagiarism_flagged: number;
  authenticity_flagged: number;
  overall_integrity_score: number;
}

export interface FlaggedSubmission {
  submission_id: number;
  assignment_id: number;
  assignment_title: string | null;
  student_id: number;
  student_name: string | null;
  flagged_for: {
    plagiarism: boolean;
    authenticity: boolean;
  };
  submission_time: string;
  submitted_at: string;
}

export interface FlaggedSubmissionsResponse {
  course_id: number;
  total_flagged: number;
  submissions: FlaggedSubmission[];
}

// Upload baseline sample
export async function uploadBaselineSample(
  sampleNumber: number,
  file: File
): Promise<BaselineSampleQualityResponse> {
  const url = `${API_BASE_URL}/forensics/enroll/baseline-sample/`;
  try {
    const token = getAuthToken();
    if (!token) {
      throw new ApiError('No authentication token found', undefined, undefined, undefined, url);
    }

    const formData = new FormData();
    formData.append('sample_number', sampleNumber.toString());
    formData.append('file', file);

    const response = await fetch(url, {
      method: 'POST',
      headers: {
        'accept': 'application/json',
        'Authorization': `Bearer ${token}`,
      },
      body: formData,
    });

    if (!response.ok) {
      if (response.status === 401) {
        removeAuthToken();
      }
      const { message, body } = await getErrorDetails(response, url);
      throw new ApiError(message || 'Failed to upload baseline sample', response.status, response.statusText, body, url);
    }

    return await response.json();
  } catch (error) {
    if (error instanceof ApiError) throw error;
    const errorMessage = error instanceof Error ? error.message : 'Unknown error occurred';
    throw new ApiError(`Failed to upload baseline sample: ${errorMessage}`, undefined, undefined, undefined, url);
  }
}

// Get enrollment status
export async function getEnrollmentStatus(): Promise<BaselineEnrollmentStatus> {
  const url = `${API_BASE_URL}/forensics/enrollment-status/`;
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
      }
      const { message, body } = await getErrorDetails(response, url);
      throw new ApiError(message || 'Failed to fetch enrollment status', response.status, response.statusText, body, url);
    }

    return await response.json();
  } catch (error) {
    if (error instanceof ApiError) throw error;
    const errorMessage = error instanceof Error ? error.message : 'Unknown error occurred';
    throw new ApiError(`Failed to fetch enrollment status: ${errorMessage}`, undefined, undefined, undefined, url);
  }
}

// Get student enrollment status (Faculty/Admin)
export async function getStudentEnrollmentStatus(studentId: number): Promise<BaselineEnrollmentStatus> {
  const url = `${API_BASE_URL}/forensics/enrollment-status/${studentId}/`;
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
      }
      const { message, body } = await getErrorDetails(response, url);
      throw new ApiError(message || 'Failed to fetch student enrollment status', response.status, response.statusText, body, url);
    }

    return await response.json();
  } catch (error) {
    if (error instanceof ApiError) throw error;
    const errorMessage = error instanceof Error ? error.message : 'Unknown error occurred';
    throw new ApiError(`Failed to fetch student enrollment status: ${errorMessage}`, undefined, undefined, undefined, url);
  }
}

// Delete baseline sample
export async function deleteBaselineSample(sampleId: number): Promise<void> {
  const url = `${API_BASE_URL}/forensics/baseline-sample/${sampleId}/`;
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
      }
      const { message, body } = await getErrorDetails(response, url);
      throw new ApiError(message || 'Failed to delete baseline sample', response.status, response.statusText, body, url);
    }

    return await response.json();
  } catch (error) {
    if (error instanceof ApiError) throw error;
    const errorMessage = error instanceof Error ? error.message : 'Unknown error occurred';
    throw new ApiError(`Failed to delete baseline sample: ${errorMessage}`, undefined, undefined, undefined, url);
  }
}

// Analyze submission
export async function analyzeSubmission(
  submissionId: number,
  options: {
    runOcr?: boolean;
    checkPlagiarism?: boolean;
    verifyWriter?: boolean;
  } = {}
): Promise<AnalyzeSubmissionResponse> {
  const url = `${API_BASE_URL}/forensics/analyze-submission/${submissionId}/`;
  try {
    const token = getAuthToken();
    if (!token) {
      throw new ApiError('No authentication token found', undefined, undefined, undefined, url);
    }

    const formData = new FormData();
    formData.append('run_ocr', (options.runOcr ?? true).toString());
    formData.append('check_plagiarism', (options.checkPlagiarism ?? true).toString());
    formData.append('verify_writer', (options.verifyWriter ?? true).toString());

    const response = await fetch(url, {
      method: 'POST',
      headers: {
        'accept': 'application/json',
        'Authorization': `Bearer ${token}`,
      },
      body: formData,
    });

    if (!response.ok) {
      if (response.status === 401) {
        removeAuthToken();
      }
      const { message, body } = await getErrorDetails(response, url);
      throw new ApiError(message || 'Failed to analyze submission', response.status, response.statusText, body, url);
    }

    return await response.json();
  } catch (error) {
    if (error instanceof ApiError) throw error;
    const errorMessage = error instanceof Error ? error.message : 'Unknown error occurred';
    throw new ApiError(`Failed to analyze submission: ${errorMessage}`, undefined, undefined, undefined, url);
  }
}

// Get forensic report
export async function getForensicReport(submissionId: number): Promise<ForensicReport | null> {
  const url = `${API_BASE_URL}/forensics/report/${submissionId}/`;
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
      if (response.status === 404) {
        return null; // Analysis not yet performed
      }
      if (response.status === 401) {
        removeAuthToken();
      }
      const { message, body } = await getErrorDetails(response, url);
      throw new ApiError(message || 'Failed to fetch forensic report', response.status, response.statusText, body, url);
    }

    return await response.json();
  } catch (error) {
    if (error instanceof ApiError) throw error;
    const errorMessage = error instanceof Error ? error.message : 'Unknown error occurred';
    throw new ApiError(`Failed to fetch forensic report: ${errorMessage}`, undefined, undefined, undefined, url);
  }
}

// Get comparison data
export async function getComparisonData(submissionId: number): Promise<any> {
  const url = `${API_BASE_URL}/forensics/comparison-data/${submissionId}/`;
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
      }
      const { message, body } = await getErrorDetails(response, url);
      throw new ApiError(message || 'Failed to fetch comparison data', response.status, response.statusText, body, url);
    }

    return await response.json();
  } catch (error) {
    if (error instanceof ApiError) throw error;
    const errorMessage = error instanceof Error ? error.message : 'Unknown error occurred';
    throw new ApiError(`Failed to fetch comparison data: ${errorMessage}`, undefined, undefined, undefined, url);
  }
}

// Analyze all submissions for assignment
export async function analyzeAllSubmissionsForAssignment(assignmentId: number): Promise<any> {
  const url = `${API_BASE_URL}/forensics/analyze-assignment/${assignmentId}/`;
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
      }
      const { message, body } = await getErrorDetails(response, url);
      throw new ApiError(message || 'Failed to analyze assignment submissions', response.status, response.statusText, body, url);
    }

    return await response.json();
  } catch (error) {
    if (error instanceof ApiError) throw error;
    const errorMessage = error instanceof Error ? error.message : 'Unknown error occurred';
    throw new ApiError(`Failed to analyze assignment submissions: ${errorMessage}`, undefined, undefined, undefined, url);
  }
}

// Get course forensics statistics
export async function getCourseForensicsStatistics(courseId: number): Promise<CourseForensicsStatistics> {
  const url = `${API_BASE_URL}/forensics/statistics/course/${courseId}/`;
  try {
    const token = getAuthToken();
    if (!token) {
      throw new ApiError('Please login to access forensics data', 401, 'Unauthorized', undefined, url);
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
        throw new ApiError('Session expired. Please login again.', 401, 'Unauthorized', undefined, url);
      }
      if (response.status === 403) {
        throw new ApiError('Access denied. Faculty or Admin role required.', 403, 'Forbidden', undefined, url);
      }
      const { message, body } = await getErrorDetails(response, url);
      throw new ApiError(message || 'Failed to fetch forensics statistics', response.status, response.statusText, body, url);
    }

    return await response.json();
  } catch (error) {
    if (error instanceof ApiError) throw error;
    
    // Handle network errors more specifically
    if (error instanceof TypeError && error.message.includes('fetch')) {
      throw new ApiError(
        'Cannot connect to server. Please ensure:\n1. Backend server is running on port 8000\n2. You are using correct credentials\n3. Your network connection is stable',
        undefined,
        'Network Error',
        undefined,
        url
      );
    }
    
    const errorMessage = error instanceof Error ? error.message : 'Unknown error occurred';
    throw new ApiError(`Error: ${errorMessage}`, undefined, undefined, undefined, url);
  }
}

// Get flagged submissions for course
export async function getFlaggedSubmissions(courseId: number): Promise<FlaggedSubmissionsResponse> {
  const url = `${API_BASE_URL}/forensics/flagged-submissions/course/${courseId}/`;
  try {
    const token = getAuthToken();
    if (!token) {
      throw new ApiError('Please login to access forensics data', 401, 'Unauthorized', undefined, url);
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
        throw new ApiError('Session expired. Please login again.', 401, 'Unauthorized', undefined, url);
      }
      if (response.status === 403) {
        throw new ApiError('Access denied. Faculty or Admin role required.', 403, 'Forbidden', undefined, url);
      }
      const { message, body } = await getErrorDetails(response, url);
      throw new ApiError(message || 'Failed to fetch flagged submissions', response.status, response.statusText, body, url);
    }

    return await response.json();
  } catch (error) {
    if (error instanceof ApiError) throw error;

    // Handle network errors more specifically
    if (error instanceof TypeError && error.message.includes('fetch')) {
      throw new ApiError(
        'Cannot connect to server. Please ensure the backend is running.',
        undefined,
        'Network Error',
        undefined,
        url
      );
    }

    const errorMessage = error instanceof Error ? error.message : 'Unknown error occurred';
    throw new ApiError(`Error: ${errorMessage}`, undefined, undefined, undefined, url);
  }
}

// ── Chat / AI Tutor ───────────────────────────────────────────────────────────

export interface ChatSessionInfo {
  id: number;
  title: string;
  created_at: string;
  message_count: number;
}

export interface ChatMessageInfo {
  id: number;
  role: 'user' | 'assistant';
  content: string;
  created_at: string;
}

function chatHeaders(): HeadersInit {
  const token = getAuthToken();
  return { 'accept': 'application/json', 'Content-Type': 'application/json', 'Authorization': `Bearer ${token}` };
}

export async function fetchChatSessions(courseId: number): Promise<ChatSessionInfo[]> {
  const url = `${API_BASE_URL}/chat/sessions/${courseId}/`;
  const res = await fetch(url, { headers: chatHeaders() });
  if (!res.ok) { const { message } = await getErrorDetails(res, url); throw new ApiError(message, res.status, res.statusText, undefined, url); }
  return res.json();
}

export async function createChatSession(courseId: number): Promise<{ session_id: number; title: string }> {
  const url = `${API_BASE_URL}/chat/sessions/${courseId}/`;
  const res = await fetch(url, { method: 'POST', headers: chatHeaders() });
  if (!res.ok) { const { message } = await getErrorDetails(res, url); throw new ApiError(message, res.status, res.statusText, undefined, url); }
  return res.json();
}

export async function fetchAIChatMessages(courseId: number, sessionId: number): Promise<ChatMessageInfo[]> {
  const url = `${API_BASE_URL}/chat/sessions/${courseId}/${sessionId}/messages/`;
  const res = await fetch(url, { headers: chatHeaders() });
  if (!res.ok) { const { message } = await getErrorDetails(res, url); throw new ApiError(message, res.status, res.statusText, undefined, url); }
  return res.json();
}

export async function sendChatMessage(
  courseId: number,
  sessionId: number,
  content: string,
): Promise<{ user_message: ChatMessageInfo; assistant_message: ChatMessageInfo }> {
  const url = `${API_BASE_URL}/chat/sessions/${courseId}/${sessionId}/messages/`;
  const res = await fetch(url, { method: 'POST', headers: chatHeaders(), body: JSON.stringify({ content }) });
  if (!res.ok) { const { message } = await getErrorDetails(res, url); throw new ApiError(message, res.status, res.statusText, undefined, url); }
  return res.json();
}

export async function deleteChatSession(courseId: number, sessionId: number): Promise<void> {
  const url = `${API_BASE_URL}/chat/sessions/${courseId}/${sessionId}/`;
  const res = await fetch(url, { method: 'DELETE', headers: chatHeaders() });
  if (!res.ok) { const { message } = await getErrorDetails(res, url); throw new ApiError(message, res.status, res.statusText, undefined, url); }
}

export async function transcribeAudio(audioBlob: Blob): Promise<string> {
  const url = `${API_BASE_URL}/chat/transcribe/`;
  const token = getAuthToken();
  const form = new FormData();
  form.append('audio', audioBlob, 'recording.webm');
  const res = await fetch(url, {
    method: 'POST',
    headers: { 'Authorization': `Bearer ${token}` },
    body: form,
  });
  if (!res.ok) { const { message } = await getErrorDetails(res, url); throw new ApiError(message, res.status, res.statusText, undefined, url); }
  const data = await res.json();
  return data.transcript as string;
}

// ── CLO (Course Learning Objectives) ─────────────────────────────────

export interface CourseObjective {
  id: number;
  course_id: number;
  code: string;
  description: string;
  weight: string;
  created_at: string;
  updated_at: string;
}

export interface CLOAttainmentItem {
  clo_id: number;
  code: string;
  description: string;
  weight: string;
  attainment_pct: number;
  total_marks_possible: number;
  total_marks_earned: number;
  assessment_count: number;
}

function authHeaders() {
  const token = getAuthToken();
  return { 'Content-Type': 'application/json', 'Authorization': `Bearer ${token}` };
}

export async function fetchCourseCLOs(courseId: number): Promise<CourseObjective[]> {
  const url = `${API_BASE_URL}/courses/${courseId}/clos/`;
  const res = await fetch(url, { headers: authHeaders() });
  if (!res.ok) { const { message } = await getErrorDetails(res, url); throw new ApiError(message, res.status, res.statusText, undefined, url); }
  return res.json();
}

export async function createCLO(courseId: number, code: string, description: string, weight?: string): Promise<CourseObjective> {
  const url = `${API_BASE_URL}/courses/${courseId}/clos/`;
  const res = await fetch(url, { method: 'POST', headers: authHeaders(), body: JSON.stringify({ code, description, weight: weight || '1.00' }) });
  if (!res.ok) { const { message } = await getErrorDetails(res, url); throw new ApiError(message, res.status, res.statusText, undefined, url); }
  return res.json();
}

export async function updateCLO(cloId: number, data: Partial<{ code: string; description: string; weight: string }>): Promise<CourseObjective> {
  const url = `${API_BASE_URL}/clos/${cloId}/`;
  const res = await fetch(url, { method: 'PATCH', headers: authHeaders(), body: JSON.stringify(data) });
  if (!res.ok) { const { message } = await getErrorDetails(res, url); throw new ApiError(message, res.status, res.statusText, undefined, url); }
  return res.json();
}

export async function deleteCLO(cloId: number): Promise<void> {
  const url = `${API_BASE_URL}/clos/${cloId}/`;
  const res = await fetch(url, { method: 'DELETE', headers: authHeaders() });
  if (!res.ok) { const { message } = await getErrorDetails(res, url); throw new ApiError(message, res.status, res.statusText, undefined, url); }
}

export async function fetchCLOAttainment(courseId: number): Promise<{ course_id: number; clos: CLOAttainmentItem[] }> {
  const url = `${API_BASE_URL}/courses/${courseId}/clos/attainment/`;
  const res = await fetch(url, { headers: authHeaders() });
  if (!res.ok) { const { message } = await getErrorDetails(res, url); throw new ApiError(message, res.status, res.statusText, undefined, url); }
  return res.json();
}

export async function setQuizCLOs(quizId: number, cloIds: number[]): Promise<void> {
  const url = `${API_BASE_URL}/quizzes/${quizId}/clos/`;
  const res = await fetch(url, { method: 'PUT', headers: authHeaders(), body: JSON.stringify({ clo_ids: cloIds }) });
  if (!res.ok) { const { message } = await getErrorDetails(res, url); throw new ApiError(message, res.status, res.statusText, undefined, url); }
}

export async function setAssignmentCLOs(assignmentId: number, cloIds: number[]): Promise<void> {
  const url = `${API_BASE_URL}/assignments/${assignmentId}/clos/`;
  const res = await fetch(url, { method: 'PUT', headers: authHeaders(), body: JSON.stringify({ clo_ids: cloIds }) });
  if (!res.ok) { const { message } = await getErrorDetails(res, url); throw new ApiError(message, res.status, res.statusText, undefined, url); }
}

// ── Gradebook ─────────────────────────────────────────────────────────

export interface GradebookColumn {
  id: string;
  type: 'assignment' | 'quiz';
  title: string;
  total_marks: number;
  difficulty: string | null;
}

export interface GradebookCell {
  submitted: boolean;
  score: number | null;
  total: number;
  pct: number | null;
}

export interface GradebookRow {
  student: { id: number; name: string; email: string };
  grades: Record<string, GradebookCell>;
  overall_pct: number | null;
}

export interface GradebookData {
  course_id: number;
  columns: GradebookColumn[];
  rows: GradebookRow[];
}

export async function fetchGradebook(courseId: number): Promise<GradebookData> {
  const url = `${API_BASE_URL}/courses/${courseId}/gradebook/`;
  const res = await fetch(url, { headers: authHeaders() });
  if (!res.ok) { const { message } = await getErrorDetails(res, url); throw new ApiError(message, res.status, res.statusText, undefined, url); }
  return res.json();
}

// ── Analytics ──────────────────────────────────────────────────────────

export interface AnalyticsTrendItem {
  type: 'assignment' | 'quiz';
  id: number;
  title: string;
  deadline: string;
  difficulty: string | null;
  total_marks: number;
  submissions: number;
  graded: number;
  avg_score_pct: number | null;
  max_score_pct: number | null;
  min_score_pct: number | null;
}

export interface CourseAnalytics {
  course_id: number;
  enrolled_students: number;
  total_assessments: number;
  total_assignments: number;
  total_quizzes: number;
  course_materials_uploaded: number;
  completion_rate_pct: number;
  trend: AnalyticsTrendItem[];
}

export async function fetchCourseAnalytics(courseId: number): Promise<CourseAnalytics> {
  const url = `${API_BASE_URL}/courses/${courseId}/analytics/`;
  const res = await fetch(url, { headers: authHeaders() });
  if (!res.ok) { const { message } = await getErrorDetails(res, url); throw new ApiError(message, res.status, res.statusText, undefined, url); }
  return res.json();
}

// ── Quiz Plagiarism Report ──────────────────────────────────────────────

export interface QuizPlagiarismPair {
  submission_a: number;
  student_a: number;
  submission_b: number;
  student_b: number;
  similarity: number;
  matching_answers: number;
  total_compared: number;
}

export interface QuizPlagiarismReport {
  quiz_id: number;
  total_submissions: number;
  total_questions: number;
  threshold_pct: number;
  flagged_pairs: QuizPlagiarismPair[];
}

export async function fetchQuizPlagiarismReport(quizId: number, threshold?: number): Promise<QuizPlagiarismReport> {
  const params = threshold !== undefined ? `?threshold=${threshold}` : '';
  const url = `${API_BASE_URL}/quizzes/${quizId}/plagiarism-report/${params}`;
  const res = await fetch(url, { headers: authHeaders() });
  if (!res.ok) { const { message } = await getErrorDetails(res, url); throw new ApiError(message, res.status, res.statusText, undefined, url); }
  return res.json();
}

// ── Audit Logs ─────────────────────────────────────────────────────────────

export interface AuditLog {
  id: number;
  user_id: number | null;
  user_email: string | null;
  user_role: string | null;
  action: string;
  resource_type: string | null;
  resource_id: number | null;
  resource_name: string | null;
  course_id: number | null;
  details: Record<string, any> | null;
  ip_address: string | null;
  created_at: string;
}

export interface AuditLogsResponse {
  logs: AuditLog[];
  total: number;
  page: number;
  size: number;
}

export interface AuditLogFilters {
  action?: string;
  resource_type?: string;
  user_id?: number;
  course_id?: number;
  date_from?: string;
  date_to?: string;
  page?: number;
  size?: number;
}

export async function fetchAuditLogs(filters: AuditLogFilters = {}): Promise<AuditLogsResponse> {
  const params = new URLSearchParams();
  if (filters.action) params.set('action', filters.action);
  if (filters.resource_type) params.set('resource_type', filters.resource_type);
  if (filters.user_id) params.set('user_id', String(filters.user_id));
  if (filters.course_id) params.set('course_id', String(filters.course_id));
  if (filters.date_from) params.set('date_from', filters.date_from);
  if (filters.date_to) params.set('date_to', filters.date_to);
  if (filters.page) params.set('page', String(filters.page));
  if (filters.size) params.set('size', String(filters.size));
  const url = `${API_BASE_URL}/audit-logs/?${params.toString()}`;
  const res = await fetch(url, { headers: authHeaders() });
  if (!res.ok) { const { message } = await getErrorDetails(res, url); throw new ApiError(message, res.status, res.statusText, undefined, url); }
  return res.json();
}

export async function fetchAuditStats(courseId?: number): Promise<Record<string, number>> {
  const params = courseId ? `?course_id=${courseId}` : '';
  const url = `${API_BASE_URL}/audit-logs/stats/${params}`;
  const res = await fetch(url, { headers: authHeaders() });
  if (!res.ok) { const { message } = await getErrorDetails(res, url); throw new ApiError(message, res.status, res.statusText, undefined, url); }
  return res.json();
}

export interface StudentActivitySummary {
  student_id: number;
  student_email: string;
  logins: number;
  submissions: number;
  uploads: number;
  chat_messages: number;
  session_pings: number;
  estimated_minutes: number;
  last_seen: string | null;
}

export interface CourseActivityResponse {
  logs: AuditLog[];
  total: number;
  page: number;
  size: number;
  student_summaries: StudentActivitySummary[];
}

export interface CourseActivityFilters {
  action?: string;
  student_id?: number;
  date_from?: string;
  date_to?: string;
  page?: number;
  size?: number;
}

export async function fetchCourseActivity(courseId: number, filters: CourseActivityFilters = {}): Promise<CourseActivityResponse> {
  const params = new URLSearchParams();
  if (filters.action) params.set('action', filters.action);
  if (filters.student_id) params.set('student_id', String(filters.student_id));
  if (filters.date_from) params.set('date_from', filters.date_from);
  if (filters.date_to) params.set('date_to', filters.date_to);
  if (filters.page) params.set('page', String(filters.page));
  if (filters.size) params.set('size', String(filters.size));
  const url = `${API_BASE_URL}/audit-logs/course/${courseId}/?${params.toString()}`;
  const res = await fetch(url, { headers: authHeaders() });
  if (!res.ok) { const { message } = await getErrorDetails(res, url); throw new ApiError(message, res.status, res.statusText, undefined, url); }
  return res.json();
}

export async function sessionPing(courseId?: number): Promise<void> {
  const params = courseId ? `?course_id=${courseId}` : '';
  const url = `${API_BASE_URL}/audit-logs/session-ping/${params}`;
  await fetch(url, { method: 'POST', headers: authHeaders() });
  // Fire-and-forget — ignore errors
}

// ── Chatroom ──────────────────────────────────────────────────────────────────

export interface ChatPollOption {
  id: number;
  text: string;
}

export interface ChatPoll {
  id: number;
  course_id: number;
  created_by_id: number | null;
  question: string;
  options: (ChatPollOption & { votes: number })[];
  is_closed: boolean;
  closes_at: string | null;
  created_at: string;
  total_votes: number;
  user_voted_option: number | null;
}

export interface ChatParentPreview {
  id: number;
  sender_email: string | null;
  sender_role: string | null;
  content: string | null;
  message_type: string;
  upload_name: string | null;
  is_deleted: boolean;
}

export interface ChatMessage {
  id: number;
  course_id: number;
  sender_id: number | null;
  sender_email: string | null;
  sender_role: string | null;
  content: string | null;
  message_type: 'text' | 'file' | 'announcement' | 'poll' | 'system';
  upload_id: number | null;
  upload_name: string | null;
  poll_id: number | null;
  parent_id: number | null;
  parent_preview: ChatParentPreview | null;
  is_pinned: boolean;
  is_deleted: boolean;
  is_announcement: boolean;
  created_at: string;
  updated_at: string;
  poll?: ChatPoll | null;
}

export interface ChatMessagesResponse {
  messages: ChatMessage[];
  has_more: boolean;
}

export async function fetchChatMessages(
  courseId: number,
  opts: { before_id?: number; limit?: number; search?: string; pinned_only?: boolean; parent_id?: number } = {}
): Promise<ChatMessagesResponse> {
  const params = new URLSearchParams();
  if (opts.before_id) params.set('before_id', String(opts.before_id));
  if (opts.limit) params.set('limit', String(opts.limit));
  if (opts.search) params.set('search', opts.search);
  if (opts.pinned_only) params.set('pinned_only', 'true');
  if (opts.parent_id) params.set('parent_id', String(opts.parent_id));
  const url = `${API_BASE_URL}/chatroom/${courseId}/messages/?${params}`;
  const res = await fetch(url, { headers: authHeaders() });
  if (!res.ok) { const { message } = await getErrorDetails(res, url); throw new ApiError(message, res.status, res.statusText, undefined, url); }
  return res.json();
}

export async function deleteChatMessage(courseId: number, messageId: number): Promise<void> {
  const url = `${API_BASE_URL}/chatroom/${courseId}/messages/${messageId}/`;
  const res = await fetch(url, { method: 'DELETE', headers: authHeaders() });
  if (!res.ok) { const { message } = await getErrorDetails(res, url); throw new ApiError(message, res.status, res.statusText, undefined, url); }
}

export async function pinChatMessage(courseId: number, messageId: number): Promise<{ is_pinned: boolean }> {
  const url = `${API_BASE_URL}/chatroom/${courseId}/messages/${messageId}/pin/`;
  const res = await fetch(url, { method: 'PATCH', headers: authHeaders() });
  if (!res.ok) { const { message } = await getErrorDetails(res, url); throw new ApiError(message, res.status, res.statusText, undefined, url); }
  return res.json();
}

export async function fetchChatPolls(courseId: number): Promise<ChatPoll[]> {
  const url = `${API_BASE_URL}/chatroom/${courseId}/polls/`;
  const res = await fetch(url, { headers: authHeaders() });
  if (!res.ok) { const { message } = await getErrorDetails(res, url); throw new ApiError(message, res.status, res.statusText, undefined, url); }
  return res.json();
}

export async function createChatPoll(
  courseId: number,
  data: { question: string; options: string[]; closes_at?: string }
): Promise<ChatPoll> {
  const url = `${API_BASE_URL}/chatroom/${courseId}/polls/`;
  const res = await fetch(url, {
    method: 'POST',
    headers: { ...authHeaders(), 'Content-Type': 'application/json' },
    body: JSON.stringify(data),
  });
  if (!res.ok) { const { message } = await getErrorDetails(res, url); throw new ApiError(message, res.status, res.statusText, undefined, url); }
  return res.json();
}

export async function voteChatPoll(courseId: number, pollId: number, optionId: number): Promise<ChatPoll> {
  const url = `${API_BASE_URL}/chatroom/${courseId}/polls/${pollId}/vote/?option_id=${optionId}`;
  const res = await fetch(url, { method: 'POST', headers: authHeaders() });
  if (!res.ok) { const { message } = await getErrorDetails(res, url); throw new ApiError(message, res.status, res.statusText, undefined, url); }
  return res.json();
}

export async function closeChatPoll(courseId: number, pollId: number): Promise<void> {
  const url = `${API_BASE_URL}/chatroom/${courseId}/polls/${pollId}/close/`;
  const res = await fetch(url, { method: 'PATCH', headers: authHeaders() });
  if (!res.ok) { const { message } = await getErrorDetails(res, url); throw new ApiError(message, res.status, res.statusText, undefined, url); }
}

export async function fetchChatroomOnline(courseId: number): Promise<{ online: number }> {
  const url = `${API_BASE_URL}/chatroom/${courseId}/online/`;
  const res = await fetch(url, { headers: authHeaders() });
  if (!res.ok) { const { message } = await getErrorDetails(res, url); throw new ApiError(message, res.status, res.statusText, undefined, url); }
  return res.json();
}

export interface ChatroomSummaryItem {
  course_id: number;
  course_name: string;
  recent_count: number;
  online: number;
  last_message: ChatMessage | null;
}

export async function fetchChatroomSummary(): Promise<ChatroomSummaryItem[]> {
  const url = `${API_BASE_URL}/chatroom/summary/`;
  const res = await fetch(url, { headers: authHeaders() });
  if (!res.ok) return [];
  return res.json();
}


// ── Weekly Roadmap ────────────────────────────────────────────────────────────

export interface ParsedCLO {
  code: string;
  description: string;
  weight: number;
}

export interface WeeklyRoadmapItem {
  week_number: number;
  topic: string;
  objectives?: string | null;
  notes?: string | null;
}

export interface WeeklyRoadmapResponse extends WeeklyRoadmapItem {
  id: number;
  course_id: number;
  is_completed: boolean;
  created_at: string;
  updated_at: string;
}

export interface OutlineParseResponse {
  clos: ParsedCLO[];
  roadmap: WeeklyRoadmapItem[];
  raw_text_length: number;
}

export async function parseOutline(
  courseId: number,
  input: { file: File } | { text: string },
): Promise<OutlineParseResponse> {
  const url = `${API_BASE_URL}/courses/${courseId}/parse-outline/`;
  const form = new FormData();
  if ('file' in input) {
    form.append('file', input.file);
  } else {
    form.append('text', input.text);
  }
  const token = getAuthToken();
  const res = await fetch(url, { method: 'POST', headers: { 'Authorization': `Bearer ${token}` }, body: form });
  if (!res.ok) { const { message } = await getErrorDetails(res, url); throw new ApiError(message, res.status, res.statusText, undefined, url); }
  return res.json();
}

export async function bulkSaveRoadmap(
  courseId: number,
  weeks: WeeklyRoadmapItem[],
  replace = true,
): Promise<WeeklyRoadmapResponse[]> {
  const url = `${API_BASE_URL}/courses/${courseId}/roadmap/bulk/`;
  const res = await fetch(url, {
    method: 'POST',
    headers: authHeaders(),
    body: JSON.stringify({ weeks, replace }),
  });
  if (!res.ok) { const { message } = await getErrorDetails(res, url); throw new ApiError(message, res.status, res.statusText, undefined, url); }
  return res.json();
}

export async function fetchRoadmap(courseId: number): Promise<WeeklyRoadmapResponse[]> {
  const url = `${API_BASE_URL}/courses/${courseId}/roadmap/`;
  const res = await fetch(url, { headers: authHeaders() });
  if (!res.ok) { const { message } = await getErrorDetails(res, url); throw new ApiError(message, res.status, res.statusText, undefined, url); }
  return res.json();
}

export async function updateRoadmapWeek(
  courseId: number,
  weekId: number,
  data: { topic?: string; objectives?: string; notes?: string; is_completed?: boolean },
): Promise<WeeklyRoadmapResponse> {
  const url = `${API_BASE_URL}/courses/${courseId}/roadmap/${weekId}/`;
  const res = await fetch(url, { method: 'PATCH', headers: authHeaders(), body: JSON.stringify(data) });
  if (!res.ok) { const { message } = await getErrorDetails(res, url); throw new ApiError(message, res.status, res.statusText, undefined, url); }
  return res.json();
}

export async function deleteRoadmapWeek(courseId: number, weekId: number): Promise<void> {
  const url = `${API_BASE_URL}/courses/${courseId}/roadmap/${weekId}/`;
  const res = await fetch(url, { method: 'DELETE', headers: authHeaders() });
  if (!res.ok) { const { message } = await getErrorDetails(res, url); throw new ApiError(message, res.status, res.statusText, undefined, url); }
}

export async function clearRoadmap(courseId: number): Promise<void> {
  const url = `${API_BASE_URL}/courses/${courseId}/roadmap/`;
  const res = await fetch(url, { method: 'DELETE', headers: authHeaders() });
  if (!res.ok) { const { message } = await getErrorDetails(res, url); throw new ApiError(message, res.status, res.statusText, undefined, url); }
}

// ── Media Comments ────────────────────────────────────────────────────────────

export interface CommentResponse {
  id: number;
  upload_id: number;
  author_id: number;
  parent_id: number | null;
  content: string;
  is_pinned: boolean;
  is_deleted: boolean;
  is_highlighted: boolean;
  like_count: number;
  author_name: string;
  author_role: string;
  user_has_liked: boolean;
  reply_count: number;
  replies: CommentResponse[];
  created_at: string;
  updated_at: string;
}

export interface CommentsListResponse {
  comments: CommentResponse[];
  total: number;
  page: number;
  per_page: number;
}

export interface AISummaryResponse {
  summary: string;
  comment_count: number;
}

export async function fetchComments(
  uploadId: number,
  page = 1,
  sort: 'newest' | 'oldest' | 'most_liked' = 'newest',
): Promise<CommentsListResponse> {
  const url = `${API_BASE_URL}/uploads/${uploadId}/comments/?page=${page}&sort=${sort}`;
  const res = await fetch(url, { headers: authHeaders() });
  if (!res.ok) { const { message } = await getErrorDetails(res, url); throw new ApiError(message, res.status, res.statusText, undefined, url); }
  return res.json();
}

export async function createComment(
  uploadId: number,
  content: string,
  parentId?: number | null,
): Promise<CommentResponse> {
  const url = `${API_BASE_URL}/uploads/${uploadId}/comments/`;
  const res = await fetch(url, {
    method: 'POST',
    headers: authHeaders(),
    body: JSON.stringify({ content, parent_id: parentId ?? null }),
  });
  if (!res.ok) { const { message } = await getErrorDetails(res, url); throw new ApiError(message, res.status, res.statusText, undefined, url); }
  return res.json();
}

export async function editComment(commentId: number, content: string): Promise<CommentResponse> {
  const url = `${API_BASE_URL}/comments/${commentId}/`;
  const res = await fetch(url, { method: 'PATCH', headers: authHeaders(), body: JSON.stringify({ content }) });
  if (!res.ok) { const { message } = await getErrorDetails(res, url); throw new ApiError(message, res.status, res.statusText, undefined, url); }
  return res.json();
}

export async function deleteComment(commentId: number): Promise<void> {
  const url = `${API_BASE_URL}/comments/${commentId}/`;
  const res = await fetch(url, { method: 'DELETE', headers: authHeaders() });
  if (!res.ok) { const { message } = await getErrorDetails(res, url); throw new ApiError(message, res.status, res.statusText, undefined, url); }
}

export async function toggleCommentLike(commentId: number): Promise<{ liked: boolean; like_count: number }> {
  const url = `${API_BASE_URL}/comments/${commentId}/like/`;
  const res = await fetch(url, { method: 'POST', headers: authHeaders() });
  if (!res.ok) { const { message } = await getErrorDetails(res, url); throw new ApiError(message, res.status, res.statusText, undefined, url); }
  return res.json();
}

export async function toggleCommentPin(commentId: number): Promise<{ is_pinned: boolean }> {
  const url = `${API_BASE_URL}/comments/${commentId}/pin/`;
  const res = await fetch(url, { method: 'POST', headers: authHeaders() });
  if (!res.ok) { const { message } = await getErrorDetails(res, url); throw new ApiError(message, res.status, res.statusText, undefined, url); }
  return res.json();
}

export async function toggleCommentHighlight(commentId: number): Promise<{ is_highlighted: boolean }> {
  const url = `${API_BASE_URL}/comments/${commentId}/highlight/`;
  const res = await fetch(url, { method: 'POST', headers: authHeaders() });
  if (!res.ok) { const { message } = await getErrorDetails(res, url); throw new ApiError(message, res.status, res.statusText, undefined, url); }
  return res.json();
}

export async function reportComment(commentId: number, reason?: string): Promise<void> {
  const url = `${API_BASE_URL}/comments/${commentId}/report/`;
  const res = await fetch(url, { method: 'POST', headers: authHeaders(), body: JSON.stringify({ reason: reason ?? null }) });
  if (!res.ok) { const { message } = await getErrorDetails(res, url); throw new ApiError(message, res.status, res.statusText, undefined, url); }
}

export async function fetchCommentAISummary(uploadId: number): Promise<AISummaryResponse> {
  const url = `${API_BASE_URL}/uploads/${uploadId}/comments/summary/`;
  const res = await fetch(url, { headers: authHeaders() });
  if (!res.ok) { const { message } = await getErrorDetails(res, url); throw new ApiError(message, res.status, res.statusText, undefined, url); }
  return res.json();
}

// ── Teacher Review System ─────────────────────────────────────────────────────

export interface ReviewEligibility {
  can_review: boolean;
  reason: string;
  session_count: number;
  already_reviewed: boolean;
  min_sessions: number;
}

export interface ReviewAnonymized {
  id: number;
  course_id: number;
  semester: string;
  year: number;
  rating_overall: number;
  rating_clarity: number;
  rating_knowledge: number;
  rating_engagement: number;
  rating_support: number;
  rating_communication: number;
  rating_practical: number;
  review_text: string | null;
  sentiment_score: number | null;
  moderation_status: string;
  created_at: string;
}

export interface CourseRatingSummary {
  course_id: number;
  course_name: string;
  semester: string;
  year: number;
  avg_overall: number;
  avg_clarity: number;
  avg_knowledge: number;
  avg_engagement: number;
  avg_support: number;
  avg_communication: number;
  avg_practical: number;
  review_count: number;
  sentiment_avg: number | null;
  strengths: string[];
  weaknesses: string[];
  reviews: ReviewAnonymized[];
}

export interface TeacherProfile {
  teacher_id: number;
  teacher_name: string;
  overall_rating: number;
  total_reviews: number;
  course_summaries: CourseRatingSummary[];
  ai_summary: string | null;
}

export interface DisputeResponse {
  id: number;
  review_id: number;
  teacher_id: number;
  reason: string;
  defense_text: string | null;
  status: string;
  admin_notes: string | null;
  resolved_at: string | null;
  created_at: string;
}

export interface ReviewAdminView {
  id: number;
  teacher_id: number;
  teacher_name: string;
  teacher_email: string;
  course_id: number;
  course_name: string;
  reviewer_id: number | null;
  reviewer_email: string | null;
  semester: string;
  year: number;
  rating_overall: number;
  rating_clarity: number;
  rating_knowledge: number;
  rating_engagement: number;
  rating_support: number;
  rating_communication: number;
  rating_practical: number;
  review_text: string | null;
  sentiment_score: number | null;
  ai_anomaly_score: number | null;
  is_spam: boolean;
  is_verified_student: boolean;
  moderation_status: string;
  admin_notes: string | null;
  sessions_at_review: number;
  dispute_count: number;
  created_at: string;
}

export interface DisputeAdminView {
  id: number;
  review_id: number;
  teacher_id: number;
  teacher_name: string;
  teacher_email: string;
  course_name: string;
  reason: string;
  defense_text: string | null;
  status: string;
  admin_notes: string | null;
  resolved_at: string | null;
  created_at: string;
}

export interface TeacherMatrixRow {
  teacher_id: number;
  teacher_name: string;
  teacher_email: string;
  overall_rating: number;
  total_reviews: number;
  dispute_count: number;
  course_count: number;
  courses: CourseRatingSummary[];
}

export interface TeacherMatrix {
  teachers: TeacherMatrixRow[];
  generated_at: string;
}

export interface ReviewCreatePayload {
  course_id: number;
  rating_overall: number;
  rating_clarity: number;
  rating_knowledge: number;
  rating_engagement: number;
  rating_support: number;
  rating_communication: number;
  rating_practical: number;
  review_text?: string;
}

export async function checkReviewEligibility(courseId: number): Promise<ReviewEligibility> {
  const url = `${API_BASE_URL}/reviews/eligibility/${courseId}/`;
  const res = await fetch(url, { headers: authHeaders() });
  if (!res.ok) { const { message } = await getErrorDetails(res, url); throw new ApiError(message, res.status, res.statusText, undefined, url); }
  return res.json();
}

export async function submitReview(payload: ReviewCreatePayload): Promise<ReviewAnonymized> {
  const url = `${API_BASE_URL}/reviews/`;
  const res = await fetch(url, { method: 'POST', headers: authHeaders(), body: JSON.stringify(payload) });
  if (!res.ok) { const { message } = await getErrorDetails(res, url); throw new ApiError(message, res.status, res.statusText, undefined, url); }
  return res.json();
}

export async function fetchMyTeacherProfile(): Promise<TeacherProfile> {
  const url = `${API_BASE_URL}/reviews/my-profile/`;
  const res = await fetch(url, { headers: authHeaders() });
  if (!res.ok) { const { message } = await getErrorDetails(res, url); throw new ApiError(message, res.status, res.statusText, undefined, url); }
  return res.json();
}

export async function fetchMyCourseReviews(courseId: number): Promise<CourseRatingSummary | null> {
  const url = `${API_BASE_URL}/reviews/my-courses/${courseId}/`;
  const res = await fetch(url, { headers: authHeaders() });
  if (!res.ok) {
    if (res.status === 404) return null; // no reviews yet
    const { message } = await getErrorDetails(res, url);
    throw new ApiError(message, res.status, res.statusText, undefined, url);
  }
  const data = await res.json();
  return data ?? null;
}

export async function fileDispute(reviewId: number, reason: string, defenseText?: string): Promise<DisputeResponse> {
  const url = `${API_BASE_URL}/reviews/disputes/`;
  const res = await fetch(url, { method: 'POST', headers: authHeaders(), body: JSON.stringify({ review_id: reviewId, reason, defense_text: defenseText ?? null }) });
  if (!res.ok) { const { message } = await getErrorDetails(res, url); throw new ApiError(message, res.status, res.statusText, undefined, url); }
  return res.json();
}

export async function fetchMyDisputes(): Promise<DisputeResponse[]> {
  const url = `${API_BASE_URL}/reviews/disputes/my/`;
  const res = await fetch(url, { headers: authHeaders() });
  if (!res.ok) { const { message } = await getErrorDetails(res, url); throw new ApiError(message, res.status, res.statusText, undefined, url); }
  return res.json();
}

export async function adminListReviews(params?: { teacher_id?: number; course_id?: number; moderation_status?: string; is_spam?: boolean; page?: number }): Promise<ReviewAdminView[]> {
  const p = new URLSearchParams();
  if (params?.teacher_id) p.set('teacher_id', String(params.teacher_id));
  if (params?.course_id) p.set('course_id', String(params.course_id));
  if (params?.moderation_status) p.set('moderation_status', params.moderation_status);
  if (params?.is_spam !== undefined) p.set('is_spam', String(params.is_spam));
  if (params?.page) p.set('page', String(params.page));
  const url = `${API_BASE_URL}/reviews/admin/all/?${p.toString()}`;
  const res = await fetch(url, { headers: authHeaders() });
  if (!res.ok) { const { message } = await getErrorDetails(res, url); throw new ApiError(message, res.status, res.statusText, undefined, url); }
  return res.json();
}

export async function moderateReview(reviewId: number, action: string, notes?: string): Promise<void> {
  const url = `${API_BASE_URL}/reviews/admin/${reviewId}/moderate/`;
  const res = await fetch(url, { method: 'PATCH', headers: authHeaders(), body: JSON.stringify({ action, notes: notes ?? null }) });
  if (!res.ok) { const { message } = await getErrorDetails(res, url); throw new ApiError(message, res.status, res.statusText, undefined, url); }
}

export async function adminListDisputes(status?: string): Promise<DisputeAdminView[]> {
  const url = `${API_BASE_URL}/reviews/admin/disputes/${status ? `?status=${status}` : ''}`;
  const res = await fetch(url, { headers: authHeaders() });
  if (!res.ok) { const { message } = await getErrorDetails(res, url); throw new ApiError(message, res.status, res.statusText, undefined, url); }
  return res.json();
}

export async function resolveDispute(disputeId: number, action: string, adminNotes?: string): Promise<void> {
  const url = `${API_BASE_URL}/reviews/admin/disputes/${disputeId}/resolve/`;
  const res = await fetch(url, { method: 'PATCH', headers: authHeaders(), body: JSON.stringify({ action, admin_notes: adminNotes ?? null }) });
  if (!res.ok) { const { message } = await getErrorDetails(res, url); throw new ApiError(message, res.status, res.statusText, undefined, url); }
}

export async function fetchTeacherMatrix(): Promise<TeacherMatrix> {
  const url = `${API_BASE_URL}/reviews/admin/matrix/`;
  const res = await fetch(url, { headers: authHeaders() });
  if (!res.ok) { const { message } = await getErrorDetails(res, url); throw new ApiError(message, res.status, res.statusText, undefined, url); }
  return res.json();
}

export async function adminAiScan(): Promise<{ detail: string; updated: number }> {
  const url = `${API_BASE_URL}/reviews/admin/ai-scan/`;
  const res = await fetch(url, { method: 'POST', headers: authHeaders() });
  if (!res.ok) { const { message } = await getErrorDetails(res, url); throw new ApiError(message, res.status, res.statusText, undefined, url); }
  return res.json();
}

// ── Lecture Feedback ──────────────────────────────────────────────────────────

export interface FeedbackStatus {
  already_submitted: boolean;
  upload_id: number;
}

export interface FeedbackCreatePayload {
  upload_id: number;
  rating_overall: number;
  rating_clarity: number;
  rating_pace: number;
  rating_usefulness: number;
  difficulty_level?: 'too_easy' | 'just_right' | 'too_hard';
  feedback_text?: string;
}

export interface FeedbackOut {
  id: number;
  upload_id: number;
  rating_overall: number;
  rating_clarity: number;
  rating_pace: number;
  rating_usefulness: number;
  difficulty_level: string | null;
  feedback_text: string | null;
  created_at: string;
}

export interface LectureFeedbackSummary {
  upload_id: number;
  upload_name: string;
  response_count: number;
  confidence_label: string;
  confidence_score: number;
  avg_overall: number;
  avg_clarity: number;
  avg_pace: number;
  avg_usefulness: number;
  difficulty_dist: Record<string, number>;
  sentiment_avg: number | null;
  ai_summary: string | null;
  positive_themes: string[];
  improvement_areas: string[];
}

export interface CourseFeedbackSummary {
  course_id: number;
  course_name: string;
  lectures: LectureFeedbackSummary[];
  total_responses: number;
}

export async function checkFeedbackStatus(uploadId: number): Promise<FeedbackStatus> {
  const url = `${API_BASE_URL}/lecture-feedback/status/${uploadId}/`;
  const res = await fetch(url, { headers: authHeaders() });
  if (!res.ok) { const { message } = await getErrorDetails(res, url); throw new ApiError(message, res.status, res.statusText, undefined, url); }
  return res.json();
}

export async function submitLectureFeedback(payload: FeedbackCreatePayload): Promise<FeedbackOut> {
  const url = `${API_BASE_URL}/lecture-feedback/`;
  const res = await fetch(url, { method: 'POST', headers: authHeaders(), body: JSON.stringify(payload) });
  if (!res.ok) { const { message } = await getErrorDetails(res, url); throw new ApiError(message, res.status, res.statusText, undefined, url); }
  return res.json();
}

export async function fetchCourseFeedbackSummary(courseId: number): Promise<CourseFeedbackSummary> {
  const url = `${API_BASE_URL}/lecture-feedback/my-course/${courseId}/`;
  const res = await fetch(url, { headers: authHeaders() });
  if (!res.ok) { const { message } = await getErrorDetails(res, url); throw new ApiError(message, res.status, res.statusText, undefined, url); }
  return res.json();
}

export async function adminFetchCourseFeedback(courseId: number): Promise<CourseFeedbackSummary> {
  const url = `${API_BASE_URL}/lecture-feedback/admin/course/${courseId}/`;
  const res = await fetch(url, { headers: authHeaders() });
  if (!res.ok) { const { message } = await getErrorDetails(res, url); throw new ApiError(message, res.status, res.statusText, undefined, url); }
  return res.json();
}

export async function adminLectureFeedbackAiScan(): Promise<{ detail: string; updated: number }> {
  const url = `${API_BASE_URL}/lecture-feedback/admin/ai-scan/`;
  const res = await fetch(url, { method: 'POST', headers: authHeaders() });
  if (!res.ok) { const { message } = await getErrorDetails(res, url); throw new ApiError(message, res.status, res.statusText, undefined, url); }
  return res.json();
}

// ── Weekly Class Feedback ─────────────────────────────────────────────────────

export interface WeeklyFeedbackStatus {
  already_submitted: boolean;
  course_id: number;
  week_start: string; // "YYYY-MM-DD"
}

export interface WeeklyFeedbackPayload {
  course_id: number;
  week_start: string; // "YYYY-MM-DD" — Monday of the week
  rating_overall: number;
  rating_clarity: number;
  rating_engagement: number;
  rating_pace: number;
  difficulty_level?: 'too_easy' | 'just_right' | 'too_hard';
  feedback_text?: string;
}

export interface WeekSummary {
  week_start: string;
  week_label: string;
  response_count: number;
  confidence_label: string;
  confidence_score: number;
  avg_overall: number;
  avg_clarity: number;
  avg_engagement: number;
  avg_pace: number;
  difficulty_dist: Record<string, number>;
  sentiment_avg: number | null;
  ai_summary: string | null;
  strengths: string[];
  improvement_areas: string[];
}

export interface CourseWeeklyFeedbackView {
  course_id: number;
  course_name: string;
  total_responses: number;
  weeks_with_data: number;
  overall_avg: number;
  weeks: WeekSummary[];
}

export async function getWeeklyFeedbackStatus(courseId: number, weekStart: string): Promise<WeeklyFeedbackStatus> {
  const url = `${API_BASE_URL}/weekly-feedback/status/${courseId}/${weekStart}/`;
  const res = await fetch(url, { headers: authHeaders() });
  if (!res.ok) { const { message } = await getErrorDetails(res, url); throw new ApiError(message, res.status, res.statusText, undefined, url); }
  return res.json();
}

export async function submitWeeklyFeedback(payload: WeeklyFeedbackPayload): Promise<WeeklyFeedbackStatus> {
  const url = `${API_BASE_URL}/weekly-feedback/`;
  const res = await fetch(url, { method: 'POST', headers: authHeaders(), body: JSON.stringify(payload) });
  if (!res.ok) { const { message } = await getErrorDetails(res, url); throw new ApiError(message, res.status, res.statusText, undefined, url); }
  return res.json();
}

export async function fetchCourseWeeklyFeedback(courseId: number): Promise<CourseWeeklyFeedbackView> {
  const url = `${API_BASE_URL}/weekly-feedback/course/${courseId}/`;
  const res = await fetch(url, { headers: authHeaders() });
  if (!res.ok) { const { message } = await getErrorDetails(res, url); throw new ApiError(message, res.status, res.statusText, undefined, url); }
  return res.json();
}

export async function adminFetchCourseWeeklyFeedback(courseId: number): Promise<CourseWeeklyFeedbackView> {
  const url = `${API_BASE_URL}/weekly-feedback/admin/course/${courseId}/`;
  const res = await fetch(url, { headers: authHeaders() });
  if (!res.ok) { const { message } = await getErrorDetails(res, url); throw new ApiError(message, res.status, res.statusText, undefined, url); }
  return res.json();
}

export async function adminWeeklyFeedbackAiScan(): Promise<{ detail: string; updated: number }> {
  const url = `${API_BASE_URL}/weekly-feedback/admin/ai-scan/`;
  const res = await fetch(url, { method: 'POST', headers: authHeaders() });
  if (!res.ok) { const { message } = await getErrorDetails(res, url); throw new ApiError(message, res.status, res.statusText, undefined, url); }
  return res.json();
}

// ── Student Performance Summary ───────────────────────────────────────────────

export interface StudentPerformanceTrendItem {
  course: string;
  title: string;
  type: 'assignment' | 'quiz';
  date: string;
  score_pct: number;
}

export interface StudentCourseSummary {
  course_id: number;
  course_name: string;
  semester: string | null;
  year: number | null;
  is_active: boolean;
  total_assessments: number;
  attempted: number;
  graded: number;
  avg_score_pct: number | null;
}

export interface StudentPerformanceSummary {
  total_enrolled: number;
  total_assessments: number;
  attempted: number;
  graded: number;
  overall_avg_pct: number | null;
  courses: StudentCourseSummary[];
  trend: StudentPerformanceTrendItem[];
}

export async function fetchMyPerformanceSummary(): Promise<StudentPerformanceSummary> {
  const url = `${API_BASE_URL}/courses/student-performance/me/`;
  const res = await fetch(url, { headers: authHeaders() });
  if (!res.ok) { const { message } = await getErrorDetails(res, url); throw new ApiError(message, res.status, res.statusText, undefined, url); }
  return res.json();
}

// ── Assessment Attempt History ────────────────────────────────────────────────

export interface AssessmentAttemptItem {
  type: 'quiz' | 'assignment';
  assessment_id: number;
  submission_id: number;
  title: string;
  course_name: string;
  course_id: number | null;
  attempt_number: number;
  submitted_at: string;
  score: number | null;
  total_marks: number | null;
  score_pct: number | null;
  graded: boolean;
  feedback: string | null;
}

export async function fetchMyAssessmentHistory(): Promise<AssessmentAttemptItem[]> {
  const url = `${API_BASE_URL}/quizzes/history/my-attempts/`;
  const res = await fetch(url, { headers: authHeaders() });
  if (!res.ok) { const { message } = await getErrorDetails(res, url); throw new ApiError(message, res.status, res.statusText, undefined, url); }
  return res.json();
}

// ── Rooms (admin-managed registry) ─────────────────────────────────────────

export interface Room {
  id: number;
  name: string;
  building: string | null;
  capacity: number | null;
  room_type: string;           // classroom | lab | auditorium | other
  notes: string | null;
  is_active: boolean;
  created_at: string;
  updated_at: string;
}

export interface RoomWithUsage extends Room {
  bookings_count: number;
}

export interface RoomsResponse {
  items: RoomWithUsage[];
  total: number;
  semester: string | null;
  year: number | null;
}

export interface CreateRoomRequest {
  name: string;
  building?: string | null;
  capacity?: number | null;
  room_type?: string;
  notes?: string | null;
}

export interface UpdateRoomRequest extends Partial<CreateRoomRequest> {
  is_active?: boolean;
}

export interface AvailableRoomsResponse {
  items: Room[];
  day: string;
  schedule_time: string;
  semester: string;
  year: number;
  message: string | null;      // set when no room is free for the slot
}

export interface RoomOccupancyEntry {
  day: string;
  schedule_time: string;
  course_id: number;
  course_name: string;
  instructor_name: string | null;
}

export interface RoomDayOccupancy {
  day: string;
  bookings: RoomOccupancyEntry[];
  free_windows: string[];      // "HH:MM-HH:MM" gaps in the campus day
}

export interface RoomOccupancy {
  room: Room;
  semester: string | null;
  year: number | null;
  days: RoomDayOccupancy[];
  total_bookings: number;
  utilization_percent: number;
}

export async function fetchRooms(params?: { semester?: string; year?: number; include_inactive?: boolean }): Promise<RoomsResponse> {
  const qs = new URLSearchParams();
  if (params?.semester) qs.set('semester', params.semester);
  if (params?.year) qs.set('year', String(params.year));
  if (params?.include_inactive) qs.set('include_inactive', 'true');
  const url = `${API_BASE_URL}/rooms/${qs.toString() ? `?${qs}` : ''}`;
  const res = await fetch(url, { headers: authHeaders() });
  if (!res.ok) { const { message } = await getErrorDetails(res, url); throw new ApiError(message, res.status, res.statusText, undefined, url); }
  return res.json();
}

export async function createRoom(payload: CreateRoomRequest): Promise<Room> {
  const url = `${API_BASE_URL}/rooms/`;
  const res = await fetch(url, { method: 'POST', headers: authHeaders(), body: JSON.stringify(payload) });
  if (!res.ok) { const { message } = await getErrorDetails(res, url); throw new ApiError(message, res.status, res.statusText, undefined, url); }
  return res.json();
}

export async function updateRoom(roomId: number, payload: UpdateRoomRequest): Promise<Room> {
  const url = `${API_BASE_URL}/rooms/${roomId}/`;
  const res = await fetch(url, { method: 'PATCH', headers: authHeaders(), body: JSON.stringify(payload) });
  if (!res.ok) { const { message } = await getErrorDetails(res, url); throw new ApiError(message, res.status, res.statusText, undefined, url); }
  return res.json();
}

export async function deleteRoom(roomId: number): Promise<{ msg: string }> {
  const url = `${API_BASE_URL}/rooms/${roomId}/`;
  const res = await fetch(url, { method: 'DELETE', headers: authHeaders() });
  if (!res.ok) { const { message } = await getErrorDetails(res, url); throw new ApiError(message, res.status, res.statusText, undefined, url); }
  return res.json();
}

export async function fetchRoomOccupancy(roomId: number, params?: { semester?: string; year?: number }): Promise<RoomOccupancy> {
  const qs = new URLSearchParams();
  if (params?.semester) qs.set('semester', params.semester);
  if (params?.year) qs.set('year', String(params.year));
  const url = `${API_BASE_URL}/rooms/${roomId}/occupancy/${qs.toString() ? `?${qs}` : ''}`;
  const res = await fetch(url, { headers: authHeaders() });
  if (!res.ok) { const { message } = await getErrorDetails(res, url); throw new ApiError(message, res.status, res.statusText, undefined, url); }
  return res.json();
}

export async function fetchAvailableRooms(params: {
  day: string;
  schedule_time: string;
  semester?: string;
  year?: number;
  exclude_course_id?: number;
}): Promise<AvailableRoomsResponse> {
  const qs = new URLSearchParams({ day: params.day, schedule_time: params.schedule_time });
  if (params.semester) qs.set('semester', params.semester);
  if (params.year) qs.set('year', String(params.year));
  if (params.exclude_course_id) qs.set('exclude_course_id', String(params.exclude_course_id));
  const url = `${API_BASE_URL}/rooms/available/?${qs}`;
  const res = await fetch(url, { headers: authHeaders() });
  if (!res.ok) { const { message } = await getErrorDetails(res, url); throw new ApiError(message, res.status, res.statusText, undefined, url); }
  return res.json();
}

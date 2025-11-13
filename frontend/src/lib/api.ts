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
  try {
    const formData = new URLSearchParams();
    formData.append('grant_type', 'password');
    formData.append('username', credentials.username);
    formData.append('password', credentials.password);
    formData.append('scope', '');
    formData.append('client_id', '');
    formData.append('client_secret', '');

    const response = await fetch(`${API_BASE_URL}/auth/login`, {
      method: 'POST',
      headers: {
        'accept': 'application/json',
        'Content-Type': 'application/x-www-form-urlencoded',
      },
      body: formData,
    });

    if (!response.ok) {
      throw new Error('Login failed');
    }

    const data: LoginResponse = await response.json();
    setAuthToken(data.access_token);
  } catch (error) {
    console.error('Login error:', error);
    throw error;
  }
}

export async function fetchUser(): Promise<User> {
  try {
    const token = getAuthToken();
    if (!token) {
      throw new Error('No authentication token found');
    }

    const response = await fetch(`${API_BASE_URL}/users/me/`, {
      method: 'GET',
      headers: {
        'accept': 'application/json',
        'Authorization': `Bearer ${token}`,
      },
    });

    if (!response.ok) {
      if (response.status === 401) {
        removeAuthToken();
        throw new Error('Unauthorized');
      }
      throw new Error('Failed to fetch user');
    }

    const user: User = await response.json();
    return user;
  } catch (error) {
    console.error('Fetch user error:', error);
    throw error;
  }
}

export function logout(): void {
  removeAuthToken();
}

export function isAuthenticated(): boolean {
  return getAuthToken() !== null;
}

interface CreateUserRequest {
  email: string;
  password: string;
  first_name?: string;
  last_name?: string;
  role?: 'Student' | 'Faculty' | 'Admin';
}

export async function createUser(userData: CreateUserRequest): Promise<User> {
  try {
    const token = getAuthToken();
    if (!token) {
      throw new Error('No authentication token found');
    }

    const response = await fetch(`${API_BASE_URL}/users/`, {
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
        throw new Error('Unauthorized');
      }
      throw new Error('Failed to create user');
    }

    const user: User = await response.json();
    return user;
  } catch (error) {
    console.error('Create user error:', error);
    throw error;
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

export async function fetchCourses(page: number = 1, size: number = 10): Promise<Course[]> {
  try {
    const token = getAuthToken();
    if (!token) {
      throw new Error('No authentication token found');
    }

    const response = await fetch(`${API_BASE_URL}/courses/?page=${page}&size=${size}`, {
      method: 'GET',
      headers: {
        'accept': 'application/json',
        'Authorization': `Bearer ${token}`,
      },
    });

    if (!response.ok) {
      if (response.status === 401) {
        removeAuthToken();
        throw new Error('Unauthorized');
      }
      throw new Error('Failed to fetch courses');
    }

    const courses: Course[] = await response.json();
    return courses;
  } catch (error) {
    console.error('Fetch courses error:', error);
    throw error;
  }
}

export async function fetchMyCourses(page: number = 1, size: number = 10): Promise<RegisteredCourse[]> {
  try {
    const token = getAuthToken();
    if (!token) {
      throw new Error('No authentication token found');
    }

    const response = await fetch(`${API_BASE_URL}/courses/my-courses/?page=${page}&size=${size}`, {
      method: 'GET',
      headers: {
        'accept': 'application/json',
        'Authorization': `Bearer ${token}`,
      },
    });

    if (!response.ok) {
      if (response.status === 401) {
        removeAuthToken();
        throw new Error('Unauthorized');
      }
      throw new Error('Failed to fetch my courses');
    }

    const courses: RegisteredCourse[] = await response.json();
    return courses;
  } catch (error) {
    console.error('Fetch my courses error:', error);
    throw error;
  }
}

export async function fetchActiveCourses(page: number = 1, size: number = 10): Promise<Course[]> {
  try {
    const token = getAuthToken();
    if (!token) {
      throw new Error('No authentication token found');
    }

    const response = await fetch(`${API_BASE_URL}/courses/active/?page=${page}&size=${size}`, {
      method: 'GET',
      headers: {
        'accept': 'application/json',
        'Authorization': `Bearer ${token}`,
      },
    });

    if (!response.ok) {
      if (response.status === 401) {
        removeAuthToken();
        throw new Error('Unauthorized');
      }
      throw new Error('Failed to fetch active courses');
    }

    const courses: Course[] = await response.json();
    return courses;
  } catch (error) {
    console.error('Fetch active courses error:', error);
    throw error;
  }
}
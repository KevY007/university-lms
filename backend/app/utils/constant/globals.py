from enum import Enum as PythonEnum

class UserRole(str, PythonEnum):
    STUDENT = "Student"
    FACULTY = "Faculty"
    ADMIN = "Admin"


from enum import Enum as PythonEnum

class UserRole(str, PythonEnum):
    USER = "user"
    STUDENT = "student"
    FACULTY = "faculty"
    ADMIN = "admin"


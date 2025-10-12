from sqladmin import ModelView

from app.models.user import User
from app.models.course import Course
from app.models.registered_course import RegisteredCourse


class UserAdmin(ModelView, model=User):
    column_list = [
        User.id,
        User.first_name,
        User.last_name,
        User.email,
        User.password,
        User.is_active,
        User.role,
        User.created_at,
        User.updated_at,
    ]  # type: ignore


class CourseAdmin(ModelView, model=Course):
    column_list = [
        Course.id,
        Course.name,
        Course.instructor_id,
        Course.is_active,
        Course.created_at,
        Course.updated_at,
    ]  # type: ignore


class RegisteredCourseAdmin(ModelView, model=RegisteredCourse):
    column_list = [
        RegisteredCourse.id,
        RegisteredCourse.user_id,
        RegisteredCourse.course_id,
        RegisteredCourse.is_active,
        RegisteredCourse.created_at,
        RegisteredCourse.updated_at,
    ]  # type: ignore

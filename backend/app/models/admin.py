from sqladmin import ModelView

from app.models.user import User
from app.models.course import Course
from app.models.registered_course import RegisteredCourse
from app.models.semester_config import SemesterConfig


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
        Course.semester,
        Course.year,
        Course.room_number,
        Course.schedule_days,
        Course.schedule_time,
        Course.max_seats,
        Course.prerequisite_names,
        Course.is_active,
        Course.created_at,
        Course.updated_at,
    ]  # type: ignore


class RegisteredCourseAdmin(ModelView, model=RegisteredCourse):
    column_list = [
        RegisteredCourse.id,
        RegisteredCourse.user_id,
        RegisteredCourse.course_id,
        RegisteredCourse.created_at,
        RegisteredCourse.updated_at,
    ]  # type: ignore


class SemesterConfigAdmin(ModelView, model=SemesterConfig):
    column_list = [
        SemesterConfig.id,
        SemesterConfig.current_semester,
        SemesterConfig.current_year,
    ]  # type: ignore

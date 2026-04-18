from sqlalchemy.orm import Session

from app.models.course import Course
from app.models.user import User
from app.utils.constant.globals import UserRole


class CourseSeeder:
    @staticmethod
    def seed(db: Session) -> None:
        """
        Seed sample courses if no courses exist in the database
        """
        # Check if courses already exist
        existing_courses = db.query(Course).first()
        if existing_courses:
            print("Courses already exist")
            return

        # Get an instructor (use admin or first available instructor)
        instructor = db.query(User).filter(User.role == UserRole.INSTRUCTOR).first()
        if not instructor:
            instructor = db.query(User).filter(User.role == UserRole.ADMIN).first()
        
        if not instructor:
            print("No instructor or admin found to create courses")
            return

        # Create sample courses
        sample_courses = [
            Course(
                name="Introduction to Programming",
                instructor_id=instructor.id,
                semester="Spring",
                year=2026,
                room_number="101",
                schedule_days='["Mon","Wed","Fri"]',
                schedule_time="08:30-10:30",
                max_seats=30,
                prerequisite_names=None,
            ),
            Course(
                name="Data Structures and Algorithms",
                instructor_id=instructor.id,
                semester="Spring",
                year=2026,
                room_number="202",
                schedule_days='["Tue","Thu"]',
                schedule_time="11:00-13:00",
                max_seats=30,
                prerequisite_names="Introduction to Programming",
            ),
            Course(
                name="Web Development Fundamentals",
                instructor_id=instructor.id,
                semester="Spring",
                year=2026,
                room_number="303",
                schedule_days='["Mon","Wed"]',
                schedule_time="13:30-15:30",
                max_seats=25,
                prerequisite_names="Introduction to Programming",
            ),
            Course(
                name="Database Management Systems",
                instructor_id=instructor.id,
                semester="Spring",
                year=2026,
                room_number="304",
                schedule_days='["Tue","Thu"]',
                schedule_time="08:30-10:30",
                max_seats=20,
                prerequisite_names="Introduction to Programming,Data Structures and Algorithms",
            ),
        ]

        for course in sample_courses:
            db.add(course)
        
        db.commit()
        print(f"Created {len(sample_courses)} sample courses")

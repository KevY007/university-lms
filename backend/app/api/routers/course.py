from typing import Annotated, Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException

from sqlalchemy.orm import Session

from app.api.functions import auth as auth_functions
from app.api.functions import course as course_functions

from app.core.dependencies import get_db
from app.core.rolechecker import RoleChecker
from app.schemas.pagination import PaginationParams
from pydantic import BaseModel

from app.schemas.course import (
    Course,
    CourseCreate,
    CourseScheduleSlot,
    CourseUpdate,
    CourseWithInstructor,
    CoursesResponse,
    RegisteredCourse,
    RegisteredCourseCreate,
    RegisteredCourseWithDetails,
    RegisteredCoursesResponse,
    SemesterConfigResponse,
    SemesterAdvanceResponse,
)


class ClashCheckRequest(BaseModel):
    semester: str
    year: int
    # Legacy single-slot fields (still accepted)
    schedule_days: Optional[str] = None
    schedule_time: Optional[str] = None
    room_number: Optional[str] = None
    # Preferred: per-day schedule slots
    schedules: Optional[List[CourseScheduleSlot]] = None
    instructor_id: int
    exclude_course_id: Optional[int] = None
from app.utils.constant.globals import UserRole

async def bind_viewer(
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
):
    """Remember who is asking, so Course responses can hide fields (the meeting link) from
    people who are not enrolled in / teaching the course."""
    from app.core.viewer import Viewer, set_viewer
    from app.models.registered_course import RegisteredCourse

    enrolled = frozenset()
    if current_user.role == UserRole.STUDENT:
        enrolled = frozenset(
            cid for (cid,) in db.query(RegisteredCourse.course_id).filter(RegisteredCourse.user_id == current_user.id).all()
        )
    set_viewer(Viewer(user_id=current_user.id, role=current_user.role.value, enrolled_course_ids=enrolled))


router = APIRouter(dependencies=[Depends(bind_viewer)])


# ── Semester Config ────────────────────────────────────────────────

@router.get("/semester/current/", response_model=SemesterConfigResponse)
async def get_current_semester(
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
):
    """Get current active semester info"""
    config = course_functions.get_or_create_semester_config(db)
    return config


@router.post("/semester/advance/", response_model=SemesterAdvanceResponse)
async def advance_semester(
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
):
    """Advance to next semester, deactivating all current courses (Admin only)"""
    if current_user.role not in [UserRole.ADMIN]:
        raise HTTPException(status_code=403, detail="Insufficient permissions")
    
    return course_functions.advance_semester(db)


@router.post("/semester/toggle-registration/", response_model=SemesterConfigResponse)
async def toggle_registration(
    target_state: bool = None,
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
):
    """Toggle self registration open/closed (Admin only)"""
    if current_user.role not in [UserRole.ADMIN]:
        raise HTTPException(status_code=403, detail="Insufficient permissions")
    
    return course_functions.toggle_self_registration(db, target_state)


@router.get("/semester/unique/", response_model=list[dict])
async def get_unique_semesters(
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
):
    """Get all unique (semester, year) pairs available in courses"""
    return course_functions.get_unique_semesters(db)


# ── Course CRUD ─────────────────────────────────────────────────────

@router.post("/", response_model=Course)
async def create_course(
    course: CourseCreate,
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
):
    """Create a new course (Admin only)"""
    if current_user.role not in [UserRole.ADMIN]:
        raise HTTPException(status_code=403, detail="Insufficient permissions")

    created = course_functions.create_course(db, course)
    from app.utils.audit import log_audit
    log_audit(
        user_id=current_user.id, user_email=current_user.email, user_role=str(current_user.role),
        action="CREATE", resource_type="COURSE", resource_id=created.id,
        resource_name=created.name, course_id=created.id,
        details={"name": created.name, "instructor_id": created.instructor_id},
    )
    return created


@router.get("/", response_model=CoursesResponse)
async def get_all_courses(
    pagination: PaginationParams = Depends(),
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
):
    """Get all courses (active and inactive) with instructor details and counts"""
    skip = (pagination.page - 1) * pagination.size
    return course_functions.get_all_courses_with_instructor(db, skip, pagination.size)


@router.get("/current-semester/", response_model=CoursesResponse)
async def get_current_semester_courses(
    pagination: PaginationParams = Depends(),
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
):
    """Get only active courses in the current semester (for students)"""
    skip = (pagination.page - 1) * pagination.size
    return course_functions.get_current_semester_courses_with_instructor(db, skip, pagination.size)


@router.get("/by-name/{course_name}/", response_model=list[CourseWithInstructor])
async def get_courses_by_name(
    course_name: str,
    current_semester_only: bool = False,
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
):
    """Get all courses matching a name (for history or alternate sections view)"""
    courses = course_functions.get_courses_by_name(db, course_name)
    course_functions._attach_enrolled_counts(db, courses)
    
    if current_semester_only:
        sem_config = course_functions.get_or_create_semester_config(db)
        courses = [
            c for c in courses 
            if c.semester == sem_config.current_semester and c.year == sem_config.current_year
        ]
        
    return courses


@router.get("/my-courses/", response_model=list[RegisteredCourseWithDetails])
async def get_my_registered_courses(
    pagination: PaginationParams = Depends(),
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
):
    """Get current user's registered courses"""
    skip = (pagination.page - 1) * pagination.size
    return course_functions.get_registered_courses_by_user(db, current_user.id, skip, pagination.size)


@router.get("/registrations/", response_model=RegisteredCoursesResponse)
async def get_all_registered_courses(
    pagination: PaginationParams = Depends(),
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
):
    """Get all course registrations (Admin only)"""
    if current_user.role not in [UserRole.ADMIN]:
        raise HTTPException(status_code=403, detail="Insufficient permissions")
    
    skip = (pagination.page - 1) * pagination.size
    return course_functions.get_all_registered_courses_with_details(db, skip, pagination.size)


@router.get("/instructor/{instructor_id}/", response_model=list[Course])
async def get_courses_by_instructor(
    instructor_id: int,
    pagination: PaginationParams = Depends(),
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
):
    """Get all courses taught by a specific instructor"""
    skip = (pagination.page - 1) * pagination.size
    return course_functions.get_courses_by_instructor(db, instructor_id, skip, pagination.size)


@router.get("/{course_id}/", response_model=CourseWithInstructor)
async def get_course_by_id(
    course_id: int,
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
):
    """Get a specific course by ID with instructor details"""
    return await course_functions.get_course_with_instructor(db, course_id)


@router.patch(
    "/{course_id}/",
    response_model=Course,
    dependencies=[Depends(RoleChecker([UserRole.ADMIN]))],
)
async def update_course(
    course_id: int,
    course: CourseUpdate,
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
):
    """Update a course (Admin only)"""
    updated = await course_functions.update_course(db, course_id, course)
    from app.utils.audit import log_audit
    log_audit(
        user_id=current_user.id, user_email=current_user.email, user_role=str(current_user.role),
        action="UPDATE", resource_type="COURSE", resource_id=course_id,
        resource_name=getattr(updated, "name", None), course_id=course_id,
        details=course.model_dump(exclude_none=True),
    )
    return updated


class MeetingLinkBody(BaseModel):
    meeting_url: Optional[str] = None


class MeetingLinkOut(BaseModel):
    course_id: int
    meeting_url: Optional[str] = None


@router.put("/{course_id}/meeting-link/", response_model=MeetingLinkOut)
async def set_meeting_link(
    course_id: int,
    body: MeetingLinkBody,
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
):
    """Set or clear the online-class link (https only). The course's teacher or an admin."""
    from app.core.visibility import can_manage_course
    from app.utils.meeting_url import normalize_meeting_url
    from app.utils.audit import log_audit

    course = await course_functions.get_course_by_id(db, course_id)
    if not can_manage_course(current_user, course):
        raise HTTPException(status_code=403, detail="Only the course's teacher or an admin can change the meeting link")
    try:
        url = normalize_meeting_url(body.meeting_url)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    course.meeting_url = url
    db.commit()
    log_audit(
        user_id=current_user.id, user_email=current_user.email, user_role=str(current_user.role),
        action="UPDATE", resource_type="COURSE", resource_id=course_id, resource_name=course.name,
        course_id=course_id, details={"meeting_link": "set" if url else "cleared"},
    )
    return MeetingLinkOut(course_id=course_id, meeting_url=url)


@router.delete(
    "/{course_id}/",
    dependencies=[Depends(RoleChecker([UserRole.ADMIN]))],
)
async def delete_course(
    course_id: int,
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
):
    """Delete a course (Admin only)"""
    result = await course_functions.delete_course(db, course_id)
    from app.utils.audit import log_audit
    log_audit(
        user_id=current_user.id, user_email=current_user.email, user_role=str(current_user.role),
        action="DELETE", resource_type="COURSE", resource_id=course_id, course_id=course_id,
    )
    return result


# ── Registration / Enrollment ──────────────────────────────────────

@router.post("/register/", response_model=RegisteredCourse)
async def register_for_course(
    registration: RegisteredCourseCreate,
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
):
    """Register for a course (Admin only)"""
    if current_user.role not in [UserRole.ADMIN]:
        raise HTTPException(status_code=403, detail="Insufficient permissions")
    
    return course_functions.create_registered_course(db, registration)


@router.post("/{course_id}/self-register/")
async def self_register_for_course(
    course_id: int,
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
):
    """Student self-enrollment — checks seats + prerequisites"""
    if current_user.role not in [UserRole.STUDENT]:
        raise HTTPException(status_code=403, detail="Only students can self-register")

    registration = course_functions.self_register_for_course(db, current_user.id, course_id)
    from app.utils.audit import log_audit
    log_audit(
        user_id=current_user.id, user_email=current_user.email, user_role=str(current_user.role),
        action="ENROLL", resource_type="COURSE", resource_id=course_id, course_id=course_id,
        details={"registration_id": registration.id},
    )
    return {"msg": "Successfully enrolled in course", "registration_id": registration.id}


@router.get("/user/{user_id}/courses/", response_model=list[RegisteredCourseWithDetails])
async def get_user_registered_courses(
    user_id: int,
    pagination: PaginationParams = Depends(),
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
):
    """Get a specific user's registered courses"""
    # Admins can look anyone up; everyone else only themselves (a teacher does not get to see which
    # other courses a student takes: they see their own course's roster through /{course_id}/students/)
    if current_user.role != UserRole.ADMIN and current_user.id != user_id:
        raise HTTPException(status_code=403, detail="Can only view your own courses")
    
    skip = (pagination.page - 1) * pagination.size
    return course_functions.get_registered_courses_by_user(db, user_id, skip, pagination.size)


@router.get("/{course_id}/students/", response_model=list[RegisteredCourseWithDetails])
async def get_course_students(
    course_id: int,
    pagination: PaginationParams = Depends(),
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
):
    """Get all students registered for a specific course"""
    if current_user.role not in [UserRole.ADMIN, UserRole.FACULTY]:
        raise HTTPException(status_code=403, detail="Insufficient permissions")
    
    if current_user.role == UserRole.FACULTY:
        course = await course_functions.get_course_by_id(db, course_id)
        if course.instructor_id != current_user.id:
            raise HTTPException(status_code=403, detail="Can only view students for your own courses")
    
    skip = (pagination.page - 1) * pagination.size
    return course_functions.get_registered_courses_by_course(db, course_id, skip, pagination.size)


@router.get("/{course_id}/students/count/")
async def get_course_student_count(
    course_id: int,
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
):
    """Get the count of students registered for a specific course"""
    course = await course_functions.get_course_by_id(db, course_id)
    from app.models.registered_course import RegisteredCourse as RegisteredCourseModel
    # Student count is public/safe info for registration purposes
    pass
    
    count = (
        db.query(RegisteredCourseModel)
        .filter(RegisteredCourseModel.course_id == course_id)
        .count()
    )
    
    return {"count": count, "max_seats": course.max_seats}


@router.delete("/register/{registration_id}/")
async def delete_course_registration(
    registration_id: int,
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
):
    """Delete a course registration (Admin only)"""
    registration = await course_functions.get_registered_course_by_id(db, registration_id)
    
    if current_user.role != UserRole.ADMIN:
        raise HTTPException(status_code=403, detail="Only admins can delete course registrations")
    
    return await course_functions.delete_registered_course(db, registration_id)


@router.delete("/{course_id}/unregister/")
async def unregister_from_course(
    course_id: int,
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
):
    """Unregister current user from a course"""
    return await course_functions.unregister_user_from_course(db, current_user.id, course_id)


@router.post("/{course_id}/enroll/{user_id}/", dependencies=[Depends(RoleChecker([UserRole.ADMIN]))])
async def enroll_user_to_course(
    course_id: int,
    user_id: int,
    db: Session = Depends(get_db),
):
    """Enroll a user to a course (Admin only)"""
    return await course_functions.enroll_user_to_course(db, user_id, course_id)


@router.delete("/{course_id}/enroll/{user_id}/", dependencies=[Depends(RoleChecker([UserRole.ADMIN]))])
async def unenroll_user_from_course(
    course_id: int,
    user_id: int,
    db: Session = Depends(get_db),
):
    """Unenroll a user from a course (Admin only)"""
    return await course_functions.unregister_user_from_course(db, user_id, course_id)


# ── Schedule Clash Check ──────────────────────────────────────────────

@router.post("/check-clash/")
async def check_schedule_clash(
    payload: ClashCheckRequest,
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
):
    """
    Validate a course schedule for room/instructor clashes before saving.
    Returns 200 {"clash": false} if clear, or raises 400 with detail on conflict.
    Admin only.
    """
    if current_user.role not in [UserRole.ADMIN]:
        raise HTTPException(status_code=403, detail="Insufficient permissions")

    # Prefer per-day slots; fall back to legacy days × time for old clients.
    if payload.schedules is not None:
        slots = course_functions.validate_and_normalize_slots(payload.schedules)
    elif payload.schedule_days and payload.schedule_time:
        slots = course_functions.validate_and_normalize_slots([
            {"day": d, "room_number": payload.room_number, "schedule_time": payload.schedule_time}
            for d in course_functions._parse_days(payload.schedule_days)
        ])
    else:
        slots = []

    course_functions.check_schedule_clash(
        db,
        semester=payload.semester,
        year=payload.year,
        slots=slots,
        instructor_id=payload.instructor_id,
        exclude_course_id=payload.exclude_course_id,
    )
    return {"clash": False}


# ── Gradebook ────────────────────────────────────────────────────────

@router.get("/{course_id}/gradebook/")
async def get_gradebook(
    course_id: int,
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
) -> Dict[str, Any]:
    """
    Returns grade matrix: students × assessments.
    Faculty/Admin only.
    """
    from app.models.registered_course import RegisteredCourse
    from app.models.user import User
    from app.models.assignment import Assignment, AssignmentSubmission
    from app.models.quiz import Quiz, QuizSubmission

    if current_user.role not in [UserRole.FACULTY, UserRole.ADMIN]:
        raise HTTPException(status_code=403, detail="Faculty/Admin only")

    course = await course_functions.get_course_by_id(db, course_id)
    if current_user.role == UserRole.FACULTY and course.instructor_id != current_user.id:
        raise HTTPException(status_code=403, detail="Not your course")

    # Students
    enrolled = (
        db.query(RegisteredCourse)
        .filter(RegisteredCourse.course_id == course_id)
        .all()
    )
    student_ids = [e.user_id for e in enrolled]
    students = db.query(User).filter(User.id.in_(student_ids)).all()
    student_map = {s.id: {"id": s.id, "name": f"{s.first_name or ''} {s.last_name or ''}".strip() or s.email, "email": s.email} for s in students}

    # Assessments
    assignments = db.query(Assignment).filter(Assignment.course_id == course_id, Assignment.status != "draft").order_by(Assignment.deadline).all()
    quizzes = db.query(Quiz).filter(Quiz.course_id == course_id, Quiz.status != "draft").order_by(Quiz.deadline).all()

    columns = (
        [{"id": f"a_{a.id}", "type": "assignment", "title": a.title, "total_marks": float(a.total_marks), "difficulty": a.difficulty} for a in assignments] +
        [{"id": f"q_{q.id}", "type": "quiz", "title": q.title, "total_marks": float(q.total_marks), "difficulty": q.difficulty} for q in quizzes]
    )

    # Build rows
    rows = []
    for sid in student_ids:
        student_info = student_map.get(sid, {"id": sid, "name": "Unknown", "email": ""})
        grades: Dict[str, Any] = {}

        for a in assignments:
            sub = db.query(AssignmentSubmission).filter(
                AssignmentSubmission.assignment_id == a.id,
                AssignmentSubmission.student_id == sid,
            ).first()
            grades[f"a_{a.id}"] = {
                "submitted": sub is not None,
                "score": float(sub.grade) if sub and sub.grade is not None else None,
                "total": float(a.total_marks),
                "pct": round(float(sub.grade) / float(a.total_marks) * 100, 1) if sub and sub.grade is not None else None,
            }

        for q in quizzes:
            sub = db.query(QuizSubmission).filter(
                QuizSubmission.quiz_id == q.id,
                QuizSubmission.student_id == sid,
            ).first()
            grades[f"q_{q.id}"] = {
                "submitted": sub is not None,
                "score": float(sub.total_score) if sub and sub.total_score is not None else None,
                "total": float(q.total_marks),
                "pct": round(float(sub.total_score) / float(q.total_marks) * 100, 1) if sub and sub.total_score is not None else None,
            }

        # Overall average across graded items
        graded = [v["pct"] for v in grades.values() if v["pct"] is not None]
        overall = round(sum(graded) / len(graded), 1) if graded else None
        rows.append({"student": student_info, "grades": grades, "overall_pct": overall})

    return {"course_id": course_id, "columns": columns, "rows": rows}


# ── Analytics ────────────────────────────────────────────────────────

@router.get("/{course_id}/analytics/")
async def get_course_analytics(
    course_id: int,
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
) -> Dict[str, Any]:
    """
    Returns performance trends and coverage metrics for a course.
    Accessible by enrolled students, faculty, and admin.
    """
    from app.models.registered_course import RegisteredCourse
    from app.models.assignment import Assignment, AssignmentSubmission
    from app.models.quiz import Quiz, QuizSubmission
    from app.models.course_upload import CourseUpload

    course = await course_functions.get_course_by_id(db, course_id)

    # Auth check
    if current_user.role == UserRole.STUDENT:
        enrolled = db.query(RegisteredCourse).filter(
            RegisteredCourse.course_id == course_id,
            RegisteredCourse.user_id == current_user.id,
        ).first()
        if not enrolled:
            raise HTTPException(status_code=403, detail="Not enrolled")
    elif current_user.role == UserRole.FACULTY and course.instructor_id != current_user.id:
        raise HTTPException(status_code=403, detail="Not your course")

    enrolled_count = db.query(RegisteredCourse).filter(RegisteredCourse.course_id == course_id).count()

    assignments = db.query(Assignment).filter(Assignment.course_id == course_id, Assignment.status != "draft").order_by(Assignment.deadline).all()
    quizzes = db.query(Quiz).filter(Quiz.course_id == course_id, Quiz.status != "draft").order_by(Quiz.deadline).all()
    materials = db.query(CourseUpload).filter(CourseUpload.course_id == course_id, CourseUpload.is_course_material == True).count()

    # Per-assessment trend: average score % over time (chronological)
    trend: List[Dict[str, Any]] = []
    for a in assignments:
        subs = db.query(AssignmentSubmission).filter(
            AssignmentSubmission.assignment_id == a.id,
            AssignmentSubmission.grade.isnot(None),
        ).all()
        scores = [float(s.grade) / float(a.total_marks) * 100 for s in subs]
        trend.append({
            "type": "assignment",
            "id": a.id,
            "title": a.title,
            "deadline": a.deadline.isoformat(),
            "difficulty": a.difficulty,
            "total_marks": float(a.total_marks),
            "submissions": len(db.query(AssignmentSubmission).filter(AssignmentSubmission.assignment_id == a.id).all()),
            "graded": len(subs),
            "avg_score_pct": round(sum(scores) / len(scores), 1) if scores else None,
            "max_score_pct": round(max(scores), 1) if scores else None,
            "min_score_pct": round(min(scores), 1) if scores else None,
        })

    for q in quizzes:
        subs = db.query(QuizSubmission).filter(
            QuizSubmission.quiz_id == q.id,
            QuizSubmission.total_score.isnot(None),
        ).all()
        scores = [float(s.total_score) / float(q.total_marks) * 100 for s in subs]
        trend.append({
            "type": "quiz",
            "id": q.id,
            "title": q.title,
            "deadline": q.deadline.isoformat(),
            "difficulty": q.difficulty,
            "total_marks": float(q.total_marks),
            "submissions": len(db.query(QuizSubmission).filter(QuizSubmission.quiz_id == q.id).all()),
            "graded": len(subs),
            "avg_score_pct": round(sum(scores) / len(scores), 1) if scores else None,
            "max_score_pct": round(max(scores), 1) if scores else None,
            "min_score_pct": round(min(scores), 1) if scores else None,
        })

    # Sort chronologically
    trend.sort(key=lambda x: x["deadline"])

    # Completion rates
    total_assessments = len(assignments) + len(quizzes)
    total_possible_submissions = total_assessments * max(enrolled_count, 1)
    actual_submissions = (
        sum(len(db.query(AssignmentSubmission).filter(AssignmentSubmission.assignment_id == a.id).all()) for a in assignments) +
        sum(len(db.query(QuizSubmission).filter(QuizSubmission.quiz_id == q.id).all()) for q in quizzes)
    )
    completion_rate = round(actual_submissions / total_possible_submissions * 100, 1) if total_possible_submissions > 0 else 0.0

    return {
        "course_id": course_id,
        "enrolled_students": enrolled_count,
        "total_assessments": total_assessments,
        "total_assignments": len(assignments),
        "total_quizzes": len(quizzes),
        "course_materials_uploaded": materials,
        "completion_rate_pct": completion_rate,
        "trend": trend,
    }


# ── Student Performance Summary ────────────────────────────────────

@router.get("/student-performance/me/")
async def get_my_performance_summary(
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
) -> Dict[str, Any]:
    """
    Returns aggregated performance data for the authenticated student across all enrolled courses:
    - Total assessments attempted, graded, average score %
    - Per-course summary
    - Chronological score trend for a chart
    """
    from app.models.registered_course import RegisteredCourse
    from app.models.assignment import Assignment, AssignmentSubmission
    from app.models.quiz import Quiz, QuizSubmission
    from app.models.course import Course as CourseModel

    if current_user.role != UserRole.STUDENT:
        raise HTTPException(status_code=403, detail="Students only")

    enrolled = (
        db.query(RegisteredCourse)
        .filter(RegisteredCourse.user_id == current_user.id)
        .all()
    )
    enrolled_course_ids = [e.course_id for e in enrolled]

    if not enrolled_course_ids:
        return {
            "total_enrolled": 0,
            "total_assessments": 0,
            "attempted": 0,
            "graded": 0,
            "overall_avg_pct": None,
            "courses": [],
            "trend": [],
        }

    courses = (
        db.query(CourseModel)
        .filter(CourseModel.id.in_(enrolled_course_ids))
        .all()
    )
    course_map = {c.id: c for c in courses}

    all_trend: List[Dict[str, Any]] = []
    course_summaries: List[Dict[str, Any]] = []

    for course in courses:
        assignments = db.query(Assignment).filter(Assignment.course_id == course.id, Assignment.status != "draft").all()
        quizzes = db.query(Quiz).filter(Quiz.course_id == course.id, Quiz.status != "draft").all()
        course_scores: List[float] = []
        course_attempted = 0

        for a in assignments:
            sub = db.query(AssignmentSubmission).filter(
                AssignmentSubmission.assignment_id == a.id,
                AssignmentSubmission.student_id == current_user.id,
            ).first()
            if sub:
                course_attempted += 1
                if sub.grade is not None:
                    pct = round(float(sub.grade) / float(a.total_marks) * 100, 1)
                    course_scores.append(pct)
                    all_trend.append({
                        "course": course.name,
                        "title": a.title,
                        "type": "assignment",
                        "date": sub.submission_time.isoformat() if sub.submission_time else a.deadline.isoformat(),
                        "score_pct": pct,
                    })

        for q in quizzes:
            sub = db.query(QuizSubmission).filter(
                QuizSubmission.quiz_id == q.id,
                QuizSubmission.student_id == current_user.id,
            ).first()
            if sub:
                course_attempted += 1
                if sub.total_score is not None:
                    pct = round(float(sub.total_score) / float(q.total_marks) * 100, 1)
                    course_scores.append(pct)
                    all_trend.append({
                        "course": course.name,
                        "title": q.title,
                        "type": "quiz",
                        "date": sub.submission_time.isoformat(),
                        "score_pct": pct,
                    })

        course_avg = round(sum(course_scores) / len(course_scores), 1) if course_scores else None
        course_summaries.append({
            "course_id": course.id,
            "course_name": course.name,
            "semester": course.semester,
            "year": course.year,
            "is_active": course.is_active,
            "total_assessments": len(assignments) + len(quizzes),
            "attempted": course_attempted,
            "graded": len(course_scores),
            "avg_score_pct": course_avg,
        })

    all_trend.sort(key=lambda x: x["date"])
    all_scores = [c["avg_score_pct"] for c in course_summaries if c["avg_score_pct"] is not None]
    overall_avg = round(sum(all_scores) / len(all_scores), 1) if all_scores else None

    total_attempted = sum(c["attempted"] for c in course_summaries)
    total_graded = sum(c["graded"] for c in course_summaries)
    total_assessments = sum(c["total_assessments"] for c in course_summaries)

    return {
        "total_enrolled": len(enrolled_course_ids),
        "total_assessments": total_assessments,
        "attempted": total_attempted,
        "graded": total_graded,
        "overall_avg_pct": overall_avg,
        "courses": course_summaries,
        "trend": all_trend,
    }
from typing import Annotated, List, Dict, Any, Optional

from fastapi import APIRouter, Depends, HTTPException

from sqlalchemy.orm import Session

from app.api.functions import auth as auth_functions
from app.api.functions import quiz as quiz_functions
from app.api.functions import course as course_functions

from app.core.dependencies import get_db
from app.core.visibility import can_manage_course, ensure_visible
from app.core.rolechecker import RoleChecker
from app.schemas.pagination import PaginationParams
from app.schemas.quiz import (
    Quiz,
    QuizCreate,
    QuizUpdate,
    QuizWithDetails,
    QuizSubmission,
    QuizSubmissionCreate,
    QuizSubmissionWithDetails,
    QuizSubmissionGrade,
)
from app.models.quiz import QuizSubmission as QuizSubmissionModel, QuizSubmissionAnswer
from app.utils.constant.globals import UserRole

router = APIRouter()


@router.post("/", response_model=Quiz)
async def create_quiz(
    quiz: QuizCreate,
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
):
    """Create a new quiz (Faculty for own courses, Admin for all courses)"""
    # Verify course exists
    course = await course_functions.get_course_by_id(db, quiz.course_id)
    
    # Faculty can only create quizzes for their own courses
    if current_user.role == UserRole.FACULTY and course.instructor_id != current_user.id:
        raise HTTPException(
            status_code=403,
            detail="You can only create quizzes for your own courses"
        )
    
    # Only Faculty and Admin can create quizzes
    if current_user.role not in [UserRole.FACULTY, UserRole.ADMIN]:
        raise HTTPException(
            status_code=403,
            detail="Only faculty and admin can create quizzes"
        )

    created = quiz_functions.create_quiz(db, quiz, current_user.id)
    from app.utils.audit import log_audit
    log_audit(
        user_id=current_user.id, user_email=current_user.email, user_role=str(current_user.role),
        action="CREATE", resource_type="QUIZ", resource_id=created.id,
        resource_name=created.title, course_id=quiz.course_id,
        details={"num_questions": len(quiz.questions), "total_marks": str(quiz.total_marks)},
    )
    return created


@router.get("/course/{course_id}/", response_model=list[QuizWithDetails])
async def get_quizzes_by_course(
    course_id: int,
    pagination: PaginationParams = Depends(),
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
):
    """Get all quizzes for a specific course"""
    # Verify course exists
    course = await course_functions.get_course_by_id(db, course_id)
    
    if current_user.role == UserRole.STUDENT and not course_functions.can_view_course_timeline(db, current_user.id, course):
        raise HTTPException(status_code=403, detail="You do not have permission to view quizzes for this course")
    
    skip = (pagination.page - 1) * pagination.size
    quizzes = quiz_functions.get_quizzes_by_course(
        db, course_id, skip, pagination.size, include_drafts=can_manage_course(current_user, course)
    )
    
    # Add details (without correct answers for students)
    include_correct_answers = current_user.role in [UserRole.FACULTY, UserRole.ADMIN]
    result = []
    for quiz in quizzes:
        try:
            quiz_with_details = await quiz_functions.get_quiz_with_details(
                db, quiz.id, include_correct_answers=include_correct_answers
            )
            result.append(quiz_with_details)
        except Exception as e:
            # If getting details fails, return basic quiz info
            # This prevents crashes when quiz relationships are incomplete
            import logging
            logging.error(f"Failed to get quiz details for quiz {quiz.id}: {e}")
            # Return quiz without full details
            quiz.submission_count = 0
            quiz.graded_count = 0
            result.append(quiz)
    
    return result


@router.get("/{quiz_id}/", response_model=QuizWithDetails)
async def get_quiz_by_id(
    quiz_id: int,
    include_correct_answers: bool = False,
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
):
    """Get a specific quiz by ID"""
    # Only faculty and admin can request correct answers
    if include_correct_answers and current_user.role not in [UserRole.FACULTY, UserRole.ADMIN]:
        include_correct_answers = False
    
    quiz = await quiz_functions.get_quiz_with_details(db, quiz_id, include_correct_answers=include_correct_answers)
    course = await course_functions.get_course_by_id(db, quiz.course_id)

    if current_user.role == UserRole.STUDENT:
        if not course_functions.can_view_course_timeline(db, current_user.id, course):
            raise HTTPException(status_code=403, detail="You do not have permission to view quizzes for this course")

    ensure_visible(quiz, current_user, course, "Quiz")
    return quiz


@router.patch(
    "/{quiz_id}/",
    response_model=Quiz,
    dependencies=[Depends(RoleChecker([UserRole.ADMIN, UserRole.FACULTY]))],
)
async def update_quiz(
    quiz_id: int,
    quiz: QuizUpdate,
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
):
    """Update a quiz (Faculty for own courses, Admin for all courses)"""
    db_quiz = await quiz_functions.get_quiz_by_id(db, quiz_id)
    
    # Verify course exists
    course = await course_functions.get_course_by_id(db, db_quiz.course_id)
    
    # Faculty can only update quizzes for their own courses
    if current_user.role == UserRole.FACULTY and course.instructor_id != current_user.id:
        raise HTTPException(
            status_code=403,
            detail="You can only update quizzes for your own courses"
        )
    
    return await quiz_functions.update_quiz(db, quiz_id, quiz)


@router.delete(
    "/{quiz_id}/",
    dependencies=[Depends(RoleChecker([UserRole.ADMIN, UserRole.FACULTY]))],
)
async def delete_quiz(
    quiz_id: int,
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
):
    """Delete a quiz (Faculty for own courses, Admin for all courses)"""
    db_quiz = await quiz_functions.get_quiz_by_id(db, quiz_id)
    
    # Verify course exists
    course = await course_functions.get_course_by_id(db, db_quiz.course_id)
    
    # Faculty can only delete quizzes for their own courses
    if current_user.role == UserRole.FACULTY and course.instructor_id != current_user.id:
        raise HTTPException(
            status_code=403,
            detail="You can only delete quizzes for your own courses"
        )

    result = await quiz_functions.delete_quiz(db, quiz_id)
    from app.utils.audit import log_audit
    log_audit(
        user_id=current_user.id, user_email=current_user.email, user_role=str(current_user.role),
        action="DELETE", resource_type="QUIZ", resource_id=quiz_id,
        resource_name=db_quiz.title, course_id=db_quiz.course_id,
    )
    return result


@router.post(
    "/{quiz_id}/publish/",
    response_model=Quiz,
    dependencies=[Depends(RoleChecker([UserRole.ADMIN, UserRole.FACULTY]))],
)
async def publish_quiz(
    quiz_id: int,
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
):
    """Publish a draft quiz so enrolled students can see and take it (owning teacher or admin)."""
    return await _set_quiz_status(db, quiz_id, current_user, "published")


@router.post(
    "/{quiz_id}/unpublish/",
    response_model=Quiz,
    dependencies=[Depends(RoleChecker([UserRole.ADMIN, UserRole.FACULTY]))],
)
async def unpublish_quiz(
    quiz_id: int,
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
):
    """Move a published quiz back to draft. Refused once students have submitted."""
    return await _set_quiz_status(db, quiz_id, current_user, "draft")


async def _set_quiz_status(db: Session, quiz_id: int, current_user, status: str):
    quiz = await quiz_functions.get_quiz_by_id(db, quiz_id)
    course = await course_functions.get_course_by_id(db, quiz.course_id)
    if not can_manage_course(current_user, course):
        raise HTTPException(status_code=403, detail="You can only publish quizzes for your own courses")
    if status == "draft":
        has_submissions = db.query(QuizSubmissionModel).filter(QuizSubmissionModel.quiz_id == quiz_id).first()
        if has_submissions:
            raise HTTPException(status_code=400, detail="This quiz already has submissions and can't be unpublished")
    if quiz.status != status:
        quiz.status = status
        db.add(quiz)
        db.commit()
        db.refresh(quiz)
        from app.utils.audit import log_audit
        log_audit(
            user_id=current_user.id, user_email=current_user.email, user_role=str(current_user.role),
            action="UPDATE", resource_type="QUIZ", resource_id=quiz.id,
            resource_name=quiz.title, course_id=quiz.course_id,
            details={"status": status},
        )
    return quiz


# Submission endpoints
@router.post("/submissions/", response_model=QuizSubmission)
async def create_quiz_submission(
    submission: QuizSubmissionCreate,
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
):
    """Submit a quiz (Students only)"""
    if current_user.role != UserRole.STUDENT:
        raise HTTPException(
            status_code=403,
            detail="Only students can submit quizzes"
        )

    result = await quiz_functions.create_quiz_submission(db, submission, current_user.id)
    quiz_obj = await quiz_functions.get_quiz_by_id(db, submission.quiz_id)
    from app.utils.audit import log_audit
    log_audit(
        user_id=current_user.id, user_email=current_user.email, user_role=str(current_user.role),
        action="SUBMIT", resource_type="QUIZ", resource_id=submission.quiz_id,
        resource_name=getattr(quiz_obj, "title", None), course_id=getattr(quiz_obj, "course_id", None),
        details={"submission_id": result.id},
    )
    return result


@router.get("/submissions/quiz/{quiz_id}/", response_model=list[QuizSubmissionWithDetails])
async def get_submissions_by_quiz(
    quiz_id: int,
    pagination: PaginationParams = Depends(),
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
):
    """Get all submissions for a specific quiz (Faculty/Admin only)"""
    # Verify quiz exists
    quiz = await quiz_functions.get_quiz_by_id(db, quiz_id)
    course = await course_functions.get_course_by_id(db, quiz.course_id)
    
    # Only Faculty and Admin can view submissions
    if current_user.role not in [UserRole.FACULTY, UserRole.ADMIN]:
        raise HTTPException(
            status_code=403,
            detail="Only faculty and admin can view quiz submissions"
        )
    
    # Faculty can only view submissions for their own courses
    if current_user.role == UserRole.FACULTY and course.instructor_id != current_user.id:
        raise HTTPException(
            status_code=403,
            detail="You can only view submissions for your own courses"
        )
    
    skip = (pagination.page - 1) * pagination.size
    submissions = quiz_functions.get_submissions_by_quiz(db, quiz_id, skip, pagination.size)
    
    # Add details
    result = []
    for submission in submissions:
        submission_with_details = await quiz_functions.get_quiz_submission_with_details(db, submission.id)
        result.append(submission_with_details)
    
    return result


@router.get("/submissions/my-submissions/", response_model=list[QuizSubmissionWithDetails])
async def get_my_submissions(
    pagination: PaginationParams = Depends(),
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
):
    """Get current user's quiz submissions"""
    skip = (pagination.page - 1) * pagination.size
    submissions = quiz_functions.get_submissions_by_student(db, current_user.id, skip, pagination.size)
    
    # Add details
    result = []
    for submission in submissions:
        submission_with_details = await quiz_functions.get_quiz_submission_with_details(db, submission.id)
        result.append(submission_with_details)
    
    return result


@router.get("/submissions/{submission_id}/", response_model=QuizSubmissionWithDetails)
async def get_submission_by_id(
    submission_id: int,
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
):
    """Get a specific submission by ID"""
    submission = await quiz_functions.get_quiz_submission_with_details(db, submission_id)
    
    # Students can only view their own submissions
    if current_user.role == UserRole.STUDENT and submission.student_id != current_user.id:
        raise HTTPException(
            status_code=403,
            detail="You can only view your own submissions"
        )
    
    # Faculty can only view submissions for their own courses
    if current_user.role == UserRole.FACULTY:
        quiz = await quiz_functions.get_quiz_by_id(db, submission.quiz_id)
        course = await course_functions.get_course_by_id(db, quiz.course_id)
        if course.instructor_id != current_user.id:
            raise HTTPException(
                status_code=403,
                detail="You can only view submissions for your own courses"
            )
    
    return submission


@router.post(
    "/submissions/{submission_id}/grade/",
    response_model=QuizSubmission,
    dependencies=[Depends(RoleChecker([UserRole.ADMIN, UserRole.FACULTY]))],
)
async def grade_quiz_submission(
    submission_id: int,
    grade_data: QuizSubmissionGrade,
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
):
    """Grade or update grade for a quiz submission (Faculty/Admin only)"""
    submission = await quiz_functions.get_quiz_submission_by_id(db, submission_id)
    quiz = await quiz_functions.get_quiz_by_id(db, submission.quiz_id)
    course = await course_functions.get_course_by_id(db, quiz.course_id)
    
    # Faculty can only grade submissions for their own courses
    if current_user.role == UserRole.FACULTY and course.instructor_id != current_user.id:
        raise HTTPException(
            status_code=403,
            detail="You can only grade submissions for your own courses"
        )
    
    return await quiz_functions.grade_quiz_submission(
        db, submission_id, grade_data, current_user.id
    )


@router.get("/submissions/quiz/{quiz_id}/student/{student_id}/", response_model=Optional[QuizSubmissionWithDetails])
async def get_student_submission_for_quiz(
    quiz_id: int,
    student_id: int,
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
):
    """Get a student's submission for a specific quiz"""
    # Students can only view their own submissions
    if current_user.role == UserRole.STUDENT and student_id != current_user.id:
        raise HTTPException(
            status_code=403,
            detail="You can only view your own submissions"
        )
    
    # Verify quiz exists
    quiz = await quiz_functions.get_quiz_by_id(db, quiz_id)
    course = await course_functions.get_course_by_id(db, quiz.course_id)
    
    # Faculty can only view submissions for their own courses
    if current_user.role == UserRole.FACULTY and course.instructor_id != current_user.id:
        raise HTTPException(
            status_code=403,
            detail="You can only view submissions for your own courses"
        )
    
    submission = await quiz_functions.get_student_submission_for_quiz(
        db, quiz_id, student_id
    )
    
    if submission:
        return await quiz_functions.get_quiz_submission_with_details(db, submission.id)
    return None  # 200 with null body — avoids browser console 404 noise for unsubmitted checks


@router.get("/{quiz_id}/plagiarism-report/")
async def get_quiz_plagiarism_report(
    quiz_id: int,
    threshold: float = 0.80,
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
) -> Dict[str, Any]:
    """
    Collusion detection for MCQ quizzes.
    Compares answer-selection vectors across all submissions.
    Returns pairs with similarity >= threshold.
    Faculty/Admin only.
    """
    if current_user.role not in [UserRole.FACULTY, UserRole.ADMIN]:
        raise HTTPException(status_code=403, detail="Faculty/Admin only")

    quiz = await quiz_functions.get_quiz_by_id(db, quiz_id)
    course = await course_functions.get_course_by_id(db, quiz.course_id)
    if current_user.role == UserRole.FACULTY and course.instructor_id != current_user.id:
        raise HTTPException(status_code=403, detail="Not your course")

    # Build answer vector per submission: {submission_id: {question_id: option_id}}
    submissions = (
        db.query(QuizSubmissionModel)
        .filter(QuizSubmissionModel.quiz_id == quiz_id)
        .all()
    )
    if len(submissions) < 2:
        return {"quiz_id": quiz_id, "total_submissions": len(submissions), "flagged_pairs": [], "threshold": threshold}

    # Gather all question IDs for this quiz
    question_ids = sorted(set(
        a.question_id
        for sub in submissions
        for a in db.query(QuizSubmissionAnswer)
            .filter(QuizSubmissionAnswer.submission_id == sub.id)
            .all()
    ))

    # Build vectors
    vectors: Dict[int, List[int]] = {}  # submission_id -> [selected_option_id per question]
    student_map: Dict[int, int] = {}    # submission_id -> student_id
    for sub in submissions:
        student_map[sub.id] = sub.student_id
        answers = {
            a.question_id: a.selected_option_id
            for a in db.query(QuizSubmissionAnswer)
                .filter(QuizSubmissionAnswer.submission_id == sub.id)
                .all()
        }
        vectors[sub.id] = [answers.get(qid, 0) for qid in question_ids]

    # Compute pairwise Jaccard similarity on selected options
    sub_ids = list(vectors.keys())
    flagged_pairs = []
    for i in range(len(sub_ids)):
        for j in range(i + 1, len(sub_ids)):
            a, b = vectors[sub_ids[i]], vectors[sub_ids[j]]
            n = len(a)
            if n == 0:
                continue
            matches = sum(1 for x, y in zip(a, b) if x == y and x != 0)
            answered = sum(1 for x, y in zip(a, b) if x != 0 and y != 0)
            sim = matches / answered if answered > 0 else 0.0
            if sim >= threshold:
                flagged_pairs.append({
                    "submission_a": sub_ids[i],
                    "student_a": student_map[sub_ids[i]],
                    "submission_b": sub_ids[j],
                    "student_b": student_map[sub_ids[j]],
                    "similarity": round(sim * 100, 1),
                    "matching_answers": matches,
                    "total_compared": answered,
                })

    flagged_pairs.sort(key=lambda x: x["similarity"], reverse=True)
    return {
        "quiz_id": quiz_id,
        "total_submissions": len(submissions),
        "total_questions": len(question_ids),
        "threshold_pct": threshold * 100,
        "flagged_pairs": flagged_pairs,
    }


# ── Assessment Attempt History ─────────────────────────────────────────────────

@router.get("/history/my-attempts/")
async def get_my_assessment_history(
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
) -> List[Dict[str, Any]]:
    """
    Returns chronological attempt log for the authenticated student:
    - All quiz submissions with timestamp, score, attempt #, feedback
    - All assignment submissions with timestamp, grade, feedback
    Sorted newest first.
    """
    from app.models.quiz import Quiz, QuizSubmission as QS
    from app.models.assignment import Assignment, AssignmentSubmission as AS
    from app.models.course import Course as CourseModel

    if current_user.role != UserRole.STUDENT:
        raise HTTPException(status_code=403, detail="Students only")

    history: List[Dict[str, Any]] = []

    # Quiz submissions
    quiz_subs = (
        db.query(QS)
        .join(Quiz, QS.quiz_id == Quiz.id)
        .join(CourseModel, Quiz.course_id == CourseModel.id)
        .filter(QS.student_id == current_user.id)
        .all()
    )
    for sub in quiz_subs:
        quiz = db.query(Quiz).filter(Quiz.id == sub.quiz_id).first()
        course = db.query(CourseModel).filter(CourseModel.id == quiz.course_id).first() if quiz else None
        pct = None
        if sub.total_score is not None and quiz and quiz.total_marks:
            pct = round(float(sub.total_score) / float(quiz.total_marks) * 100, 1)
        history.append({
            "type": "quiz",
            "assessment_id": sub.quiz_id,
            "submission_id": sub.id,
            "title": quiz.title if quiz else "Unknown Quiz",
            "course_name": course.name if course else "Unknown Course",
            "course_id": quiz.course_id if quiz else None,
            "attempt_number": 1,
            "submitted_at": sub.submission_time.isoformat(),
            "score": float(sub.total_score) if sub.total_score is not None else None,
            "total_marks": float(quiz.total_marks) if quiz else None,
            "score_pct": pct,
            "graded": sub.total_score is not None,
            "feedback": sub.feedback,
        })

    # Assignment submissions
    assign_subs = (
        db.query(AS)
        .join(Assignment, AS.assignment_id == Assignment.id)
        .join(CourseModel, Assignment.course_id == CourseModel.id)
        .filter(AS.student_id == current_user.id)
        .all()
    )
    for sub in assign_subs:
        assignment = db.query(Assignment).filter(Assignment.id == sub.assignment_id).first()
        course = db.query(CourseModel).filter(CourseModel.id == assignment.course_id).first() if assignment else None
        pct = None
        if sub.grade is not None and assignment and assignment.total_marks:
            pct = round(float(sub.grade) / float(assignment.total_marks) * 100, 1)
        history.append({
            "type": "assignment",
            "assessment_id": sub.assignment_id,
            "submission_id": sub.id,
            "title": assignment.title if assignment else "Unknown Assignment",
            "course_name": course.name if course else "Unknown Course",
            "course_id": assignment.course_id if assignment else None,
            "attempt_number": 1,
            "submitted_at": sub.submission_time.isoformat(),
            "score": float(sub.grade) if sub.grade is not None else None,
            "total_marks": float(assignment.total_marks) if assignment else None,
            "score_pct": pct,
            "graded": sub.grade is not None,
            "feedback": sub.feedback,
        })

    history.sort(key=lambda x: x["submitted_at"], reverse=True)
    return history


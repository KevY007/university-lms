"""CLO (Course Learning Objective) CRUD + attainment analytics"""
from typing import Annotated, List

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from decimal import Decimal

from app.api.functions import auth as auth_functions
from app.api.functions import course as course_functions
from app.core.dependencies import get_db
from app.core.rolechecker import RoleChecker
from app.models.course_objective import CourseObjective as CLOModel, quiz_clos, assignment_clos
from app.models.quiz import Quiz, QuizSubmission
from app.models.assignment import Assignment, AssignmentSubmission
from app.models.registered_course import RegisteredCourse
from app.schemas.course_objective import (
    CourseObjective,
    CourseObjectiveCreate,
    CourseObjectiveUpdate,
    CLOLinkRequest,
    CLOAttainmentItem,
    CLOAttainmentResponse,
)
from app.core import course_access
from app.core.visibility import ensure_visible
from app.utils.constant.globals import UserRole

router = APIRouter()


def _validated_clo_ids(db: Session, clo_ids: List[int], course_id: int) -> List[int]:
    """Every CLO must exist (in the caller's institution) and belong to the same course."""
    wanted = list(dict.fromkeys(clo_ids))
    if not wanted:
        return []
    found = {
        row.id
        for row in db.query(CLOModel.id).filter(CLOModel.id.in_(wanted), CLOModel.course_id == course_id).all()
    }
    missing = [c for c in wanted if c not in found]
    if missing:
        raise HTTPException(status_code=404, detail="Learning objective not found")
    return wanted


# ── CRUD ────────────────────────────────────────────────────────────

@router.post("/courses/{course_id}/clos/", response_model=CourseObjective)
async def create_clo(
    course_id: int,
    body: CourseObjectiveCreate,
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
):
    course = await course_functions.get_course_by_id(db, course_id)
    course_access.require_course_manager(db, current_user, course, detail="Not your course")

    clo = CLOModel(course_id=course_id, code=body.code, description=body.description, weight=body.weight)
    db.add(clo)
    db.commit()
    db.refresh(clo)
    return clo


@router.get("/courses/{course_id}/clos/", response_model=List[CourseObjective])
async def list_clos(
    course_id: int,
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
):
    course = await course_functions.get_course_by_id(db, course_id)
    course_access.require_course_member(db, current_user, course)
    return db.query(CLOModel).filter(CLOModel.course_id == course_id).order_by(CLOModel.code).all()


@router.patch("/clos/{clo_id}/", response_model=CourseObjective)
async def update_clo(
    clo_id: int,
    body: CourseObjectiveUpdate,
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
):
    clo = db.query(CLOModel).filter(CLOModel.id == clo_id).first()
    if not clo:
        raise HTTPException(status_code=404, detail="CLO not found")
    course = await course_functions.get_course_by_id(db, clo.course_id)
    course_access.require_course_manager(db, current_user, course, detail="Not your course")

    for field, value in body.model_dump(exclude_none=True).items():
        setattr(clo, field, value)
    db.commit()
    db.refresh(clo)
    return clo


@router.delete("/clos/{clo_id}/")
async def delete_clo(
    clo_id: int,
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
):
    clo = db.query(CLOModel).filter(CLOModel.id == clo_id).first()
    if not clo:
        raise HTTPException(status_code=404, detail="CLO not found")
    course = await course_functions.get_course_by_id(db, clo.course_id)
    course_access.require_course_manager(db, current_user, course, detail="Not your course")

    db.delete(clo)
    db.commit()
    return {"detail": "Deleted"}


# ── Link assessments to CLOs ────────────────────────────────────────

@router.put("/quizzes/{quiz_id}/clos/")
async def set_quiz_clos(
    quiz_id: int,
    body: CLOLinkRequest,
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
):
    quiz = db.query(Quiz).filter(Quiz.id == quiz_id).first()
    if not quiz:
        raise HTTPException(status_code=404, detail="Quiz not found")
    course = await course_functions.get_course_by_id(db, quiz.course_id)
    course_access.require_course_manager(db, current_user, course, detail="Not your course")

    clo_ids = _validated_clo_ids(db, body.clo_ids, quiz.course_id)

    # Replace all links
    db.execute(quiz_clos.delete().where(
        quiz_clos.c.quiz_id == quiz_id,
        quiz_clos.c.institution_id == quiz.institution_id,
    ))
    for clo_id in clo_ids:
        db.execute(quiz_clos.insert().values(quiz_id=quiz_id, clo_id=clo_id, institution_id=quiz.institution_id))
    db.commit()
    return {"detail": "Updated", "clo_ids": body.clo_ids}


@router.get("/quizzes/{quiz_id}/clos/", response_model=List[CourseObjective])
async def get_quiz_clos(
    quiz_id: int,
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
):
    quiz = db.query(Quiz).filter(Quiz.id == quiz_id).first()
    if not quiz:
        raise HTTPException(status_code=404, detail="Quiz not found")
    course = await course_functions.get_course_by_id(db, quiz.course_id)
    course_access.require_course_member(db, current_user, course)
    ensure_visible(quiz, current_user, course, "Quiz")
    rows = db.execute(quiz_clos.select().where(
        quiz_clos.c.quiz_id == quiz_id, quiz_clos.c.institution_id == quiz.institution_id)).fetchall()
    clo_ids = [r.clo_id for r in rows]
    return db.query(CLOModel).filter(CLOModel.id.in_(clo_ids)).all()


@router.put("/assignments/{assignment_id}/clos/")
async def set_assignment_clos(
    assignment_id: int,
    body: CLOLinkRequest,
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
):
    assignment = db.query(Assignment).filter(Assignment.id == assignment_id).first()
    if not assignment:
        raise HTTPException(status_code=404, detail="Assignment not found")
    course = await course_functions.get_course_by_id(db, assignment.course_id)
    course_access.require_course_manager(db, current_user, course, detail="Not your course")

    clo_ids = _validated_clo_ids(db, body.clo_ids, assignment.course_id)

    db.execute(assignment_clos.delete().where(
        assignment_clos.c.assignment_id == assignment_id,
        assignment_clos.c.institution_id == assignment.institution_id,
    ))
    for clo_id in clo_ids:
        db.execute(assignment_clos.insert().values(
            assignment_id=assignment_id, clo_id=clo_id, institution_id=assignment.institution_id))
    db.commit()
    return {"detail": "Updated", "clo_ids": body.clo_ids}


@router.get("/assignments/{assignment_id}/clos/", response_model=List[CourseObjective])
async def get_assignment_clos(
    assignment_id: int,
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
):
    assignment = db.query(Assignment).filter(Assignment.id == assignment_id).first()
    if not assignment:
        raise HTTPException(status_code=404, detail="Assignment not found")
    course = await course_functions.get_course_by_id(db, assignment.course_id)
    course_access.require_course_member(db, current_user, course)
    ensure_visible(assignment, current_user, course, "Assignment")
    rows = db.execute(assignment_clos.select().where(
        assignment_clos.c.assignment_id == assignment_id,
        assignment_clos.c.institution_id == assignment.institution_id)).fetchall()
    clo_ids = [r.clo_id for r in rows]
    return db.query(CLOModel).filter(CLOModel.id.in_(clo_ids)).all()


# ── CLO Attainment ──────────────────────────────────────────────────

@router.get("/courses/{course_id}/clos/attainment/", response_model=CLOAttainmentResponse)
async def get_clo_attainment(
    course_id: int,
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
):
    """
    For each CLO in the course, compute attainment %:
      attainment = sum of student scores on linked assessments
                   / (number of enrolled students * total_marks of linked assessments) * 100
    """
    course = await course_functions.get_course_by_id(db, course_id)
    course_access.require_course_member(db, current_user, course)

    clos = db.query(CLOModel).filter(CLOModel.course_id == course_id).order_by(CLOModel.code).all()
    enrolled_count = db.query(RegisteredCourse).filter(RegisteredCourse.course_id == course_id).count()

    result = []
    for clo in clos:
        total_possible = 0.0
        total_earned = 0.0
        assessment_count = 0

        # Quiz contributions
        quiz_rows = db.execute(quiz_clos.select().where(
            quiz_clos.c.clo_id == clo.id, quiz_clos.c.institution_id == clo.institution_id)).fetchall()
        for row in quiz_rows:
            quiz = db.query(Quiz).filter(Quiz.id == row.quiz_id).first()
            if not quiz or quiz.status == "draft":
                continue
            assessment_count += 1
            possible = float(quiz.total_marks) * max(enrolled_count, 1)
            total_possible += possible
            earned = (
                db.query(QuizSubmission)
                .filter(QuizSubmission.quiz_id == quiz.id, QuizSubmission.total_score.isnot(None))
                .with_entities(QuizSubmission.total_score)
                .all()
            )
            total_earned += sum(float(s.total_score) for s in earned)

        # Assignment contributions
        asgn_rows = db.execute(assignment_clos.select().where(
            assignment_clos.c.clo_id == clo.id, assignment_clos.c.institution_id == clo.institution_id)).fetchall()
        for row in asgn_rows:
            assignment = db.query(Assignment).filter(Assignment.id == row.assignment_id).first()
            if not assignment or assignment.status == "draft":
                continue
            assessment_count += 1
            possible = float(assignment.total_marks) * max(enrolled_count, 1)
            total_possible += possible
            earned = (
                db.query(AssignmentSubmission)
                .filter(AssignmentSubmission.assignment_id == assignment.id, AssignmentSubmission.grade.isnot(None))
                .with_entities(AssignmentSubmission.grade)
                .all()
            )
            total_earned += sum(float(s.grade) for s in earned)

        attainment_pct = (total_earned / total_possible * 100) if total_possible > 0 else 0.0

        result.append(CLOAttainmentItem(
            clo_id=clo.id,
            code=clo.code,
            description=clo.description,
            weight=clo.weight,
            attainment_pct=round(attainment_pct, 1),
            total_marks_possible=total_possible,
            total_marks_earned=total_earned,
            assessment_count=assessment_count,
        ))

    return CLOAttainmentResponse(course_id=course_id, clos=result)

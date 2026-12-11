"""End-to-end test of the typed-document plagiarism analysis (app.api.functions.plagiarism)."""

import asyncio
from datetime import datetime, timedelta, timezone

import pytest

from app.api.functions import plagiarism
from app.models.assignment import Assignment, AssignmentSubmission
from app.models.course import Course
from app.models.course_upload import CourseUpload
from app.models.plagiarism import PlagiarismCheck
from app.models.user import User

ESSAY = (
    "Photosynthesis converts light energy into chemical energy stored in glucose. "
    "Chloroplasts capture sunlight, and chlorophyll absorbs mostly red and blue light. "
    "The light reactions produce ATP and NADPH, which power the Calvin cycle to fix carbon dioxide."
)
UNRELATED = (
    "The Treaty of Westphalia in 1648 ended the Thirty Years War and established "
    "the principle of state sovereignty that shaped modern European diplomacy."
)


def _submission(db, assignment, student, tmp_path, name, text):
    path = tmp_path / f"{name}.txt"
    path.write_text(text, encoding="utf-8")
    upload = CourseUpload(
        course_id=assignment.course_id, uploader_id=student.id, name=f"{name}.txt", location=str(path)
    )
    db.add(upload)
    db.commit()
    sub = AssignmentSubmission(
        assignment_id=assignment.id, student_id=student.id, upload_id=upload.id,
        submission_time=datetime.now(timezone.utc),
    )
    db.add(sub)
    db.commit()
    return sub


@pytest.mark.unit
def test_typed_plagiarism_flags_copies_and_ignores_unrelated(test_db, tmp_path, monkeypatch):
    monkeypatch.setattr(plagiarism, "_resolve_location", lambda loc: tmp_path / loc.rsplit("\\", 1)[-1].rsplit("/", 1)[-1])

    teacher = User(email="t@test.com", password="x", role="FACULTY")
    students = [User(email=f"s{i}@test.com", password="x", role="STUDENT") for i in range(3)]
    test_db.add_all([teacher, *students])
    test_db.commit()
    course = Course(name="Biology", instructor_id=teacher.id)
    test_db.add(course)
    test_db.commit()
    assignment = Assignment(
        course_id=course.id, created_by_id=teacher.id, title="Essay",
        deadline=datetime.now(timezone.utc) + timedelta(days=7), requires_typed_plagiarism=True,
    )
    test_db.add(assignment)
    test_db.commit()

    original = _submission(test_db, assignment, students[0], tmp_path, "original", ESSAY)
    copy = _submission(test_db, assignment, students[1], tmp_path, "copy", ESSAY)
    other = _submission(test_db, assignment, students[2], tmp_path, "other", UNRELATED)

    asyncio.run(plagiarism.run_text_plagiarism_analysis(copy.id, test_db))

    test_db.refresh(copy)
    assert copy.forensic_analysis_completed is True
    assert copy.forensic_progress == 100
    assert copy.ocr_status == "completed"
    assert "Photosynthesis" in copy.ocr_text

    checks = {c.matched_submission_ids: c for c in test_db.query(PlagiarismCheck).filter_by(submission_id=copy.id)}
    assert len(checks) == 2
    vs_original = checks[f"[{original.id}]"]
    vs_other = checks[f"[{other.id}]"]
    assert vs_original.flagged is True and float(vs_original.similarity_score) > 99
    assert vs_other.flagged is False and float(vs_other.similarity_score) < 30


@pytest.mark.unit
def test_typed_plagiarism_skipped_when_not_required(test_db, tmp_path, monkeypatch):
    monkeypatch.setattr(plagiarism, "_resolve_location", lambda loc: tmp_path / "x.txt")
    teacher = User(email="t2@test.com", password="x", role="FACULTY")
    student = User(email="s9@test.com", password="x", role="STUDENT")
    test_db.add_all([teacher, student])
    test_db.commit()
    course = Course(name="Chem", instructor_id=teacher.id)
    test_db.add(course)
    test_db.commit()
    assignment = Assignment(
        course_id=course.id, created_by_id=teacher.id, title="Lab",
        deadline=datetime.now(timezone.utc) + timedelta(days=1), requires_typed_plagiarism=False,
    )
    test_db.add(assignment)
    test_db.commit()
    sub = _submission(test_db, assignment, student, tmp_path, "solo", ESSAY)

    asyncio.run(plagiarism.run_text_plagiarism_analysis(sub.id, test_db))

    test_db.refresh(sub)
    assert sub.ocr_text is None
    assert sub.ocr_status == "pending"
    assert test_db.query(PlagiarismCheck).count() == 0

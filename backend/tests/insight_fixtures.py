"""Hand-built data with known numbers, for the analytics / search / notification tests."""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

from app.models.announcement import Announcement
from app.models.assignment import Assignment, AssignmentSubmission
from app.models.audit_log import AuditLog
from app.models.chat import ChatMessage, ChatSession
from app.models.course import Course, CourseSchedule
from app.models.course_upload import CourseUpload
from app.models.institution import AiUsage
from app.models.plagiarism import PlagiarismCheck
from app.models.quiz import Quiz, QuizOption, QuizQuestion, QuizSubmission, QuizSubmissionAnswer
from app.models.registered_course import RegisteredCourse
from app.models.room import Room
from app.models.semester_config import SemesterConfig
from app.utils.constant.globals import UserRole

NOW = lambda: datetime.now(timezone.utc)  # noqa: E731


def build_school(env, institution_id: int, tag: str) -> SimpleNamespace:
    """One course, five students and a teacher with:

    * assignment A1 (published, 100 marks, past due, 4 submissions: 80, 60, 40, ungraded; one late; one plagiarism flag)
    * assignment A2 (published, 50 marks, past due, 2 submissions: 45, 20)
    * assignment A3 (DRAFT; must never be counted)
    * quiz Q1 (published, 4 marks, 4 attempts: 4, 3, 1, 0; question 1 is the hardest)
    * announcement, material, room + schedule, tutor chat (2 answered with sources, 1 not)
    """
    now = NOW()
    ids = SimpleNamespace(tag=tag, institution_id=institution_id)
    ids.admin_email = f"{tag}-admin@ins.test"
    ids.teacher_email = f"{tag}-teacher@ins.test"
    ids.other_teacher_email = f"{tag}-teacher2@ins.test"
    ids.admin_id = env.add_user(institution_id, ids.admin_email, "ADMIN", first_name="Ada", last_name="Admin")
    ids.teacher_id = env.add_user(institution_id, ids.teacher_email, "FACULTY", first_name="Tess", last_name="Teacher")
    ids.other_teacher_id = env.add_user(institution_id, ids.other_teacher_email, "FACULTY", first_name="Otto", last_name="Other")
    names = ["Sam", "Mia", "Leo", "Ivy", "Raj"]
    ids.student_emails = [f"{tag}-s{i}@ins.test" for i in range(5)]
    ids.student_ids = [
        env.add_user(institution_id, e, "STUDENT", first_name=names[i], last_name="Learner") for i, e in enumerate(ids.student_emails)
    ]

    db = env.tenant_db(institution_id)
    db.add(SemesterConfig(current_semester="Fall", current_year=2026))
    room = Room(name=f"{tag}-R1", capacity=30, room_type="classroom")
    db.add(room)
    db.flush()
    course = Course(name=f"{tag} Chemistry", instructor_id=ids.teacher_id, semester="Fall", year=2026, max_seats=10)
    db.add(course)
    db.flush()
    # Mon 09:00-11:00 (2h) + Wed 10:00-11:30 (1.5h) in room R1
    db.add_all([
        CourseSchedule(course_id=course.id, day="Mon", schedule_time="09:00-11:00", room_id=room.id, room_number=room.name),
        CourseSchedule(course_id=course.id, day="Wed", schedule_time="10:00-11:30", room_id=room.id, room_number=room.name),
    ])
    for sid in ids.student_ids:
        db.add(RegisteredCourse(user_id=sid, course_id=course.id, created_at=now - timedelta(days=3)))
    material = CourseUpload(course_id=course.id, uploader_id=ids.teacher_id, name=f"{tag} Atomic Structure.pdf", location=f"missing/{tag}.pdf", is_course_material=True)
    staff_only = CourseUpload(course_id=course.id, uploader_id=ids.teacher_id, name=f"{tag} Marking scheme.pdf", location=f"missing/{tag}-ms.pdf", is_course_material=True, access_role=UserRole.FACULTY)
    sub_file = CourseUpload(course_id=course.id, uploader_id=ids.student_ids[0], name=f"{tag}-work.txt", location=f"missing/{tag}-w.txt")
    db.add_all([material, staff_only, sub_file])
    db.flush()

    deadline = now - timedelta(days=5)
    a1 = Assignment(course_id=course.id, created_by_id=ids.teacher_id, title=f"{tag} Lab report", deadline=deadline, total_marks=100, status="published", requires_typed_plagiarism=True)
    a2 = Assignment(course_id=course.id, created_by_id=ids.teacher_id, title=f"{tag} Worksheet", deadline=deadline, total_marks=50, status="published")
    a3 = Assignment(course_id=course.id, created_by_id=ids.teacher_id, title=f"{tag} DRAFT assignment", deadline=now + timedelta(days=9), total_marks=10, status="draft")
    upcoming = Assignment(course_id=course.id, created_by_id=ids.teacher_id, title=f"{tag} Next essay", deadline=now + timedelta(days=2), total_marks=20, status="published")
    db.add_all([a1, a2, a3, upcoming])
    db.flush()
    graded_at = now - timedelta(days=3)

    def sub(a, student_id, grade, late=False, graded=True):
        s = AssignmentSubmission(
            assignment_id=a.id, student_id=student_id, upload_id=sub_file.id,
            submission_time=(a.deadline + timedelta(hours=5)) if late else (a.deadline - timedelta(days=1)),
            grade=grade, graded_at=(graded_at if grade is not None and graded else None),
        )
        db.add(s)
        db.flush()
        return s

    s0 = sub(a1, ids.student_ids[0], 80)
    s1 = sub(a1, ids.student_ids[1], 60, late=True)
    s2 = sub(a1, ids.student_ids[2], 40)
    sub(a1, ids.student_ids[3], None)                       # ungraded
    sub(a2, ids.student_ids[0], 45)
    sub(a2, ids.student_ids[1], 20)
    db.add(PlagiarismCheck(submission_id=s2.id, check_type="tfidf", similarity_score=88, flagged=True))
    db.add(PlagiarismCheck(submission_id=s0.id, check_type="tfidf", similarity_score=12, flagged=False))

    quiz = Quiz(course_id=course.id, created_by_id=ids.teacher_id, title=f"{tag} Atoms quiz", deadline=deadline, total_marks=4, status="published")
    draft_quiz = Quiz(course_id=course.id, created_by_id=ids.teacher_id, title=f"{tag} DRAFT quiz", deadline=now + timedelta(days=9), total_marks=4, status="draft")
    db.add_all([quiz, draft_quiz])
    db.flush()
    questions = []
    for i in range(4):
        q = QuizQuestion(quiz_id=quiz.id, question_text=f"{tag} Question {i + 1}", marks=1, order=i)
        db.add(q)
        db.flush()
        right = QuizOption(question_id=q.id, option_text="right", is_correct=True, order=0)
        wrong = QuizOption(question_id=q.id, option_text="wrong", is_correct=False, order=1)
        db.add_all([right, wrong])
        db.flush()
        questions.append((q, right, wrong))
    # four attempts scoring 4, 3, 1, 0. Correctness per question (rows = students):
    # q1 50%, q2 75%, q3 50%, q4 25% (the hardest)
    matrix = {0: [True, True, True, True], 1: [True, True, True, False], 2: [False, True, False, False], 3: [False, False, False, False]}
    for k in range(4):
        total = sum(matrix[k])
        qs = QuizSubmission(quiz_id=quiz.id, student_id=ids.student_ids[k], submission_time=deadline - timedelta(hours=k + 2), total_score=total)
        db.add(qs)
        db.flush()
        for i, (q, right, wrong) in enumerate(questions):
            correct = matrix[k][i]
            db.add(QuizSubmissionAnswer(submission_id=qs.id, question_id=q.id, selected_option_id=(right.id if correct else wrong.id), is_correct=correct, marks_earned=1 if correct else 0))
    ann = Announcement(course_id=course.id, author_id=ids.teacher_id, title=f"{tag} Lab coats needed", body="Bring goggles to Monday's session", created_at=now - timedelta(hours=5))
    db.add(ann)

    chat_owner = ids.student_ids[0]
    cs = ChatSession(course_id=course.id, user_id=chat_owner, title="electrons")
    db.add(cs)
    db.flush()
    cited = json.dumps([{"ref": 1, "upload_id": material.id, "file_name": "Atomic Structure.pdf", "page": 1, "snippet": "x"}])
    db.add_all([
        ChatMessage(session_id=cs.id, role="user", content="How many electrons fit in shell two?"),
        ChatMessage(session_id=cs.id, role="assistant", content="Eight [1]", sources=cited),
        ChatMessage(session_id=cs.id, role="user", content="Who won the World Cup in 2010?"),
        ChatMessage(session_id=cs.id, role="assistant", content="That is not in the course material."),
        ChatMessage(session_id=cs.id, role="user", content="who won the world cup in 2010?"),
        ChatMessage(session_id=cs.id, role="assistant", content="That is not in the course material."),
    ])
    # activity: student 0..2 active recently, student 3 long ago, student 4 never
    for k, days in [(0, 1), (1, 2), (2, 4)]:
        db.add(AuditLog(user_id=ids.student_ids[k], user_email=ids.student_emails[k], user_role="Student", action="LOGIN", created_at=now - timedelta(days=days)))
        db.add(AuditLog(user_id=ids.student_ids[k], user_email=ids.student_emails[k], user_role="Student", action="SESSION", course_id=course.id, created_at=now - timedelta(days=days)))
    db.add(AuditLog(user_id=ids.student_ids[3], user_email=ids.student_emails[3], user_role="Student", action="LOGIN", created_at=now - timedelta(days=40)))
    db.add(AuditLog(user_id=ids.teacher_id, user_email=ids.teacher_email, user_role="Faculty", action="LOGIN", created_at=now - timedelta(days=1)))
    db.add_all([AiUsage(user_id=ids.teacher_id, task="quiz", model="x", created_at=now - timedelta(minutes=5)),
                AiUsage(user_id=ids.teacher_id, task="chat", model="x", created_at=now - timedelta(minutes=4)),
                AiUsage(user_id=ids.student_ids[0], task="chat", model="x", created_at=now - timedelta(days=3))])
    db.commit()
    ids.course_id, ids.room_id = course.id, room.id
    ids.a1_id, ids.a2_id, ids.draft_assignment_id, ids.upcoming_id = a1.id, a2.id, a3.id, upcoming.id
    ids.quiz_id, ids.draft_quiz_id, ids.announcement_id, ids.material_id = quiz.id, draft_quiz.id, ann.id, material.id
    db.close()
    return ids

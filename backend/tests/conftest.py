"""Shared test fixtures and configuration."""

from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient
from passlib.context import CryptContext
from sqlalchemy import create_engine, StaticPool
from sqlalchemy.orm import sessionmaker

from app.core.database import Base
from app.core.dependencies import get_db
from app.main import app

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


@pytest.fixture(autouse=True)
def _reset_ai_state():
    """Clear in-memory LLM cooldowns and AI throttles between tests."""
    from app.core import llm, throttle
    llm.reset_state()
    throttle.reset()
    yield
    llm.reset_state()
    throttle.reset()


@pytest.fixture
def test_db():
    """Create in-memory SQLite database for testing."""
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    TestingSessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    Base.metadata.create_all(bind=engine)

    db = TestingSessionLocal()
    # Legacy tests run inside one default institution (id 1); rows created directly on this
    # session are stamped with it. Multi-institution tests use the `mt_*` fixtures instead.
    from app.models.institution import Institution
    db.add(Institution(id=1, name="Default Institution", slug="default"))
    db.commit()
    db.info["default_tenant"] = 1
    # log_audit() opens its own session; keep it on the test database, not the real one.
    import app.core.database as database_module
    original_session_local = database_module.SessionLocal
    database_module.SessionLocal = TestingSessionLocal
    try:
        yield db
    finally:
        database_module.SessionLocal = original_session_local
        db.close()
        Base.metadata.drop_all(bind=engine)


@pytest.fixture
def client(test_db):
    """FastAPI test client with test database."""
    def override_get_db():
        try:
            yield test_db
        finally:
            pass

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


@pytest.fixture
def auth_headers(client, test_db):
    """Get authentication headers for a test user."""
    from app.models.user import User

    user = User(
        email="test@test.com",
        password=pwd_context.hash("testpass123"),
        role="STUDENT"
    )
    test_db.add(user)
    test_db.commit()
    test_db.refresh(user)

    response = client.post("/auth/login", data={
        "username": "test@test.com",
        "password": "testpass123"
    })
    token = response.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


# ── multi-institution fixtures ────────────────────────────────────────────────

@pytest.fixture(autouse=True)
def _no_ip_limits(monkeypatch):
    """Per-IP limits on login/signup are unit-tested explicitly; keep them off elsewhere."""
    monkeypatch.setenv("IP_LIMITS_DISABLED", "1")


@pytest.fixture
def mt(tmp_path, monkeypatch):
    """Two-or-more-institution environment on a file-backed SQLite database.

    Unlike ``client``/``test_db`` (one shared session, one institution), every request gets its
    own fail-closed session exactly like production, so isolation bugs cannot hide behind a
    shared session. Use ``mt.new_institution()`` / ``mt.world(inst)`` / ``mt.login(email)``.
    """
    from types import SimpleNamespace

    from app.core.tenancy import deny_all, set_tenant
    from app.models.institution import Institution

    engine = create_engine(
        f"sqlite:///{tmp_path / 'mt.db'}", connect_args={"check_same_thread": False}
    )
    Base.metadata.create_all(bind=engine)
    Session = sessionmaker(bind=engine, autoflush=False, autocommit=False)

    import app.core.database as database_module

    monkeypatch.setattr(database_module, "SessionLocal", Session)

    def override_get_db():
        db = Session()
        deny_all(db)
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    client = TestClient(app)

    env = SimpleNamespace(Session=Session, client=client, engine=engine, password="Passw0rd!")
    counter = {"n": 0}

    def tenant_db(institution_id):
        db = Session()
        set_tenant(db, institution_id)
        return db

    def new_institution(name=None, slug=None, **kw):
        counter["n"] += 1
        db = Session()
        inst = Institution(name=name or f"Inst {counter['n']}", slug=slug or f"inst-{counter['n']}", **kw)
        db.add(inst)
        db.commit()
        iid = inst.id
        db.close()
        return iid

    def add_user(institution_id, email, role="STUDENT", password=None, **kw):
        from app.models.user import User

        db = Session()
        u = User(
            institution_id=institution_id,
            email=email,
            password=pwd_context.hash(password or env.password),
            role=role,
            first_name=kw.pop("first_name", email.split("@")[0]),
            last_name=kw.pop("last_name", "Tester"),
            **kw,
        )
        db.add(u)
        db.commit()
        uid = u.id
        db.close()
        return uid

    def login(email, password=None, expect=200):
        r = client.post("/auth/login", data={"username": email, "password": password or env.password})
        assert r.status_code == expect, r.text
        return {"Authorization": f"Bearer {r.json()['access_token']}"} if expect == 200 else r

    env.tenant_db = tenant_db
    env.new_institution = new_institution
    env.add_user = add_user
    env.login = login
    env.world = lambda inst_id, label=None: _build_world(env, inst_id, label or f"i{inst_id}")
    yield env
    app.dependency_overrides.clear()
    engine.dispose()


def _build_world(env, institution_id, label):
    """One institution's worth of data in every tenant table. Names carry ``zz-<label>``."""
    from datetime import date, timedelta

    from app.models.announcement import Announcement
    from app.models.assignment import Assignment, AssignmentSubmission
    from app.models.audit_log import AuditLog
    from app.models.chat import ChatMessage, ChatSession
    from app.models.chatroom import ChatRoomMessage, ChatRoomPoll
    from app.models.course import Course, CourseSchedule
    from app.models.course_objective import CourseObjective
    from app.models.course_upload import CourseUpload
    from app.models.lecture_feedback import LectureFeedback
    from app.models.media_comment import MediaComment
    from app.models.plagiarism import PlagiarismCheck
    from app.models.quiz import Quiz, QuizOption, QuizQuestion, QuizSubmission
    from app.models.registered_course import RegisteredCourse
    from app.models.room import Room
    from app.models.teacher_review import TeacherReview
    from app.models.weekly_feedback import WeeklyCourseFeedback
    from app.models.weekly_roadmap import WeeklyRoadmap
    from app.models.semester_config import SemesterConfig

    mark = f"zz-{label}"
    w = {"label": label, "mark": mark, "institution_id": institution_id}
    w["admin_email"] = f"{mark}-admin@mt.test"
    w["teacher_email"] = f"{mark}-teacher@mt.test"
    w["student_email"] = f"{mark}-student@mt.test"
    w["admin_id"] = env.add_user(institution_id, w["admin_email"], "ADMIN")
    w["teacher_id"] = env.add_user(institution_id, w["teacher_email"], "FACULTY")
    w["student_id"] = env.add_user(institution_id, w["student_email"], "STUDENT")

    db = env.tenant_db(institution_id)
    now = datetime.now(timezone.utc)
    soon = now + timedelta(days=7)

    db.add(SemesterConfig(current_semester="Fall", current_year=2026))
    room = Room(name=f"{mark}-room", building="Main")
    db.add(room)
    db.flush()
    course = Course(name=f"{mark}-course", instructor_id=w["teacher_id"], semester="Fall", year=2026, max_seats=10)
    db.add(course)
    db.flush()
    db.add(CourseSchedule(course_id=course.id, day="Mon", schedule_time="09:00-10:00", room_id=room.id, room_number=room.name))
    reg = RegisteredCourse(user_id=w["student_id"], course_id=course.id)
    db.add(reg)
    upload = CourseUpload(course_id=course.id, uploader_id=w["teacher_id"], name=f"{mark}-notes.pdf", location=f"missing/{mark}.pdf", is_course_material=True)
    sub_upload = CourseUpload(course_id=course.id, uploader_id=w["student_id"], name=f"{mark}-work.txt", location=f"missing/{mark}-work.txt")
    db.add_all([upload, sub_upload])
    db.flush()
    asg = Assignment(course_id=course.id, created_by_id=w["teacher_id"], title=f"{mark}-assignment", deadline=soon, status="published")
    db.add(asg)
    db.flush()
    sub = AssignmentSubmission(assignment_id=asg.id, student_id=w["student_id"], upload_id=sub_upload.id, submission_time=now)
    db.add(sub)
    db.flush()
    db.add(PlagiarismCheck(submission_id=sub.id, check_type="tfidf", similarity_score=12))
    quiz = Quiz(course_id=course.id, created_by_id=w["teacher_id"], title=f"{mark}-quiz", deadline=soon, status="published")
    db.add(quiz)
    db.flush()
    q = QuizQuestion(quiz_id=quiz.id, question_text=f"{mark}-question")
    db.add(q)
    db.flush()
    opt = QuizOption(question_id=q.id, option_text=f"{mark}-option", is_correct=True)
    db.add(opt)
    qsub = QuizSubmission(quiz_id=quiz.id, student_id=w["student_id"], submission_time=now)
    db.add(qsub)
    chat = ChatSession(course_id=course.id, user_id=w["student_id"], title=f"{mark}-chat")
    db.add(chat)
    db.flush()
    db.add(ChatMessage(session_id=chat.id, role="user", content=f"{mark}-message"))
    rm_msg = ChatRoomMessage(course_id=course.id, sender_id=w["student_id"], sender_email=w["student_email"], sender_role="Student", content=f"{mark}-room-message")
    db.add(rm_msg)
    poll = ChatRoomPoll(course_id=course.id, created_by_id=w["teacher_id"], question=f"{mark}-poll", options=[{"id": 1, "text": "a"}])
    db.add(poll)
    ann = Announcement(course_id=course.id, author_id=w["teacher_id"], title=f"{mark}-announcement", body="body")
    db.add(ann)
    roadmap = WeeklyRoadmap(course_id=course.id, week_number=1, topic=f"{mark}-topic")
    db.add(roadmap)
    clo = CourseObjective(course_id=course.id, code="CLO-1", description=f"{mark}-clo")
    db.add(clo)
    comment = MediaComment(upload_id=upload.id, author_id=w["student_id"], content=f"{mark}-comment")
    db.add(comment)
    review = TeacherReview(teacher_id=w["teacher_id"], reviewer_id=w["student_id"], course_id=course.id, semester="Fall", year=2026,
                         rating_overall=4, rating_clarity=4, rating_knowledge=4, rating_engagement=4, rating_support=4,
                         rating_communication=4, rating_practical=4, review_text=f"{mark}-review")
    db.add(review)
    db.add(LectureFeedback(upload_id=upload.id, course_id=course.id, student_id=w["student_id"], rating_overall=4,
                           rating_clarity=4, rating_pace=3, rating_usefulness=4, feedback_text=f"{mark}-lecture-fb"))
    db.add(WeeklyCourseFeedback(course_id=course.id, student_id=w["student_id"], week_start=date(2026, 9, 7), rating_overall=4,
                                rating_clarity=4, rating_engagement=4, rating_pace=3, feedback_text=f"{mark}-weekly-fb"))
    db.add(AuditLog(user_id=w["admin_id"], user_email=w["admin_email"], user_role="Admin", action="CREATE", resource_name=f"{mark}-audit"))
    db.commit()
    w.update(
        room_id=room.id, course_id=course.id, upload_id=upload.id, sub_upload_id=sub_upload.id,
        assignment_id=asg.id, submission_id=sub.id, quiz_id=quiz.id, question_id=q.id, option_id=opt.id,
        quiz_submission_id=qsub.id, chat_session_id=chat.id, announcement_id=ann.id, clo_id=clo.id,
        comment_id=comment.id, registration_id=reg.id, message_id=rm_msg.id, poll_id=poll.id,
        week_id=roadmap.id, review_id=review.id,
    )
    db.close()
    return w

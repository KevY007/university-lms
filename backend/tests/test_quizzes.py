"""Quiz endpoint tests."""

from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest


@pytest.fixture
def admin_user(test_db):
    """Create an admin user."""
    from app.models.user import User
    from app.utils.constant.globals import UserRole
    from passlib.context import CryptContext

    pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
    user = User(
        email="admin@test.com",
        password=pwd_context.hash("admin123"),
        role=UserRole.ADMIN
    )
    test_db.add(user)
    test_db.commit()
    test_db.refresh(user)
    return user


@pytest.fixture
def faculty_user(test_db):
    """Create a faculty user."""
    from app.models.user import User
    from app.utils.constant.globals import UserRole
    from passlib.context import CryptContext

    pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
    user = User(
        email="faculty@test.com",
        password=pwd_context.hash("faculty123"),
        role=UserRole.FACULTY
    )
    test_db.add(user)
    test_db.commit()
    test_db.refresh(user)
    return user


@pytest.fixture
def student_user(test_db):
    """Create a student user."""
    from app.models.user import User
    from app.utils.constant.globals import UserRole
    from passlib.context import CryptContext

    pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
    user = User(
        email="student@test.com",
        password=pwd_context.hash("student123"),
        role=UserRole.STUDENT
    )
    test_db.add(user)
    test_db.commit()
    test_db.refresh(user)
    return user


@pytest.fixture
def test_course(test_db, faculty_user):
    """Create a test course."""
    from app.models.course import Course

    course = Course(
        name="Test Course",
        instructor_id=faculty_user.id
    )
    test_db.add(course)
    test_db.commit()
    test_db.refresh(course)
    return course


@pytest.fixture
def admin_headers(client, admin_user):
    """Get authentication headers for admin user."""
    response = client.post("/auth/login", data={
        "username": "admin@test.com",
        "password": "admin123"
    })
    token = response.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def faculty_headers(client, faculty_user):
    """Get authentication headers for faculty user."""
    response = client.post("/auth/login", data={
        "username": "faculty@test.com",
        "password": "faculty123"
    })
    token = response.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def student_headers(client, student_user):
    """Get authentication headers for student user."""
    response = client.post("/auth/login", data={
        "username": "student@test.com",
        "password": "student123"
    })
    token = response.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def sample_quiz_data(test_course):
    """Sample quiz data for testing."""
    deadline = datetime.now(timezone.utc) + timedelta(days=7)
    return {
        "course_id": test_course.id,
        "title": "Test Quiz",
        "description": "This is a test quiz",
        "deadline": deadline.isoformat(),
        "lock_after_deadline": True,
        "total_marks": 10.0,
        "time_limit_minutes": 30,
        "questions": [
            {
                "question_text": "What is 2 + 2?",
                "marks": 5.0,
                "order": 0,
                "options": [
                    {"option_text": "3", "is_correct": False, "order": 0},
                    {"option_text": "4", "is_correct": True, "order": 1},
                    {"option_text": "5", "is_correct": False, "order": 2}
                ]
            },
            {
                "question_text": "What is the capital of France?",
                "marks": 5.0,
                "order": 1,
                "options": [
                    {"option_text": "London", "is_correct": False, "order": 0},
                    {"option_text": "Paris", "is_correct": True, "order": 1},
                    {"option_text": "Berlin", "is_correct": False, "order": 2}
                ]
            }
        ]
    }


@pytest.fixture
def student_enrollment(test_db, student_user, test_course):
    """Enroll student_user in test_course so they can submit quizzes."""
    from app.models.registered_course import RegisteredCourse
    rc = RegisteredCourse(user_id=student_user.id, course_id=test_course.id)
    test_db.add(rc)
    test_db.commit()
    return rc


# Quiz Creation Tests
@pytest.mark.unit
def test_create_quiz_as_faculty(client, test_db, faculty_user, faculty_headers, sample_quiz_data):
    """Test quiz creation by faculty for their own course."""
    response = client.post("/quizzes/", headers=faculty_headers, json=sample_quiz_data)

    assert response.status_code == 200
    data = response.json()
    assert data["title"] == "Test Quiz"
    assert data["course_id"] == sample_quiz_data["course_id"]
    assert data["total_marks"] == "10.00"
    assert data["time_limit_minutes"] == 30


@pytest.mark.unit
def test_create_quiz_as_admin(client, test_db, admin_user, admin_headers, sample_quiz_data):
    """Test quiz creation by admin."""
    response = client.post("/quizzes/", headers=admin_headers, json=sample_quiz_data)

    assert response.status_code == 200
    data = response.json()
    assert data["title"] == "Test Quiz"


@pytest.mark.unit
def test_create_quiz_as_student_fails(client, test_db, student_user, student_headers, sample_quiz_data):
    """Test that students cannot create quizzes."""
    response = client.post("/quizzes/", headers=student_headers, json=sample_quiz_data)

    assert response.status_code == 403


@pytest.mark.unit
def test_create_quiz_for_other_faculty_course_fails(client, test_db, sample_quiz_data):
    """Test that faculty cannot create quizzes for other faculty's courses."""
    from app.models.user import User
    from app.models.course import Course
    from app.utils.constant.globals import UserRole
    from passlib.context import CryptContext

    pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

    # Create another faculty user
    other_faculty = User(
        email="otherfaculty@test.com",
        password=pwd_context.hash("faculty123"),
        role=UserRole.FACULTY
    )
    test_db.add(other_faculty)
    test_db.commit()

    # Login as other faculty
    response = client.post("/auth/login", data={
        "username": "otherfaculty@test.com",
        "password": "faculty123"
    })
    other_faculty_headers = {"Authorization": f"Bearer {response.json()['access_token']}"}

    # Try to create quiz for first faculty's course
    response = client.post("/quizzes/", headers=other_faculty_headers, json=sample_quiz_data)

    assert response.status_code == 403


# Quiz Retrieval Tests
@pytest.mark.unit
def test_get_quizzes_by_course(client, test_db, faculty_user, faculty_headers, test_course):
    """Test getting all quizzes for a course."""
    from app.models.quiz import Quiz, QuizQuestion, QuizOption

    # Create a quiz
    quiz = Quiz(
        course_id=test_course.id,
        created_by_id=faculty_user.id,
        title="Test Quiz",
        deadline=datetime.now(timezone.utc) + timedelta(days=7),
        total_marks=Decimal("10.00")
    )
    test_db.add(quiz)
    test_db.commit()
    test_db.refresh(quiz)

    # Add questions
    question = QuizQuestion(
        quiz_id=quiz.id,
        question_text="Test question?",
        marks=Decimal("10.00"),
        order=0
    )
    test_db.add(question)
    test_db.commit()
    test_db.refresh(question)

    # Add options
    option = QuizOption(
        question_id=question.id,
        option_text="Test option",
        is_correct=True,
        order=0
    )
    test_db.add(option)
    test_db.commit()

    response = client.get(f"/quizzes/course/{test_course.id}/", headers=faculty_headers)

    assert response.status_code == 200
    data = response.json()
    assert len(data) > 0
    assert data[0]["title"] == "Test Quiz"


@pytest.mark.unit
def test_get_quiz_by_id(client, test_db, faculty_user, faculty_headers, test_course):
    """Test getting a specific quiz by ID."""
    from app.models.quiz import Quiz, QuizQuestion, QuizOption

    # Create a quiz
    quiz = Quiz(
        course_id=test_course.id,
        created_by_id=faculty_user.id,
        title="Test Quiz",
        deadline=datetime.now(timezone.utc) + timedelta(days=7),
        total_marks=Decimal("10.00")
    )
    test_db.add(quiz)
    test_db.commit()
    test_db.refresh(quiz)

    # Add question and option
    question = QuizQuestion(
        quiz_id=quiz.id,
        question_text="Test question?",
        marks=Decimal("10.00"),
        order=0
    )
    test_db.add(question)
    test_db.commit()
    test_db.refresh(question)

    option = QuizOption(
        question_id=question.id,
        option_text="Test option",
        is_correct=True,
        order=0
    )
    test_db.add(option)
    test_db.commit()

    response = client.get(f"/quizzes/{quiz.id}/", headers=faculty_headers)

    assert response.status_code == 200
    data = response.json()
    assert data["title"] == "Test Quiz"
    assert len(data["questions"]) > 0


@pytest.mark.unit
def test_student_cannot_see_correct_answers(client, test_db, faculty_user, student_user, student_headers, test_course, student_enrollment):
    """Test that students cannot see correct answers in quiz questions."""
    from app.models.quiz import Quiz, QuizQuestion, QuizOption

    # Create a quiz
    quiz = Quiz(
        course_id=test_course.id,
        created_by_id=faculty_user.id,
        title="Test Quiz",
        deadline=datetime.now(timezone.utc) + timedelta(days=7),
        total_marks=Decimal("10.00")
    )
    test_db.add(quiz)
    test_db.commit()
    test_db.refresh(quiz)

    # Add question and options
    question = QuizQuestion(
        quiz_id=quiz.id,
        question_text="Test question?",
        marks=Decimal("10.00"),
        order=0
    )
    test_db.add(question)
    test_db.commit()
    test_db.refresh(question)

    option1 = QuizOption(
        question_id=question.id,
        option_text="Wrong answer",
        is_correct=False,
        order=0
    )
    option2 = QuizOption(
        question_id=question.id,
        option_text="Correct answer",
        is_correct=True,
        order=1
    )
    test_db.add_all([option1, option2])
    test_db.commit()

    # Student requests quiz with correct answers
    response = client.get(
        f"/quizzes/{quiz.id}/",
        headers=student_headers,
        params={"include_correct_answers": True}
    )

    assert response.status_code == 200
    data = response.json()
    # Verify that is_correct is None (hidden) for students
    for question in data["questions"]:
        for option in question["options"]:
            assert option["is_correct"] is None


# Quiz Update Tests
@pytest.mark.unit
def test_update_quiz_as_faculty(client, test_db, faculty_user, faculty_headers, test_course):
    """Test quiz update by faculty."""
    from app.models.quiz import Quiz

    quiz = Quiz(
        course_id=test_course.id,
        created_by_id=faculty_user.id,
        title="Original Title",
        deadline=datetime.now(timezone.utc) + timedelta(days=7),
        total_marks=Decimal("10.00")
    )
    test_db.add(quiz)
    test_db.commit()
    test_db.refresh(quiz)

    update_data = {
        "title": "Updated Title",
        "total_marks": 20.0
    }

    response = client.patch(f"/quizzes/{quiz.id}/", headers=faculty_headers, json=update_data)

    assert response.status_code == 200
    data = response.json()
    assert data["title"] == "Updated Title"
    assert data["total_marks"] == "20.00"


@pytest.mark.unit
def test_update_quiz_wrong_faculty_fails(client, test_db, test_course):
    """Test that faculty cannot update quizzes for other faculty's courses."""
    from app.models.user import User
    from app.models.quiz import Quiz
    from app.utils.constant.globals import UserRole
    from passlib.context import CryptContext

    pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

    # Create two faculty users
    faculty1 = User(
        email="faculty1@test.com",
        password=pwd_context.hash("faculty123"),
        role=UserRole.FACULTY
    )
    faculty2 = User(
        email="faculty2@test.com",
        password=pwd_context.hash("faculty123"),
        role=UserRole.FACULTY
    )
    test_db.add_all([faculty1, faculty2])
    test_db.commit()

    # Create quiz by faculty1
    quiz = Quiz(
        course_id=test_course.id,
        created_by_id=faculty1.id,
        title="Original Title",
        deadline=datetime.now(timezone.utc) + timedelta(days=7),
        total_marks=Decimal("10.00")
    )
    test_db.add(quiz)
    test_db.commit()
    test_db.refresh(quiz)

    # Login as faculty2
    response = client.post("/auth/login", data={
        "username": "faculty2@test.com",
        "password": "faculty123"
    })
    faculty2_headers = {"Authorization": f"Bearer {response.json()['access_token']}"}

    # Try to update quiz
    update_data = {"title": "Updated Title"}
    response = client.patch(f"/quizzes/{quiz.id}/", headers=faculty2_headers, json=update_data)

    assert response.status_code == 403


# Quiz Deletion Tests
@pytest.mark.unit
def test_delete_quiz_as_faculty(client, test_db, faculty_user, faculty_headers, test_course):
    """Test quiz deletion by faculty."""
    from app.models.quiz import Quiz

    quiz = Quiz(
        course_id=test_course.id,
        created_by_id=faculty_user.id,
        title="To Delete",
        deadline=datetime.now(timezone.utc) + timedelta(days=7),
        total_marks=Decimal("10.00")
    )
    test_db.add(quiz)
    test_db.commit()
    test_db.refresh(quiz)

    response = client.delete(f"/quizzes/{quiz.id}/", headers=faculty_headers)

    assert response.status_code == 200


@pytest.mark.unit
def test_delete_quiz_as_student_fails(client, test_db, faculty_user, student_headers, test_course):
    """Test that students cannot delete quizzes."""
    from app.models.quiz import Quiz

    quiz = Quiz(
        course_id=test_course.id,
        created_by_id=faculty_user.id,
        title="To Delete",
        deadline=datetime.now(timezone.utc) + timedelta(days=7),
        total_marks=Decimal("10.00")
    )
    test_db.add(quiz)
    test_db.commit()
    test_db.refresh(quiz)

    response = client.delete(f"/quizzes/{quiz.id}/", headers=student_headers)

    assert response.status_code == 403


# Quiz Submission Tests
@pytest.mark.unit
def test_create_quiz_submission_as_student(client, test_db, faculty_user, student_user, student_headers, test_course, student_enrollment):
    """Test quiz submission by student."""
    from app.models.quiz import Quiz, QuizQuestion, QuizOption

    # Create a quiz
    quiz = Quiz(
        course_id=test_course.id,
        created_by_id=faculty_user.id,
        title="Test Quiz",
        deadline=datetime.now(timezone.utc) + timedelta(days=7),
        total_marks=Decimal("10.00")
    )
    test_db.add(quiz)
    test_db.commit()
    test_db.refresh(quiz)

    # Add question and options
    question = QuizQuestion(
        quiz_id=quiz.id,
        question_text="What is 2 + 2?",
        marks=Decimal("10.00"),
        order=0
    )
    test_db.add(question)
    test_db.commit()
    test_db.refresh(question)

    correct_option = QuizOption(
        question_id=question.id,
        option_text="4",
        is_correct=True,
        order=0
    )
    wrong_option = QuizOption(
        question_id=question.id,
        option_text="5",
        is_correct=False,
        order=1
    )
    test_db.add_all([correct_option, wrong_option])
    test_db.commit()
    test_db.refresh(correct_option)

    submission_data = {
        "quiz_id": quiz.id,
        "answers": [
            {
                "question_id": question.id,
                "selected_option_id": correct_option.id
            }
        ],
        "time_taken_minutes": 15
    }

    response = client.post("/quizzes/submissions/", headers=student_headers, json=submission_data)

    assert response.status_code == 200
    data = response.json()
    assert data["quiz_id"] == quiz.id
    assert data["student_id"] == student_user.id


@pytest.mark.unit
def test_create_quiz_submission_as_faculty_fails(client, test_db, faculty_user, faculty_headers, test_course):
    """Test that faculty cannot submit quizzes."""
    from app.models.quiz import Quiz, QuizQuestion, QuizOption

    quiz = Quiz(
        course_id=test_course.id,
        created_by_id=faculty_user.id,
        title="Test Quiz",
        deadline=datetime.now(timezone.utc) + timedelta(days=7),
        total_marks=Decimal("10.00")
    )
    test_db.add(quiz)
    test_db.commit()
    test_db.refresh(quiz)

    question = QuizQuestion(
        quiz_id=quiz.id,
        question_text="Test?",
        marks=Decimal("10.00"),
        order=0
    )
    test_db.add(question)
    test_db.commit()
    test_db.refresh(question)

    option = QuizOption(
        question_id=question.id,
        option_text="Answer",
        is_correct=True,
        order=0
    )
    test_db.add(option)
    test_db.commit()
    test_db.refresh(option)

    submission_data = {
        "quiz_id": quiz.id,
        "answers": [
            {
                "question_id": question.id,
                "selected_option_id": option.id
            }
        ]
    }

    response = client.post("/quizzes/submissions/", headers=faculty_headers, json=submission_data)

    assert response.status_code == 403


# Get Submissions Tests
@pytest.mark.unit
def test_get_submissions_by_quiz_as_faculty(client, test_db, faculty_user, student_user, faculty_headers, test_course):
    """Test getting all submissions for a quiz by faculty."""
    from app.models.quiz import Quiz, QuizQuestion, QuizOption, QuizSubmission, QuizSubmissionAnswer

    # Create quiz
    quiz = Quiz(
        course_id=test_course.id,
        created_by_id=faculty_user.id,
        title="Test Quiz",
        deadline=datetime.now(timezone.utc) + timedelta(days=7),
        total_marks=Decimal("10.00")
    )
    test_db.add(quiz)
    test_db.commit()
    test_db.refresh(quiz)

    # Create question and option
    question = QuizQuestion(
        quiz_id=quiz.id,
        question_text="Test?",
        marks=Decimal("10.00"),
        order=0
    )
    test_db.add(question)
    test_db.commit()
    test_db.refresh(question)

    option = QuizOption(
        question_id=question.id,
        option_text="Answer",
        is_correct=True,
        order=0
    )
    test_db.add(option)
    test_db.commit()
    test_db.refresh(option)

    # Create submission
    submission = QuizSubmission(
        quiz_id=quiz.id,
        student_id=student_user.id,
        submission_time=datetime.now(timezone.utc),
        time_taken_minutes=15
    )
    test_db.add(submission)
    test_db.commit()
    test_db.refresh(submission)

    # Create answer
    answer = QuizSubmissionAnswer(
        submission_id=submission.id,
        question_id=question.id,
        selected_option_id=option.id,
        is_correct=True,
        marks_earned=Decimal("10.00")
    )
    test_db.add(answer)
    test_db.commit()

    response = client.get(f"/quizzes/submissions/quiz/{quiz.id}/", headers=faculty_headers)

    assert response.status_code == 200
    data = response.json()
    assert len(data) > 0
    assert data[0]["quiz_id"] == quiz.id


@pytest.mark.unit
def test_get_submissions_by_quiz_as_student_fails(client, test_db, faculty_user, student_headers, test_course):
    """Test that students cannot get all submissions for a quiz."""
    from app.models.quiz import Quiz

    quiz = Quiz(
        course_id=test_course.id,
        created_by_id=faculty_user.id,
        title="Test Quiz",
        deadline=datetime.now(timezone.utc) + timedelta(days=7),
        total_marks=Decimal("10.00")
    )
    test_db.add(quiz)
    test_db.commit()
    test_db.refresh(quiz)

    response = client.get(f"/quizzes/submissions/quiz/{quiz.id}/", headers=student_headers)

    assert response.status_code == 403


@pytest.mark.unit
def test_get_my_submissions_as_student(client, test_db, faculty_user, student_user, student_headers, test_course):
    """Test student getting their own submissions."""
    from app.models.quiz import Quiz, QuizQuestion, QuizOption, QuizSubmission, QuizSubmissionAnswer

    # Create quiz
    quiz = Quiz(
        course_id=test_course.id,
        created_by_id=faculty_user.id,
        title="Test Quiz",
        deadline=datetime.now(timezone.utc) + timedelta(days=7),
        total_marks=Decimal("10.00")
    )
    test_db.add(quiz)
    test_db.commit()
    test_db.refresh(quiz)

    # Create question and option
    question = QuizQuestion(
        quiz_id=quiz.id,
        question_text="Test?",
        marks=Decimal("10.00"),
        order=0
    )
    test_db.add(question)
    test_db.commit()
    test_db.refresh(question)

    option = QuizOption(
        question_id=question.id,
        option_text="Answer",
        is_correct=True,
        order=0
    )
    test_db.add(option)
    test_db.commit()
    test_db.refresh(option)

    # Create submission
    submission = QuizSubmission(
        quiz_id=quiz.id,
        student_id=student_user.id,
        submission_time=datetime.now(timezone.utc)
    )
    test_db.add(submission)
    test_db.commit()
    test_db.refresh(submission)

    # Create answer
    answer = QuizSubmissionAnswer(
        submission_id=submission.id,
        question_id=question.id,
        selected_option_id=option.id
    )
    test_db.add(answer)
    test_db.commit()

    response = client.get("/quizzes/submissions/my-submissions/", headers=student_headers)

    assert response.status_code == 200
    data = response.json()
    assert len(data) > 0
    assert data[0]["student_id"] == student_user.id


# Grade Submission Tests
@pytest.mark.unit
def test_grade_submission_as_faculty(client, test_db, faculty_user, student_user, faculty_headers, test_course):
    """Test grading a submission by faculty."""
    from app.models.quiz import Quiz, QuizQuestion, QuizOption, QuizSubmission, QuizSubmissionAnswer

    # Create quiz
    quiz = Quiz(
        course_id=test_course.id,
        created_by_id=faculty_user.id,
        title="Test Quiz",
        deadline=datetime.now(timezone.utc) + timedelta(days=7),
        total_marks=Decimal("10.00")
    )
    test_db.add(quiz)
    test_db.commit()
    test_db.refresh(quiz)

    # Create question and option
    question = QuizQuestion(
        quiz_id=quiz.id,
        question_text="Test?",
        marks=Decimal("10.00"),
        order=0
    )
    test_db.add(question)
    test_db.commit()
    test_db.refresh(question)

    option = QuizOption(
        question_id=question.id,
        option_text="Answer",
        is_correct=True,
        order=0
    )
    test_db.add(option)
    test_db.commit()
    test_db.refresh(option)

    # Create submission
    submission = QuizSubmission(
        quiz_id=quiz.id,
        student_id=student_user.id,
        submission_time=datetime.now(timezone.utc)
    )
    test_db.add(submission)
    test_db.commit()
    test_db.refresh(submission)

    # Create answer
    answer = QuizSubmissionAnswer(
        submission_id=submission.id,
        question_id=question.id,
        selected_option_id=option.id
    )
    test_db.add(answer)
    test_db.commit()

    grade_data = {
        "total_score": 8.5,
        "feedback": "Good job!"
    }

    response = client.post(
        f"/quizzes/submissions/{submission.id}/grade/",
        headers=faculty_headers,
        json=grade_data
    )

    assert response.status_code == 200
    data = response.json()
    assert data["total_score"] == "8.50"
    assert data["feedback"] == "Good job!"
    assert data["graded_by_id"] == faculty_user.id


@pytest.mark.unit
def test_grade_submission_as_student_fails(client, test_db, faculty_user, student_user, student_headers, test_course):
    """Test that students cannot grade submissions."""
    from app.models.quiz import Quiz, QuizSubmission

    quiz = Quiz(
        course_id=test_course.id,
        created_by_id=faculty_user.id,
        title="Test Quiz",
        deadline=datetime.now(timezone.utc) + timedelta(days=7),
        total_marks=Decimal("10.00")
    )
    test_db.add(quiz)
    test_db.commit()
    test_db.refresh(quiz)

    submission = QuizSubmission(
        quiz_id=quiz.id,
        student_id=student_user.id,
        submission_time=datetime.now(timezone.utc)
    )
    test_db.add(submission)
    test_db.commit()
    test_db.refresh(submission)

    grade_data = {
        "total_score": 10.0,
        "feedback": "Perfect!"
    }

    response = client.post(
        f"/quizzes/submissions/{submission.id}/grade/",
        headers=student_headers,
        json=grade_data
    )

    assert response.status_code == 403


# Get Student Submission for Quiz Tests
@pytest.mark.unit
def test_get_student_submission_for_quiz(client, test_db, faculty_user, student_user, student_headers, test_course):
    """Test getting a student's submission for a specific quiz."""
    from app.models.quiz import Quiz, QuizQuestion, QuizOption, QuizSubmission, QuizSubmissionAnswer

    # Create quiz
    quiz = Quiz(
        course_id=test_course.id,
        created_by_id=faculty_user.id,
        title="Test Quiz",
        deadline=datetime.now(timezone.utc) + timedelta(days=7),
        total_marks=Decimal("10.00")
    )
    test_db.add(quiz)
    test_db.commit()
    test_db.refresh(quiz)

    # Create question and option
    question = QuizQuestion(
        quiz_id=quiz.id,
        question_text="Test?",
        marks=Decimal("10.00"),
        order=0
    )
    test_db.add(question)
    test_db.commit()
    test_db.refresh(question)

    option = QuizOption(
        question_id=question.id,
        option_text="Answer",
        is_correct=True,
        order=0
    )
    test_db.add(option)
    test_db.commit()
    test_db.refresh(option)

    # Create submission
    submission = QuizSubmission(
        quiz_id=quiz.id,
        student_id=student_user.id,
        submission_time=datetime.now(timezone.utc)
    )
    test_db.add(submission)
    test_db.commit()
    test_db.refresh(submission)

    # Create answer
    answer = QuizSubmissionAnswer(
        submission_id=submission.id,
        question_id=question.id,
        selected_option_id=option.id
    )
    test_db.add(answer)
    test_db.commit()

    response = client.get(
        f"/quizzes/submissions/quiz/{quiz.id}/student/{student_user.id}/",
        headers=student_headers
    )

    assert response.status_code == 200
    data = response.json()
    assert data["quiz_id"] == quiz.id
    assert data["student_id"] == student_user.id


@pytest.mark.unit
def test_student_cannot_view_other_student_submission(client, test_db, faculty_user, student_user, test_course):
    """Test that students cannot view other students' submissions."""
    from app.models.user import User
    from app.models.quiz import Quiz, QuizSubmission
    from app.utils.constant.globals import UserRole
    from passlib.context import CryptContext

    pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

    # Create another student
    other_student = User(
        email="otherstudent@test.com",
        password=pwd_context.hash("student123"),
        role=UserRole.STUDENT
    )
    test_db.add(other_student)
    test_db.commit()
    test_db.refresh(other_student)

    # Create quiz
    quiz = Quiz(
        course_id=test_course.id,
        created_by_id=faculty_user.id,
        title="Test Quiz",
        deadline=datetime.now(timezone.utc) + timedelta(days=7),
        total_marks=Decimal("10.00")
    )
    test_db.add(quiz)
    test_db.commit()
    test_db.refresh(quiz)

    # Create submission by student_user
    submission = QuizSubmission(
        quiz_id=quiz.id,
        student_id=student_user.id,
        submission_time=datetime.now(timezone.utc)
    )
    test_db.add(submission)
    test_db.commit()

    # Login as other student
    response = client.post("/auth/login", data={
        "username": "otherstudent@test.com",
        "password": "student123"
    })
    other_student_headers = {"Authorization": f"Bearer {response.json()['access_token']}"}

    # Try to view first student's submission
    response = client.get(
        f"/quizzes/submissions/quiz/{quiz.id}/student/{student_user.id}/",
        headers=other_student_headers
    )

    assert response.status_code == 403


# Quiz Validation Tests
@pytest.mark.unit
def test_create_quiz_with_no_correct_option_fails(client, test_db, faculty_user, faculty_headers, sample_quiz_data):
    """Test that creating a quiz with no correct options fails."""
    # Modify quiz data to have no correct options
    sample_quiz_data["questions"][0]["options"][0]["is_correct"] = False
    sample_quiz_data["questions"][0]["options"][1]["is_correct"] = False
    sample_quiz_data["questions"][0]["options"][2]["is_correct"] = False

    response = client.post("/quizzes/", headers=faculty_headers, json=sample_quiz_data)

    assert response.status_code == 400
    assert "must have at least one correct option" in response.json()["detail"]


@pytest.mark.unit
def test_create_quiz_with_multiple_correct_options_fails(client, test_db, faculty_user, faculty_headers, sample_quiz_data):
    """Test that creating a quiz with multiple correct options fails (single-select MCQ)."""
    # Modify quiz data to have multiple correct options
    sample_quiz_data["questions"][0]["options"][0]["is_correct"] = True
    sample_quiz_data["questions"][0]["options"][1]["is_correct"] = True

    response = client.post("/quizzes/", headers=faculty_headers, json=sample_quiz_data)

    assert response.status_code == 400
    assert "can only have one correct option" in response.json()["detail"]


@pytest.mark.unit
def test_create_quiz_with_less_than_two_options_fails(client, test_db, faculty_user, faculty_headers, sample_quiz_data):
    """Test that creating a quiz with less than 2 options fails."""
    # Modify quiz data to have only 1 option
    sample_quiz_data["questions"][0]["options"] = [
        {"option_text": "Only option", "is_correct": True, "order": 0}
    ]

    response = client.post("/quizzes/", headers=faculty_headers, json=sample_quiz_data)

    assert response.status_code == 400
    assert "must have at least 2 options" in response.json()["detail"]


@pytest.mark.unit
def test_create_quiz_for_nonexistent_course_fails(client, test_db, faculty_headers, sample_quiz_data):
    """Test that creating a quiz for a non-existent course fails."""
    sample_quiz_data["course_id"] = 99999  # Non-existent course

    response = client.post("/quizzes/", headers=faculty_headers, json=sample_quiz_data)

    assert response.status_code == 404
    assert "Course not found" in response.json()["detail"]


# Quiz Deadline and Locking Tests
@pytest.mark.unit
def test_submit_quiz_after_deadline_with_lock_fails(client, test_db, faculty_user, student_user, student_headers, test_course, student_enrollment):
    """Test that submitting a quiz after deadline with lock_after_deadline=True fails."""
    from app.models.quiz import Quiz, QuizQuestion, QuizOption

    # Create quiz with deadline in the past
    quiz = Quiz(
        course_id=test_course.id,
        created_by_id=faculty_user.id,
        title="Locked Quiz",
        deadline=datetime.now(timezone.utc) - timedelta(days=1),  # Past deadline
        lock_after_deadline=True,
        total_marks=Decimal("10.00")
    )
    test_db.add(quiz)
    test_db.commit()
    test_db.refresh(quiz)

    # Add question and option
    question = QuizQuestion(
        quiz_id=quiz.id,
        question_text="Test?",
        marks=Decimal("10.00"),
        order=0
    )
    test_db.add(question)
    test_db.commit()
    test_db.refresh(question)

    option = QuizOption(
        question_id=question.id,
        option_text="Answer",
        is_correct=True,
        order=0
    )
    test_db.add(option)
    test_db.commit()
    test_db.refresh(option)

    # Try to submit
    submission_data = {
        "quiz_id": quiz.id,
        "answers": [
            {
                "question_id": question.id,
                "selected_option_id": option.id
            }
        ]
    }

    response = client.post("/quizzes/submissions/", headers=student_headers, json=submission_data)

    assert response.status_code == 400
    assert "deadline has passed" in response.json()["detail"].lower()


@pytest.mark.unit
def test_submit_quiz_after_deadline_without_lock_succeeds(client, test_db, faculty_user, student_user, student_headers, test_course, student_enrollment):
    """Test that submitting a quiz after deadline with lock_after_deadline=False succeeds."""
    from app.models.quiz import Quiz, QuizQuestion, QuizOption

    # Create quiz with deadline in the past but no lock
    quiz = Quiz(
        course_id=test_course.id,
        created_by_id=faculty_user.id,
        title="Unlocked Quiz",
        deadline=datetime.now(timezone.utc) - timedelta(days=1),
        lock_after_deadline=False,  # Allow submissions after deadline
        total_marks=Decimal("10.00")
    )
    test_db.add(quiz)
    test_db.commit()
    test_db.refresh(quiz)

    # Add question and option
    question = QuizQuestion(
        quiz_id=quiz.id,
        question_text="Test?",
        marks=Decimal("10.00"),
        order=0
    )
    test_db.add(question)
    test_db.commit()
    test_db.refresh(question)

    option = QuizOption(
        question_id=question.id,
        option_text="Answer",
        is_correct=True,
        order=0
    )
    test_db.add(option)
    test_db.commit()
    test_db.refresh(option)

    submission_data = {
        "quiz_id": quiz.id,
        "answers": [
            {
                "question_id": question.id,
                "selected_option_id": option.id
            }
        ]
    }

    response = client.post("/quizzes/submissions/", headers=student_headers, json=submission_data)

    assert response.status_code == 200


@pytest.mark.unit
def test_duplicate_submission_fails(client, test_db, faculty_user, student_user, student_headers, test_course, student_enrollment):
    """Test that submitting a quiz twice fails."""
    from app.models.quiz import Quiz, QuizQuestion, QuizOption

    # Create quiz
    quiz = Quiz(
        course_id=test_course.id,
        created_by_id=faculty_user.id,
        title="One Attempt Quiz",
        deadline=datetime.now(timezone.utc) + timedelta(days=7),
        total_marks=Decimal("10.00")
    )
    test_db.add(quiz)
    test_db.commit()
    test_db.refresh(quiz)

    # Add question and option
    question = QuizQuestion(
        quiz_id=quiz.id,
        question_text="Test?",
        marks=Decimal("10.00"),
        order=0
    )
    test_db.add(question)
    test_db.commit()
    test_db.refresh(question)

    option = QuizOption(
        question_id=question.id,
        option_text="Answer",
        is_correct=True,
        order=0
    )
    test_db.add(option)
    test_db.commit()
    test_db.refresh(option)

    submission_data = {
        "quiz_id": quiz.id,
        "answers": [
            {
                "question_id": question.id,
                "selected_option_id": option.id
            }
        ]
    }

    # First submission
    response1 = client.post("/quizzes/submissions/", headers=student_headers, json=submission_data)
    assert response1.status_code == 200

    # Second submission (should fail)
    response2 = client.post("/quizzes/submissions/", headers=student_headers, json=submission_data)
    assert response2.status_code == 400
    assert "already submitted" in response2.json()["detail"].lower()


@pytest.mark.unit
def test_submit_quiz_with_missing_answers_fails(client, test_db, faculty_user, student_user, student_headers, test_course, student_enrollment):
    """Test that submitting a quiz without answering all questions fails."""
    from app.models.quiz import Quiz, QuizQuestion, QuizOption

    # Create quiz with 2 questions
    quiz = Quiz(
        course_id=test_course.id,
        created_by_id=faculty_user.id,
        title="Complete Quiz",
        deadline=datetime.now(timezone.utc) + timedelta(days=7),
        total_marks=Decimal("20.00")
    )
    test_db.add(quiz)
    test_db.commit()
    test_db.refresh(quiz)

    # Add 2 questions
    question1 = QuizQuestion(
        quiz_id=quiz.id,
        question_text="Question 1?",
        marks=Decimal("10.00"),
        order=0
    )
    question2 = QuizQuestion(
        quiz_id=quiz.id,
        question_text="Question 2?",
        marks=Decimal("10.00"),
        order=1
    )
    test_db.add_all([question1, question2])
    test_db.commit()
    test_db.refresh(question1)
    test_db.refresh(question2)

    # Add options
    option1 = QuizOption(
        question_id=question1.id,
        option_text="Answer 1",
        is_correct=True,
        order=0
    )
    option2 = QuizOption(
        question_id=question2.id,
        option_text="Answer 2",
        is_correct=True,
        order=0
    )
    test_db.add_all([option1, option2])
    test_db.commit()
    test_db.refresh(option1)

    # Submit with only 1 answer (missing question 2)
    submission_data = {
        "quiz_id": quiz.id,
        "answers": [
            {
                "question_id": question1.id,
                "selected_option_id": option1.id
            }
        ]
    }

    response = client.post("/quizzes/submissions/", headers=student_headers, json=submission_data)

    assert response.status_code == 400
    assert "All questions must be answered" in response.json()["detail"]


@pytest.mark.unit
def test_submit_quiz_with_invalid_question_id_fails(client, test_db, faculty_user, student_user, student_headers, test_course, student_enrollment):
    """Test that submitting a quiz with an invalid question ID fails."""
    from app.models.quiz import Quiz, QuizQuestion, QuizOption

    # Create quiz
    quiz = Quiz(
        course_id=test_course.id,
        created_by_id=faculty_user.id,
        title="Test Quiz",
        deadline=datetime.now(timezone.utc) + timedelta(days=7),
        total_marks=Decimal("10.00")
    )
    test_db.add(quiz)
    test_db.commit()
    test_db.refresh(quiz)

    # Add question and option
    question = QuizQuestion(
        quiz_id=quiz.id,
        question_text="Test?",
        marks=Decimal("10.00"),
        order=0
    )
    test_db.add(question)
    test_db.commit()
    test_db.refresh(question)

    option = QuizOption(
        question_id=question.id,
        option_text="Answer",
        is_correct=True,
        order=0
    )
    test_db.add(option)
    test_db.commit()
    test_db.refresh(option)

    # Submit with invalid question ID
    submission_data = {
        "quiz_id": quiz.id,
        "answers": [
            {
                "question_id": 99999,  # Invalid question ID
                "selected_option_id": option.id
            }
        ]
    }

    response = client.post("/quizzes/submissions/", headers=student_headers, json=submission_data)

    assert response.status_code == 400


@pytest.mark.unit
def test_submit_quiz_with_invalid_option_id_fails(client, test_db, faculty_user, student_user, student_headers, test_course, student_enrollment):
    """Test that submitting a quiz with an invalid option ID fails."""
    from app.models.quiz import Quiz, QuizQuestion, QuizOption

    # Create quiz
    quiz = Quiz(
        course_id=test_course.id,
        created_by_id=faculty_user.id,
        title="Test Quiz",
        deadline=datetime.now(timezone.utc) + timedelta(days=7),
        total_marks=Decimal("10.00")
    )
    test_db.add(quiz)
    test_db.commit()
    test_db.refresh(quiz)

    # Add question and option
    question = QuizQuestion(
        quiz_id=quiz.id,
        question_text="Test?",
        marks=Decimal("10.00"),
        order=0
    )
    test_db.add(question)
    test_db.commit()
    test_db.refresh(question)

    option = QuizOption(
        question_id=question.id,
        option_text="Answer",
        is_correct=True,
        order=0
    )
    test_db.add(option)
    test_db.commit()

    # Submit with invalid option ID
    submission_data = {
        "quiz_id": quiz.id,
        "answers": [
            {
                "question_id": question.id,
                "selected_option_id": 99999  # Invalid option ID
            }
        ]
    }

    response = client.post("/quizzes/submissions/", headers=student_headers, json=submission_data)

    assert response.status_code == 404


# Permission Tests
@pytest.mark.unit
def test_faculty_cannot_view_other_faculty_submissions(client, test_db, test_course):
    """Test that faculty cannot view submissions for other faculty's courses."""
    from app.models.user import User
    from app.models.course import Course
    from app.models.quiz import Quiz, QuizQuestion, QuizOption, QuizSubmission
    from app.utils.constant.globals import UserRole
    from passlib.context import CryptContext

    pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

    # Create two faculty users
    faculty1 = User(
        email="faculty1@test.com",
        password=pwd_context.hash("faculty123"),
        role=UserRole.FACULTY
    )
    faculty2 = User(
        email="faculty2@test.com",
        password=pwd_context.hash("faculty123"),
        role=UserRole.FACULTY
    )
    test_db.add_all([faculty1, faculty2])
    test_db.commit()

    # Create course for faculty2
    course2 = Course(
        name="Faculty 2 Course",
        instructor_id=faculty2.id
    )
    test_db.add(course2)
    test_db.commit()
    test_db.refresh(course2)

    # Create quiz for faculty2's course
    quiz = Quiz(
        course_id=course2.id,
        created_by_id=faculty2.id,
        title="Test Quiz",
        deadline=datetime.now(timezone.utc) + timedelta(days=7),
        total_marks=Decimal("10.00")
    )
    test_db.add(quiz)
    test_db.commit()
    test_db.refresh(quiz)

    # Login as faculty1
    response = client.post("/auth/login", data={
        "username": "faculty1@test.com",
        "password": "faculty123"
    })
    faculty1_headers = {"Authorization": f"Bearer {response.json()['access_token']}"}

    # Try to view submissions for faculty2's quiz
    response = client.get(f"/quizzes/submissions/quiz/{quiz.id}/", headers=faculty1_headers)

    assert response.status_code == 403


@pytest.mark.unit
def test_get_quiz_by_nonexistent_id_fails(client, test_db, faculty_headers):
    """Test that getting a non-existent quiz fails."""
    response = client.get("/quizzes/99999/", headers=faculty_headers)

    assert response.status_code == 404
    assert "Quiz not found" in response.json()["detail"]


@pytest.mark.unit
def test_update_nonexistent_quiz_fails(client, test_db, faculty_headers):
    """Test that updating a non-existent quiz fails."""
    update_data = {"title": "Updated Title"}

    response = client.patch("/quizzes/99999/", headers=faculty_headers, json=update_data)

    assert response.status_code == 404


@pytest.mark.unit
def test_delete_nonexistent_quiz_fails(client, test_db, faculty_headers):
    """Test that deleting a non-existent quiz fails."""
    response = client.delete("/quizzes/99999/", headers=faculty_headers)

    assert response.status_code == 404


@pytest.mark.unit
def test_grade_exceeds_total_marks_fails(client, test_db, faculty_user, student_user, faculty_headers, test_course):
    """Test that grading with score exceeding total marks fails."""
    from app.models.quiz import Quiz, QuizSubmission

    # Create quiz
    quiz = Quiz(
        course_id=test_course.id,
        created_by_id=faculty_user.id,
        title="Test Quiz",
        deadline=datetime.now(timezone.utc) + timedelta(days=7),
        total_marks=Decimal("10.00")
    )
    test_db.add(quiz)
    test_db.commit()
    test_db.refresh(quiz)

    # Create submission
    submission = QuizSubmission(
        quiz_id=quiz.id,
        student_id=student_user.id,
        submission_time=datetime.now(timezone.utc)
    )
    test_db.add(submission)
    test_db.commit()
    test_db.refresh(submission)

    # Try to grade with score > total marks
    grade_data = {
        "total_score": 15.0,  # Exceeds 10.00
        "feedback": "Exceeded score"
    }

    response = client.post(
        f"/quizzes/submissions/{submission.id}/grade/",
        headers=faculty_headers,
        json=grade_data
    )

    assert response.status_code == 400
    assert "cannot exceed total marks" in response.json()["detail"].lower()


@pytest.mark.unit
def test_get_submission_by_nonexistent_id_fails(client, test_db, faculty_headers):
    """Test that getting a non-existent submission fails."""
    response = client.get("/quizzes/submissions/99999/", headers=faculty_headers)

    assert response.status_code == 404


@pytest.mark.unit
def test_grade_nonexistent_submission_fails(client, test_db, faculty_headers):
    """Test that grading a non-existent submission fails."""
    grade_data = {
        "total_score": 10.0,
        "feedback": "Good"
    }

    response = client.post(
        "/quizzes/submissions/99999/grade/",
        headers=faculty_headers,
        json=grade_data
    )

    assert response.status_code == 404


@pytest.mark.unit
def test_get_student_submission_for_nonexistent_quiz_fails(client, test_db, student_user, student_headers):
    """Test that getting student submission for non-existent quiz fails."""
    response = client.get(
        f"/quizzes/submissions/quiz/99999/student/{student_user.id}/",
        headers=student_headers
    )

    assert response.status_code == 404


@pytest.mark.unit
def test_get_student_submission_when_none_exists_returns_null(client, test_db, faculty_user, student_user, student_headers, test_course, student_enrollment):
    """No submission yet → endpoint returns 200 with null (not 404) to avoid frontend noise."""
    from app.models.quiz import Quiz

    quiz = Quiz(
        course_id=test_course.id,
        created_by_id=faculty_user.id,
        title="Test Quiz",
        deadline=datetime.now(timezone.utc) + timedelta(days=7),
        total_marks=Decimal("10.00")
    )
    test_db.add(quiz)
    test_db.commit()
    test_db.refresh(quiz)

    response = client.get(
        f"/quizzes/submissions/quiz/{quiz.id}/student/{student_user.id}/",
        headers=student_headers
    )

    assert response.status_code == 200
    assert response.json() is None


@pytest.mark.unit
def test_auto_grading_calculates_correct_score(client, test_db, faculty_user, student_user, student_headers, test_course, student_enrollment):
    """Test that auto-grading correctly calculates the score."""
    from app.models.quiz import Quiz, QuizQuestion, QuizOption

    # Create quiz with 2 questions
    quiz = Quiz(
        course_id=test_course.id,
        created_by_id=faculty_user.id,
        title="Auto Grade Quiz",
        deadline=datetime.now(timezone.utc) + timedelta(days=7),
        total_marks=Decimal("20.00")
    )
    test_db.add(quiz)
    test_db.commit()
    test_db.refresh(quiz)

    # Question 1 (10 marks)
    q1 = QuizQuestion(
        quiz_id=quiz.id,
        question_text="Question 1?",
        marks=Decimal("10.00"),
        order=0
    )
    test_db.add(q1)
    test_db.commit()
    test_db.refresh(q1)

    q1_correct = QuizOption(
        question_id=q1.id,
        option_text="Correct",
        is_correct=True,
        order=0
    )
    q1_wrong = QuizOption(
        question_id=q1.id,
        option_text="Wrong",
        is_correct=False,
        order=1
    )
    test_db.add_all([q1_correct, q1_wrong])
    test_db.commit()
    test_db.refresh(q1_correct)
    test_db.refresh(q1_wrong)

    # Question 2 (10 marks)
    q2 = QuizQuestion(
        quiz_id=quiz.id,
        question_text="Question 2?",
        marks=Decimal("10.00"),
        order=1
    )
    test_db.add(q2)
    test_db.commit()
    test_db.refresh(q2)

    q2_correct = QuizOption(
        question_id=q2.id,
        option_text="Correct",
        is_correct=True,
        order=0
    )
    q2_wrong = QuizOption(
        question_id=q2.id,
        option_text="Wrong",
        is_correct=False,
        order=1
    )
    test_db.add_all([q2_correct, q2_wrong])
    test_db.commit()
    test_db.refresh(q2_correct)
    test_db.refresh(q2_wrong)

    # Submit with one correct and one wrong answer
    submission_data = {
        "quiz_id": quiz.id,
        "answers": [
            {
                "question_id": q1.id,
                "selected_option_id": q1_correct.id  # Correct
            },
            {
                "question_id": q2.id,
                "selected_option_id": q2_wrong.id  # Wrong
            }
        ],
        "time_taken_minutes": 20
    }

    response = client.post("/quizzes/submissions/", headers=student_headers, json=submission_data)

    assert response.status_code == 200
    data = response.json()
    assert data["total_score"] == "10.00"  # Only got Q1 correct
    assert data["graded_at"] is not None  # Auto-graded


@pytest.mark.unit
def test_admin_can_create_quiz_for_any_course(client, test_db, admin_user, admin_headers, test_course, sample_quiz_data):
    """Test that admin can create quizzes for any course."""
    response = client.post("/quizzes/", headers=admin_headers, json=sample_quiz_data)

    assert response.status_code == 200
    data = response.json()
    assert data["title"] == "Test Quiz"


@pytest.mark.unit
def test_admin_can_update_any_quiz(client, test_db, faculty_user, admin_headers, test_course):
    """Test that admin can update any quiz regardless of course ownership."""
    from app.models.quiz import Quiz

    quiz = Quiz(
        course_id=test_course.id,
        created_by_id=faculty_user.id,
        title="Original Title",
        deadline=datetime.now(timezone.utc) + timedelta(days=7),
        total_marks=Decimal("10.00")
    )
    test_db.add(quiz)
    test_db.commit()
    test_db.refresh(quiz)

    update_data = {"title": "Admin Updated Title"}

    response = client.patch(f"/quizzes/{quiz.id}/", headers=admin_headers, json=update_data)

    assert response.status_code == 200
    assert response.json()["title"] == "Admin Updated Title"


@pytest.mark.unit
def test_admin_can_delete_any_quiz(client, test_db, faculty_user, admin_headers, test_course):
    """Test that admin can delete any quiz regardless of course ownership."""
    from app.models.quiz import Quiz

    quiz = Quiz(
        course_id=test_course.id,
        created_by_id=faculty_user.id,
        title="To Delete",
        deadline=datetime.now(timezone.utc) + timedelta(days=7),
        total_marks=Decimal("10.00")
    )
    test_db.add(quiz)
    test_db.commit()
    test_db.refresh(quiz)

    response = client.delete(f"/quizzes/{quiz.id}/", headers=admin_headers)

    assert response.status_code == 200


@pytest.mark.unit
def test_pagination_for_quizzes(client, test_db, faculty_user, faculty_headers, test_course):
    """Test pagination when getting quizzes by course."""
    from app.models.quiz import Quiz

    # Create 5 quizzes
    for i in range(5):
        quiz = Quiz(
            course_id=test_course.id,
            created_by_id=faculty_user.id,
            title=f"Quiz {i+1}",
            deadline=datetime.now(timezone.utc) + timedelta(days=i+1),
            total_marks=Decimal("10.00")
        )
        test_db.add(quiz)
    test_db.commit()

    # Get first page (size=2)
    response = client.get(
        f"/quizzes/course/{test_course.id}/",
        headers=faculty_headers,
        params={"page": 1, "size": 2}
    )

    assert response.status_code == 200
    data = response.json()
    assert len(data) == 2

    # Get second page
    response = client.get(
        f"/quizzes/course/{test_course.id}/",
        headers=faculty_headers,
        params={"page": 2, "size": 2}
    )

    assert response.status_code == 200
    data = response.json()
    assert len(data) == 2


@pytest.mark.unit
def test_pagination_for_submissions(client, test_db, faculty_user, student_user, faculty_headers, test_course):
    """Test pagination when getting quiz submissions."""
    from app.models.user import User
    from app.models.quiz import Quiz, QuizQuestion, QuizOption, QuizSubmission
    from app.utils.constant.globals import UserRole
    from passlib.context import CryptContext

    pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

    # Create quiz
    quiz = Quiz(
        course_id=test_course.id,
        created_by_id=faculty_user.id,
        title="Test Quiz",
        deadline=datetime.now(timezone.utc) + timedelta(days=7),
        total_marks=Decimal("10.00")
    )
    test_db.add(quiz)
    test_db.commit()
    test_db.refresh(quiz)

    # Add question and option
    question = QuizQuestion(
        quiz_id=quiz.id,
        question_text="Test?",
        marks=Decimal("10.00"),
        order=0
    )
    test_db.add(question)
    test_db.commit()
    test_db.refresh(question)

    option = QuizOption(
        question_id=question.id,
        option_text="Answer",
        is_correct=True,
        order=0
    )
    test_db.add(option)
    test_db.commit()

    # Create 3 students with submissions
    for i in range(3):
        student = User(
            email=f"student{i}@test.com",
            password=pwd_context.hash("student123"),
            role=UserRole.STUDENT
        )
        test_db.add(student)
        test_db.commit()
        test_db.refresh(student)

        submission = QuizSubmission(
            quiz_id=quiz.id,
            student_id=student.id,
            submission_time=datetime.now(timezone.utc)
        )
        test_db.add(submission)
    test_db.commit()

    # Get first page (size=2)
    response = client.get(
        f"/quizzes/submissions/quiz/{quiz.id}/",
        headers=faculty_headers,
        params={"page": 1, "size": 2}
    )

    assert response.status_code == 200
    data = response.json()
    assert len(data) == 2

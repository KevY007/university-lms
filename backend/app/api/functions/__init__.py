from . import auth, user, course, course_upload, assignment, quiz

# plagiarism is intentionally NOT eager-imported here: it pulls scikit-learn.
# The assignment router imports it directly.
__all__ = ["auth", "user", "course", "course_upload", "assignment", "quiz"]

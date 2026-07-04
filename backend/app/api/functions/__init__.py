from . import auth, user, course, course_upload, assignment, quiz

# forensic_orchestrator and handwriting_forensics are intentionally NOT
# eager-imported here: they pull the heavy ML chain (torch, opencv,
# scikit-image). Their routers import them directly.
__all__ = ["auth", "user", "course", "course_upload", "assignment", "quiz"]

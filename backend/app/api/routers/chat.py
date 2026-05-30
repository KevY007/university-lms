"""
AI Learning Tutor chat router.
Students can have RAG-powered conversations about course content.
"""
import os
from pathlib import Path
from typing import Annotated, List, Optional

from fastapi import APIRouter, Depends, HTTPException, UploadFile, File
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.functions import auth as auth_functions
from app.api.functions import course as course_functions
from app.api.functions import course_upload as upload_functions
from app.core.dependencies import get_db
from app.core.storage import get_storage
from app.models.chat import ChatMessage, ChatSession
from app.models.course import Course as CourseModel
from app.utils.ai_chat import generate_chat_response
from app.utils.constant.globals import UserRole

router = APIRouter()


# ── Schemas ─────────────────────────────────────────────────────────────────

class ChatMessageOut(BaseModel):
    id: int
    role: str
    content: str
    created_at: str

    class Config:
        from_attributes = True


class ChatSessionOut(BaseModel):
    id: int
    title: str
    created_at: str
    message_count: int

    class Config:
        from_attributes = True


class SendMessageRequest(BaseModel):
    content: str


class SendMessageResponse(BaseModel):
    user_message: ChatMessageOut
    assistant_message: ChatMessageOut


class NewSessionResponse(BaseModel):
    session_id: int
    title: str


# ── Helpers ──────────────────────────────────────────────────────────────────

def _require_course_access(db: Session, course_id: int, current_user) -> None:
    """Raise 403 if user has no access to course (not enrolled / not instructor / not admin)."""
    if current_user.role == UserRole.ADMIN:
        return

    try:
        course = db.query(CourseModel).filter_by(id=course_id).first()
    except Exception:
        course = None

    if course is None:
        raise HTTPException(status_code=404, detail="Course not found")

    if current_user.role == UserRole.FACULTY:
        if course.instructor_id == current_user.id:
            return
        # Faculty teaching same-name course also allowed
        raise HTTPException(status_code=403, detail="Access denied")

    # Student: must be enrolled
    if not course_functions.is_enrolled(db, current_user.id, course_id):
        raise HTTPException(status_code=403, detail="You are not enrolled in this course")


def _get_course_pdf_uploads(db: Session, course_id: int) -> list:
    """Return list of (upload_id, pdf_path) for all PDF materials in the course.

    Resolves through the storage provider so Supabase-backed objects are
    downloaded to a local temp cache before being passed to the RAG loader.
    """
    materials = upload_functions.get_course_materials(db, course_id, skip=0, limit=200)
    storage = get_storage()
    result = []
    for m in materials:
        if not m.name.lower().endswith(".pdf"):
            continue
        key = (m.location or "").replace("\\", "/").lstrip("/")
        if key.startswith("data/"):
            key = key[len("data/"):]
        p = storage.resolve(key)
        if p and p.exists():
            result.append((m.id, str(p)))
    return result


def _session_to_out(session: ChatSession) -> ChatSessionOut:
    return ChatSessionOut(
        id=session.id,
        title=session.title,
        created_at=session.created_at.isoformat(),
        message_count=len(session.messages),
    )


def _message_to_out(msg: ChatMessage) -> ChatMessageOut:
    return ChatMessageOut(
        id=msg.id,
        role=msg.role,
        content=msg.content,
        created_at=msg.created_at.isoformat(),
    )


# ── Endpoints ────────────────────────────────────────────────────────────────

@router.get("/sessions/{course_id}/", response_model=List[ChatSessionOut])
async def list_sessions(
    course_id: int,
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
):
    """List all chat sessions for current user in a course."""
    _require_course_access(db, course_id, current_user)

    sessions = (
        db.query(ChatSession)
        .filter_by(course_id=course_id, user_id=current_user.id, is_archived=False)
        .order_by(ChatSession.created_at.desc())
        .all()
    )
    return [_session_to_out(s) for s in sessions]


@router.post("/sessions/{course_id}/", response_model=NewSessionResponse)
async def create_session(
    course_id: int,
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
):
    """Create a new chat session for current user in a course."""
    _require_course_access(db, course_id, current_user)

    course = db.query(CourseModel).filter_by(id=course_id).first()
    title = f"Conversation about {course.name}" if course else "New Conversation"

    session = ChatSession(course_id=course_id, user_id=current_user.id, title=title)
    db.add(session)
    db.commit()
    db.refresh(session)

    from app.utils.audit import log_audit
    log_audit(
        user_id=current_user.id, user_email=current_user.email, user_role=str(current_user.role),
        action="CREATE", resource_type="CHAT_SESSION", resource_id=session.id,
        resource_name=session.title, course_id=course_id,
    )
    return NewSessionResponse(session_id=session.id, title=session.title)


@router.get("/sessions/{course_id}/{session_id}/messages/", response_model=List[ChatMessageOut])
async def get_session_messages(
    course_id: int,
    session_id: int,
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
):
    """Get all messages in a session."""
    _require_course_access(db, course_id, current_user)

    session = db.query(ChatSession).filter_by(
        id=session_id, course_id=course_id, user_id=current_user.id
    ).first()
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")

    return [_message_to_out(m) for m in session.messages]


@router.post("/sessions/{course_id}/{session_id}/messages/", response_model=SendMessageResponse)
async def send_message(
    course_id: int,
    session_id: int,
    body: SendMessageRequest,
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
):
    """Send a message and receive AI tutor response."""
    _require_course_access(db, course_id, current_user)

    if not body.content.strip():
        raise HTTPException(status_code=400, detail="Message cannot be empty")

    session = db.query(ChatSession).filter_by(
        id=session_id, course_id=course_id, user_id=current_user.id
    ).first()
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")

    # Persist user message
    user_msg = ChatMessage(session_id=session_id, role="user", content=body.content.strip())
    db.add(user_msg)
    db.flush()

    # Build history for LLM (exclude the message we just added)
    history = [{"role": m.role, "content": m.content} for m in session.messages if m.id != user_msg.id]

    # Get course info + PDFs
    course = db.query(CourseModel).filter_by(id=course_id).first()
    course_name = course.name if course else "this course"
    upload_ids_and_paths = _get_course_pdf_uploads(db, course_id)

    # Generate AI response
    try:
        ai_text = generate_chat_response(
            user_message=body.content.strip(),
            history=history,
            course_name=course_name,
            upload_ids_and_paths=upload_ids_and_paths,
            user_role=current_user.role.value,
        )
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"AI generation failed: {str(e)}")

    # Persist assistant message
    assistant_msg = ChatMessage(session_id=session_id, role="assistant", content=ai_text)
    db.add(assistant_msg)

    # Auto-update session title from first user message (truncated)
    if len(session.messages) == 0:
        session.title = body.content.strip()[:80] or session.title

    db.commit()
    db.refresh(user_msg)
    db.refresh(assistant_msg)

    from app.utils.audit import log_audit
    log_audit(
        user_id=current_user.id, user_email=current_user.email, user_role=str(current_user.role),
        action="CHAT", resource_type="CHAT_SESSION", resource_id=session_id,
        course_id=course_id,
        details={"message_preview": body.content.strip()[:100]},
    )
    return SendMessageResponse(
        user_message=_message_to_out(user_msg),
        assistant_message=_message_to_out(assistant_msg),
    )


@router.delete("/sessions/{course_id}/{session_id}/")
async def delete_session(
    course_id: int,
    session_id: int,
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
):
    """Delete (archive) a chat session."""
    _require_course_access(db, course_id, current_user)

    session = db.query(ChatSession).filter_by(
        id=session_id, course_id=course_id, user_id=current_user.id
    ).first()
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")

    db.delete(session)
    db.commit()
    return {"detail": "Session deleted"}


class TranscribeResponse(BaseModel):
    transcript: str


@router.post("/transcribe/", response_model=TranscribeResponse)
async def transcribe_audio(
    audio: UploadFile = File(...),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
):
    """Transcribe spoken audio to text using Groq Whisper. Supports Urdu, English, Roman Urdu."""
    api_key = os.environ.get("GROQ_API_KEY")
    if not api_key:
        raise HTTPException(status_code=500, detail="GROQ_API_KEY not configured")

    allowed_types = {
        "audio/webm", "audio/mp4", "audio/mpeg", "audio/mp3",
        "audio/wav", "audio/ogg", "audio/flac", "audio/x-m4a",
    }
    content_type = (audio.content_type or "").split(";")[0].strip()
    if content_type and content_type not in allowed_types:
        raise HTTPException(status_code=400, detail=f"Unsupported audio format: {content_type}")

    audio_bytes = await audio.read()
    if len(audio_bytes) > 25 * 1024 * 1024:  # 25 MB Groq limit
        raise HTTPException(status_code=400, detail="Audio file too large (max 25 MB)")
    if len(audio_bytes) < 100:
        raise HTTPException(status_code=400, detail="Audio file is empty or too short")

    try:
        from groq import Groq
        client = Groq(api_key=api_key)
        filename = audio.filename or "audio.webm"
        transcription = client.audio.transcriptions.create(
            file=(filename, audio_bytes, content_type or "audio/webm"),
            model="whisper-large-v3-turbo",
            response_format="text",
            # No language param — auto-detect handles Urdu/English/Roman Urdu
        )
        text = transcription if isinstance(transcription, str) else transcription.text
        return TranscribeResponse(transcript=text.strip())
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Transcription failed: {str(e)}")

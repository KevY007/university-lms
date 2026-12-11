"""
Course Chatroom — WebSocket real-time messaging + HTTP REST endpoints.

WebSocket: WS /chatroom/{course_id}/ws?token={jwt}

Client → Server frames (JSON):
  {"type": "message",      "content": "...", "parent_id": null}
  {"type": "announcement", "content": "..."}        # faculty/admin
  {"type": "file",         "upload_id": 123}
  {"type": "typing",       "is_typing": true}

Server → all clients in room (JSON):
  {"type": "message",     "data": <MessageOut>}
  {"type": "announcement","data": <MessageOut>}
  {"type": "typing",      "data": {"user_id":1,"email":"...","is_typing":true}}
  {"type": "delete",      "data": {"message_id":1}}
  {"type": "pin",         "data": {"message_id":1,"is_pinned":true}}
  {"type": "poll_update", "data": <PollOut>}
  {"type": "user_joined", "data": {"email":"...","role":"..."}}
  {"type": "user_left",   "data": {"email":"..."}}
  {"type": "error",       "data": {"detail":"..."}}
"""
import json
import logging
from datetime import datetime
from typing import Annotated, Dict, List, Optional, Set

from fastapi import APIRouter, Depends, HTTPException, Query, WebSocket, WebSocketDisconnect
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.functions import auth as auth_functions
from app.api.functions import course as course_functions
from app.core.dependencies import get_db
from app.models.chatroom import ChatRoomMessage, ChatRoomPoll, ChatRoomPollVote
from app.models.course_upload import CourseUpload
from app.models.registered_course import RegisteredCourse
from app.core import course_access
from app.utils.constant.globals import UserRole

logger = logging.getLogger(__name__)
router = APIRouter()


# ── Connection Manager ────────────────────────────────────────────────────────

class _Conn:
    """Metadata attached to a live WebSocket connection."""
    def __init__(self, ws: WebSocket, user_id: int, email: str, role: str):
        self.ws = ws
        self.user_id = user_id
        self.email = email
        self.role = role


class ConnectionManager:
    def __init__(self):
        # course_id → set of _Conn
        self._rooms: Dict[int, Set[_Conn]] = {}

    def _room(self, course_id: int) -> Set[_Conn]:
        if course_id not in self._rooms:
            self._rooms[course_id] = set()
        return self._rooms[course_id]

    async def connect(self, course_id: int, conn: _Conn):
        self._room(course_id).add(conn)
        await conn.ws.accept()

    def disconnect(self, course_id: int, conn: _Conn):
        self._room(course_id).discard(conn)

    def online_count(self, course_id: int) -> int:
        return len(self._room(course_id))

    async def broadcast(self, course_id: int, payload: dict, exclude: Optional[_Conn] = None):
        text = json.dumps(payload, default=str)
        dead: List[_Conn] = []
        for conn in list(self._room(course_id)):
            if conn is exclude:
                continue
            try:
                await conn.ws.send_text(text)
            except Exception:
                dead.append(conn)
        for d in dead:
            self.disconnect(course_id, d)

    async def send_to(self, conn: _Conn, payload: dict):
        try:
            await conn.ws.send_text(json.dumps(payload, default=str))
        except Exception:
            pass


manager = ConnectionManager()


# ── Pydantic schemas ──────────────────────────────────────────────────────────

class MessageOut(BaseModel):
    id: int
    course_id: int
    sender_id: Optional[int] = None
    sender_email: Optional[str] = None
    sender_role: Optional[str] = None
    content: Optional[str] = None
    message_type: str
    upload_id: Optional[int] = None
    upload_name: Optional[str] = None
    poll_id: Optional[int] = None
    parent_id: Optional[int] = None
    is_pinned: bool
    is_deleted: bool
    is_announcement: bool
    reply_count: int = 0
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class PollOptionResult(BaseModel):
    id: int
    text: str
    votes: int


class PollOut(BaseModel):
    id: int
    course_id: int
    created_by_id: Optional[int] = None
    question: str
    options: List[PollOptionResult]
    is_closed: bool
    closes_at: Optional[datetime] = None
    total_votes: int
    user_voted_option: Optional[int] = None  # caller's vote
    created_at: datetime

    class Config:
        from_attributes = True


class CreatePollRequest(BaseModel):
    question: str
    options: List[str]  # option texts
    closes_at: Optional[datetime] = None


# ── Helpers ───────────────────────────────────────────────────────────────────

def _check_room_access(db: Session, course_id: int, user) -> None:
    """Raise unless ``user`` belongs in the course chatroom: the course's own teacher, an
    institution admin, or a student enrolled in the course.

    The course must exist inside the caller's institution for EVERY role (admins included): the
    session is scoped, so another institution's course id is simply "not found"."""

    course = course_access.get_course_or_404(db, course_id)
    course_access.require_course_member(db, user, course, detail=None)


def _serialize_message(db: Session, msg: ChatRoomMessage, _depth: int = 0) -> dict:
    upload_name = None
    if msg.upload_id:
        up = db.query(CourseUpload).filter_by(id=msg.upload_id).first()
        upload_name = up.name if up else None

    reply_count = db.query(ChatRoomMessage).filter(
        ChatRoomMessage.parent_id == msg.id,
        ChatRoomMessage.is_deleted == False,
    ).count()

    # Embed parent message (one level deep only) for reply preview in UI
    parent_preview = None
    if msg.parent_id and _depth == 0:
        parent = db.query(ChatRoomMessage).filter_by(id=msg.parent_id).first()
        if parent:
            parent_preview = {
                "id": parent.id,
                "sender_email": parent.sender_email,
                "sender_role": parent.sender_role,
                "content": None if parent.is_deleted else parent.content,
                "message_type": parent.message_type,
                "upload_name": None,
                "is_deleted": parent.is_deleted,
            }

    return {
        "id": msg.id,
        "course_id": msg.course_id,
        "sender_id": msg.sender_id,
        "sender_email": msg.sender_email,
        "sender_role": msg.sender_role,
        "content": None if msg.is_deleted else msg.content,
        "message_type": msg.message_type,
        "upload_id": msg.upload_id,
        "upload_name": upload_name,
        "poll_id": msg.poll_id,
        "parent_id": msg.parent_id,
        "parent_preview": parent_preview,
        "is_pinned": msg.is_pinned,
        "is_deleted": msg.is_deleted,
        "is_announcement": msg.is_announcement,
        "reply_count": reply_count,
        "created_at": msg.created_at.isoformat() if msg.created_at else None,
        "updated_at": msg.updated_at.isoformat() if msg.updated_at else None,
    }


def _serialize_poll(db: Session, poll: ChatRoomPoll, caller_id: Optional[int] = None) -> dict:
    vote_counts: Dict[int, int] = {}
    user_voted: Optional[int] = None
    for v in poll.votes:
        vote_counts[v.option_id] = vote_counts.get(v.option_id, 0) + 1
        if caller_id and v.user_id == caller_id:
            user_voted = v.option_id

    options_out = [
        {"id": opt["id"], "text": opt["text"], "votes": vote_counts.get(opt["id"], 0)}
        for opt in (poll.options or [])
    ]
    return {
        "id": poll.id,
        "course_id": poll.course_id,
        "created_by_id": poll.created_by_id,
        "question": poll.question,
        "options": options_out,
        "is_closed": poll.is_closed,
        "closes_at": poll.closes_at.isoformat() if poll.closes_at else None,
        "total_votes": sum(vote_counts.values()),
        "user_voted_option": user_voted,
        "created_at": poll.created_at.isoformat() if poll.created_at else None,
    }


# ── WebSocket ─────────────────────────────────────────────────────────────────

@router.websocket("/{course_id}/ws")
async def chatroom_ws(
    course_id: int,
    websocket: WebSocket,
    token: str = Query(...),
):
    """Real-time WebSocket endpoint. Auth via ?token=<jwt>."""
    from app.core.database import SessionLocal

    db = SessionLocal()
    try:
        user = await auth_functions.verify_token(token, db)
    except Exception:
        await websocket.close(code=4001)
        db.close()
        return

    try:
        _check_room_access(db, course_id, user)
    except HTTPException:
        await websocket.close(code=4003)
        db.close()
        return

    role_str = user.role.value
    conn = _Conn(websocket, user.id, user.email, role_str)
    await manager.connect(course_id, conn)

    # Notify others
    await manager.broadcast(course_id, {
        "type": "user_joined",
        "data": {"user_id": user.id, "email": user.email, "role": role_str,
                 "online": manager.online_count(course_id)},
    }, exclude=conn)

    # Send online count to joiner
    await manager.send_to(conn, {
        "type": "room_info",
        "data": {"online": manager.online_count(course_id)},
    })

    try:
        while True:
            raw = await websocket.receive_text()
            try:
                frame = json.loads(raw)
            except Exception:
                await manager.send_to(conn, {"type": "error", "data": {"detail": "Invalid JSON"}})
                continue

            frame_type = frame.get("type", "")

            # ── Typing indicator ─────────────────────────────────────────────
            if frame_type == "typing":
                await manager.broadcast(course_id, {
                    "type": "typing",
                    "data": {
                        "user_id": conn.user_id,
                        "email": conn.email,
                        "is_typing": bool(frame.get("is_typing", False)),
                    },
                }, exclude=conn)

            # ── Text message ─────────────────────────────────────────────────
            elif frame_type == "message":
                content = (frame.get("content") or "").strip()
                if not content:
                    continue
                parent_id = frame.get("parent_id")
                msg = ChatRoomMessage(
                    course_id=course_id,
                    sender_id=conn.user_id,
                    sender_email=conn.email,
                    sender_role=role_str,
                    content=content,
                    message_type="text",
                    parent_id=parent_id,
                )
                db.add(msg)
                db.commit()
                db.refresh(msg)
                payload = _serialize_message(db, msg)
                await manager.broadcast(course_id, {"type": "message", "data": payload})

            # ── Announcement (faculty / admin) ────────────────────────────────
            elif frame_type == "announcement":
                if user.role not in (UserRole.FACULTY, UserRole.ADMIN):
                    await manager.send_to(conn, {"type": "error", "data": {"detail": "Not authorised"}})
                    continue
                content = (frame.get("content") or "").strip()
                if not content:
                    continue
                msg = ChatRoomMessage(
                    course_id=course_id,
                    sender_id=conn.user_id,
                    sender_email=conn.email,
                    sender_role=role_str,
                    content=content,
                    message_type="announcement",
                    is_announcement=True,
                )
                db.add(msg)
                db.commit()
                db.refresh(msg)
                payload = _serialize_message(db, msg)
                await manager.broadcast(course_id, {"type": "announcement", "data": payload})

            # ── File share ───────────────────────────────────────────────────
            elif frame_type == "file":
                upload_id = frame.get("upload_id")
                if not upload_id:
                    continue
                upload = db.query(CourseUpload).filter_by(id=upload_id).first()
                # only this course's own files, and only ones the sender uploaded (or staff of the
                # course): otherwise a member could republish someone else's submission to the room
                if (
                    not upload
                    or upload.course_id != course_id
                    or not (upload.uploader_id == user.id or user.role == UserRole.ADMIN or course_access.is_course_teacher(user, upload.course))
                ):
                    await manager.send_to(conn, {"type": "error", "data": {"detail": "Upload not found"}})
                    continue
                msg = ChatRoomMessage(
                    course_id=course_id,
                    sender_id=conn.user_id,
                    sender_email=conn.email,
                    sender_role=role_str,
                    content=upload.name,
                    message_type="file",
                    upload_id=upload_id,
                )
                db.add(msg)
                db.commit()
                db.refresh(msg)
                payload = _serialize_message(db, msg)
                await manager.broadcast(course_id, {"type": "message", "data": payload})

            else:
                await manager.send_to(conn, {"type": "error", "data": {"detail": f"Unknown type: {frame_type}"}})

    except WebSocketDisconnect:
        pass
    except Exception as e:
        logger.error(f"[ChatroomWS] Error for {conn.email} in course {course_id}: {e}")
    finally:
        manager.disconnect(course_id, conn)
        db.close()
        # Use snapshot from _Conn (user obj may be detached after db.close())
        await manager.broadcast(course_id, {
            "type": "user_left",
            "data": {"user_id": conn.user_id, "email": conn.email,
                     "online": manager.online_count(course_id)},
        })


# ── HTTP: Messages ────────────────────────────────────────────────────────────

@router.get("/{course_id}/messages/")
async def get_messages(
    course_id: int,
    before_id: Optional[int] = Query(None, description="Paginate: load messages older than this ID"),
    limit: int = Query(50, ge=1, le=100),
    search: Optional[str] = Query(None),
    pinned_only: bool = Query(False),
    parent_id: Optional[int] = Query(None, description="Get thread replies for a message"),
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
):
    _check_room_access(db, course_id, current_user)

    q = db.query(ChatRoomMessage).filter(
        ChatRoomMessage.course_id == course_id,
        ChatRoomMessage.is_deleted == False,
    )

    if parent_id is not None:
        q = q.filter(ChatRoomMessage.parent_id == parent_id)

    if pinned_only:
        q = q.filter(ChatRoomMessage.is_pinned == True)
    if search:
        q = q.filter(ChatRoomMessage.content.ilike(f"%{search}%"))
    if before_id:
        q = q.filter(ChatRoomMessage.id < before_id)

    # Fetch one extra to detect if more exist
    rows = q.order_by(ChatRoomMessage.id.desc()).limit(limit + 1).all()
    has_more = len(rows) > limit
    rows = rows[:limit]
    rows.reverse()  # oldest first

    return {"messages": [_serialize_message(db, m) for m in rows], "has_more": has_more}


@router.delete("/{course_id}/messages/{message_id}/")
async def delete_message(
    course_id: int,
    message_id: int,
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
):
    _check_room_access(db, course_id, current_user)
    msg = db.query(ChatRoomMessage).filter_by(id=message_id, course_id=course_id).first()
    if not msg:
        raise HTTPException(404, "Message not found")

    # Faculty/Admin can delete any; student only own
    if current_user.role == UserRole.STUDENT and msg.sender_id != current_user.id:
        raise HTTPException(403, "Cannot delete others' messages")

    msg.is_deleted = True
    msg.content = None
    db.commit()

    # Notify room
    import asyncio
    asyncio.create_task(
        manager.broadcast(course_id, {"type": "delete", "data": {"message_id": message_id}})
    )
    return {"ok": True}


@router.patch("/{course_id}/messages/{message_id}/pin/")
async def toggle_pin(
    course_id: int,
    message_id: int,
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
):
    _check_room_access(db, course_id, current_user)
    if current_user.role == UserRole.STUDENT:
        raise HTTPException(403, "Only faculty/admin can pin messages")

    msg = db.query(ChatRoomMessage).filter_by(id=message_id, course_id=course_id).first()
    if not msg:
        raise HTTPException(404, "Message not found")

    msg.is_pinned = not msg.is_pinned
    db.commit()

    import asyncio
    asyncio.create_task(
        manager.broadcast(course_id, {
            "type": "pin",
            "data": {"message_id": message_id, "is_pinned": msg.is_pinned},
        })
    )
    return {"message_id": message_id, "is_pinned": msg.is_pinned}


# ── HTTP: Polls ───────────────────────────────────────────────────────────────

@router.get("/{course_id}/polls/")
async def get_polls(
    course_id: int,
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
):
    _check_room_access(db, course_id, current_user)
    polls = db.query(ChatRoomPoll).filter_by(course_id=course_id).order_by(ChatRoomPoll.id.desc()).all()
    return [_serialize_poll(db, p, caller_id=current_user.id) for p in polls]


@router.post("/{course_id}/polls/")
async def create_poll(
    course_id: int,
    body: CreatePollRequest,
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
):
    _check_room_access(db, course_id, current_user)
    if current_user.role == UserRole.STUDENT:
        raise HTTPException(403, "Only faculty/admin can create polls")
    if len(body.options) < 2:
        raise HTTPException(400, "Poll needs at least 2 options")

    options = [{"id": i + 1, "text": opt.strip()} for i, opt in enumerate(body.options)]
    poll = ChatRoomPoll(
        course_id=course_id,
        created_by_id=current_user.id,
        question=body.question,
        options=options,
        closes_at=body.closes_at,
    )
    db.add(poll)
    db.flush()

    # Create a system message in the chatroom for the poll
    msg = ChatRoomMessage(
        course_id=course_id,
        sender_id=current_user.id,
        sender_email=current_user.email,
        sender_role=str(current_user.role),
        content=f"📊 Poll: {body.question}",
        message_type="poll",
        poll_id=poll.id,
    )
    db.add(msg)
    db.commit()
    db.refresh(poll)

    poll_data = _serialize_poll(db, poll, caller_id=current_user.id)

    import asyncio
    asyncio.create_task(
        manager.broadcast(course_id, {"type": "poll_update", "data": poll_data})
    )
    return poll_data


@router.post("/{course_id}/polls/{poll_id}/vote/")
async def vote_poll(
    course_id: int,
    poll_id: int,
    option_id: int = Query(...),
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
):
    _check_room_access(db, course_id, current_user)
    poll = db.query(ChatRoomPoll).filter_by(id=poll_id, course_id=course_id).first()
    if not poll:
        raise HTTPException(404, "Poll not found")
    if poll.is_closed:
        raise HTTPException(400, "Poll is closed")

    valid_ids = {opt["id"] for opt in (poll.options or [])}
    if option_id not in valid_ids:
        raise HTTPException(400, "Invalid option")

    existing = db.query(ChatRoomPollVote).filter_by(poll_id=poll_id, user_id=current_user.id).first()
    if existing:
        existing.option_id = option_id  # change vote
    else:
        db.add(ChatRoomPollVote(poll_id=poll_id, user_id=current_user.id, option_id=option_id))
    db.commit()
    db.refresh(poll)

    poll_data = _serialize_poll(db, poll, caller_id=current_user.id)

    import asyncio
    asyncio.create_task(
        manager.broadcast(course_id, {"type": "poll_update", "data": poll_data})
    )
    return poll_data


@router.patch("/{course_id}/polls/{poll_id}/close/")
async def close_poll(
    course_id: int,
    poll_id: int,
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
):
    _check_room_access(db, course_id, current_user)
    if current_user.role == UserRole.STUDENT:
        raise HTTPException(403, "Only faculty/admin can close polls")
    poll = db.query(ChatRoomPoll).filter_by(id=poll_id, course_id=course_id).first()
    if not poll:
        raise HTTPException(404, "Poll not found")
    poll.is_closed = True
    db.commit()
    db.refresh(poll)
    poll_data = _serialize_poll(db, poll)

    import asyncio
    asyncio.create_task(
        manager.broadcast(course_id, {"type": "poll_update", "data": poll_data})
    )
    return poll_data


@router.get("/{course_id}/online/")
async def online_count(
    course_id: int,
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
):
    _check_room_access(db, course_id, current_user)
    return {"online": manager.online_count(course_id)}


@router.get("/summary/")
async def chatroom_summary(
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
):
    """
    Returns all chatrooms the user can access, ordered by latest activity.
    Includes last message preview, message count in last 24 h, and online count.
    Used by the global quick-access widget and notification polling.
    """
    from datetime import datetime, timedelta
    from sqlalchemy import func as sqlfunc
    from app.models.course import Course
    from app.models.registered_course import RegisteredCourse as RC

    cutoff = datetime.utcnow() - timedelta(hours=24)

    if current_user.role == UserRole.ADMIN:
        courses = db.query(Course).all()
    elif current_user.role == UserRole.FACULTY:
        courses = db.query(Course).filter(Course.instructor_id == current_user.id).all()
    else:
        ids = [r.course_id for r in db.query(RC.course_id).filter(RC.user_id == current_user.id).all()]
        courses = db.query(Course).filter(Course.id.in_(ids)).all() if ids else []

    result = []
    for c in courses:
        recent_count = db.query(sqlfunc.count(ChatRoomMessage.id)).filter(
            ChatRoomMessage.course_id == c.id,
            ChatRoomMessage.is_deleted == False,
            ChatRoomMessage.created_at >= cutoff,
            ChatRoomMessage.message_type.notin_(["system", "poll"]),
        ).scalar() or 0

        last_msg = db.query(ChatRoomMessage).filter(
            ChatRoomMessage.course_id == c.id,
            ChatRoomMessage.is_deleted == False,
            ChatRoomMessage.message_type.notin_(["system", "poll"]),
        ).order_by(ChatRoomMessage.id.desc()).first()

        result.append({
            "course_id": c.id,
            "course_name": c.name,
            "recent_count": recent_count,
            "online": manager.online_count(c.id),
            "last_message": _serialize_message(db, last_msg) if last_msg else None,
        })

    result.sort(
        key=lambda x: x["last_message"]["created_at"] if x["last_message"] else "",
        reverse=True,
    )
    return result

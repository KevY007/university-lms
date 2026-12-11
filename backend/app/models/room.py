from sqlalchemy import Column, Integer, String, Text, UniqueConstraint

from .common import CommonModel, TenantMixin


class Room(TenantMixin, CommonModel):
    """A physical room in the university's registry.

    Admin-managed. Course schedules reference rooms via
    CourseSchedule.room_id; the schedule row's room_number string is kept in
    sync with Room.name so legacy readers and the string-based clash check
    keep working. Deactivating a room (is_active=False) hides it from the
    availability picker without touching existing schedules.
    """

    __tablename__ = "rooms"

    __table_args__ = (UniqueConstraint("institution_id", "name", name="uq_room_institution_name"),)

    name = Column(String(50), nullable=False, index=True)  # e.g. "CS-201"
    building = Column(String(100), nullable=True)
    capacity = Column(Integer, nullable=True)
    room_type = Column(String(30), nullable=False, default="classroom")  # classroom | lab | auditorium | other
    notes = Column(Text, nullable=True)

    def __repr__(self):
        return f"Room(id={self.id}, name={self.name}, type={self.room_type}, active={self.is_active})"

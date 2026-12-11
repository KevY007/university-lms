from datetime import datetime
from sqlalchemy import Column, Integer, String, Boolean, UniqueConstraint

from app.core.database import Base
from app.models.common import TenantMixin


def get_default_semester():
    month = datetime.now().month
    if month == 1 or month >= 9:
        return "Fall"
    elif 2 <= month <= 5:
        return "Spring"
    return "Summer"


class SemesterConfig(TenantMixin, Base):
    """Singleton-style table to track the current active semester.
    
    Semester order per year: Spring -> Summer -> Fall
    When admin advances, the next semester is calculated automatically.
    """
    __tablename__ = "semester_config"
    __table_args__ = (UniqueConstraint("institution_id", name="uq_semester_config_institution"),)

    id = Column(Integer, primary_key=True, autoincrement=True)
    current_semester = Column(String(20), nullable=False, default=get_default_semester)
    current_year = Column(Integer, nullable=False, default=lambda: datetime.now().year)
    is_self_registration_open = Column(Boolean, nullable=False, default=True)

    # Semester ordering: Spring=1, Summer=2, Fall=3
    SEMESTER_ORDER = {"Spring": 1, "Summer": 2, "Fall": 3}
    SEMESTER_SEQUENCE = ["Spring", "Summer", "Fall"]

    def get_next_semester(self):
        """Return (next_semester, next_year) tuple."""
        idx = self.SEMESTER_SEQUENCE.index(self.current_semester)
        if idx == 2:  # Fall -> Spring of next year
            return "Spring", self.current_year + 1
        else:
            return self.SEMESTER_SEQUENCE[idx + 1], self.current_year

    def __repr__(self):
        return f"SemesterConfig(semester={self.current_semester}, year={self.current_year})"

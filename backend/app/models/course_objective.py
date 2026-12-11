from sqlalchemy import Column, ForeignKey, Integer, Numeric, String, Table, Text
from sqlalchemy.orm import relationship

from app.core.database import Base
from .common import ConcreteDataModel, TenantMixin


# Junction tables (no ORM class needed)
quiz_clos = Table(
    'quiz_clos',
    Base.metadata,
    Column('quiz_id', Integer, ForeignKey('quizzes.id', ondelete='CASCADE'), primary_key=True),
    Column('clo_id', Integer, ForeignKey('course_objectives.id', ondelete='CASCADE'), primary_key=True),
    # Junction rows carry the tenant too; they are written explicitly (Core inserts bypass the ORM stamp).
    Column('institution_id', Integer, ForeignKey('institutions.id', ondelete='CASCADE'), nullable=False, index=True),
)

assignment_clos = Table(
    'assignment_clos',
    Base.metadata,
    Column('assignment_id', Integer, ForeignKey('assignments.id', ondelete='CASCADE'), primary_key=True),
    Column('clo_id', Integer, ForeignKey('course_objectives.id', ondelete='CASCADE'), primary_key=True),
    # Junction rows carry the tenant too; they are written explicitly (Core inserts bypass the ORM stamp).
    Column('institution_id', Integer, ForeignKey('institutions.id', ondelete='CASCADE'), nullable=False, index=True),
)


class CourseObjective(TenantMixin, ConcreteDataModel):
    __tablename__ = 'course_objectives'

    course_id = Column(Integer, ForeignKey('courses.id', ondelete='CASCADE'), nullable=False)
    code = Column(String(20), nullable=False)        # e.g. "CLO-1"
    description = Column(Text, nullable=False)
    weight = Column(Numeric(5, 2), nullable=False, default=1.00)

    course = relationship('Course', foreign_keys=[course_id])
    quizzes = relationship('Quiz', secondary=quiz_clos, backref='clos')
    assignments = relationship('Assignment', secondary=assignment_clos, backref='clos')

    def __repr__(self):
        return f"CourseObjective(id={self.id}, code={self.code}, course_id={self.course_id})"

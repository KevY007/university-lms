"""Response schemas for the analytics endpoints (``/insights/*``)."""
from datetime import date, datetime
from typing import Dict, List, Optional

from pydantic import BaseModel


class RangeInfo(BaseModel):
    key: str                      # "30d" | "90d" | "term"
    start: datetime
    end: datetime
    days: int


# ── institution (admin) ───────────────────────────────────────────────────────

class InstitutionHeadline(BaseModel):
    students: int
    teachers: int
    admins: int
    inactive_members: int
    active_courses: int
    enrolments: int
    published_assignments: int
    published_quizzes: int
    submissions_in_range: int
    ai_calls_in_range: int


class CourseFill(BaseModel):
    course_id: int
    name: str
    instructor_name: Optional[str] = None
    semester: Optional[str] = None
    year: Optional[int] = None
    seats: int
    enrolled: int
    fill_pct: float


class EnrolmentPoint(BaseModel):
    date: date
    new: int
    cumulative: int


class DailyUsers(BaseModel):
    date: date
    users: int


class WeeklyUsers(BaseModel):
    week_start: date
    users: int


class ActiveUsers(BaseModel):
    daily: List[DailyUsers]
    weekly: List[WeeklyUsers]
    daily_average: float
    distinct_in_range: int
    source: str = "logins and session heartbeats"


class RoomUsage(BaseModel):
    room_id: int
    name: str
    room_type: str
    capacity: Optional[int] = None
    booked_slots: int
    booked_hours_per_week: float
    available_hours_per_week: float
    utilisation_pct: float
    hours_by_day: Dict[str, float]


class RoomUtilisation(BaseModel):
    rooms: List[RoomUsage]
    overall_pct: float
    day_window: str               # e.g. "08:00-18:00, Mon-Sat"
    basis: str = "active courses of the current term"


class OldestUngraded(BaseModel):
    assignment_id: int
    title: str
    course_id: int
    course_name: str
    waiting: int
    oldest_submitted_at: datetime
    waiting_days: float


class WorkBacklog(BaseModel):
    ungraded_submissions: int
    graded_in_range: int
    submissions_in_range: int
    average_grading_turnaround_hours: Optional[float] = None
    oldest_ungraded: List[OldestUngraded]


class CountByLabel(BaseModel):
    label: str
    count: int


class DailyCount(BaseModel):
    date: date
    count: int


class AiUsageInsight(BaseModel):
    enabled: bool
    daily_quota: Optional[int] = None
    used_today: int
    quota_used_pct: Optional[float] = None
    in_range: int
    by_task: List[CountByLabel]
    by_day: List[DailyCount]


class QuietCourse(BaseModel):
    course_id: int
    name: str
    instructor_name: Optional[str] = None
    enrolled: int
    last_activity: Optional[datetime] = None


class InstitutionInsights(BaseModel):
    range: RangeInfo
    generated_at: datetime
    headline: InstitutionHeadline
    enrolment_by_course: List[CourseFill]
    enrolment_trend: List[EnrolmentPoint]
    active_users: ActiveUsers
    room_utilisation: RoomUtilisation
    work: WorkBacklog
    ai_usage: AiUsageInsight
    quiet_courses: List[QuietCourse]


# ── course (teacher / admin) ──────────────────────────────────────────────────

class CourseSummary(BaseModel):
    id: int
    name: str
    instructor_name: Optional[str] = None
    enrolled: int
    semester: Optional[str] = None
    year: Optional[int] = None


class GradeBucket(BaseModel):
    label: str
    min_pct: int
    max_pct: int
    count: int


class GradeDistribution(BaseModel):
    buckets: List[GradeBucket]
    graded_students: int
    average_pct: Optional[float] = None
    median_pct: Optional[float] = None


class AssignmentInsight(BaseModel):
    id: int
    title: str
    deadline: datetime
    total_marks: float
    expected: int
    submitted: int
    submission_rate_pct: float
    late: int
    graded: int
    average_pct: Optional[float] = None
    plagiarism_flagged: int = 0
    plagiarism_checked: bool = False


class HardQuestion(BaseModel):
    question_id: int
    quiz_id: int
    quiz_title: str
    text: str
    answered: int
    correct_pct: float


class QuizInsight(BaseModel):
    id: int
    title: str
    deadline: datetime
    total_marks: float
    expected: int
    attempts: int
    attempt_rate_pct: float
    average_pct: Optional[float] = None
    hardest_questions: List[HardQuestion]


class RiskReason(BaseModel):
    code: str                     # LOW_AVERAGE | MISSING_WORK | INACTIVE
    detail: str


class AtRiskStudent(BaseModel):
    student_id: int
    name: str
    email: str
    average_pct: Optional[float] = None
    missing_items: int
    last_active: Optional[datetime] = None
    reasons: List[RiskReason]


class EngagementPoint(BaseModel):
    date: date
    active_students: int
    tutor_questions: int
    submissions: int


class PlagiarismSummary(BaseModel):
    assignments_checked: int
    flagged_submissions: int
    highest_similarity_pct: Optional[float] = None


class UnansweredQuestion(BaseModel):
    question: str
    times_asked: int


class TutorUsage(BaseModel):
    questions_asked: int
    answered_from_material: int
    without_material_sources: int
    answered_from_material_pct: Optional[float] = None
    top_unanswered: List[UnansweredQuestion]
    note: str = "Questions are shown without the names of the students who asked them."


class CourseInsights(BaseModel):
    range: RangeInfo
    generated_at: datetime
    course: CourseSummary
    drafts_hidden: int
    grade_distribution: GradeDistribution
    assignments: List[AssignmentInsight]
    quizzes: List[QuizInsight]
    hardest_questions: List[HardQuestion]
    at_risk: List[AtRiskStudent]
    engagement: List[EngagementPoint]
    plagiarism: PlagiarismSummary
    tutor: TutorUsage


# ── student ───────────────────────────────────────────────────────────────────

class StudentCourseProgress(BaseModel):
    course_id: int
    name: str
    teacher_name: Optional[str] = None
    graded_items: int
    submitted: int
    due_so_far: int
    total_items: int
    average_pct: Optional[float] = None
    course_average_pct: Optional[float] = None   # anonymous aggregate, only when >= 3 students are graded
    standing: Optional[str] = None               # "above" | "near" | "below" the course average


class TrendPoint(BaseModel):
    date: datetime
    course_id: int
    course: str
    title: str
    type: str
    score_pct: float


class UpcomingItem(BaseModel):
    kind: str                     # assignment | quiz
    id: int
    course_id: int
    course: str
    title: str
    deadline: datetime
    days_left: float


class AttentionItem(BaseModel):
    kind: str                     # assignment | quiz
    reason: str                   # overdue | low_score
    id: int
    course_id: int
    course: str
    title: str
    detail: str
    when: Optional[datetime] = None


class StudentSummary(BaseModel):
    overall_average_pct: Optional[float] = None
    graded: int
    submitted: int
    overdue: int
    courses: int


class StudentInsights(BaseModel):
    generated_at: datetime
    summary: StudentSummary
    courses: List[StudentCourseProgress]
    trend: List[TrendPoint]
    upcoming: List[UpcomingItem]
    needs_attention: List[AttentionItem]

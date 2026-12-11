"""
Pydantic schemas for handwriting forensics system
"""

from datetime import datetime
from typing import Optional, List, Dict, Any
from decimal import Decimal
from pydantic import BaseModel, Field


# ============= Handwriting Baseline Schemas =============

class HandwritingBaselineSampleBase(BaseModel):
    """Base schema for handwriting baseline samples"""
    sample_number: int = Field(..., ge=1, le=5, description="Sample number (1-5)")
    quality_score: Optional[Decimal] = Field(None, ge=0, le=100, description="Image quality score (0-100)")
    preprocessing_status: str = Field(default='pending', description="pending/processing/completed/failed")
    image_dimensions: Optional[str] = None
    dpi: Optional[int] = None
    is_approved: bool = False
    rejection_reason: Optional[str] = None


class HandwritingBaselineSampleCreate(BaseModel):
    """Schema for creating a baseline sample (file uploaded separately)"""
    sample_number: int = Field(..., ge=1, le=5)


class HandwritingBaselineSample(HandwritingBaselineSampleBase):
    """Complete baseline sample schema"""
    id: int
    student_id: int
    upload_id: Optional[int] = None
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class BaselineEnrollmentStatus(BaseModel):
    """Schema for student's baseline enrollment status"""
    student_id: int
    total_samples: int
    approved_samples: int
    pending_samples: int
    rejected_samples: int
    is_enrollment_complete: bool  # True if >= 3 approved samples
    samples: List[HandwritingBaselineSample]


class BaselineSampleQualityResponse(BaseModel):
    """Response for baseline sample upload"""
    status: str  # 'accepted' or 'rejected'
    sample_number: int
    quality_score: float
    quality_details: Dict[str, Any]
    rejection_reasons: List[str]
    message: str


# ============= Plagiarism Check Schemas =============

class PlagiarismMatch(BaseModel):
    """Individual plagiarism match"""
    submission_id: int
    student_id: int
    similarity: float  # 0-1
    similarity_percent: float  # 0-100
    matched_text_sample: str
    assignment_name: Optional[str] = None  # Name of the assignment the matched submission belongs to


class PlagiarismCheckBase(BaseModel):
    """Base schema for plagiarism checks"""
    check_type: str  # 'tfidf' or 'llm_semantic'
    similarity_score: Decimal = Field(..., ge=0, le=100)
    flagged: bool = False


class PlagiarismCheckCreate(PlagiarismCheckBase):
    """Schema for creating plagiarism check record"""
    submission_id: int
    matched_submission_ids: Optional[str] = None  # JSON string
    matched_snippets: Optional[str] = None  # JSON string


class PlagiarismCheck(PlagiarismCheckBase):
    """Complete plagiarism check schema"""
    id: int
    submission_id: int
    matched_submission_ids: Optional[str] = None
    matched_snippets: Optional[str] = None
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class PlagiarismResult(BaseModel):
    """Plagiarism detection result"""
    similarity_score: float  # 0-100
    matches: List[PlagiarismMatch]
    flagged: bool
    method: str  # 'tfidf_cosine' or 'llm_semantic'


# ============= Writer Verification Schemas =============

class WriterVerificationResultBase(BaseModel):
    """Base schema for writer verification"""
    similarity_score: Decimal = Field(..., ge=0, le=1, description="Similarity score (0-1)")
    confidence_level: str  # 'verified', 'review_needed', 'flagged'
    baseline_comparison_count: int = Field(default=3, ge=0)
    flagged: bool = False


class WriterVerificationResultCreate(WriterVerificationResultBase):
    """Schema for creating writer verification record"""
    submission_id: int
    student_id: int


class WriterVerificationResult(WriterVerificationResultBase):
    """Complete writer verification schema"""
    id: int
    submission_id: int
    student_id: int
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


# ============= Forensic Analysis Schemas =============

class OCRAnalysis(BaseModel):
    """OCR extraction results"""
    text_extracted: str
    confidence: float  # 0-1
    word_count: int
    char_count: int
    status: str  # 'completed' or 'failed'


class PlagiarismAnalysis(BaseModel):
    """Plagiarism analysis summary"""
    score: float  # 0-100
    flagged: bool
    match_count: int
    top_matches: List[PlagiarismMatch]
    method: str


class AuthenticityAnalysis(BaseModel):
    """Writer authentication summary"""
    verified: bool
    confidence: str  # 'verified', 'review_needed', 'flagged'
    similarity_score: float  # 0-1
    flagged: bool
    # Ensemble breakdown surfaced to the review page (optional — older rows omit)
    decision: Optional[str] = None            # 'VERIFIED' | 'UNCERTAIN' | 'FLAGGED' | 'PENDING'
    method: Optional[str] = None              # 'classical_only' | 'ensemble'
    classical_score: Optional[float] = None   # 0-100
    mobilenet_score: Optional[float] = None   # 0-100 (None when MobileNet branch unused)
    baseline_samples_compared: Optional[int] = None


class QualityMetricsResponse(BaseModel):
    """Image quality metrics"""
    dpi: int
    dimensions: List[int]
    file_size_mb: float
    brightness_mean: float
    contrast_std: float
    blur_score: float
    text_density: float
    skew_angle: float
    quality_score: float  # 0-100
    is_acceptable: bool
    rejection_reasons: List[str]


class ForensicReport(BaseModel):
    """Complete forensic analysis report"""
    overall_status: str  # 'verified' or 'flagged'
    flagged_categories: List[str]  # ['plagiarism', 'authenticity', 'quality']
    ocr_analysis: OCRAnalysis
    plagiarism_analysis: PlagiarismAnalysis
    authenticity_analysis: AuthenticityAnalysis
    quality_metrics: QualityMetricsResponse
    recommendation: str
    # Contextual metadata
    assignment_title: Optional[str] = None
    submission_time: Optional[str] = None  # ISO datetime string
    requires_handwriting: Optional[bool] = None
    requires_typed_plagiarism: Optional[bool] = None


class AnalyzeSubmissionRequest(BaseModel):
    """Request to analyze a submission"""
    submission_id: int
    run_ocr: bool = True
    check_plagiarism: bool = True
    verify_writer: bool = True


class AnalyzeSubmissionResponse(BaseModel):
    """Response after triggering analysis"""
    submission_id: int
    status: str  # 'queued', 'processing', 'completed', 'failed'
    message: str
    analysis_started_at: Optional[datetime] = None


# ============= Manual Review Schemas =============

class ManualReviewDecision(BaseModel):
    """Faculty manual review decision"""
    submission_id: int
    decision: str = Field(..., description="approve/request_resubmit/reject/academic_integrity_violation")
    review_notes: Optional[str] = None
    override_plagiarism: Optional[bool] = None
    override_authenticity: Optional[bool] = None


class ManualReviewResponse(BaseModel):
    """Response after manual review"""
    submission_id: int
    decision: str
    reviewed_by_id: int
    reviewed_at: datetime
    message: str


# ============= Comparison Data Schemas =============

class ComparisonData(BaseModel):
    """Data for side-by-side comparison view"""
    submission_id: int
    student_id: int
    submission_image_url: str
    baseline_sample_urls: List[str]
    forensic_report: Optional[ForensicReport] = None


# ============= Extended Assignment Submission Schema =============

class AssignmentSubmissionForensics(BaseModel):
    """Extended assignment submission with forensics data"""
    id: int
    assignment_id: int
    student_id: int
    upload_id: int
    submission_time: datetime
    grade: Optional[Decimal] = None
    graded_by_id: Optional[int] = None
    graded_at: Optional[datetime] = None
    feedback: Optional[str] = None
    
    # Forensics fields
    ocr_text: Optional[str] = None
    ocr_confidence: Optional[Decimal] = None
    ocr_status: str = 'pending'
    preprocessing_metadata: Optional[str] = None  # JSON string
    forensic_analysis_completed: bool = False
    forensic_analysis_at: Optional[datetime] = None
    
    # Relationships
    plagiarism_checks: Optional[List[PlagiarismCheck]] = None
    writer_verification: Optional[WriterVerificationResult] = None

    class Config:
        from_attributes = True


# ============= Forensics Settings Schemas =============

class ForensicsSettingsBase(BaseModel):
    """Base schema for forensics settings"""
    plagiarism_threshold: Decimal = Field(default=Decimal('0.85'), ge=0, le=1, description="Plagiarism detection threshold (0-1)")
    writer_verification_threshold: Decimal = Field(default=Decimal('0.60'), ge=0, le=1, description="Writer verification threshold (0-1)")
    writer_flag_threshold: Decimal = Field(default=Decimal('0.35'), ge=0, le=1, description="Writer flagging threshold (0-1)")
    auto_analyze_on_submission: bool = Field(default=True, description="Automatically analyze on submission")
    require_baseline_samples: bool = Field(default=True, description="Require baseline enrollment")
    min_baseline_samples: int = Field(default=3, ge=1, le=10, description="Minimum baseline samples required")


class ForensicsSettingsCreate(ForensicsSettingsBase):
    """Schema for creating forensics settings"""
    pass


class ForensicsSettingsUpdate(BaseModel):
    """Schema for updating forensics settings (all fields optional)"""
    plagiarism_threshold: Optional[Decimal] = Field(None, ge=0, le=1)
    writer_verification_threshold: Optional[Decimal] = Field(None, ge=0, le=1)
    writer_flag_threshold: Optional[Decimal] = Field(None, ge=0, le=1)
    auto_analyze_on_submission: Optional[bool] = None
    require_baseline_samples: Optional[bool] = None
    min_baseline_samples: Optional[int] = Field(None, ge=1, le=10)


class ForensicsSettings(ForensicsSettingsBase):
    """Complete forensics settings schema"""
    id: int
    updated_by: Optional[int] = None
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True

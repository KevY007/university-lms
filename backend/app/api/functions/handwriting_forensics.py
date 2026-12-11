"""
Business logic functions for handwriting forensics system
"""

from datetime import datetime, timezone
from pathlib import Path
from typing import List, Optional
import json

from fastapi import HTTPException, UploadFile
from sqlalchemy.orm import Session
from sqlalchemy import and_

from app.models.handwriting_forensics import (
    HandwritingBaselineSample,
    WriterVerificationResult
)
from app.models.plagiarism import PlagiarismCheck
from app.models.assignment import AssignmentSubmission, Assignment
from app.models.course_upload import CourseUpload
from app.models.user import User
from app.schemas.handwriting_forensics import (
    HandwritingBaselineSampleCreate,
    BaselineEnrollmentStatus,
    BaselineSampleQualityResponse,
    ForensicReport
)
from app.core.storage import get_storage, tenant_key
from app.core import llm
from app.utils.writer_inputs import baseline_candidate_keys, cleanup as cleanup_query_image, prepare_query_image
from app.core.ai_access import ai_block_reason
from app.utils.forensic_analyzer import ForensicAnalyzer
import cv2
import numpy as np
import shutil
import tempfile as _tempfile

# Local scratch dirs (transient — under OS tempdir, cleaned by OS)
_FORENSIC_TMP = Path(_tempfile.gettempdir()) / "unilms-forensics"
_BASELINES_TMP = _FORENSIC_TMP / "baselines_tmp"
_SUBMISSIONS_CACHE = _FORENSIC_TMP / "submissions_cache"


def _baseline_original_key(student_id: int, sample_number: int, ext: str, institution_id: Optional[int] = None) -> str:
    return tenant_key(institution_id, f"handwriting_baselines/{student_id}/sample_{sample_number}{ext}")


def _baseline_processed_key(student_id: int, sample_number: int, institution_id: Optional[int] = None) -> str:
    return tenant_key(institution_id, f"preprocessed_baselines/{student_id}/sample_{sample_number}_processed.jpg")


def _institution_of_user(db: Session, user_id: int) -> Optional[int]:
    """Institution of a user (the session is tenant-scoped, so only same-institution users resolve)."""
    row = db.query(User.institution_id).filter(User.id == user_id).first()
    return row[0] if row else None
import logging
from app.core.settings import config
from app.utils.image_preprocessor import HandwritingPreprocessor
from app.api.functions import course_upload as upload_functions

logger = logging.getLogger(__name__)


# ==================== Baseline Sample Management ====================

async def get_student_baseline_samples(db: Session, student_id: int) -> List[HandwritingBaselineSample]:
    """Get all baseline samples for a student"""
    samples = db.query(HandwritingBaselineSample).filter(
        HandwritingBaselineSample.student_id == student_id
    ).order_by(HandwritingBaselineSample.sample_number).all()
    return samples


async def get_baseline_enrollment_status(db: Session, student_id: int) -> BaselineEnrollmentStatus:
    """Get student's baseline enrollment status"""
    samples = await get_student_baseline_samples(db, student_id)
    
    approved_count = sum(1 for s in samples if s.is_approved)
    pending_count = sum(1 for s in samples if s.preprocessing_status == 'pending')
    rejected_count = sum(1 for s in samples if not s.is_approved and s.rejection_reason)
    
    return BaselineEnrollmentStatus(
        student_id=student_id,
        total_samples=len(samples),
        approved_samples=approved_count,
        pending_samples=pending_count,
        rejected_samples=rejected_count,
        is_enrollment_complete=approved_count >= 3,  # Minimum 3 approved samples
        samples=samples
    )


async def approve_baseline_sample(db: Session, sample_id: int):
    """Approve a baseline sample"""
    sample = db.query(HandwritingBaselineSample).filter(
        HandwritingBaselineSample.id == sample_id
    ).first()

    if not sample:
        raise HTTPException(status_code=404, detail="Baseline sample not found")

    sample.is_approved = True
    sample.rejection_reason = None
    db.commit()
    db.refresh(sample)

    return {
        "message": "Baseline sample approved successfully",
        "sample_id": sample_id,
        "is_approved": True
    }


async def disapprove_baseline_sample(db: Session, sample_id: int, rejection_reason: str):
    """Disapprove a baseline sample with a reason"""
    sample = db.query(HandwritingBaselineSample).filter(
        HandwritingBaselineSample.id == sample_id
    ).first()

    if not sample:
        raise HTTPException(status_code=404, detail="Baseline sample not found")

    sample.is_approved = False
    sample.rejection_reason = rejection_reason
    db.commit()
    db.refresh(sample)

    return {
        "message": "Baseline sample disapproved",
        "sample_id": sample_id,
        "is_approved": False,
        "rejection_reason": rejection_reason
    }


async def delete_baseline_sample(db: Session, sample_id: int, current_user):
    """
    Delete a baseline sample and its associated files
    
    Permission rules:
    - Students can delete their own samples (pending/rejected only, not approved)
    - Admins can delete any sample
    """
    from app.utils.constant.globals import UserRole
    
    sample = db.query(HandwritingBaselineSample).filter(
        HandwritingBaselineSample.id == sample_id
    ).first()

    if not sample:
        raise HTTPException(status_code=404, detail="Baseline sample not found")

    # Permission check
    is_admin = current_user.role == UserRole.ADMIN
    is_owner = sample.student_id == current_user.id
    
    if not is_admin and not is_owner:
        raise HTTPException(
            status_code=403, 
            detail="You don't have permission to delete this sample"
        )
    
    # Students cannot delete approved samples
    if not is_admin and sample.is_approved:
        raise HTTPException(
            status_code=403,
            detail="Cannot delete approved samples. Contact admin if you need to remove an approved sample."
        )

    # Delete associated files from storage provider (Supabase or local)
    try:
        storage = get_storage()
        if sample.embedding_vector_json:
            data = json.loads(sample.embedding_vector_json)
            original_path = data.get("original_path")
            processed_path = data.get("processed_path")

            if original_path:
                # Tolerate legacy rows that prefixed the key with "data/"
                key = original_path.replace("data/", "", 1).replace("data\\", "", 1)
                storage.delete(key)

            if processed_path:
                key = processed_path.replace("data/", "", 1).replace("data\\", "", 1)
                storage.delete(key)
    except Exception as e:
        logger.warning(f"Failed to delete sample files: {e}")

    # Delete database record
    db.delete(sample)
    db.commit()

    return {
        "message": "Baseline sample deleted successfully",
        "sample_id": sample_id
    }


async def get_baseline_sample_image_path(db: Session, sample_id: int):
    """Get the image path for a baseline sample"""
    sample = db.query(HandwritingBaselineSample).filter(
        HandwritingBaselineSample.id == sample_id
    ).first()

    if not sample:
        raise HTTPException(status_code=404, detail="Baseline sample not found")

    if not sample.embedding_vector_json:
        raise HTTPException(status_code=404, detail="Sample image path not found")

    try:
        data = json.loads(sample.embedding_vector_json)
        original_path = data.get("original_path")

        if not original_path:
            raise HTTPException(status_code=404, detail="Sample image path not found")

        # Strip legacy 'data/' prefix; new rows store the bare storage key.
        image_path = original_path.replace("data/", "", 1).replace("data\\", "", 1)

        return {
            "sample_id": sample_id,
            "image_path": image_path,
            "quality_score": float(sample.quality_score) if sample.quality_score else None,
            "is_approved": sample.is_approved,
            "rejection_reason": sample.rejection_reason
        }
    except json.JSONDecodeError:
        raise HTTPException(status_code=500, detail="Invalid sample data")


async def create_baseline_sample(
    db: Session,
    student_id: int,
    sample_number: int,
    file: UploadFile
) -> BaselineSampleQualityResponse:
    """
    Create a new baseline sample with quality validation
    Returns acceptance/rejection decision
    """
    # Check if sample number already exists for this student
    existing = db.query(HandwritingBaselineSample).filter(
        and_(
            HandwritingBaselineSample.student_id == student_id,
            HandwritingBaselineSample.sample_number == sample_number
        )
    ).first()
    
    if existing:
        # Allow resubmission by deleting old sample
        db.delete(existing)
        db.commit()
    
    # Save file temporarily for quality assessment
    temp_dir = _FORENSIC_TMP / "temp"
    temp_dir.mkdir(parents=True, exist_ok=True)
    
    temp_path = temp_dir / f"baseline_temp_{student_id}_{sample_number}_{file.filename}"
    content = await file.read()
    with open(temp_path, "wb") as f:
        f.write(content)
    await file.seek(0)  # Reset for potential reuse

    # Enhancement + Quality Assessment
    preprocessor = HandwritingPreprocessor()

    # Create enhancement directory
    enhanced_dir = _FORENSIC_TMP / "enhanced_temp"
    enhanced_dir.mkdir(parents=True, exist_ok=True)
    enhanced_path = enhanced_dir / f"enhanced_{student_id}_{sample_number}_{file.filename}"

    # Apply enhancement BEFORE quality assessment
    try:
        enhancement_result = preprocessor.enhance_for_baseline_enrollment(
            temp_path,
            enhanced_path,
            target_dpi=300,
            aggressive_enhancement=True
        )
    except Exception as e:
        # Fallback to original if enhancement fails
        logger.warning(f"Enhancement failed: {e}. Using original image.")
        enhanced_path = temp_path
        enhancement_result = {"operations": ["enhancement_failed"], "error": str(e)}

    # Assess ENHANCED image quality (not original)
    quality_metrics = preprocessor.assess_image_quality(enhanced_path)
    
    if not quality_metrics.is_acceptable:
        # Reject and return reasons
        temp_path.unlink()  # Delete temp file
        if enhanced_path != temp_path and enhanced_path.exists():
            enhanced_path.unlink()  # Delete enhanced temp file
        return BaselineSampleQualityResponse(
            status="rejected",
            sample_number=sample_number,
            quality_score=quality_metrics.quality_score,
            quality_details=quality_metrics.to_dict(),
            rejection_reasons=quality_metrics.rejection_reasons,
            message="Image quality insufficient even after enhancement. Please ensure good lighting, focus, and resolution."
        )
    
    try:
        storage = get_storage()
        _BASELINES_TMP.mkdir(parents=True, exist_ok=True)

        # Stage enhanced + preprocessed images locally, then push to storage
        ext = Path(file.filename).suffix.lower() or ".jpg"
        original_local = _BASELINES_TMP / f"{student_id}_{sample_number}_original{ext}"
        shutil.copy(enhanced_path, original_local)

        processed_local = _BASELINES_TMP / f"{student_id}_{sample_number}_processed.jpg"
        preprocessor.preprocess_for_writer_identification(enhanced_path, processed_local)

        institution_id = _institution_of_user(db, student_id)
        original_key = _baseline_original_key(student_id, sample_number, ext, institution_id)
        processed_key = _baseline_processed_key(student_id, sample_number, institution_id)
        storage.save_path(original_local, original_key, content_type="image/jpeg")
        storage.save_path(processed_local, processed_key, content_type="image/jpeg")

        baseline_sample = HandwritingBaselineSample(
            student_id=student_id,
            sample_number=sample_number,
            upload_id=None,
            quality_score=quality_metrics.quality_score,
            preprocessing_status="completed",
            image_dimensions=f"{quality_metrics.dimensions[0]}x{quality_metrics.dimensions[1]}",
            dpi=quality_metrics.dpi,
            embedding_vector_json=json.dumps({
                "original_path": original_key,
                "processed_path": processed_key,
                "enhancement_applied": True,
                "enhancement_operations": enhancement_result.get("operations", []),
                "original_dpi": enhancement_result.get("original_dpi", quality_metrics.dpi),
                "scale_factor": enhancement_result.get("scale_factor", 1.0)
            }),
            is_approved=True,
            rejection_reason=None
        )

        db.add(baseline_sample)
        db.commit()
        db.refresh(baseline_sample)

        # Clean up local staging
        for p in (temp_path, original_local, processed_local):
            try:
                p.unlink()
            except FileNotFoundError:
                pass
        if enhanced_path != temp_path and enhanced_path.exists():
            enhanced_path.unlink()
        
        return BaselineSampleQualityResponse(
            status="accepted",
            sample_number=sample_number,
            quality_score=quality_metrics.quality_score,
            quality_details=quality_metrics.to_dict(),
            rejection_reasons=[],
            message=f"Baseline sample {sample_number} accepted successfully!"
        )
        
    except Exception as e:
        # Clean up on error
        if temp_path.exists():
            temp_path.unlink()
        raise HTTPException(status_code=500, detail=f"Failed to save baseline sample: {str(e)}")


# ==================== Forensic Analysis ====================

async def analyze_submission(
    db: Session,
    submission_id: int,
    run_ocr: bool = True,
    check_plagiarism: bool = True,
    verify_writer: bool = True
) -> ForensicReport:
    """
    Perform complete forensic analysis on an assignment submission
    """
    # Get submission with upload
    submission = db.query(AssignmentSubmission).filter(
        AssignmentSubmission.id == submission_id
    ).first()
    
    if not submission:
        raise HTTPException(status_code=404, detail="Submission not found")
    
    # Get uploaded file
    upload = db.query(CourseUpload).filter(
        CourseUpload.id == submission.upload_id
    ).first()
    
    if not upload:
        raise HTTPException(status_code=404, detail="Upload file not found")
    
    storage = get_storage()
    upload_path = storage.resolve(upload.location)

    if not upload_path or not upload_path.exists():
        raise HTTPException(status_code=404, detail="Upload file not found")

    # Initialize analyzers
    preprocessor = HandwritingPreprocessor()
    analyzer = ForensicAnalyzer()

    # Quality assessment
    quality_metrics = preprocessor.assess_image_quality(upload_path)

    # Cache preprocessed artefacts under /tmp — pure cache, regenerable
    preprocessed_dir = _SUBMISSIONS_CACHE
    preprocessed_dir.mkdir(parents=True, exist_ok=True)
    preprocessed_path = preprocessed_dir / f"submission_{submission_id}_ocr.jpg"
    
    preprocessor.preprocess_for_ocr(upload_path, preprocessed_path)
    
    # OCR Extraction
    ocr_result = {"text": "", "confidence": 0.0, "word_count": 0, "char_count": 0}
    if run_ocr:
        ocr_result = await analyzer.extract_text_simple(preprocessed_path)

        # pytesseract needs the tesseract binary and silently yields empty text when
        # it is missing or fails. The automatic pipeline (run_forensic_analysis) uses
        # Gemini with a TrOCR fallback instead, so reuse that here rather than letting
        # this endpoint report a failed OCR. Keeps both entrypoints in agreement.
        if not ocr_result.get("text"):
            try:
                from app.utils.gemini_ocr import extract_text_with_fallback

                _blocked = ai_block_reason(db, submission.institution_id)
                if _blocked:
                    raise RuntimeError(f"AI OCR skipped: {_blocked}")
                llm.set_usage_context(submission.institution_id, submission.student_id)
                _text, _conf = await extract_text_with_fallback(preprocessed_path)
                if _text:
                    ocr_result = {
                        "text": _text,
                        "confidence": float(_conf),
                        "word_count": len(_text.split()),
                        "char_count": len(_text),
                        "method": "gemini_fallback",
                    }
            except Exception as _ocr_err:  # noqa: BLE001 - report failure, never 500
                logger.warning(f"[FORENSICS] OCR fallback failed: {_ocr_err}")
        
        # Update submission with OCR results
        submission.ocr_text = ocr_result.get('text', '')
        submission.ocr_confidence = ocr_result.get('confidence', 0.0)
        submission.ocr_status = 'completed' if ocr_result.get('text') else 'failed'
        submission.preprocessing_metadata = json.dumps(quality_metrics.to_dict())
    
    # Plagiarism Detection
    plagiarism_result = {"similarity_score": 0.0, "matches": [], "flagged": False, "method": "none"}
    if check_plagiarism and ocr_result.get('text'):
        # Get all other submissions for the same assignment
        all_submissions = db.query(AssignmentSubmission).filter(
            and_(
                AssignmentSubmission.assignment_id == submission.assignment_id,
                AssignmentSubmission.id != submission_id,
                AssignmentSubmission.ocr_text.isnot(None)
            )
        ).all()
        
        submission_data = [
            {
                'id': sub.id,
                'student_id': sub.student_id,
                'ocr_text': sub.ocr_text
            }
            for sub in all_submissions
        ]
        
        plagiarism_result = await analyzer.check_plagiarism_tfidf(
            ocr_result['text'],
            submission_data
        )
        
        # Save plagiarism check result
        plagiarism_check = PlagiarismCheck(
            submission_id=submission_id,
            check_type='tfidf',
            similarity_score=plagiarism_result['similarity_score'],
            matched_submission_ids=json.dumps([m['submission_id'] for m in plagiarism_result['matches']]),
            matched_snippets=json.dumps(plagiarism_result['matches']),
            flagged=plagiarism_result['flagged']
        )
        db.add(plagiarism_check)
    
    # Writer Verification
    writer_result = {
        "verified": False,
        "confidence": "insufficient_baselines",
        "similarity_score": 0.0,
        "flagged": True
    }
    # What generate_forensic_report() receives. verify_writer() returns the raw
    # verifier dict (numeric confidence, similarity 0-100); ForensicReport wants a
    # confidence *label* and similarity 0-1, so keep a normalised copy alongside it.
    writer_report = dict(writer_result)
    
    if verify_writer:
        # Get student's baseline samples
        baseline_samples = await get_student_baseline_samples(db, submission.student_id)
        approved_samples = [s for s in baseline_samples if s.is_approved]
        
        if len(approved_samples) >= 3:
            # Resolve baseline storage keys from each sample's embedding_vector_json,
            # then download to local cache for the preprocessor + analyzer.
            baseline_paths = []
            for sample in approved_samples:
                if not sample.embedding_vector_json:
                    continue
                try:
                    meta = json.loads(sample.embedding_vector_json)
                except json.JSONDecodeError:
                    continue
                # Enrolment-enhanced original first (same stage as the enhanced submission below);
                # the binarised copy is only a fallback. See app/utils/writer_inputs.py.
                for _key in baseline_candidate_keys(meta):
                    key = _key.replace("data/", "", 1).replace("data\\", "", 1)
                    local = storage.resolve(key)
                    if local and local.exists():
                        baseline_paths.append(local)
                        break
            
            if baseline_paths:
                # Adaptive ensemble writer verification (classical features +
                # per-student adaptive thresholds). Feed the RAW submission image;
                # the ensemble runs its own enhancement internally. Mirrors the
                # run_forensic_analysis path so both entrypoints agree.
                query_path, query_tmp = prepare_query_image(upload_path, f"man{submission_id}")
                try:
                    writer_result = analyzer.verify_writer(
                        query_path,
                        baseline_paths
                    )
                finally:
                    cleanup_query_image(query_tmp)

                _decision = writer_result.get("decision", "ERROR")
                _conf_level, _is_flagged = {
                    "VERIFIED": ("verified", False),
                    "FLAGGED": ("flagged", True),
                    "UNCERTAIN": ("uncertain", False),
                }.get(_decision, ("flagged", True))

                # Save writer verification result
                writer_verification = WriterVerificationResult(
                    submission_id=submission_id,
                    student_id=submission.student_id,
                    similarity_score=round(writer_result.get("similarity_score", 0.0) / 100.0, 4),
                    confidence_level=_conf_level,
                    baseline_comparison_count=len(baseline_paths),
                    flagged=_is_flagged
                )
                db.add(writer_verification)

                writer_report = {
                    "verified": _conf_level == "verified",
                    "confidence": _conf_level,
                    "similarity_score": round(writer_result.get("similarity_score", 0.0) / 100.0, 4),
                    "flagged": _is_flagged,
                }
    
    # Update submission forensic status
    submission.forensic_analysis_completed = True
    submission.forensic_analysis_at = datetime.now(timezone.utc)
    
    db.commit()
    
    # Generate comprehensive report
    report = await analyzer.generate_forensic_report(
        ocr_result,
        plagiarism_result,
        writer_report,
        quality_metrics.to_dict()
    )
    
    return ForensicReport(**report)


async def calculate_image_quality(file_path: str) -> dict:
    """Calculate actual image quality metrics from uploaded file"""
    try:
        # Resolve through storage provider (downloads from Supabase if needed)
        key = file_path.replace("\\", "/").replace("data/", "", 1)
        full_path = get_storage().resolve(key)

        if not full_path or not full_path.exists():
            return get_default_quality_metrics()
        
        # Read image
        img = cv2.imread(str(full_path))
        if img is None:
            return get_default_quality_metrics()
        
        # Get dimensions
        height, width = img.shape[:2]
        
        # Convert to grayscale for analysis
        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        
        # Calculate blur score (Laplacian variance)
        laplacian_var = cv2.Laplacian(gray, cv2.CV_64F).var()
        blur_score = float(laplacian_var)
        
        # Calculate brightness and contrast
        brightness_mean = float(np.mean(gray))
        contrast_std = float(np.std(gray))
        
        # Estimate text density (ratio of dark pixels)
        _, binary = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
        text_density = float((255 - np.mean(binary)) / 255 * 100)
        
        # Calculate quality score (0-100)
        quality_score = 100.0
        rejection_reasons = []
        
        # Check if blur is too high (laplacian variance too low)
        if blur_score < 100:
            quality_score -= 30
            rejection_reasons.append("Image appears blurry")
        
        # Check resolution
        if width < 800 or height < 600:
            quality_score -= 20
            rejection_reasons.append("Low resolution")
        
        # Check brightness
        if brightness_mean < 50 or brightness_mean > 205:
            quality_score -= 15
            rejection_reasons.append("Poor lighting")
        
        # Check contrast
        if contrast_std < 30:
            quality_score -= 15
            rejection_reasons.append("Low contrast")
        
        is_acceptable = quality_score >= 60
        
        return {
            "dpi": 300,
            "dimensions": [width, height],
            "file_size_mb": round(full_path.stat().st_size / (1024 * 1024), 2),
            "brightness_mean": round(brightness_mean, 2),
            "contrast_std": round(contrast_std, 2),
            "blur_score": round(blur_score, 2),
            "text_density": round(text_density, 2),
            "skew_angle": 0.0,
            "quality_score": round(quality_score, 2),
            "is_acceptable": is_acceptable,
            "rejection_reasons": rejection_reasons
        }
        
    except Exception as e:
        print(f"Error calculating quality metrics: {str(e)}")
        return get_default_quality_metrics()


def get_default_quality_metrics() -> dict:
    """Return default quality metrics when calculation fails"""
    return {
        "dpi": 300,
        "dimensions": [0, 0],
        "file_size_mb": 0.0,
        "brightness_mean": 0.0,
        "contrast_std": 0.0,
        "blur_score": 0.0,
        "text_density": 0.0,
        "skew_angle": 0.0,
        "quality_score": 100.0,
        "is_acceptable": True,
        "rejection_reasons": []
    }


async def get_forensic_report(db: Session, submission_id: int) -> Optional[ForensicReport]:
    """Get existing forensic report for a submission"""
    submission = db.query(AssignmentSubmission).filter(
        AssignmentSubmission.id == submission_id
    ).first()
    
    if not submission:
        raise HTTPException(status_code=404, detail="Submission not found")
    
    # Get submission upload for quality analysis
    upload = db.query(CourseUpload).filter(
        CourseUpload.id == submission.upload_id
    ).first()
    
    # Check if forensic analysis has been completed by looking for results
    writer_verification = db.query(WriterVerificationResult).filter(
        WriterVerificationResult.submission_id == submission_id
    ).first()
    
    plagiarism_checks = db.query(PlagiarismCheck).filter(
        PlagiarismCheck.submission_id == submission_id
    ).all()
    
    # Check if forensic analysis has been completed (based on submission status)
    # Show report if analysis was completed, even if some steps failed
    if not submission.forensic_analysis_completed:
        return None
    
    # If analysis completed but no results exist at all (not even OCR), return None
    has_any_results = (
        (submission.ocr_text and len(submission.ocr_text.strip()) > 0) or
        writer_verification is not None or
        len(plagiarism_checks) > 0
    )
    
    if not has_any_results:
        return None

    # Determine if this is a typed-only plagiarism assignment (no handwriting)
    assignment = db.query(Assignment).filter(
        Assignment.id == submission.assignment_id
    ).first()
    is_typed_only = (
        assignment is not None and
        assignment.requires_typed_plagiarism and
        not assignment.requires_handwriting
    )
    # Reconstruct report from existing forensic results
    
    # OCR Analysis - Get from submission if available
    ocr_text = submission.ocr_text if hasattr(submission, 'ocr_text') and submission.ocr_text else ""
    ocr_confidence = submission.ocr_confidence if hasattr(submission, 'ocr_confidence') and submission.ocr_confidence else 0.0
    ocr_status = submission.ocr_status if hasattr(submission, 'ocr_status') and submission.ocr_status else "not_implemented"
    
    ocr_analysis = {
        "text_extracted": ocr_text,
        "confidence": float(ocr_confidence) if ocr_confidence else 0.0,
        "word_count": len(ocr_text.split()) if ocr_text else 0,
        "char_count": len(ocr_text) if ocr_text else 0,
        "status": ocr_status
    }
    
    # Plagiarism Analysis
    top_matches = []
    if plagiarism_checks:
        for check in plagiarism_checks[:5]:  # Top 5 matches
            # Get matched submission IDs from JSON
            matched_ids = json.loads(check.matched_submission_ids) if check.matched_submission_ids else []
            for matched_id in matched_ids:
                matched_sub = db.query(AssignmentSubmission).filter(
                    AssignmentSubmission.id == matched_id
                ).first()
                if matched_sub:
                    # Get the assignment name for the matched submission
                    matched_assignment = db.query(Assignment).filter(
                        Assignment.id == matched_sub.assignment_id
                    ).first()
                    top_matches.append({
                        "submission_id": matched_id,
                        "student_id": matched_sub.student_id,
                        "similarity": float(check.similarity_score) / 100,
                        "similarity_percent": float(check.similarity_score),
                        "matched_text_sample": check.matched_snippets[:200] if check.matched_snippets else "",
                        "assignment_name": matched_assignment.title if matched_assignment else None,
                    })
    
    plagiarism_analysis = {
        "score": float(plagiarism_checks[0].similarity_score) if plagiarism_checks else 0.0,
        "flagged": plagiarism_checks[0].flagged if plagiarism_checks else False,
        "match_count": len(top_matches),
        "top_matches": top_matches,
        "method": plagiarism_checks[0].check_type if plagiarism_checks else "handwriting_features"
    }
    
    # Authenticity Analysis
    # Map the stored confidence_level onto the ensemble "decision" vocabulary the
    # review page renders. The live verifier runs classical-only (use_mobilenet=False),
    # so the final score IS the classical score and there is no MobileNet branch.
    _decision_map = {
        "verified": "VERIFIED",
        "flagged": "FLAGGED",
        "uncertain": "UNCERTAIN",
        "review_needed": "UNCERTAIN",
        "pending": "PENDING",
    }
    if writer_verification:
        _sim = float(writer_verification.similarity_score)  # 0-1
        authenticity_analysis = {
            "verified": writer_verification.confidence_level == "verified",
            "confidence": writer_verification.confidence_level,
            "similarity_score": _sim,
            "flagged": writer_verification.flagged,
            "decision": _decision_map.get(writer_verification.confidence_level, "UNCERTAIN"),
            "method": "classical_only",
            "classical_score": round(_sim * 100, 1),  # 0-100; equals final in classical-only mode
            "mobilenet_score": None,
            "baseline_samples_compared": writer_verification.baseline_comparison_count,
        }
    else:
        # Writer verification failed or wasn't run - use "pending" status
        authenticity_analysis = {
            "verified": False,
            "confidence": "pending",
            "similarity_score": 0.0,
            "flagged": False,
            "decision": "PENDING",
            "method": "classical_only",
            "classical_score": None,
            "mobilenet_score": None,
            "baseline_samples_compared": 0,
        }
    
    # Quality Metrics - Calculate from actual image
    quality_metrics = await calculate_image_quality(upload.location) if upload else get_default_quality_metrics()
    
    # Determine flagged categories
    flagged_categories = []
    if plagiarism_analysis["flagged"]:
        flagged_categories.append("plagiarism")
    
    # Check authenticity - flag if explicitly flagged OR if confidence is uncertain/pending
    if authenticity_analysis["flagged"]:
        flagged_categories.append("authenticity")
    elif authenticity_analysis["confidence"] in ["uncertain", "pending", "flagged"]:
        # Don't automatically flag uncertain - let manual review decide
        pass  
    elif authenticity_analysis["similarity_score"] < 0.35:  # Updated threshold to 0.35
        # Very low similarity score should flag
        flagged_categories.append("authenticity")
    
    if not quality_metrics["is_acceptable"]:
        flagged_categories.append("quality")
    
    # Determine overall status - must be verified to pass
    if is_typed_only:
        # For typed-only assignments, verification is based solely on plagiarism result
        is_verified = not plagiarism_analysis["flagged"]
    else:
        is_verified = (
            authenticity_analysis["verified"] and
            authenticity_analysis["confidence"] == "verified" and
            not plagiarism_analysis["flagged"] and
            quality_metrics["is_acceptable"]
        )
    # Recommendation
    if is_verified:
        if is_typed_only:
            recommendation = "Submission clean. No plagiarism detected."
        else:
            recommendation = "Submission verified. No issues detected."
    elif "plagiarism" in flagged_categories:
        recommendation = "FLAGGED: High similarity to other submissions detected. Manual review required."
    elif "authenticity" in flagged_categories:
        if authenticity_analysis["confidence"] == "pending":
            recommendation = "Writer verification pending or failed. Manual review required."
        elif authenticity_analysis["similarity_score"] < 0.35:
            recommendation = "FLAGGED: Handwriting does not match baseline samples. Manual review required for potential academic integrity violation."
        else:
            recommendation = "UNCERTAIN: Handwriting similarity inconclusive. Manual review recommended."
    else:
        recommendation = "FLAGGED: Quality issues detected. Manual review recommended."
    # Build report
    report = {
        "overall_status": "verified" if is_verified else "flagged",
        "flagged_categories": flagged_categories,
        "ocr_analysis": ocr_analysis,
        "plagiarism_analysis": plagiarism_analysis,
        "authenticity_analysis": authenticity_analysis,
        "quality_metrics": quality_metrics,
        "recommendation": recommendation,
        "assignment_title": assignment.title if assignment else None,
        "submission_time": submission.submission_time.isoformat() if submission.submission_time else None,
        "requires_handwriting": assignment.requires_handwriting if assignment else None,
        "requires_typed_plagiarism": assignment.requires_typed_plagiarism if assignment else None,
    }
    
    return ForensicReport(**report)


async def get_comparison_data(db: Session, submission_id: int):
    """Get data for side-by-side comparison view"""
    submission = db.query(AssignmentSubmission).filter(
        AssignmentSubmission.id == submission_id
    ).first()
    
    if not submission:
        raise HTTPException(status_code=404, detail="Submission not found")
    
    # Get submission upload
    upload = db.query(CourseUpload).filter(
        CourseUpload.id == submission.upload_id
    ).first()
    
    if not upload:
        raise HTTPException(status_code=404, detail="Submission file not found")
    
    # Get baseline samples
    baseline_samples = db.query(HandwritingBaselineSample).filter(
        HandwritingBaselineSample.student_id == submission.student_id,
        HandwritingBaselineSample.is_approved == True
    ).all()
    
    # Extract baseline image storage keys from embedding_vector_json.
    # Frontend hits /api/files/<key>, backend redirects to a signed Supabase URL.
    baseline_images = []
    for sample in baseline_samples:
        if sample.embedding_vector_json:
            try:
                data = json.loads(sample.embedding_vector_json)
                original_path = data.get("original_path")
                if original_path:
                    path = original_path.replace("data/", "", 1).replace("data\\", "", 1)
                    baseline_images.append({
                        "id": sample.id,
                        "sample_number": sample.sample_number,
                        "path": path,
                        "quality_score": sample.quality_score
                    })
            except Exception:
                continue

    submission_path = upload.location.replace("data/", "", 1).replace("data\\", "", 1)
    
    return {
        "submission_id": submission_id,
        "student_id": submission.student_id,
        "submission_image": submission_path,
        "baseline_images": baseline_images
    }

"""
Forensic Analysis Orchestrator
Automatically runs writer verification and plagiarism detection on handwritten submissions
(handwriting verification add-on)
"""

import logging
import cv2
import numpy as np
from pathlib import Path
from sqlalchemy.orm import Session
from app.models.assignment import Assignment, AssignmentSubmission
from app.models.handwriting_forensics import (
    HandwritingBaselineSample,
    WriterVerificationResult,
)
from app.models.plagiarism import PlagiarismCheck
# Typed-document plagiarism (run_text_plagiarism_analysis / detect_text_plagiarism) lives in
# app/api/functions/plagiarism.py; the storage-location helper is shared from there.
from app.api.functions.plagiarism import _resolve_location
from app.core import llm
from app.utils.writer_inputs import baseline_candidate_keys, cleanup as cleanup_query_image, prepare_query_image
from app.core.addons import HANDWRITING_VERIFICATION, addon_enabled
from app.core.ai_access import ai_block_reason
from app.models.course_upload import CourseUpload
from app.utils.image_preprocessor import HandwritingPreprocessor
from app.utils.gemini_ocr import extract_text_with_fallback
from app.utils.task_manager import task_manager
from app.utils.ensemble_verifier import EnsembleWriterVerifier
from app.core.storage import get_storage
from pathlib import Path
import json
import numpy as np
from datetime import datetime, timezone
import asyncio


logger = logging.getLogger(__name__)


async def run_forensic_analysis(submission_id: int, db: Session):
    """
    Run complete forensic analysis on a submission
    Includes:
    1. OCR text extraction (Gemini Vision API with TrOCR fallback)
    2. Writer verification (compare submission vs student's baseline)
    3. Plagiarism detection (compare submission vs other submissions)
    """
    submission = None
    skipped_addon_off = False
    try:
        # Check if task was cancelled before starting
        if task_manager.is_cancelled(submission_id):
            logger.info(f"[FORENSICS] ⛔ Analysis cancelled before start for submission {submission_id}")
            task_manager.unregister_task(submission_id)
            return

        logger.info(f"[FORENSICS] 🔍 Background analysis started for submission {submission_id}")

        # Get submission with related data
        submission = db.query(AssignmentSubmission).filter(
            AssignmentSubmission.id == submission_id
        ).first()

        if not submission:
            logger.error(f"[FORENSICS] ❌ Submission {submission_id} not found (may have been deleted)")
            task_manager.unregister_task(submission_id)
            return

        # Get assignment to check if forensics required
        assignment = db.query(Assignment).filter(
            Assignment.id == submission.assignment_id
        ).first()

        if not assignment:
            logger.error(f"[FORENSICS] ❌ Assignment for submission {submission_id} not found (may have been deleted)")
            # Mark as completed to prevent retries
            submission.forensic_analysis_completed = True
            submission.forensic_analysis_at = datetime.now(timezone.utc)
            submission.ocr_status = 'failed'
            db.commit()
            return

        if not assignment.requires_handwriting:
            logger.info(f"[FORENSICS] ⏭️  Assignment {assignment.id} does not require handwriting analysis - skipping")
            return

        # Add-on gate: the platform administrator enables handwriting verification per institution.
        if not addon_enabled(db, submission.institution_id, HANDWRITING_VERIFICATION):
            logger.info(f"[FORENSICS] ⏭️  Handwriting verification add-on is off for institution {submission.institution_id} - skipping")
            skipped_addon_off = True  # leave the submission untouched so it can be analysed once the add-on is on
            return

        logger.info(f"[FORENSICS] 📋 Processing submission {submission_id} for assignment '{assignment.title}' (Student ID: {submission.student_id})")
        
        # Initialize progress
        submission.forensic_progress = 0
        db.commit()
        
        # Get the uploaded file path
        upload = db.query(CourseUpload).filter(
            CourseUpload.id == submission.upload_id
        ).first()

        if not upload or not upload.location:
            logger.error(f"[FORENSICS] ❌ Upload file not found for submission {submission_id}")
            # Still mark as completed even if file not found
            submission.forensic_analysis_completed = True
            submission.forensic_analysis_at = datetime.now(timezone.utc)
            submission.ocr_status = 'failed'
            db.commit()
            return

        logger.info(f"[FORENSICS] 📁 File located: {upload.location}")

        # Update status: Starting feature extraction (Step 1/4 - 25%)
        submission.ocr_status = 'extracting_features'
        submission.forensic_progress = 25
        db.commit()

        # Extract features from submission
        logger.info(f"[FORENSICS] 🔬 Step 1/4: Extracting handwriting features...")
        submission_features = await extract_handwriting_features(upload.location, submission.student_id, submission_id)

        if submission_features is None or len(submission_features) == 0:
            logger.warning(f"[FORENSICS] ⚠️  Failed to extract features from submission {submission_id}, but marking as analyzed")
            # Persist a fallback writer result so the summary/report render a real
            # status instead of a perpetual "—"/"pending" (file unreadable → review).
            _persist_failed_writer_result(db, submission, reason="feature_extraction_failed")
            # Still mark as completed even if feature extraction fails
            submission.forensic_analysis_completed = True
            submission.forensic_analysis_at = datetime.now(timezone.utc)
            submission.ocr_status = 'failed'
            db.commit()
            return

        logger.info(f"[FORENSICS] ✅ Features extracted successfully")

        # Check cancellation before OCR
        if task_manager.is_cancelled(submission_id):
            logger.info(f"[FORENSICS] ⛔ Analysis cancelled after feature extraction for submission {submission_id}")
            task_manager.unregister_task(submission_id)
            return

        # Update status: Starting OCR (Step 2/4 - 50%)
        submission.forensic_progress = 50
        submission.ocr_status = 'processing'
        db.commit()

        # Run OCR text extraction
        logger.info(f"[FORENSICS] 📝 Step 2/4: Running OCR text extraction (Gemini Vision)...")
        try:
            await extract_ocr_text(upload.location, submission, db)
            logger.info(f"[FORENSICS] ✅ OCR extraction completed")
        except Exception as e:
            if "UPDATE statement" in str(e) or "rolled back" in str(e):
                logger.warning(f"[FORENSICS] ⚠️  Submission {submission_id} was deleted during OCR extraction - aborting analysis")
                return
            logger.error(f"[FORENSICS] ❌ OCR extraction failed: {str(e)}")
            # Continue even if OCR fails

        # Check cancellation before writer verification
        if task_manager.is_cancelled(submission_id):
            logger.info(f"[FORENSICS] ⛔ Analysis cancelled after OCR for submission {submission_id}")
            task_manager.unregister_task(submission_id)
            return

        submission.forensic_progress = 75
        # Update status: Starting writer verification (Step 3/4 - 75%)
        submission.ocr_status = 'verifying_writer'
        db.commit()

        # Run writer verification
        logger.info(f"[FORENSICS] 🔍 Step 3/4: Running writer verification...")
        try:
            await verify_writer(submission, submission_features, db)
            logger.info(f"[FORENSICS] ✅ Writer verification completed")
        except Exception as e:
            if "UPDATE statement" in str(e) or "rolled back" in str(e):
                logger.warning(f"[FORENSICS] ⚠️  Submission {submission_id} was deleted during writer verification - aborting analysis")
                return
            logger.error(f"[FORENSICS] ❌ Writer verification failed: {str(e)}")
            # Continue even if verification fails

        # Check cancellation before plagiarism detection
        if task_manager.is_cancelled(submission_id):
            logger.info(f"[FORENSICS] ⛔ Analysis cancelled after writer verification for submission {submission_id}")
            task_manager.unregister_task(submission_id)
            return

        submission.forensic_progress = 90
        # Update status: Starting plagiarism detection (Step 4/4 - 90%)
        submission.ocr_status = 'checking_plagiarism'
        db.commit()

        # Run plagiarism detection
        logger.info(f"[FORENSICS] 📊 Step 4/4: Running plagiarism detection...")
        try:
            await detect_plagiarism(submission, submission_features, db)
            logger.info(f"[FORENSICS] ✅ Plagiarism detection completed")
        except Exception as e:
            if "UPDATE statement" in str(e) or "rolled back" in str(e):
                logger.warning(f"[FORENSICS] ⚠️  Submission {submission_id} was deleted during plagiarism detection - aborting analysis")
                return
            logger.error(f"[FORENSICS] ❌ Plagiarism detection failed: {str(e)}")
            # Continue even if plagiarism check fails

        submission.forensic_progress = 100
        
        # Update status: analysis finished (100%). The status describes the OCR step: it stays
        # 'failed' when no text was extracted (OCR skipped because AI is off or over quota, or it
        # failed) so the report doesn't present an empty extraction as a success. Writer
        # verification and plagiarism results are unaffected.
        submission.ocr_status = 'completed' if (submission.ocr_text or '').strip() else 'failed'
        db.commit()

        logger.info(f"[FORENSICS] 🎉 Complete forensic analysis finished for submission {submission_id}")

    except asyncio.CancelledError:
        logger.info(f"[FORENSICS] ⛔ Task was cancelled for submission {submission_id}")
        task_manager.unregister_task(submission_id)
        raise  # Re-raise to properly handle cancellation
    except Exception as e:
        if "UPDATE statement" in str(e) or "rolled back" in str(e):
            logger.warning(f"[FORENSICS] ⚠️  Submission {submission_id} was deleted during analysis - aborting")
        else:
            logger.error(f"[FORENSICS] ❌ Error in forensic analysis for submission {submission_id}: {str(e)}")
        # Don't raise - we want to mark as completed anyway
    finally:
        # Unregister task from manager
        task_manager.unregister_task(submission_id)

        # ALWAYS mark forensic analysis as completed, regardless of success/failure
        # This prevents the "pending..." status from showing forever
        if submission and not skipped_addon_off and not task_manager.is_cancelled(submission_id):
            try:
                submission.forensic_progress = 100
                submission.forensic_analysis_completed = True
                submission.forensic_analysis_at = datetime.now(timezone.utc)
                db.commit()
                logger.info(f"[FORENSICS] ✓ Marked submission {submission_id} analysis as completed")
            except Exception as e:
                if "UPDATE statement" in str(e) or "rolled back" in str(e):
                    logger.info(f"[FORENSICS] ℹ️  Submission {submission_id} was deleted - analysis aborted")
                else:
                    logger.error(f"[FORENSICS] ❌ Failed to mark submission as completed: {str(e)}")
                db.rollback()


async def extract_handwriting_features(file_path: str, student_id: int, submission_id: int):
    """Extract handwriting features from uploaded image"""
    try:
        full_path = _resolve_location(file_path)
        if not full_path:
            logger.error(f"File not found: {file_path}")
            return None

        logger.info(f"Processing image at: {full_path}")
        
        # Read image directly with OpenCV
        img = cv2.imread(str(full_path))
        if img is None:
            logger.error(f"Failed to load image: {full_path}")
            return None
        
        # PREPROCESSING for better feature extraction
        # 1. Convert to grayscale
        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        
        # 2. Resize to standard size (helps with scale invariance)
        height, width = gray.shape
        max_dim = 1000
        if max(height, width) > max_dim:
            scale = max_dim / max(height, width)
            new_width = int(width * scale)
            new_height = int(height * scale)
            gray = cv2.resize(gray, (new_width, new_height), interpolation=cv2.INTER_AREA)
        
        # 3. Normalize brightness and contrast
        gray = cv2.equalizeHist(gray)
        
        # 4. Apply slight Gaussian blur to reduce noise
        gray = cv2.GaussianBlur(gray, (3, 3), 0)
        
        # Initialize ORB detector with MORE features for better matching
        orb = cv2.ORB_create(
            nfeatures=2000,  # Increased from 1000 to 2000
            scaleFactor=1.2,
            nlevels=8,
            edgeThreshold=15,
            firstLevel=0,
            WTA_K=2,
            scoreType=cv2.ORB_HARRIS_SCORE,
            patchSize=31,
            fastThreshold=10  # Lower threshold = more features
        )
        
        # Detect keypoints and compute descriptors
        keypoints, descriptors = orb.detectAndCompute(gray, None)
        
        if descriptors is None or len(descriptors) == 0:
            logger.warning(f"No features extracted from submission {submission_id}")
            return None
        
        logger.info(f"Extracted {len(descriptors)} features from submission {submission_id}")
        return descriptors
    
    except Exception as e:
        logger.error(f"Error extracting features from submission {submission_id}: {str(e)}")
        return None


async def extract_ocr_text(file_path: str, submission: AssignmentSubmission, db: Session):
    """Extract text from handwritten submission using Gemini Vision API"""
    try:
        full_path = _resolve_location(file_path)

        if not full_path:
            logger.error(f"[OCR] ❌ File not found: {file_path}")
            submission.ocr_status = 'failed'
            submission.ocr_text = ''
            submission.ocr_confidence = 0.0
            try:
                db.commit()
            except Exception as commit_err:
                logger.warning(f"[OCR] ⚠️  Submission {submission.id} may have been deleted during analysis")
                db.rollback()
            return

        # Institution AI controls (platform switch, admin switch, daily quota). When AI is off the
        # OCR step is skipped and marked failed; writer verification (classical features) still runs.
        blocked = ai_block_reason(db, submission.institution_id)
        if blocked:
            logger.warning(f"[OCR] ⏭️  OCR skipped for submission {submission.id}: {blocked}")
            submission.ocr_status = 'failed'
            submission.ocr_text = ''
            submission.ocr_confidence = 0.0
            try:
                db.commit()
            except Exception:
                db.rollback()
            return
        llm.set_usage_context(submission.institution_id, submission.student_id)

        logger.info(f"[OCR] 🤖 Processing submission {submission.id} with Gemini Vision API...")

        # Extract text using Gemini (with TrOCR fallback)
        extracted_text, confidence = await extract_text_with_fallback(full_path)

        word_count = len(extracted_text.split())
        logger.info(f"[OCR] 📊 Extraction results: {word_count} words, confidence={confidence*100:.1f}%")

        # Update submission with OCR results
        submission.ocr_text = extracted_text
        submission.ocr_confidence = confidence  # Already in 0-1 range
        submission.ocr_status = 'completed' if extracted_text else 'failed'

        try:
            db.commit()
            logger.info(f"[OCR] 💾 Saved: {len(submission.ocr_text)} characters, "
                       f"confidence={confidence*100:.1f}%")
        except Exception as commit_err:
            logger.warning(f"[OCR] ⚠️  Submission {submission.id} was deleted during analysis - skipping OCR save")
            db.rollback()

    except Exception as e:
        logger.error(f"[OCR] ❌ Error in OCR extraction: {str(e)}")
        try:
            submission.ocr_status = 'failed'
            submission.ocr_text = ''
            submission.ocr_confidence = 0.0
            db.commit()
        except:
            logger.warning(f"[OCR] ⚠️  Submission {submission.id} was deleted during analysis")
            db.rollback()


async def verify_writer(submission: AssignmentSubmission, submission_features, db: Session):
    """
    Verify if submission matches student's baseline samples using the adaptive
    ensemble verifier (classical features 60% + MobileNetV3 40%, per-student
    adaptive thresholds with per-baseline consistency guard)
    
    Args:
        submission: AssignmentSubmission database record
        submission_features: DEPRECATED (ignored - kept for backward compatibility)
        db: Database session
        
    Returns:
        None (creates WriterVerificationResult in database)
        
    Thresholds:
        ≥0.60 (60%): VERIFIED - High confidence match
        0.35-0.60 (35-60%): UNCERTAIN - Manual review recommended
        <0.35 (35%) OR outliers >25%: FLAGGED - Likely fraud/error
    """
    try:
        from datetime import datetime, timezone
        import json
        
        # ==================== LOAD BASELINE SAMPLES ====================
        
        # Get student's approved baseline samples
        baseline_samples = db.query(HandwritingBaselineSample).filter(
            HandwritingBaselineSample.student_id == submission.student_id,
            HandwritingBaselineSample.is_approved == True
        ).all()
        
        if not baseline_samples or len(baseline_samples) < 3:
            logger.warning(
                f"Insufficient baseline samples for student {submission.student_id}: "
                f"Found {len(baseline_samples) if baseline_samples else 0}, need minimum 3"
            )
            # Create flagged verification result
            result = WriterVerificationResult(
                submission_id=submission.id,
                student_id=submission.student_id,
                similarity_score=0.0,
                confidence_level="flagged",
                baseline_comparison_count=len(baseline_samples) if baseline_samples else 0,
                flagged=True
            )
            db.add(result)
            db.commit()
            return
        
        logger.info(f"Loading {len(baseline_samples)} baseline samples for student {submission.student_id}")
        
        # ==================== EXTRACT BASELINE IMAGE PATHS ====================
        
        baseline_paths = []

        for baseline in baseline_samples:
            try:
                if not baseline.embedding_vector_json:
                    logger.warning(f"Baseline {baseline.id} has no embedding data")
                    continue

                # Parse JSON metadata
                baseline_data = json.loads(baseline.embedding_vector_json)

                # Verify against the enrolment-enhanced original (the submission gets the same
                # enhancement below); the binarised copy is only a fallback. Mixing stages makes the
                # scores meaningless, see app/utils/writer_inputs.py.
                # Resolve through storage
                for path_key in baseline_candidate_keys(baseline_data):
                    if path_key:
                        full_path = _resolve_location(path_key)
                        if full_path:
                            baseline_paths.append(str(full_path))
                            logger.debug(f"Loaded baseline {baseline.id}: {full_path.name}")
                            break
                else:
                    logger.warning(f"Baseline {baseline.id} file not found in storage")
            
            except json.JSONDecodeError:
                logger.error(f"Baseline {baseline.id} has invalid JSON metadata")
            except Exception as e:
                logger.error(f"Error loading baseline {baseline.id}: {str(e)}")
        
        # Verify we have enough baselines
        if len(baseline_paths) < 3:
            logger.error(
                f"Could not load sufficient baseline images for student {submission.student_id}: "
                f"Found {len(baseline_paths)} files, need minimum 3"
            )
            result = WriterVerificationResult(
                submission_id=submission.id,
                student_id=submission.student_id,
                similarity_score=0.0,
                confidence_level="flagged",
                baseline_comparison_count=len(baseline_paths),
                flagged=True
            )
            db.add(result)
            db.commit()
            return
        
        # ==================== PREPARE SUBMISSION FILE ====================
        
        # Get submission file path from upload relationship (via storage provider)
        submission_path = _resolve_location(submission.upload.location)

        if not submission_path:
            logger.error(f"Submission file not found: {submission.upload.location}")
            raise FileNotFoundError(f"Submission file not found: {submission.upload.location}")

        logger.info(f"Submission file: {submission_path.name} ({submission_path.stat().st_size / 1024:.1f} KB)")
        
        # ==================== ADAPTIVE WRITER VERIFICATION ====================
        #
        # Classical handwriting features (edge-hinge, angular, connected-component,
        # run-length) with per-student adaptive thresholds (mu +/- k*sigma,
        # sigma-floor) and a per-baseline consistency guard. Replaces the
        # patch-based MobileNet-only path.
        #
        # use_mobilenet=False on purpose: the ensemble's MobileNet branch calls
        # WriterVerifier.verify_writer(baselines, query), but the shipped
        # WriterVerifier only exposes the patch-based verify_assignment(), so that
        # branch can never execute (it would just log a warning per submission and
        # fall back to classical anyway). The validated results come from this
        # classical adaptive path. See app/utils/ensemble_verifier.py.

        verifier = EnsembleWriterVerifier(use_mobilenet=False)
        logger.info("\U0001f9e0 Adaptive writer verifier initialized (classical features, CPU)")

        query_path, query_tmp = prepare_query_image(submission_path, f"sub{submission.id}")
        try:
            ensemble_result = verifier.verify(
                baseline_image_paths=baseline_paths,
                query_image_path=str(query_path),
            )
        finally:
            cleanup_query_image(query_tmp)

        decision = ensemble_result.get("decision", "ERROR")

        if decision == "ERROR":
            # No verdict possible (e.g. query/baseline rejected by the quality
            # gate). Treat as flagged so it routes to manual review.
            logger.warning(
                f"[WRITER] Ensemble returned ERROR for submission {submission.id}: "
                f"{ensemble_result.get('error')}"
            )
            median_score = 0.0
            confidence_level = "flagged"
            is_flagged = True
        else:
            # 'score' is the final weighted similarity in percent (0-100).
            median_score = round(ensemble_result.get("score", 0.0) / 100.0, 4)
            # Map ensemble decision onto the existing confidence_level vocabulary
            # so downstream status / teacher-review logic stays unchanged.
            decision_map = {
                "VERIFIED": ("verified", False),
                "FLAGGED": ("flagged", True),
                "UNCERTAIN": ("uncertain", False),
            }
            confidence_level, is_flagged = decision_map.get(decision, ("flagged", True))

        logger.info(
            f"\u2705 Verification complete for submission {submission.id}: "
            f"{confidence_level.upper()} (score: {median_score:.2%}, "
            f"decision: {decision}, method: {ensemble_result.get('method', 'n/a')})"
        )

        # ==================== SAVE RESULTS TO DATABASE ====================
        
        # Create verification result record
        result = WriterVerificationResult(
            submission_id=submission.id,
            student_id=submission.student_id,
            similarity_score=median_score,  # 0.0-1.0
            confidence_level=confidence_level,  # "verified", "uncertain", "flagged"
            baseline_comparison_count=len(baseline_paths),
            flagged=is_flagged
        )
        
        db.add(result)

        try:
            db.commit()
            db.refresh(result)
            logger.info(f"WriterVerificationResult {result.id} created successfully")
        except Exception as commit_err:
            logger.warning(f"[WRITER] ⚠️  Submission {submission.id} was deleted during analysis - skipping writer verification save")
            db.rollback()

    except FileNotFoundError as e:
        logger.error(f"[WRITER] ❌ File not found during writer verification: {str(e)}")
        _persist_failed_writer_result(db, submission, reason="file_not_found")

    except Exception as e:
        logger.error(f"[WRITER] ❌ Error in writer verification: {str(e)}", exc_info=True)
        _persist_failed_writer_result(db, submission, reason="error")


def _persist_failed_writer_result(db: Session, submission: AssignmentSubmission, reason: str = "error"):
    """Ensure a WriterVerificationResult row exists even when verification could not
    run to completion (e.g. submission file unresolvable, unexpected error).

    Without this, the orchestrator marks the submission complete but no result row
    exists, so the submission summary shows "—" and the review page shows "pending"
    forever. Persisting a flagged row routes the submission to manual review and
    lets both surfaces render a real status.
    """
    try:
        db.rollback()
        existing = db.query(WriterVerificationResult).filter(
            WriterVerificationResult.submission_id == submission.id
        ).first()
        if existing:
            return
        db.add(WriterVerificationResult(
            submission_id=submission.id,
            student_id=submission.student_id,
            similarity_score=0.0,
            confidence_level="flagged",
            baseline_comparison_count=0,
            flagged=True,
        ))
        db.commit()
        logger.info(f"[WRITER] Persisted flagged fallback result for submission {submission.id} (reason={reason})")
    except Exception as persist_err:
        logger.warning(f"[WRITER] Could not persist fallback result for submission {submission.id}: {persist_err}")
        db.rollback()


async def detect_plagiarism(submission: AssignmentSubmission, submission_features, db: Session):
    """
    Check for plagiarism against other submissions in the same assignment.
    """
    try:
        # Get all other submissions for this assignment only
        other_submissions = db.query(AssignmentSubmission).filter(
            AssignmentSubmission.assignment_id == submission.assignment_id,
            AssignmentSubmission.id != submission.id
        ).all()

        if not other_submissions:
            logger.info(f"No other submissions to compare for assignment {submission.assignment_id}")
            return
        
        # Compare with each submission
        for other_sub in other_submissions:
            try:
                # Get other submission's file
                other_upload = db.query(CourseUpload).filter(
                    CourseUpload.id == other_sub.upload_id
                ).first()
                
                if not other_upload or not other_upload.location:
                    continue
                
                # Extract features from other submission
                other_features = await extract_handwriting_features(
                    other_upload.location,
                    other_sub.student_id,
                    other_sub.id
                )
                
                if other_features is None or len(other_features) == 0:
                    continue
                
                # Calculate similarity
                similarity = calculate_feature_similarity(submission_features, other_features)
                
                # Threshold: > 0.85 similarity = potential plagiarism
                # Convert to 0-100 scale for database
                similarity_percent = similarity * 100
                is_flagged = similarity > 0.85
                
                # Store matched submission IDs in JSON
                import json
                matched_ids = json.dumps([other_sub.id])
                
                # Save plagiarism check result
                check = PlagiarismCheck(
                    submission_id=submission.id,
                    check_type='handwriting_features',
                    similarity_score=float(similarity_percent),
                    matched_submission_ids=matched_ids,
                    matched_snippets=None,
                    flagged=is_flagged
                )
                db.add(check)
                
                logger.info(f"Plagiarism check: {submission.id} vs {other_sub.id}, similarity={similarity:.2f}, flagged={is_flagged}")

            except Exception as e:
                logger.error(f"Error comparing with submission {other_sub.id}: {str(e)}")
                continue

        try:
            db.commit()
            logger.info(f"Plagiarism detection complete for submission {submission.id}")
        except Exception as commit_err:
            logger.warning(f"[PLAGIARISM] ⚠️  Submission {submission.id} was deleted during analysis - skipping plagiarism save")
            db.rollback()

    except Exception as e:
        logger.error(f"[PLAGIARISM] ❌ Error in plagiarism detection: {str(e)}")
        db.rollback()
        raise


def calculate_feature_similarity(features1, features2):
    """
    Calculate similarity between two feature sets using descriptor matching
    Optimized for handwriting comparison with relaxed matching criteria
    Returns float between 0 (no match) and 1 (perfect match)
    """
    try:
        import cv2
        
        if features1 is None or features2 is None:
            return 0.0
        
        if len(features1) == 0 or len(features2) == 0:
            return 0.0
        
        # Convert to proper format if needed
        if isinstance(features1, list):
            features1 = np.array(features1, dtype=np.uint8)
        if isinstance(features2, list):
            features2 = np.array(features2, dtype=np.uint8)
        
        # Use BFMatcher with Hamming distance for ORB features
        bf = cv2.BFMatcher(cv2.NORM_HAMMING, crossCheck=False)
        
        # Match descriptors - get more candidates
        matches = bf.knnMatch(features1, features2, k=2)
        
        # Apply VERY RELAXED ratio test for handwriting
        # Handwriting varies naturally, so we need to be lenient
        good_matches = []
        for match_pair in matches:
            if len(match_pair) >= 2:
                m, n = match_pair[0], match_pair[1]
                # RELAXED: 0.9 instead of 0.75 (more tolerant of variations)
                if m.distance < 0.9 * n.distance:
                    good_matches.append(m)
            elif len(match_pair) == 1:
                # Single match - include it with distance check
                if match_pair[0].distance < 50:  # Hamming distance threshold
                    good_matches.append(match_pair[0])
        
        # IMPROVED: Also try direct matching with crossCheck for very similar images
        try:
            bf_cross = cv2.BFMatcher(cv2.NORM_HAMMING, crossCheck=True)
            cross_matches = bf_cross.match(features1, features2)
            # Filter by distance threshold
            cross_good = [m for m in cross_matches if m.distance < 50]
            
            # Use whichever gives more matches (more lenient)
            if len(cross_good) > len(good_matches):
                good_matches = cross_good
        except:
            pass
        
        # Calculate similarity score
        # Use MINIMUM feature count for normalization (more lenient)
        min_features = min(len(features1), len(features2))
        if min_features == 0:
            return 0.0
        
        # Base similarity on matches
        base_similarity = len(good_matches) / min_features
        
        # Boost factor for high match counts (reward strong matches)
        if len(good_matches) > min_features * 0.3:  # If >30% features match
            boost = 1.2
            base_similarity = min(base_similarity * boost, 1.0)
        
        logger.info(f"Feature matching: {len(good_matches)} good matches out of {min_features} features = {base_similarity:.1%}")
        
        return min(base_similarity, 1.0)  # Cap at 1.0
        
    except Exception as e:
        logger.error(f"Error calculating similarity: {str(e)}")
        return 0.0

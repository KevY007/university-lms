"""
Typed-document plagiarism analysis.

Runs in the background after a submission to an assignment that has
`requires_typed_plagiarism` enabled: extracts the document text and compares it
against the other submissions to the same assignment using TF-IDF cosine similarity.
"""

import asyncio
import json
import logging
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy.orm import Session

from app.core.storage import get_storage
from app.models.assignment import Assignment, AssignmentSubmission
from app.models.course_upload import CourseUpload
from app.models.plagiarism import PlagiarismCheck
from app.utils.task_manager import task_manager

logger = logging.getLogger(__name__)


def _resolve_location(location: str) -> Path | None:
    """Resolve a stored location string (legacy `data/...` or Supabase key)
    to a local Path through the active storage provider. Returns None if not
    found. Used by the plagiarism check to get a real file handle.
    """
    if not location:
        return None
    key = location.replace("\\", "/").lstrip("/")
    if key.startswith("data/"):
        key = key[len("data/"):]
    p = get_storage().resolve(key)
    if p and p.exists():
        return p
    return None


async def run_text_plagiarism_analysis(submission_id: int, db: Session):
    """
    Run text-based plagiarism analysis on a typed document submission (.txt / .docx / .pdf).
    Progress and status are reported through the submission's `forensic_progress`,
    `ocr_status` and `forensic_analysis_*` columns.

    Phase 1 (50%): Extract plain text from document
    Phase 2 (100%): TF-IDF cosine similarity against other submissions
    """
    submission = None
    try:
        if task_manager.is_cancelled(submission_id):
            task_manager.unregister_task(submission_id)
            return

        logger.info(f"[TEXT_PLAGIARISM] 🔍 Started for submission {submission_id}")

        submission = db.query(AssignmentSubmission).filter(
            AssignmentSubmission.id == submission_id
        ).first()

        if not submission:
            logger.error(f"[TEXT_PLAGIARISM] ❌ Submission {submission_id} not found")
            task_manager.unregister_task(submission_id)
            return

        assignment = db.query(Assignment).filter(
            Assignment.id == submission.assignment_id
        ).first()

        if not assignment or not assignment.requires_typed_plagiarism:
            task_manager.unregister_task(submission_id)
            return

        submission.forensic_progress = 0
        submission.ocr_status = 'processing'
        db.commit()

        upload = db.query(CourseUpload).filter(
            CourseUpload.id == submission.upload_id
        ).first()

        if not upload or not upload.location:
            submission.forensic_analysis_completed = True
            submission.forensic_analysis_at = datetime.now(timezone.utc)
            submission.ocr_status = 'failed'
            db.commit()
            return

        # ── Phase 1: extract text ──────────────────────────────────────────
        logger.info(f"[TEXT_PLAGIARISM] 📝 Phase 1: extracting text from {upload.location}")

        from app.utils.text_extractor import extract_text_from_file, is_typed_document
        full_path = _resolve_location(upload.location)

        if not full_path:
            logger.error(f"[TEXT_PLAGIARISM] ❌ File not found: {upload.location}")
            submission.ocr_status = 'failed'
            submission.forensic_analysis_completed = True
            submission.forensic_analysis_at = datetime.now(timezone.utc)
            db.commit()
            return

        if not is_typed_document(str(full_path)):
            logger.warning(f"[TEXT_PLAGIARISM] ⚠️  Not a typed document: {full_path.suffix}")
            submission.ocr_status = 'failed'
            submission.forensic_analysis_completed = True
            submission.forensic_analysis_at = datetime.now(timezone.utc)
            db.commit()
            return

        text, confidence = extract_text_from_file(str(full_path))

        submission.ocr_text = text
        submission.ocr_confidence = confidence
        submission.ocr_status = 'completed' if text else 'failed'
        submission.forensic_progress = 50
        db.commit()

        if not text:
            logger.warning(f"[TEXT_PLAGIARISM] ⚠️  No text extracted from submission {submission_id}")
            submission.forensic_analysis_completed = True
            submission.forensic_analysis_at = datetime.now(timezone.utc)
            db.commit()
            return

        logger.info(f"[TEXT_PLAGIARISM] ✅ Extracted {len(text.split())} words (confidence={confidence:.0%})")

        if task_manager.is_cancelled(submission_id):
            task_manager.unregister_task(submission_id)
            return

        # ── Phase 2: plagiarism detection ─────────────────────────────────
        logger.info(f"[TEXT_PLAGIARISM] 📊 Phase 2: TF-IDF plagiarism detection")
        submission.ocr_status = 'checking_plagiarism'
        db.commit()

        try:
            await detect_text_plagiarism(submission, text, db)
            logger.info(f"[TEXT_PLAGIARISM] ✅ Plagiarism detection complete")
        except Exception as e:
            logger.error(f"[TEXT_PLAGIARISM] ❌ Plagiarism detection failed: {e}")

        submission.forensic_progress = 100
        submission.ocr_status = 'completed'
        db.commit()

        logger.info(f"[TEXT_PLAGIARISM] 🎉 Analysis complete for submission {submission_id}")

    except asyncio.CancelledError:
        task_manager.unregister_task(submission_id)
        raise
    except Exception as e:
        logger.error(f"[TEXT_PLAGIARISM] ❌ Unexpected error for submission {submission_id}: {e}")
    finally:
        task_manager.unregister_task(submission_id)
        if submission and not task_manager.is_cancelled(submission_id):
            try:
                submission.forensic_progress = 100
                submission.forensic_analysis_completed = True
                submission.forensic_analysis_at = datetime.now(timezone.utc)
                db.commit()
            except Exception as e:
                if "UPDATE statement" not in str(e) and "rolled back" not in str(e):
                    logger.error(f"[TEXT_PLAGIARISM] ❌ Failed to mark completed: {e}")
                db.rollback()


async def detect_text_plagiarism(submission: AssignmentSubmission, text: str, db: Session):
    """
    Compare submission text against all other submissions in the same course
    using TF-IDF cosine similarity.

    For typed (essay/report) assignments: flags at >= 70% similarity.
    For coding assignments: only flags at >= 90% (high similarity) or >= 99% (exact copy),
    because code answers are naturally similar in structure.
    """
    try:
        from sklearn.feature_extraction.text import TfidfVectorizer
        from sklearn.metrics.pairwise import cosine_similarity

        # Determine threshold based on assignment type
        assignment = db.query(Assignment).filter(
            Assignment.id == submission.assignment_id
        ).first()
        is_coding = assignment and getattr(assignment, 'is_coding_assignment', False)

        # Compare only within the same assignment
        other_submissions = db.query(AssignmentSubmission).filter(
            AssignmentSubmission.assignment_id == submission.assignment_id,
            AssignmentSubmission.id != submission.id
        ).all()

        if not other_submissions:
            logger.info(f"[TEXT_PLAGIARISM] No other submissions to compare for assignment {submission.assignment_id}")
            return

        if is_coding:
            # For coding assignments only flag high similarity or exact copies
            TEXT_PLAGIARISM_THRESHOLD = 0.90   # 90% — high similarity
            EXACT_COPY_THRESHOLD = 0.99        # 99% — near-exact copy
        else:
            TEXT_PLAGIARISM_THRESHOLD = 0.70   # 70% — standard typed document threshold
            EXACT_COPY_THRESHOLD = None

        for other_sub in other_submissions:
            try:
                # Use stored ocr_text if available; otherwise extract now
                other_text = other_sub.ocr_text

                if not other_text:
                    other_upload = db.query(CourseUpload).filter(
                        CourseUpload.id == other_sub.upload_id
                    ).first()

                    if not other_upload or not other_upload.location:
                        continue

                    from app.utils.text_extractor import extract_text_from_file, is_typed_document
                    other_path = _resolve_location(other_upload.location)

                    if not other_path or not is_typed_document(str(other_path)):
                        continue

                    other_text, _ = extract_text_from_file(str(other_path))

                if not other_text:
                    continue

                vectorizer = TfidfVectorizer(
                    ngram_range=(1, 2),
                    min_df=1,
                    stop_words='english'
                )
                tfidf_matrix = vectorizer.fit_transform([text, other_text])
                similarity = float(cosine_similarity(tfidf_matrix[0:1], tfidf_matrix[1:2])[0][0])

                similarity_percent = similarity * 100
                if is_coding:
                    # For coding: flag only at high similarity or exact copy
                    is_flagged = similarity >= TEXT_PLAGIARISM_THRESHOLD
                else:
                    is_flagged = similarity >= TEXT_PLAGIARISM_THRESHOLD

                check = PlagiarismCheck(
                    submission_id=submission.id,
                    check_type='tfidf',
                    similarity_score=similarity_percent,
                    matched_submission_ids=json.dumps([other_sub.id]),
                    matched_snippets=None,
                    flagged=is_flagged
                )
                db.add(check)

                logger.info(
                    f"[TEXT_PLAGIARISM] Compared submission {submission.id} vs {other_sub.id}: "
                    f"similarity={similarity:.2%}, flagged={is_flagged}"
                )

            except Exception as e:
                logger.error(f"[TEXT_PLAGIARISM] Error comparing with submission {other_sub.id}: {e}")
                continue

        try:
            db.commit()
        except Exception as e:
            logger.warning(f"[TEXT_PLAGIARISM] ⚠️  Submission may have been deleted during plagiarism save")
            db.rollback()

    except Exception as e:
        logger.error(f"[TEXT_PLAGIARISM] ❌ detect_text_plagiarism error: {e}")
        db.rollback()
        raise

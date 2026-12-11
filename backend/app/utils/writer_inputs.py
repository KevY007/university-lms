"""Matching image stages for writer verification.

The classical verifier enhances every image it is given, so baseline and query images must come from
the SAME processing stage. A baseline is stored twice at enrolment: the enrolment-enhanced original
(``original_path``) and a further binarised/deskewed copy (``processed_path``). Verifying a raw
submission against the binarised copies compares different stages and the scores stop meaning
anything (measured on synthetic writers: same-writer 51 vs different-writer 50). The correct pairing
is the enhanced original for the baselines and the same enrolment enhancement applied to the
submission, which separates them cleanly (94.7 vs 70.8 on the same data).
"""
from __future__ import annotations

import logging
import tempfile
from pathlib import Path
from typing import Iterable, Optional

logger = logging.getLogger(__name__)

_QUERY_TMP = Path(tempfile.gettempdir()) / "unilms-forensics" / "queries"


def baseline_candidate_keys(meta: dict) -> list:
    """Storage keys of one baseline sample in order of preference for verification:
    the enrolment-enhanced original first, the binarised copy only as a fallback."""
    return [k for k in (meta.get("original_path"), meta.get("processed_path")) if k]


def prepare_query_image(submission_path: Path, tag: str) -> tuple[Path, Optional[Path]]:
    """Apply the enrolment enhancement to a submission image.

    Returns ``(path_to_verify, temp_file_or_None)``. If the enhancement fails for any reason the raw
    file is used (the verifier still enhances internally), so verification never fails because of it.
    """
    from app.utils.image_preprocessor import HandwritingPreprocessor

    _QUERY_TMP.mkdir(parents=True, exist_ok=True)
    out = _QUERY_TMP / f"query_{tag}.jpg"
    try:
        HandwritingPreprocessor().enhance_for_baseline_enrollment(
            Path(submission_path), out, target_dpi=300, aggressive_enhancement=True
        )
        if out.exists() and out.stat().st_size > 0:
            return out, out
    except Exception as exc:  # noqa: BLE001 - fall back to the raw image
        logger.warning("[WRITER] Enrolment-style enhancement of the submission failed (%s); using the raw image", exc)
    return Path(submission_path), None


def cleanup(temp: Optional[Path]) -> None:
    if temp is not None:
        try:
            temp.unlink()
        except OSError:
            pass

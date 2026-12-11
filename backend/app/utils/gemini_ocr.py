"""
Gemini Vision for OCR - enhanced handwriting recognition
Uses Google's Gemini vision models (model chain configurable via LLM_VISION_MODELS)
"""

import logging
from pathlib import Path
from typing import Tuple

logger = logging.getLogger(__name__)


class GeminiOCRError(Exception):
    """Custom exception for Gemini OCR-related errors"""
    pass


_MIME = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp", ".bmp": "image/bmp", ".gif": "image/gif"}

OCR_PROMPT = """You are an expert OCR system specialized in handwritten text. Extract ALL text from this handwritten document.

IMPORTANT RULES:
1. Extract every word exactly as written
2. Use single spaces between words (no extra spaces)
3. Use single line breaks between lines
4. Preserve paragraph breaks with double line breaks
5. If text is unclear, make your best educated guess
6. Include ALL content - do not skip or truncate anything
7. Return ONLY the extracted text with NO explanations, notes, or metadata
8. Do NOT add phrases like "Here is the text" or "Extracted content:"

Extract the complete text now:"""


async def extract_text_with_gemini(image_path: Path) -> Tuple[str, float]:
    """
    Extract text from handwritten image using Gemini Vision (through app.core.llm so that the
    model chain, fallbacks, cooldowns and per-institution usage accounting are shared).

    Args:
        image_path: Path to the image file

    Returns:
        Tuple of (extracted_text, confidence_score)

    Raises:
        GeminiOCRError: If extraction fails
    """
    import asyncio

    from app.core import llm

    try:
        image_path = Path(image_path)
        logger.info(f"[Gemini OCR] 📸 Processing image: {image_path.name}")
        if not image_path.exists():
            raise GeminiOCRError(f"Image file not found: {image_path}")
        image_bytes = image_path.read_bytes()
        mime = _MIME.get(image_path.suffix.lower(), "image/jpeg")

        logger.info("[Gemini OCR] 🤖 Sending request to the vision model chain...")
        # The HTTP call is blocking; run it in a worker thread (context vars, e.g. the usage
        # attribution set by the caller, are copied into the thread).
        result = await asyncio.to_thread(llm.complete_vision, OCR_PROMPT, image_bytes, mime)
        extracted_text = (result.text or "").strip()
        if not extracted_text:
            raise GeminiOCRError("Empty response from the vision model")

        # Gemini doesn't provide explicit confidence, so we estimate it
        confidence = calculate_confidence(extracted_text)
        word_count = len(extracted_text.split())
        logger.info(
            f"[Gemini OCR] ✅ Extracted {word_count} words with {confidence*100:.1f}% confidence ({result.model})"
        )
        return extracted_text, confidence

    except GeminiOCRError:
        raise
    except llm.LLMError as e:
        logger.error(f"[Gemini OCR] ❌ Extraction failed: {str(e)}")
        raise GeminiOCRError(f"Gemini OCR failed: {str(e)}")
    except Exception as e:
        logger.error(f"[Gemini OCR] ❌ Extraction failed: {str(e)}")
        raise GeminiOCRError(f"Gemini OCR failed: {str(e)}")


def calculate_confidence(text: str) -> float:
    """
    Estimate confidence score based on text quality
    
    Args:
        text: Extracted text
        
    Returns:
        Confidence score between 0 and 1
    """
    if not text or len(text.strip()) < 10:
        return 0.3  # Low confidence for very short text
    
    # Factors that increase confidence
    word_count = len(text.split())
    has_punctuation = any(c in text for c in '.,!?;:')
    has_uppercase = any(c.isupper() for c in text)
    has_lowercase = any(c.islower() for c in text)
    avg_word_length = len(text.replace(' ', '')) / max(word_count, 1)
    
    # Base confidence for Gemini (generally high)
    base_confidence = 0.85
    
    # Adjust based on text characteristics
    if word_count >= 50:
        base_confidence += 0.05
    if has_punctuation and has_uppercase and has_lowercase:
        base_confidence += 0.05
    if 3 <= avg_word_length <= 8:  # Reasonable word length
        base_confidence += 0.03
    
    # Cap at 0.98 (never claim 100% confidence)
    return min(base_confidence, 0.98)


async def extract_text_async(image_path: Path) -> Tuple[str, float]:
    """
    Async wrapper for Gemini OCR extraction
    Compatible with existing TrOCR interface
    
    Args:
        image_path: Path to the image file
        
    Returns:
        Tuple of (extracted_text, confidence_score)
    """
    return await extract_text_with_gemini(image_path)


# Fallback to TrOCR if Gemini fails
async def extract_text_with_fallback(image_path: Path) -> Tuple[str, float]:
    """
    Try Gemini first, fallback to TrOCR if it fails
    
    Args:
        image_path: Path to the image file
        
    Returns:
        Tuple of (extracted_text, confidence_score)
    """
    try:
        # Try Gemini first
        logger.info("[OCR] Attempting Gemini Vision OCR...")
        return await extract_text_with_gemini(image_path)
    except Exception as e:
        logger.warning(f"[OCR] Gemini failed ({str(e)}), falling back to TrOCR...")
        try:
            from app.utils.trocr_extractor import extract_text_async as trocr_extract
            return await trocr_extract(image_path)
        except Exception as trocr_error:
            logger.error(f"[OCR] Both Gemini and TrOCR failed: {str(trocr_error)}")
            raise GeminiOCRError(f"All OCR methods failed. Gemini: {str(e)}, TrOCR: {str(trocr_error)}")

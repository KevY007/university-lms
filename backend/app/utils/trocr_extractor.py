"""
TrOCR-based text extraction with line detection for handwritten documents
Uses Microsoft's TrOCR model fine-tuned for handwriting recognition
Enhanced with comprehensive error handling and multi-page support
"""

import cv2
import numpy as np
from PIL import Image
from pathlib import Path
from typing import List, Dict, Tuple, Optional
import logging
import traceback

logger = logging.getLogger(__name__)


class TrOCRError(Exception):
    """Custom exception for TrOCR-related errors"""
    pass

# Global model cache
_model = None
_processor = None


def get_trocr_model():
    """
    Lazy load TrOCR model (singleton pattern to avoid reloading)

    Returns:
        Tuple of (processor, model)

    Raises:
        TrOCRError: If model loading fails
    """
    global _model, _processor

    if _model is None or _processor is None:
        try:
            from transformers import TrOCRProcessor, VisionEncoderDecoderModel
            import torch
            import warnings
            import os

            # Suppress ALL transformers warnings (they're expected and safe to ignore)
            warnings.filterwarnings('ignore')
            os.environ['TRANSFORMERS_VERBOSITY'] = 'error'

            logger.info("Loading TrOCR model for handwriting recognition...")

            # Using handwritten model - better for handwriting than printed
            model_name = "microsoft/trocr-large-handwritten"

            # Load processor with use_fast=True to suppress warning
            try:
                _processor = TrOCRProcessor.from_pretrained(
                    model_name,
                    use_fast=True,
                    local_files_only=False
                )
            except Exception as e:
                raise TrOCRError(f"Failed to load TrOCR processor: {str(e)}")

            # Load model (suppress initialization warnings - they're safe for pretrained models)
            try:
                _model = VisionEncoderDecoderModel.from_pretrained(
                    model_name,
                    local_files_only=False
                )

                # Move to GPU if available
                if torch.cuda.is_available():
                    _model = _model.cuda()
                    logger.info("TrOCR model loaded on GPU")
                else:
                    logger.info("TrOCR model loaded on CPU")

                # Set to evaluation mode
                _model.eval()

            except Exception as e:
                raise TrOCRError(f"Failed to load TrOCR model: {str(e)}")

            logger.info("TrOCR model loaded successfully")

        except TrOCRError:
            raise
        except Exception as e:
            logger.error(f"Unexpected error loading TrOCR model: {e}")
            logger.error(traceback.format_exc())
            raise TrOCRError(f"Model loading failed: {str(e)}")

    return _processor, _model


def detect_text_lines(image_path: Path) -> List[Tuple[np.ndarray, Dict]]:
    """
    Detect individual text lines in a handwritten document
    Uses horizontal projection profile method

    Args:
        image_path: Path to image file

    Returns:
        List of (line_image, metadata) tuples

    Raises:
        TrOCRError: If line detection fails
    """
    try:
        # Validate image path
        if not image_path.exists():
            raise TrOCRError(f"Image file not found: {image_path}")

        # Read image
        img = cv2.imread(str(image_path))
        if img is None:
            raise TrOCRError(f"Failed to load image: {image_path}. File may be corrupted.")

        # Validate image dimensions
        if img.shape[0] < 50 or img.shape[1] < 50:
            raise TrOCRError(f"Image too small: {img.shape[1]}x{img.shape[0]}. Minimum: 50x50")

        logger.info(f"Processing image: {img.shape[1]}x{img.shape[0]}")

        # Convert to grayscale
        try:
            gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        except Exception as e:
            raise TrOCRError(f"Failed to convert image to grayscale: {str(e)}")

        # Apply adaptive thresholding to handle varying lighting
        try:
            binary = cv2.adaptiveThreshold(
                gray, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY_INV, 21, 10
            )
        except Exception as e:
            raise TrOCRError(f"Adaptive thresholding failed: {str(e)}")

        # Noise removal
        kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (3, 3))
        binary = cv2.morphologyEx(binary, cv2.MORPH_CLOSE, kernel, iterations=1)

        # Horizontal projection profile to find text lines
        horizontal_proj = np.sum(binary, axis=1)

        # Find line boundaries (where projection goes from low to high and back)
        threshold = np.max(horizontal_proj) * 0.1  # 10% of max
        in_line = False
        line_starts = []
        line_ends = []

        for i, val in enumerate(horizontal_proj):
            if not in_line and val > threshold:
                line_starts.append(i)
                in_line = True
            elif in_line and val < threshold:
                line_ends.append(i)
                in_line = False

        # Handle case where last line extends to bottom
        if len(line_starts) > len(line_ends):
            line_ends.append(len(horizontal_proj) - 1)

        # Extract line images
        lines = []
        for start, end in zip(line_starts, line_ends):
            # Add padding
            padding = 5
            start_padded = max(0, start - padding)
            end_padded = min(img.shape[0], end + padding)

            # Extract line
            line_img = img[start_padded:end_padded, :]

            # Skip very small lines (likely noise)
            if line_img.shape[0] < 10:
                continue

            metadata = {
                'y_start': start_padded,
                'y_end': end_padded,
                'height': end_padded - start_padded,
                'line_number': len(lines) + 1
            }

            lines.append((line_img, metadata))

        logger.info(f"Detected {len(lines)} text lines in image")
        return lines

    except TrOCRError:
        raise
    except Exception as e:
        logger.error(f"Unexpected error in line detection: {e}")
        logger.error(traceback.format_exc())
        raise TrOCRError(f"Line detection failed: {str(e)}")


def extract_text_from_line(line_image: np.ndarray) -> Dict:
    """
    Extract text from a single line using TrOCR
    Returns dict with text and confidence
    """
    try:
        processor, model = get_trocr_model()
        
        # Convert OpenCV image (BGR) to PIL Image (RGB)
        line_rgb = cv2.cvtColor(line_image, cv2.COLOR_BGR2RGB)
        pil_image = Image.fromarray(line_rgb)
        
        # Preprocess for TrOCR
        pixel_values = processor(pil_image, return_tensors="pt").pixel_values
        
        # Generate text
        generated_ids = model.generate(pixel_values)
        text = processor.batch_decode(generated_ids, skip_special_tokens=True)[0]
        
        # TrOCR doesn't provide confidence scores easily, so we estimate quality
        # based on text length and character diversity
        confidence = min(100.0, len(text) * 2.0)  # Rough estimate
        
        return {
            'text': text.strip(),
            'confidence': confidence
        }
        
    except Exception as e:
        logger.error(f"Error extracting text from line: {e}")
        return {
            'text': '',
            'confidence': 0.0
        }


def extract_text_with_trocr(image_path: Path) -> Dict:
    """
    Main function: Extract all text from handwritten image using TrOCR
    Returns dict with full text, line-by-line breakdown, and statistics
    """
    try:
        # Detect text lines
        lines = detect_text_lines(image_path)
        
        if not lines:
            logger.warning(f"No text lines detected in {image_path}")
            return {
                'text': '',
                'confidence': 0.0,
                'word_count': 0,
                'char_count': 0,
                'line_count': 0,
                'lines': []
            }
        
        # Extract text from each line
        extracted_lines = []
        full_text_parts = []
        total_confidence = 0.0
        
        for line_img, metadata in lines:
            result = extract_text_from_line(line_img)
            
            if result['text']:
                line_data = {
                    'line_number': metadata['line_number'],
                    'text': result['text'],
                    'confidence': result['confidence'],
                    'y_position': metadata['y_start']
                }
                extracted_lines.append(line_data)
                full_text_parts.append(result['text'])
                total_confidence += result['confidence']
        
        # Combine results
        full_text = '\n'.join(full_text_parts)
        avg_confidence = total_confidence / len(extracted_lines) if extracted_lines else 0.0
        
        result = {
            'text': full_text,
            'confidence': min(100.0, avg_confidence),
            'word_count': len(full_text.split()),
            'char_count': len(full_text),
            'line_count': len(extracted_lines),
            'lines': extracted_lines
        }
        
        logger.info(f"OCR extracted {result['word_count']} words from {len(extracted_lines)} lines")
        return result
        
    except Exception as e:
        logger.error(f"Error in TrOCR extraction: {e}")
        return {
            'text': '',
            'confidence': 0.0,
            'word_count': 0,
            'char_count': 0,
            'line_count': 0,
            'lines': []
        }


async def extract_text_async(image_path: Path) -> Dict:
    """
    Async wrapper for TrOCR extraction

    Args:
        image_path: Path to image file

    Returns:
        Dict with OCR results
    """
    # TrOCR processing is CPU/GPU intensive, but we'll run it synchronously
    # In production, you might want to use asyncio.to_thread() or a task queue
    return extract_text_with_trocr(image_path)


def extract_text_from_multiple_images(image_paths: List[Path]) -> Dict:
    """
    Extract text from multiple images (e.g., multi-page PDF converted to images)
    Combines results from all pages

    Args:
        image_paths: List of image paths (in order)

    Returns:
        Dict with combined OCR results from all pages

    Raises:
        TrOCRError: If extraction fails
    """
    try:
        if not image_paths:
            raise TrOCRError("No image paths provided")

        logger.info(f"Processing {len(image_paths)} images")

        all_results = []
        combined_text_parts = []
        total_words = 0
        total_chars = 0
        total_lines = 0
        total_confidence = 0.0

        for idx, img_path in enumerate(image_paths, 1):
            try:
                logger.info(f"Extracting text from page {idx}/{len(image_paths)}")

                result = extract_text_with_trocr(img_path)

                if result['text']:
                    combined_text_parts.append(f"[Page {idx}]")
                    combined_text_parts.append(result['text'])
                    combined_text_parts.append("")  # Empty line between pages

                all_results.append({
                    'page_number': idx,
                    'text': result['text'],
                    'confidence': result['confidence'],
                    'word_count': result['word_count'],
                    'char_count': result['char_count'],
                    'line_count': result['line_count'],
                    'lines': result['lines']
                })

                total_words += result['word_count']
                total_chars += result['char_count']
                total_lines += result['line_count']
                total_confidence += result['confidence']

            except Exception as e:
                logger.error(f"Failed to process page {idx}: {e}")
                # Add error placeholder for this page
                all_results.append({
                    'page_number': idx,
                    'text': '',
                    'confidence': 0.0,
                    'word_count': 0,
                    'char_count': 0,
                    'line_count': 0,
                    'lines': [],
                    'error': str(e)
                })

        # Combine all text
        combined_text = '\n'.join(combined_text_parts)

        # Calculate average confidence
        successful_pages = sum(1 for r in all_results if r.get('text'))
        avg_confidence = total_confidence / successful_pages if successful_pages > 0 else 0.0

        logger.info(
            f"Multi-page OCR completed: {successful_pages}/{len(image_paths)} pages successful, "
            f"{total_words} words, {total_lines} lines"
        )

        return {
            'text': combined_text,
            'confidence': min(100.0, avg_confidence),
            'word_count': total_words,
            'char_count': total_chars,
            'line_count': total_lines,
            'page_count': len(image_paths),
            'successful_pages': successful_pages,
            'pages': all_results
        }

    except TrOCRError:
        raise
    except Exception as e:
        logger.error(f"Multi-page OCR failed: {e}")
        logger.error(traceback.format_exc())
        raise TrOCRError(f"Multi-page text extraction failed: {str(e)}")


async def extract_text_from_multiple_images_async(image_paths: List[Path]) -> Dict:
    """
    Async wrapper for multi-page text extraction

    Args:
        image_paths: List of image paths

    Returns:
        Dict with combined OCR results
    """
    return extract_text_from_multiple_images(image_paths)

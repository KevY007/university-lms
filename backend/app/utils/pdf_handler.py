"""
Enhanced PDF Handler for Handwriting Forensics
Handles PDF to image conversion with comprehensive error handling and validation
"""

import logging
from pathlib import Path
from typing import List, Dict, Optional, Tuple
from PIL import Image
import fitz  # PyMuPDF - more reliable than pdf2image
import cv2
import numpy as np

logger = logging.getLogger(__name__)


class PDFHandlerError(Exception):
    """Custom exception for PDF handling errors"""
    pass


class PDFHandler:
    """
    Production-grade PDF handler with comprehensive error handling
    Supports conversion to images with quality validation
    """

    # Configuration
    DEFAULT_DPI = 300
    MIN_DPI = 150
    MAX_DPI = 600
    MAX_FILE_SIZE_MB = 50
    MAX_PAGES = 20  # Prevent memory issues with huge PDFs

    def __init__(self, dpi: int = DEFAULT_DPI):
        """
        Initialize PDF handler

        Args:
            dpi: Resolution for PDF to image conversion (150-600)
        """
        if dpi < self.MIN_DPI or dpi > self.MAX_DPI:
            raise ValueError(f"DPI must be between {self.MIN_DPI} and {self.MAX_DPI}")
        self.dpi = dpi
        self.zoom = dpi / 72  # 72 is the default PDF DPI

    def validate_pdf(self, pdf_path: Path) -> Dict[str, any]:
        """
        Validate PDF file before processing

        Args:
            pdf_path: Path to PDF file

        Returns:
            Dict with validation results

        Raises:
            PDFHandlerError: If validation fails
        """
        try:
            # Check if file exists
            if not pdf_path.exists():
                raise PDFHandlerError(f"PDF file not found: {pdf_path}")

            # Check file size
            file_size_mb = pdf_path.stat().st_size / (1024 * 1024)
            if file_size_mb > self.MAX_FILE_SIZE_MB:
                raise PDFHandlerError(
                    f"PDF file too large ({file_size_mb:.1f}MB). "
                    f"Maximum: {self.MAX_FILE_SIZE_MB}MB"
                )

            # Try to open PDF
            try:
                doc = fitz.open(str(pdf_path))
            except Exception as e:
                raise PDFHandlerError(f"Invalid or corrupted PDF file: {str(e)}")

            # Get page count
            page_count = len(doc)

            if page_count == 0:
                doc.close()
                raise PDFHandlerError("PDF file has no pages")

            if page_count > self.MAX_PAGES:
                doc.close()
                raise PDFHandlerError(
                    f"PDF has too many pages ({page_count}). "
                    f"Maximum: {self.MAX_PAGES} pages"
                )

            # Check if pages have content
            first_page = doc[0]
            text = first_page.get_text().strip()
            images = first_page.get_images()

            # PDF should have either text or images
            has_content = len(text) > 0 or len(images) > 0

            doc.close()

            return {
                "is_valid": True,
                "page_count": page_count,
                "file_size_mb": round(file_size_mb, 2),
                "has_content": has_content,
                "validation_errors": []
            }

        except PDFHandlerError:
            raise
        except Exception as e:
            logger.error(f"Unexpected error validating PDF: {e}")
            raise PDFHandlerError(f"PDF validation failed: {str(e)}")

    def convert_pdf_to_images(
        self,
        pdf_path: Path,
        output_dir: Path,
        prefix: str = "page"
    ) -> List[Dict[str, any]]:
        """
        Convert PDF pages to high-quality images

        Args:
            pdf_path: Path to PDF file
            output_dir: Directory to save images
            prefix: Prefix for image filenames

        Returns:
            List of dicts with page info and image paths

        Raises:
            PDFHandlerError: If conversion fails
        """
        try:
            # Validate PDF first
            validation = self.validate_pdf(pdf_path)
            logger.info(f"PDF validation passed: {validation['page_count']} pages")

            # Create output directory
            output_dir.mkdir(parents=True, exist_ok=True)

            # Open PDF
            doc = fitz.open(str(pdf_path))

            converted_pages = []

            # Convert each page
            for page_num in range(len(doc)):
                try:
                    page = doc[page_num]

                    # Create transformation matrix for DPI
                    mat = fitz.Matrix(self.zoom, self.zoom)

                    # Render page to pixmap
                    pix = page.get_pixmap(matrix=mat, alpha=False)

                    # Convert to PIL Image
                    img_data = pix.tobytes("png")
                    from io import BytesIO
                    pil_image = Image.open(BytesIO(img_data))

                    # Save as high-quality JPEG
                    output_path = output_dir / f"{prefix}_{page_num + 1}.jpg"
                    pil_image.save(output_path, "JPEG", quality=95, dpi=(self.dpi, self.dpi))

                    # Get page dimensions
                    width, height = pil_image.size

                    logger.info(
                        f"Converted page {page_num + 1}/{len(doc)}: "
                        f"{width}x{height} @ {self.dpi} DPI"
                    )

                    converted_pages.append({
                        "page_number": page_num + 1,
                        "image_path": output_path,
                        "width": width,
                        "height": height,
                        "dpi": self.dpi,
                        "file_size_kb": round(output_path.stat().st_size / 1024, 2)
                    })

                except Exception as e:
                    logger.error(f"Failed to convert page {page_num + 1}: {e}")
                    # Continue with other pages
                    continue

            doc.close()

            if not converted_pages:
                raise PDFHandlerError("Failed to convert any pages from PDF")

            logger.info(f"Successfully converted {len(converted_pages)} pages")
            return converted_pages

        except PDFHandlerError:
            raise
        except Exception as e:
            logger.error(f"PDF conversion failed: {e}")
            raise PDFHandlerError(f"Failed to convert PDF to images: {str(e)}")

    def extract_single_page_image(
        self,
        pdf_path: Path,
        output_path: Path,
        page_number: int = 1
    ) -> Dict[str, any]:
        """
        Extract a single page from PDF as image

        Args:
            pdf_path: Path to PDF file
            output_path: Path to save image
            page_number: Page number (1-indexed)

        Returns:
            Dict with page info

        Raises:
            PDFHandlerError: If extraction fails
        """
        try:
            # Validate PDF
            validation = self.validate_pdf(pdf_path)

            if page_number < 1 or page_number > validation['page_count']:
                raise PDFHandlerError(
                    f"Invalid page number {page_number}. "
                    f"PDF has {validation['page_count']} pages"
                )

            # Open PDF
            doc = fitz.open(str(pdf_path))
            page = doc[page_number - 1]  # Convert to 0-indexed

            # Create transformation matrix
            mat = fitz.Matrix(self.zoom, self.zoom)

            # Render page
            pix = page.get_pixmap(matrix=mat, alpha=False)

            # Convert to PIL Image
            img_data = pix.tobytes("png")
            from io import BytesIO
            pil_image = Image.open(BytesIO(img_data))

            # Ensure output directory exists
            output_path.parent.mkdir(parents=True, exist_ok=True)

            # Save
            pil_image.save(output_path, "JPEG", quality=95, dpi=(self.dpi, self.dpi))

            doc.close()

            width, height = pil_image.size

            logger.info(
                f"Extracted page {page_number}: {width}x{height} @ {self.dpi} DPI"
            )

            return {
                "page_number": page_number,
                "image_path": output_path,
                "width": width,
                "height": height,
                "dpi": self.dpi,
                "file_size_kb": round(output_path.stat().st_size / 1024, 2)
            }

        except PDFHandlerError:
            raise
        except Exception as e:
            logger.error(f"Failed to extract page {page_number}: {e}")
            raise PDFHandlerError(f"Page extraction failed: {str(e)}")

    def compare_page_counts(
        self,
        baseline_path: Path,
        submission_path: Path
    ) -> Dict[str, any]:
        """
        Compare page counts between baseline and submission PDFs

        Args:
            baseline_path: Path to baseline PDF
            submission_path: Path to submission PDF

        Returns:
            Dict with comparison results
        """
        try:
            baseline_validation = self.validate_pdf(baseline_path)
            submission_validation = self.validate_pdf(submission_path)

            baseline_pages = baseline_validation['page_count']
            submission_pages = submission_validation['page_count']

            pages_match = baseline_pages == submission_pages

            return {
                "pages_match": pages_match,
                "baseline_pages": baseline_pages,
                "submission_pages": submission_pages,
                "page_difference": abs(baseline_pages - submission_pages),
                "is_valid_comparison": pages_match,
                "error": None if pages_match else (
                    f"Page count mismatch: Baseline has {baseline_pages} pages, "
                    f"submission has {submission_pages} pages"
                )
            }

        except PDFHandlerError as e:
            return {
                "pages_match": False,
                "baseline_pages": 0,
                "submission_pages": 0,
                "page_difference": 0,
                "is_valid_comparison": False,
                "error": str(e)
            }
        except Exception as e:
            logger.error(f"Page count comparison failed: {e}")
            return {
                "pages_match": False,
                "baseline_pages": 0,
                "submission_pages": 0,
                "page_difference": 0,
                "is_valid_comparison": False,
                "error": f"Comparison failed: {str(e)}"
            }

    @staticmethod
    def is_pdf(file_path: Path) -> bool:
        """
        Check if a file is a PDF

        Args:
            file_path: Path to file

        Returns:
            True if file is PDF, False otherwise
        """
        try:
            # Check extension
            if file_path.suffix.lower() != '.pdf':
                return False

            # Check magic bytes (PDF signature)
            with open(file_path, 'rb') as f:
                header = f.read(4)
                return header == b'%PDF'

        except Exception:
            return False

    @staticmethod
    def is_image(file_path: Path) -> bool:
        """
        Check if a file is an image

        Args:
            file_path: Path to file

        Returns:
            True if file is image, False otherwise
        """
        try:
            Image.open(file_path)
            return True
        except Exception:
            return False

    def detect_and_convert(
        self,
        input_path: Path,
        output_dir: Path,
        prefix: str = "converted"
    ) -> List[Dict[str, any]]:
        """
        Automatically detect file type and convert to images

        Args:
            input_path: Path to PDF or image file
            output_dir: Directory to save converted images
            prefix: Prefix for output filenames

        Returns:
            List of converted image info dicts

        Raises:
            PDFHandlerError: If file type unsupported or conversion fails
        """
        try:
            if self.is_pdf(input_path):
                logger.info(f"Detected PDF file: {input_path}")
                return self.convert_pdf_to_images(input_path, output_dir, prefix)

            elif self.is_image(input_path):
                logger.info(f"Detected image file: {input_path}")
                # Copy image to output directory
                output_dir.mkdir(parents=True, exist_ok=True)
                output_path = output_dir / f"{prefix}_1.jpg"

                # Load and save as JPEG with DPI metadata
                img = Image.open(input_path)
                img.save(output_path, "JPEG", quality=95, dpi=(self.dpi, self.dpi))

                width, height = img.size

                return [{
                    "page_number": 1,
                    "image_path": output_path,
                    "width": width,
                    "height": height,
                    "dpi": self.dpi,
                    "file_size_kb": round(output_path.stat().st_size / 1024, 2)
                }]

            else:
                raise PDFHandlerError(
                    f"Unsupported file type: {input_path.suffix}. "
                    "Only PDF and image files are supported."
                )

        except PDFHandlerError:
            raise
        except Exception as e:
            logger.error(f"File detection and conversion failed: {e}")
            raise PDFHandlerError(f"Failed to process file: {str(e)}")


# Convenience functions
def convert_pdf_to_images(
    pdf_path: Path,
    output_dir: Path,
    dpi: int = 300
) -> List[Path]:
    """
    Simple convenience function to convert PDF to images

    Args:
        pdf_path: Path to PDF file
        output_dir: Directory to save images
        dpi: Resolution (default: 300)

    Returns:
        List of image paths
    """
    handler = PDFHandler(dpi=dpi)
    results = handler.convert_pdf_to_images(pdf_path, output_dir)
    return [result['image_path'] for result in results]


def validate_pdf_file(pdf_path: Path) -> Tuple[bool, str]:
    """
    Simple validation function

    Args:
        pdf_path: Path to PDF file

    Returns:
        Tuple of (is_valid, error_message)
    """
    try:
        handler = PDFHandler()
        validation = handler.validate_pdf(pdf_path)
        return True, ""
    except PDFHandlerError as e:
        return False, str(e)

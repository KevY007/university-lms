"""
PDF Processing Module for Multi-Page Handwritten Assignments
Extracts text-containing patches from PDF pages for writer verification
"""

import cv2
import numpy as np
from pathlib import Path
from typing import List, Tuple, Optional
import logging
from PIL import Image
import pymupdf  # PyMuPDF for PDF processing

logger = logging.getLogger(__name__)


class PDFProcessorError(Exception):
    """Custom exception for PDF processing errors"""
    pass


class PDFProcessor:
    """
    Processes multi-page PDF assignments and extracts handwriting patches
    Optimized for CPU performance with intelligent patch selection
    """
    
    def __init__(
        self,
        patch_size: int = 224,
        patches_per_page: int = 12,
        min_text_coverage: float = 0.15,
        max_pages: int = 20
    ):
        """
        Initialize PDF processor
        
        Args:
            patch_size: Size of extracted patches (224x224 for MobileNet)
            patches_per_page: Number of patches to extract per page
            min_text_coverage: Minimum ratio of text pixels in patch (15%)
            max_pages: Maximum pages to process (prevent abuse)
        """
        self.patch_size = patch_size
        self.patches_per_page = patches_per_page
        self.min_text_coverage = min_text_coverage
        self.max_pages = max_pages
        
        logger.info(f"PDFProcessor initialized: {patches_per_page} patches/page, "
                   f"patch_size={patch_size}px")
    
    def pdf_to_images(self, pdf_path: Path, dpi: int = 150) -> List[np.ndarray]:
        """
        Convert PDF pages to grayscale images
        
        Args:
            pdf_path: Path to PDF file
            dpi: Resolution for rendering (150 balances quality/speed)
            
        Returns:
            List of grayscale numpy arrays (one per page)
            
        Raises:
            PDFProcessorError: If PDF cannot be processed
        """
        try:
            if not pdf_path.exists():
                raise PDFProcessorError(f"PDF file not found: {pdf_path}")
            
            # Open PDF
            doc = pymupdf.open(str(pdf_path))
            
            if len(doc) == 0:
                raise PDFProcessorError("PDF contains no pages")
            
            if len(doc) > self.max_pages:
                logger.warning(f"PDF has {len(doc)} pages, limiting to {self.max_pages}")
            
            pages = []
            page_count = min(len(doc), self.max_pages)
            
            for page_num in range(page_count):
                try:
                    page = doc[page_num]
                    
                    # Render page to pixmap at specified DPI
                    zoom = dpi / 72  # 72 DPI is default
                    mat = pymupdf.Matrix(zoom, zoom)
                    pix = page.get_pixmap(matrix=mat, alpha=False)
                    
                    # Convert to numpy array
                    img = np.frombuffer(pix.samples, dtype=np.uint8)
                    img = img.reshape(pix.height, pix.width, pix.n)
                    
                    # Convert to grayscale if needed
                    if pix.n == 3:  # RGB
                        img = cv2.cvtColor(img, cv2.COLOR_RGB2GRAY)
                    elif pix.n == 4:  # RGBA
                        img = cv2.cvtColor(img, cv2.COLOR_RGBA2GRAY)
                    
                    pages.append(img)
                    logger.debug(f"Processed page {page_num + 1}/{page_count}: "
                               f"shape={img.shape}")
                    
                except Exception as e:
                    logger.error(f"Failed to process page {page_num + 1}: {e}")
                    continue
            
            doc.close()
            
            if not pages:
                raise PDFProcessorError("No pages could be extracted from PDF")
            
            logger.info(f"Extracted {len(pages)} pages from PDF")
            return pages
            
        except pymupdf.FileDataError as e:
            raise PDFProcessorError(f"Invalid or corrupted PDF: {e}")
        except Exception as e:
            raise PDFProcessorError(f"PDF processing failed: {e}")
    
    def _detect_text_regions(self, image: np.ndarray) -> np.ndarray:
        """
        Detect regions containing handwritten text using contour detection
        
        Args:
            image: Grayscale image
            
        Returns:
            Binary mask where text regions are white (255)
        """
        # Adaptive thresholding for varying lighting
        binary = cv2.adaptiveThreshold(
            image,
            255,
            cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
            cv2.THRESH_BINARY_INV,  # Invert: text=white, bg=black
            blockSize=21,
            C=10
        )
        
        # Morphological operations to connect text components
        kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (5, 5))
        dilated = cv2.dilate(binary, kernel, iterations=2)
        
        # Remove noise
        opened = cv2.morphologyEx(dilated, cv2.MORPH_OPEN, kernel)
        
        return opened
    
    def _calculate_text_coverage(self, patch: np.ndarray) -> float:
        """
        Calculate ratio of text pixels in patch
        
        Args:
            patch: Grayscale image patch
            
        Returns:
            Float between 0 and 1 (ratio of text pixels)
        """
        # Otsu's binarization
        _, binary = cv2.threshold(patch, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
        
        # Count text pixels (white in inverted image)
        text_pixels = np.sum(binary > 0)
        total_pixels = binary.size
        
        return text_pixels / total_pixels
    
    def extract_patches(
        self,
        image: np.ndarray,
        num_patches: Optional[int] = None
    ) -> List[np.ndarray]:
        """
        Extract patches containing handwriting from image (DETERMINISTIC - grid-based)
        
        Args:
            image: Grayscale image of a page
            num_patches: Number of patches to extract (default: patches_per_page)
            
        Returns:
            List of 224x224 grayscale patches
        """
        if num_patches is None:
            num_patches = self.patches_per_page
        
        height, width = image.shape
        patch_size = self.patch_size
        
        # Detect text regions
        text_mask = self._detect_text_regions(image)
        
        # Use deterministic grid-based sampling instead of random
        patches = []
        
        # Calculate grid stride (50% overlap for better coverage)
        stride = patch_size // 2
        
        # Generate candidate positions using grid
        candidate_positions = []
        for y in range(0, max(1, height - patch_size + 1), stride):
            for x in range(0, max(1, width - patch_size + 1), stride):
                # Calculate text coverage for this position
                if height >= patch_size and width >= patch_size:
                    patch_region = text_mask[y:y+patch_size, x:x+patch_size]
                    text_coverage = np.mean(patch_region > 0)
                    candidate_positions.append((x, y, text_coverage))
        
        # Sort by text coverage (descending) - deterministic ordering
        candidate_positions.sort(key=lambda p: p[2], reverse=True)
        
        # Extract top N patches with highest text coverage
        for x, y, coverage in candidate_positions:
            if len(patches) >= num_patches:
                break
                
            if coverage >= self.min_text_coverage:
                # Ensure patch is within bounds
                if y + patch_size <= height and x + patch_size <= width:
                    patch = image[y:y+patch_size, x:x+patch_size]
                    patches.append(patch)
        
        # Fallback if not enough text-rich patches found
        if len(patches) < num_patches and len(candidate_positions) > 0:
            logger.warning(f"Only found {len(patches)} text-rich patches, adding lower-coverage patches")
            for x, y, coverage in candidate_positions:
                if len(patches) >= num_patches:
                    break
                if y + patch_size <= height and x + patch_size <= width:
                    patch = image[y:y+patch_size, x:x+patch_size]
                    # Avoid duplicate patches
                    is_duplicate = False
                    for existing in patches:
                        if np.array_equal(patch, existing):
                            is_duplicate = True
                            break
                    if not is_duplicate:
                        patches.append(patch)
        
        if len(patches) == 0:
            # Fallback: extract center patch even if low text
            logger.warning("No text-rich patches found, using center patch")
            
            # Resize image if too small
            if width < patch_size or height < patch_size:
                scale = max(patch_size / width, patch_size / height) * 1.1
                image = cv2.resize(image, None, fx=scale, fy=scale)
                height, width = image.shape
            
            center_y = max(0, (height - patch_size) // 2)
            center_x = max(0, (width - patch_size) // 2)
            patch = image[center_y:center_y+patch_size, center_x:center_x+patch_size]
            
            # Resize if needed
            if patch.shape[0] != patch_size or patch.shape[1] != patch_size:
                patch = cv2.resize(patch, (patch_size, patch_size))
            
            patches.append(patch)
        
        logger.debug(f"Extracted {len(patches)} patches deterministically "
                    f"(shape={image.shape}, coverage-based grid sampling)")
        
        return patches
    
    def process_pdf(self, pdf_path: Path) -> Tuple[List[np.ndarray], dict]:
        """
        Complete PDF processing pipeline
        
        Args:
            pdf_path: Path to PDF file
            
        Returns:
            Tuple of (list of patches, metadata dict)
            
        Raises:
            PDFProcessorError: If processing fails
        """
        try:
            logger.info(f"Processing PDF: {pdf_path.name}")
            
            # Convert PDF to images
            pages = self.pdf_to_images(pdf_path)
            
            # Extract patches from each page
            all_patches = []
            page_patch_counts = []
            
            for page_num, page_image in enumerate(pages):
                patches = self.extract_patches(page_image)
                all_patches.extend(patches)
                page_patch_counts.append(len(patches))
                
                logger.debug(f"Page {page_num + 1}: extracted {len(patches)} patches")
            
            if not all_patches:
                raise PDFProcessorError("No valid patches extracted from PDF")
            
            # Metadata
            metadata = {
                'total_pages': len(pages),
                'total_patches': len(all_patches),
                'patches_per_page': page_patch_counts,
                'avg_patches_per_page': np.mean(page_patch_counts),
                'pdf_file': str(pdf_path.name)
            }
            
            logger.info(f"PDF processing complete: {len(all_patches)} patches "
                       f"from {len(pages)} pages")
            
            return all_patches, metadata
            
        except PDFProcessorError:
            raise
        except Exception as e:
            raise PDFProcessorError(f"Unexpected error processing PDF: {e}")
    
    def validate_pdf(self, pdf_path: Path) -> dict:
        """
        Quick validation of PDF quality without full processing
        
        Args:
            pdf_path: Path to PDF file
            
        Returns:
            Dict with validation results
        """
        try:
            doc = pymupdf.open(str(pdf_path))
            
            validation = {
                'valid': True,
                'page_count': len(doc),
                'too_many_pages': len(doc) > self.max_pages,
                'file_size_mb': pdf_path.stat().st_size / (1024 * 1024),
                'warnings': []
            }
            
            if len(doc) == 0:
                validation['valid'] = False
                validation['warnings'].append("PDF contains no pages")
            
            if len(doc) > self.max_pages:
                validation['warnings'].append(
                    f"PDF has {len(doc)} pages (max: {self.max_pages})"
                )
            
            if validation['file_size_mb'] > 50:
                validation['warnings'].append(
                    f"Large file size: {validation['file_size_mb']:.1f}MB"
                )
            
            doc.close()
            return validation
            
        except Exception as e:
            return {
                'valid': False,
                'error': str(e),
                'warnings': [f"Could not open PDF: {e}"]
            }


def process_assignment_pdf(
    pdf_path: Path,
    patches_per_page: int = 12
) -> Tuple[List[np.ndarray], dict]:
    """
    Convenience function to process a PDF assignment
    
    Args:
        pdf_path: Path to PDF file
        patches_per_page: Number of patches per page
        
    Returns:
        Tuple of (patches, metadata)
    """
    processor = PDFProcessor(patches_per_page=patches_per_page)
    return processor.process_pdf(pdf_path)

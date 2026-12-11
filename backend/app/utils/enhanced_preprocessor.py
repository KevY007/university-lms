"""
Enhanced Document Preprocessing Engine
Implements 10-step preprocessing pipeline for robust handwriting analysis

Handles:
- Shadows & uneven illumination
- Paper texture noise
- Lined/ruled paper
- Skewed/rotated pages
- Broken/faded strokes
"""

import numpy as np
import cv2
from pathlib import Path
from typing import Dict, Tuple, Optional, Union
import logging
from skimage.morphology import label
from skimage.measure import regionprops
from skimage.filters import threshold_sauvola

logger = logging.getLogger(__name__)


class DocumentEnhancementEngine:
    """
    Robust document enhancement for handwriting analysis with 10-step pipeline.
    """

    def __init__(self, target_size=(2480, 3508), verbose=False):
        """
        Args:
            target_size: Target size (width, height) - A4 at 300 DPI default
            verbose: Print progress messages
        """
        self.target_size = target_size
        self.verbose = verbose
        self.quality_metrics = {}

    def log(self, msg: str):
        """Log message if verbose mode enabled"""
        if self.verbose:
            logger.info(f"[ENHANCED_PREPROC] {msg}")

    # ==================== STEP 1: LOAD & NORMALIZE ====================

    def load_image(self, source: Union[str, Path, np.ndarray]) -> Tuple[np.ndarray, np.ndarray]:
        """
        Load image from various sources and convert to grayscale.
        
        Args:
            source: File path, numpy array, or PIL Image
            
        Returns:
            Tuple of (original, grayscale)
        """
        if isinstance(source, (str, Path)):
            # File path
            img = cv2.imread(str(source))
            if img is None:
                # Try with PIL
                from PIL import Image
                img = np.array(Image.open(source))
                if len(img.shape) == 3 and img.shape[2] == 4:
                    img = cv2.cvtColor(img, cv2.COLOR_RGBA2BGR)
        elif isinstance(source, np.ndarray):
            img = source.copy()
        else:
            # PIL Image
            from PIL import Image
            img = np.array(source)

        # Convert to grayscale if needed
        if len(img.shape) == 3:
            gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        else:
            gray = img

        return img, gray

    # ==================== STEP 2: ORIENTATION CORRECTION ====================

    def fix_orientation(self, gray: np.ndarray) -> np.ndarray:
        """
        Detect and fix if image is horizontal (landscape) instead of portrait.
        
        Args:
            gray: Grayscale image
            
        Returns:
            Oriented image
        """
        h, w = gray.shape

        # If width > height significantly, it's likely landscape
        if w > h * 1.2:
            self.log("Detected landscape orientation → Rotating to portrait")
            gray = cv2.rotate(gray, cv2.ROTATE_90_CLOCKWISE)

        return gray

    # ==================== STEP 3: DESKEWING ====================

    def deskew(self, gray: np.ndarray) -> Tuple[np.ndarray, float]:
        """
        Correct skew using Hough line detection.
        
        Args:
            gray: Grayscale image
            
        Returns:
            Tuple of (deskewed_image, skew_angle)
        """
        # Detect edges
        edges = cv2.Canny(gray, 50, 150, apertureSize=3)

        # Detect lines
        lines = cv2.HoughLinesP(edges, 1, np.pi/180, threshold=100,
                                minLineLength=gray.shape[1]//4, maxLineGap=10)

        if lines is None or len(lines) < 5:
            self.log("Not enough lines for deskew detection")
            return gray, 0.0

        # Calculate angles of detected lines
        angles = []
        for line in lines:
            x1, y1, x2, y2 = line[0]
            if x2 - x1 != 0:
                angle = np.degrees(np.arctan2(y2 - y1, x2 - x1))
                # Only consider near-horizontal lines
                if -45 < angle < 45:
                    angles.append(angle)

        if len(angles) < 3:
            self.log("Insufficient horizontal lines for deskew")
            return gray, 0.0

        # Median angle (robust to outliers)
        median_angle = np.median(angles)

        # Only correct if skew is significant but not extreme
        if abs(median_angle) < 0.5:
            self.log(f"Skew angle {median_angle:.2f}° is negligible")
            return gray, median_angle

        if abs(median_angle) > 15:
            self.log(f"Skew angle {median_angle:.2f}° too extreme, limiting to 15°")
            median_angle = np.sign(median_angle) * 15

        self.log(f"Correcting skew: {median_angle:.2f}°")

        # Rotate image
        h, w = gray.shape
        center = (w // 2, h // 2)
        M = cv2.getRotationMatrix2D(center, median_angle, 1.0)
        rotated = cv2.warpAffine(gray, M, (w, h),
                                  flags=cv2.INTER_LINEAR,
                                  borderMode=cv2.BORDER_REPLICATE)

        return rotated, median_angle

    # ==================== STEP 4: SHADOW & ILLUMINATION CORRECTION ====================

    def remove_shadows(self, gray: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
        """
        Remove shadows using background estimation and subtraction.

        Method:
        1. Estimate background using large morphological closing
        2. Divide original by background to normalize illumination
        
        Args:
            gray: Grayscale image
            
        Returns:
            Tuple of (shadow_removed_image, background)
        """
        self.log("Estimating background for shadow removal...")

        # Morphological background estimation
        # Large kernel to capture only background (larger than text)
        kernel_size = max(gray.shape) // 20
        if kernel_size % 2 == 0:
            kernel_size += 1
        kernel_size = max(kernel_size, 51)  # At least 51

        # Dilate then erode (closing) with large kernel
        kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (kernel_size, kernel_size))
        background = cv2.morphologyEx(gray, cv2.MORPH_CLOSE, kernel)

        # Additional Gaussian blur for smoother background
        background = cv2.GaussianBlur(background, (kernel_size, kernel_size), 0)

        # Normalize: divide original by background
        # This removes uneven illumination
        gray_float = gray.astype(np.float32)
        bg_float = background.astype(np.float32) + 1  # Avoid division by zero

        normalized = (gray_float / bg_float) * 255
        normalized = np.clip(normalized, 0, 255).astype(np.uint8)

        self.log(f"Shadow removal complete (kernel size: {kernel_size})")

        return normalized, background

    # ==================== STEP 5: CONTRAST ENHANCEMENT (CLAHE) ====================

    def enhance_contrast(self, gray: np.ndarray) -> np.ndarray:
        """
        Apply CLAHE (Contrast Limited Adaptive Histogram Equalization).

        Args:
            gray: Grayscale image
            
        Returns:
            Enhanced image
        """
        self.log("Applying CLAHE contrast enhancement...")

        # Create CLAHE object
        clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
        enhanced = clahe.apply(gray)

        self.log("CLAHE complete")

        return enhanced

    # ==================== STEP 6: DENOISING ====================

    def denoise(self, gray: np.ndarray) -> np.ndarray:
        """
        Remove noise while preserving edges using bilateral filter.
        
        Args:
            gray: Grayscale image
            
        Returns:
            Denoised image
        """
        self.log("Applying denoising filter...")

        denoised = cv2.bilateralFilter(gray, d=9, sigmaColor=75, sigmaSpace=75)

        return denoised

    # ==================== STEP 7: ADAPTIVE BINARIZATION ====================

    def adaptive_binarize(self, gray: np.ndarray, method='sauvola') -> np.ndarray:
        """
        Convert to binary using ADAPTIVE thresholding.
        Uses Sauvola method which is best for documents with uneven illumination.
        
        Args:
            gray: Grayscale image
            method: Binarization method ('sauvola' or 'adaptive_gaussian')
            
        Returns:
            Binary image
        """
        self.log(f"Applying adaptive binarization (method: {method})...")

        if method == 'sauvola':
            # Sauvola thresholding - best for shadows
            window_size = 25
            if window_size % 2 == 0:
                window_size += 1

            thresh = threshold_sauvola(gray, window_size=window_size, k=0.2)
            binary = (gray > thresh).astype(np.uint8) * 255

        else:  # adaptive_gaussian
            # OpenCV adaptive thresholding
            binary = cv2.adaptiveThreshold(
                gray, 255,
                cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
                cv2.THRESH_BINARY,
                blockSize=25,  # Must be odd
                C=10
            )

        # Ensure ink is white on black background (for feature extraction)
        white_ratio = np.sum(binary > 0) / binary.size
        if white_ratio > 0.5:
            self.log(f"Inverting binary (white ratio: {white_ratio:.2f})")
            binary = 255 - binary

        return binary

    # ==================== STEP 8: LINE REMOVAL (RULED PAPER) ====================

    def remove_ruled_lines(self, binary: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
        """
        Remove horizontal ruled lines from lined paper.

        Args:
            binary: Binary image
            
        Returns:
            Tuple of (lines_removed_image, detected_lines)
        """
        self.log("Detecting and removing ruled lines...")

        # Create horizontal kernel
        h, w = binary.shape
        horizontal_kernel_width = w // 15

        # Horizontal line detection kernel
        horizontal_kernel = cv2.getStructuringElement(cv2.MORPH_RECT,
                                                       (horizontal_kernel_width, 1))

        # Detect horizontal lines
        detected_lines = cv2.morphologyEx(binary, cv2.MORPH_OPEN,
                                          horizontal_kernel, iterations=2)

        # Count line pixels
        line_pixels = np.sum(detected_lines > 0)
        total_ink = np.sum(binary > 0)
        line_ratio = line_pixels / (total_ink + 1)

        self.log(f"Detected line pixels: {line_pixels} ({line_ratio*100:.1f}% of ink)")

        if line_ratio > 0.05:  # If lines are significant
            # Dilate detected lines slightly
            detected_lines = cv2.dilate(detected_lines, np.ones((3, 3), np.uint8))

            # Subtract lines from binary
            result = cv2.subtract(binary, detected_lines)

            self.log("Ruled lines removed")
            return result, detected_lines
        else:
            self.log("No significant ruled lines detected")
            return binary, np.zeros_like(binary)

    # ==================== STEP 9: MORPHOLOGICAL STROKE REPAIR ====================

    def repair_strokes(self, binary: np.ndarray) -> np.ndarray:
        """
        Repair broken or faded strokes using morphological operations.
        
        Args:
            binary: Binary image
            
        Returns:
            Repaired binary image
        """
        self.log("Repairing broken strokes...")

        # Small closing to connect broken strokes
        close_kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3))
        closed = cv2.morphologyEx(binary, cv2.MORPH_CLOSE, close_kernel)

        # Small opening to remove noise specks
        open_kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2, 2))
        cleaned = cv2.morphologyEx(closed, cv2.MORPH_OPEN, open_kernel)

        # Remove very small components (noise)
        labeled = label(cleaned > 0)
        regions = regionprops(labeled)

        # Filter out tiny components
        min_area = 15  # Minimum component area
        mask = np.zeros_like(cleaned)
        for region in regions:
            if region.area >= min_area:
                mask[labeled == region.label] = 255

        removed = len(regions) - np.sum([1 for r in regions if r.area >= min_area])
        self.log(f"Removed {removed} noise specks")

        return mask

    # ==================== STEP 10: QUALITY ASSESSMENT ====================

    def assess_quality(self, gray: np.ndarray, binary: np.ndarray) -> Tuple[bool, Dict, Optional[str]]:
        """
        Assess image quality and decide if page should be rejected.

        Checks:
        1. Blur (using Laplacian variance)
        2. Ink coverage (too little = empty page)
        3. Contrast (overexposure check)

        Args:
            gray: Grayscale image
            binary: Binary image
            
        Returns:
            Tuple of (is_valid, metrics_dict, rejection_reason)
        """
        self.log("Assessing image quality...")

        # 1. Blur detection (Laplacian variance)
        laplacian = cv2.Laplacian(gray, cv2.CV_64F)
        blur_score = laplacian.var()

        # 2. Ink coverage
        ink_pixels = np.sum(binary > 0)
        total_pixels = binary.size
        ink_ratio = ink_pixels / total_pixels

        # 3. Contrast
        contrast = gray.std()

        metrics = {
            'blur_score': blur_score,
            'ink_ratio': ink_ratio,
            'contrast': contrast
        }

        self.log(f"Quality metrics: blur={blur_score:.1f}, ink={ink_ratio*100:.1f}%, contrast={contrast:.1f}")

        # Quality thresholds
        is_valid = True
        reason = None

        if blur_score < 50:
            is_valid = False
            reason = f"Extreme blur (score: {blur_score:.1f} < 50)"
        elif ink_ratio < 0.005:
            is_valid = False
            reason = f"Insufficient ink ({ink_ratio*100:.2f}% < 0.5%)"
        elif ink_ratio > 0.6:
            is_valid = False
            reason = f"Too much ink/noise ({ink_ratio*100:.1f}% > 60%)"
        elif contrast < 20:
            is_valid = False
            reason = f"Low contrast ({contrast:.1f} < 20)"

        if is_valid:
            self.log("✓ Quality check PASSED")
        else:
            self.log(f"✗ Quality check FAILED: {reason}")

        return is_valid, metrics, reason

    # ==================== MAIN ENHANCEMENT PIPELINE ====================

    def enhance(self, source: Union[str, Path, np.ndarray]) -> Dict:
        """
        Complete enhancement pipeline.

        Args:
            source: Image path, numpy array, or PIL Image

        Returns:
            Dict with enhanced image and metadata:
            {
                'binary': np.ndarray,
                'grayscale': np.ndarray,
                'is_valid': bool,
                'rejection_reason': Optional[str],
                'quality_metrics': dict,
                'skew_angle': float,
                'steps': dict  # Intermediate results
            }
        """
        logger.info("[ENHANCED_PREPROC] Starting 10-step enhancement pipeline")

        steps = {}  # Store intermediate results

        # Step 1: Load
        original, gray = self.load_image(source)
        steps['1_original'] = gray.copy()
        self.log(f"Loaded: {gray.shape}")

        # Step 2: Orientation
        gray = self.fix_orientation(gray)
        steps['2_oriented'] = gray.copy()

        # Step 3: Deskew
        gray, skew_angle = self.deskew(gray)
        steps['3_deskewed'] = gray.copy()

        # Step 4: Shadow removal
        gray, background = self.remove_shadows(gray)
        steps['4_shadow_removed'] = gray.copy()

        # Step 5: CLAHE
        gray = self.enhance_contrast(gray)
        steps['5_clahe'] = gray.copy()

        # Step 6: Denoise
        gray = self.denoise(gray)
        steps['6_denoised'] = gray.copy()

        # Step 7: Binarize
        binary = self.adaptive_binarize(gray, method='sauvola')
        steps['7_binary'] = binary.copy()

        # Step 8: Remove ruled lines
        binary, detected_lines = self.remove_ruled_lines(binary)
        steps['8_lines_removed'] = binary.copy()

        # Step 9: Repair strokes
        binary = self.repair_strokes(binary)
        steps['9_repaired'] = binary.copy()

        # Step 10: Quality check
        is_valid, metrics, reason = self.assess_quality(steps['6_denoised'], binary)

        # Prepare result
        result = {
            'binary': binary,
            'grayscale': steps['6_denoised'],
            'is_valid': is_valid,
            'rejection_reason': reason,
            'quality_metrics': metrics,
            'skew_angle': skew_angle,
            'steps': steps
        }

        if is_valid:
            logger.info("[ENHANCED_PREPROC] ✅ Enhancement complete - Image ready for analysis")
        else:
            logger.warning(f"[ENHANCED_PREPROC] ❌ Image rejected: {reason}")

        return result

"""
Image Preprocessing Module for Handwriting Forensics
Handles quality assessment, preprocessing for OCR, and feature extraction
Enhanced with comprehensive error handling and validation
"""

import cv2
import numpy as np
from PIL import Image
from pathlib import Path
from typing import Tuple, Dict, Optional, List
from dataclasses import dataclass
import json
import logging
import traceback

logger = logging.getLogger(__name__)


class PreprocessingError(Exception):
    """Custom exception for preprocessing errors"""
    pass


@dataclass
class ImageQualityMetrics:
    """Quality assessment results for uploaded images"""
    dpi: int
    dimensions: Tuple[int, int]
    file_size_mb: float
    brightness_mean: float
    contrast_std: float
    blur_score: float  # Laplacian variance
    text_density: float  # Percentage of image with text
    skew_angle: float
    quality_score: float  # 0-100 composite score
    is_acceptable: bool
    rejection_reasons: List[str]
    
    def to_dict(self) -> Dict:
        """Convert to dictionary for JSON serialization"""
        return {
            'dpi': self.dpi,
            'dimensions': list(self.dimensions),
            'file_size_mb': round(self.file_size_mb, 2),
            'brightness_mean': round(self.brightness_mean, 2),
            'contrast_std': round(self.contrast_std, 2),
            'blur_score': round(self.blur_score, 2),
            'text_density': round(self.text_density, 2),
            'skew_angle': round(self.skew_angle, 2),
            'quality_score': round(self.quality_score, 2),
            'is_acceptable': self.is_acceptable,
            'rejection_reasons': self.rejection_reasons
        }


class HandwritingPreprocessor:
    """
    Production-grade preprocessing for handwriting analysis
    Handles: A4/Letter/Legal, 150-600 DPI, JPEG/PNG/HEIC/PDF
    """
    
    # Quality Thresholds
    MIN_DPI = 150
    OPTIMAL_DPI = 300
    MIN_RESOLUTION = (1240, 1754)  # A4 @ 150 DPI
    MAX_FILE_SIZE_MB = 20
    MIN_BRIGHTNESS = 70
    MAX_BRIGHTNESS = 200
    MIN_BLUR_THRESHOLD = 100  # Laplacian variance
    MAX_SKEW_DEGREES = 15
    MIN_CONTRAST = 30
    MIN_TEXT_DENSITY = 5  # Percentage

    # Enhancement parameters for baseline enrollment
    ENHANCE_TARGET_DPI = 300
    ENHANCE_CLAHE_CLIP_LIMIT = 3.0
    ENHANCE_CLAHE_TILE_SIZE = (8, 8)
    ENHANCE_SHARPEN_AMOUNT = 1.5
    ENHANCE_SHARPEN_SIGMA = 1.5
    ENHANCE_BILATERAL_D = 5
    ENHANCE_BILATERAL_SIGMA = 50

    def __init__(self, quality_gates_enabled: bool = True):
        self.quality_gates_enabled = quality_gates_enabled
    
    def assess_image_quality(self, image_path: Path) -> ImageQualityMetrics:
        """
        Comprehensive quality check BEFORE preprocessing
        Returns: Accept/Reject decision with specific reasons
        """
        try:
            # Load image with PIL for metadata
            img_pil = Image.open(image_path)
            
            # Load with OpenCV for analysis
            img_cv = cv2.imread(str(image_path))
            if img_cv is None:
                # Try converting from PIL if OpenCV fails
                img_cv = cv2.cvtColor(np.array(img_pil), cv2.COLOR_RGB2BGR)
            
            # 1. Extract Metadata
            dpi = img_pil.info.get('dpi', (72, 72))[0] if 'dpi' in img_pil.info else 72
            width, height = img_pil.size
            file_size_mb = image_path.stat().st_size / (1024 * 1024)
            
            # 2. Convert to grayscale for analysis
            gray = cv2.cvtColor(img_cv, cv2.COLOR_BGR2GRAY)
            
            # 3. Brightness Analysis
            brightness_mean = np.mean(gray)
            
            # 4. Contrast Analysis
            contrast_std = np.std(gray)
            
            # 5. Blur Detection (Laplacian Variance)
            laplacian_var = cv2.Laplacian(gray, cv2.CV_64F).var()
            
            # 6. Skew Detection (Hough Transform)
            skew_angle = self._detect_skew(gray)
            
            # 7. Text Density (adaptive threshold)
            _, binary = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
            text_pixels = np.sum(binary < 128)
            total_pixels = binary.size
            text_density = (text_pixels / total_pixels) * 100
            
            # 8. Quality Scoring & Gating
            rejection_reasons = []
            
            if dpi < self.MIN_DPI:
                rejection_reasons.append(f"DPI too low ({dpi}). Minimum: {self.MIN_DPI}")
            if width < self.MIN_RESOLUTION[0] or height < self.MIN_RESOLUTION[1]:
                rejection_reasons.append(
                    f"Resolution too low ({width}x{height}). Minimum: {self.MIN_RESOLUTION[0]}x{self.MIN_RESOLUTION[1]}"
                )
            if file_size_mb > self.MAX_FILE_SIZE_MB:
                rejection_reasons.append(
                    f"File too large ({file_size_mb:.1f}MB). Maximum: {self.MAX_FILE_SIZE_MB}MB"
                )
            if brightness_mean < self.MIN_BRIGHTNESS:
                rejection_reasons.append(
                    f"Image too dark (brightness: {brightness_mean:.0f}). Minimum: {self.MIN_BRIGHTNESS}"
                )
            if brightness_mean > self.MAX_BRIGHTNESS:
                rejection_reasons.append(
                    f"Image overexposed (brightness: {brightness_mean:.0f}). Maximum: {self.MAX_BRIGHTNESS}"
                )
            if laplacian_var < self.MIN_BLUR_THRESHOLD:
                rejection_reasons.append(
                    f"Image too blurry (score: {laplacian_var:.0f}). Minimum: {self.MIN_BLUR_THRESHOLD}"
                )
            if abs(skew_angle) > self.MAX_SKEW_DEGREES:
                rejection_reasons.append(
                    f"Severe skew detected ({skew_angle:.1f}°). Maximum: {self.MAX_SKEW_DEGREES}°"
                )
            if text_density < self.MIN_TEXT_DENSITY:
                rejection_reasons.append(
                    f"Insufficient handwriting detected ({text_density:.1f}%). Minimum: {self.MIN_TEXT_DENSITY}%"
                )
            if contrast_std < self.MIN_CONTRAST:
                rejection_reasons.append(
                    f"Low contrast ({contrast_std:.0f}). Minimum: {self.MIN_CONTRAST}"
                )
            
            # Composite Quality Score (0-100)
            dpi_score = min((dpi / self.OPTIMAL_DPI) * 30, 30)
            blur_score = min((laplacian_var / 500) * 25, 25)
            brightness_score = 20 if self.MIN_BRIGHTNESS <= brightness_mean <= self.MAX_BRIGHTNESS else 0
            contrast_score = min((contrast_std / 100) * 15, 15)
            density_score = min((text_density / 30) * 10, 10)
            
            quality_score = dpi_score + blur_score + brightness_score + contrast_score + density_score
            # Convert to Python bool to avoid numpy.bool_ serialization issues
            is_acceptable = bool(len(rejection_reasons) == 0 and quality_score >= 60)
            
            return ImageQualityMetrics(
                dpi=dpi,
                dimensions=(width, height),
                file_size_mb=file_size_mb,
                brightness_mean=float(brightness_mean),  # Convert numpy types to Python types
                contrast_std=float(contrast_std),
                blur_score=float(laplacian_var),
                text_density=float(text_density),
                skew_angle=float(skew_angle),
                quality_score=float(quality_score),
                is_acceptable=is_acceptable,
                rejection_reasons=rejection_reasons
            )
            
        except Exception as e:
            # Return failed quality check on error
            return ImageQualityMetrics(
                dpi=0,
                dimensions=(0, 0),
                file_size_mb=0,
                brightness_mean=0,
                contrast_std=0,
                blur_score=0,
                text_density=0,
                skew_angle=0,
                quality_score=0,
                is_acceptable=False,
                rejection_reasons=[f"Error analyzing image: {str(e)}"]
            )
    
    def preprocess_for_ocr(self, image_path: Path, output_path: Path) -> Dict:
        """
        OCR-optimized preprocessing (TrOCR model ready)
        Steps: Grayscale → Noise Reduction → CLAHE → Otsu Binarization → Deskew
        """
        img = cv2.imread(str(image_path))
        if img is None:
            raise ValueError(f"Failed to load image: {image_path}")
        
        # 1. Grayscale Conversion
        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        
        # 2. Noise Reduction (Bilateral Filter - preserves edges)
        denoised = cv2.bilateralFilter(gray, 9, 75, 75)
        
        # 3. CLAHE (Contrast Limited Adaptive Histogram Equalization)
        clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
        contrast_enhanced = clahe.apply(denoised)
        
        # 4. Otsu's Binarization
        _, binary = cv2.threshold(contrast_enhanced, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
        
        # 5. Deskew Correction
        binary_deskewed = self._deskew_image(binary)
        
        # 6. Morphological Operations (remove small noise)
        kernel = np.ones((2, 2), np.uint8)
        cleaned = cv2.morphologyEx(binary_deskewed, cv2.MORPH_CLOSE, kernel)
        
        # Save preprocessed image
        cv2.imwrite(str(output_path), cleaned)
        
        return {
            "original_path": str(image_path),
            "processed_path": str(output_path),
            "operations": ["grayscale", "bilateral_filter", "clahe", "otsu_threshold", "deskew", "morphology"]
        }
    
    def preprocess_for_writer_identification(self, image_path: Path, output_path: Path) -> Dict:
        """
        Feature extraction preprocessing (Siamese Network ready)
        Preserves stroke characteristics for writer verification
        """
        img = cv2.imread(str(image_path))
        if img is None:
            raise ValueError(f"Failed to load image: {image_path}")

        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)

        # 1. Median Blur (noise reduction without losing stroke detail)
        denoised = cv2.medianBlur(gray, 3)

        # 2. Adaptive Thresholding (better for varying lighting)
        binary = cv2.adaptiveThreshold(
            denoised, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
            cv2.THRESH_BINARY, 11, 2
        )

        # 3. Deskew
        deskewed = self._deskew_image(binary)

        # 4. Resize to standard dimension (for neural network)
        target_size = (224, 224)  # Standard size for CNN models
        resized = cv2.resize(deskewed, target_size, interpolation=cv2.INTER_AREA)

        cv2.imwrite(str(output_path), resized)

        return {
            "original_path": str(image_path),
            "processed_path": str(output_path),
            "target_size": target_size,
            "operations": ["median_blur", "adaptive_threshold", "deskew", "resize"]
        }

    def enhance_for_baseline_enrollment(
        self,
        image_path: Path,
        output_path: Path,
        target_dpi: int = 300,
        aggressive_enhancement: bool = True
    ) -> Dict:
        """
        Enhance phone-captured images for baseline enrollment.

        Applies aggressive enhancement pipeline to meet quality thresholds:
        1. DPI upscaling (Lanczos interpolation)
        2. Contrast enhancement (CLAHE)
        3. Brightness correction (Gamma correction)
        4. Sharpening (Unsharp masking)
        5. Denoising (Bilateral filter)

        Args:
            image_path: Input image path (typically phone capture at 72 DPI)
            output_path: Where to save enhanced image
            target_dpi: Target DPI for upscaling (default: 300)
            aggressive_enhancement: Enable all enhancement steps (default: True)

        Returns:
            Dict with enhancement metadata:
            - original_path, enhanced_path
            - operations: list of applied enhancements
            - original_dpi, target_dpi, scale_factor
            - original_dimensions, enhanced_dimensions

        Raises:
            PreprocessingError: If enhancement fails

        Note:
            - Uses Lanczos interpolation for quality upscaling
            - CLAHE parameters: clipLimit=3.0, tileGridSize=(8,8)
            - Unsharp masking: sigma=1.5, amount=1.5
            - Preserves handwriting stroke characteristics
        """
        try:
            operations = []

            # Load image with PIL for metadata extraction
            img_pil = Image.open(image_path)
            original_dpi = img_pil.info.get('dpi', (72, 72))[0] if 'dpi' in img_pil.info else 72
            original_width, original_height = img_pil.size

            # Load with OpenCV for processing
            img_cv = cv2.imread(str(image_path))
            if img_cv is None:
                img_cv = cv2.cvtColor(np.array(img_pil), cv2.COLOR_RGB2BGR)

            logger.info(f"Enhancing baseline image: {image_path}")
            logger.debug(f"Original DPI: {original_dpi}, Target DPI: {target_dpi}")
            logger.debug(f"Original dimensions: {original_width}x{original_height}")

            # Step 1: DPI Upscaling (if needed)
            scale_factor = target_dpi / original_dpi
            if scale_factor > 1.0:
                new_width = int(original_width * scale_factor)
                new_height = int(original_height * scale_factor)
                img_cv = cv2.resize(
                    img_cv,
                    (new_width, new_height),
                    interpolation=cv2.INTER_LANCZOS4
                )
                operations.append("dpi_upscaling")
                logger.debug(f"Upscaled to: {new_width}x{new_height} (scale factor: {scale_factor:.2f})")
            else:
                new_width, new_height = original_width, original_height
                operations.append("dpi_preserved")

            # Convert to grayscale for enhancement
            gray = cv2.cvtColor(img_cv, cv2.COLOR_BGR2GRAY)

            # Step 2: Contrast Enhancement (CLAHE)
            clahe = cv2.createCLAHE(
                clipLimit=self.ENHANCE_CLAHE_CLIP_LIMIT,
                tileGridSize=self.ENHANCE_CLAHE_TILE_SIZE
            )
            enhanced = clahe.apply(gray)
            operations.append("clahe_contrast")

            # Step 3: Brightness Correction (Gamma)
            current_brightness = np.mean(enhanced)
            logger.debug(f"Current brightness: {current_brightness:.2f}")

            if current_brightness < self.MIN_BRIGHTNESS or current_brightness > self.MAX_BRIGHTNESS:
                # Calculate target brightness (midpoint of acceptable range)
                target_brightness = (self.MIN_BRIGHTNESS + self.MAX_BRIGHTNESS) / 2

                # Apply gamma correction
                gamma = np.log(target_brightness / 255.0) / np.log(current_brightness / 255.0)
                gamma = np.clip(gamma, 0.5, 2.0)  # Limit gamma range for safety

                enhanced = np.power(enhanced / 255.0, gamma) * 255.0
                enhanced = enhanced.astype(np.uint8)
                operations.append("gamma_brightness")
                logger.debug(f"Applied gamma correction: {gamma:.2f}, new brightness: {np.mean(enhanced):.2f}")

            # Step 4: Sharpening (Unsharp Masking)
            gaussian = cv2.GaussianBlur(enhanced, (5, 5), self.ENHANCE_SHARPEN_SIGMA)
            unsharp_mask = enhanced.astype(float) - gaussian.astype(float)
            sharpened = enhanced + (self.ENHANCE_SHARPEN_AMOUNT * unsharp_mask)
            sharpened = np.clip(sharpened, 0, 255).astype(np.uint8)
            operations.append("unsharp_sharpening")

            # Calculate blur score improvement
            original_blur = cv2.Laplacian(gray, cv2.CV_64F).var()
            enhanced_blur = cv2.Laplacian(sharpened, cv2.CV_64F).var()
            logger.debug(f"Blur score: {original_blur:.2f} → {enhanced_blur:.2f}")

            # Step 5: Denoising (Bilateral Filter)
            denoised = cv2.bilateralFilter(
                sharpened,
                d=self.ENHANCE_BILATERAL_D,
                sigmaColor=self.ENHANCE_BILATERAL_SIGMA,
                sigmaSpace=self.ENHANCE_BILATERAL_SIGMA
            )
            operations.append("bilateral_denoising")

            # Step 6: Save enhanced image with updated metadata
            cv2.imwrite(str(output_path), denoised, [cv2.IMWRITE_JPEG_QUALITY, 95])

            # Update DPI metadata using PIL
            img_final = Image.open(output_path)
            img_final.save(output_path, dpi=(target_dpi, target_dpi))

            logger.info(f"Enhancement complete: {', '.join(operations)}")

            return {
                "original_path": str(image_path),
                "enhanced_path": str(output_path),
                "operations": operations,
                "original_dpi": original_dpi,
                "target_dpi": target_dpi,
                "scale_factor": float(scale_factor),
                "original_dimensions": (original_width, original_height),
                "enhanced_dimensions": (new_width, new_height)
            }

        except Exception as e:
            logger.error(f"Enhancement failed: {str(e)}")
            logger.error(traceback.format_exc())
            raise PreprocessingError(f"Failed to enhance image: {str(e)}")

    # Only near-horizontal segments (ruled lines, text baselines, underlines) tell us how far the page
    # is rotated. Near-vertical segments are letter strokes: for slanted handwriting they used to drag
    # the median to 45-70 degrees, which rejected perfectly good photos and, in _deskew_image, rotated
    # the page by that angle.
    SKEW_MAX_SEGMENT_ANGLE = 30.0

    def _detect_skew(self, gray_img: np.ndarray) -> float:
        """Detect skew angle using Hough Transform (near-horizontal line segments only)"""
        try:
            edges = cv2.Canny(gray_img, 50, 150, apertureSize=3)
            lines = cv2.HoughLinesP(edges, 1, np.pi / 180, 100, minLineLength=100, maxLineGap=10)
            
            if lines is None:
                return 0.0
            
            angles = []
            for line in lines[:200]:
                x1, y1, x2, y2 = line[0]
                angle = float(np.degrees(np.arctan2(y2 - y1, x2 - x1)))
                if angle > 90:        # direction of the segment is arbitrary: fold into (-90, 90]
                    angle -= 180
                elif angle <= -90:
                    angle += 180
                if abs(angle) <= self.SKEW_MAX_SEGMENT_ANGLE:
                    angles.append(angle)
            
            return float(np.median(angles)) if angles else 0.0
        except Exception:
            return 0.0
    
    def _deskew_image(self, binary_img: np.ndarray) -> np.ndarray:
        """Deskew using Hough Transform"""
        angle = self._detect_skew(binary_img)
        
        if abs(angle) < 0.5:  # Skip if angle is negligible
            return binary_img
        
        # Rotate image
        (h, w) = binary_img.shape
        center = (w // 2, h // 2)
        M = cv2.getRotationMatrix2D(center, angle, 1.0)
        rotated = cv2.warpAffine(
            binary_img, M, (w, h),
            flags=cv2.INTER_CUBIC,
            borderMode=cv2.BORDER_REPLICATE
        )
        
        return rotated
    
    def convert_pdf_to_images(self, pdf_path: Path, output_dir: Path) -> List[Path]:
        """
        Convert PDF pages to images
        Returns list of image paths
        """
        try:
            from pdf2image import convert_from_path
            
            # Convert PDF to images (300 DPI for quality)
            images = convert_from_path(str(pdf_path), dpi=300)
            
            image_paths = []
            for i, image in enumerate(images):
                output_path = output_dir / f"page_{i+1}.jpg"
                image.save(output_path, 'JPEG', quality=95)
                image_paths.append(output_path)
            
            return image_paths
        except ImportError:
            raise ImportError("pdf2image library required for PDF processing. Install with: pip install pdf2image")
        except Exception as e:
            raise ValueError(f"Failed to convert PDF: {str(e)}")

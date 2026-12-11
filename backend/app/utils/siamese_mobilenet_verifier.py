"""
Optimized Siamese Neural Network for Writer Verification
CPU-Optimized with MobileNetV3-Small backbone for production use
Supports multi-baseline centroid-based verification with voting system
"""

import torch
import torch.nn as nn
import torch.nn.functional as F
from torchvision import models, transforms
from PIL import Image
import numpy as np
from pathlib import Path
from typing import Dict, List, Tuple, Optional
import logging
import time

logger = logging.getLogger(__name__)


class SiameseWriterVerificationError(Exception):
    """Custom exception for Siamese network errors"""
    pass


class SiameseNetworkMobileV3(nn.Module):
    """
    CPU-Optimized Siamese Neural Network with MobileNetV3-Small backbone
    10x faster than ResNet-50 on CPU with minimal accuracy loss
    """

    def __init__(self, embedding_size: int = 128, pretrained: bool = True):
        """
        Initialize Siamese network with MobileNetV3-Small

        Args:
            embedding_size: Size of the embedding vector (128 or 64)
            pretrained: Use pretrained MobileNetV3 weights
        """
        super(SiameseNetworkMobileV3, self).__init__()

        # Load MobileNetV3-Small (5.4M params vs ResNet-50's 25.5M)
        mobilenet = models.mobilenet_v3_small(pretrained=pretrained)

        # Extract feature layers (exclude classifier)
        self.backbone = mobilenet.features  # Outputs 576 channels
        self.pool = nn.AdaptiveAvgPool2d((1, 1))

        # Custom embedding layer (lighter than ResNet)
        self.embedding_layer = nn.Sequential(
            nn.Linear(576, 256),  # MobileNetV3-Small outputs 576 features
            nn.ReLU(inplace=True),
            nn.Dropout(0.3),
            nn.Linear(256, embedding_size),
            nn.BatchNorm1d(embedding_size)
        )

        logger.info(f"SiameseNetworkMobileV3 initialized: embedding_size={embedding_size}, "
                   f"params={sum(p.numel() for p in self.parameters()) / 1e6:.1f}M")

    def forward_once(self, x: torch.Tensor) -> torch.Tensor:
        """
        Forward pass through one branch of the network

        Args:
            x: Input image tensor [B, 3, 224, 224]

        Returns:
            Embedding vector [B, embedding_size]
        """
        # Pass through MobileNetV3 backbone
        features = self.backbone(x)  # [B, 576, 7, 7]
        features = self.pool(features)  # [B, 576, 1, 1]
        features = features.view(features.size(0), -1)  # [B, 576]

        # Pass through embedding layer
        embedding = self.embedding_layer(features)  # [B, embedding_size]

        # L2 normalize the embedding
        embedding = F.normalize(embedding, p=2, dim=1)

        return embedding

    def forward(self, img1: torch.Tensor, img2: torch.Tensor) -> Tuple[torch.Tensor, torch.Tensor]:
        """
        Forward pass through both branches

        Args:
            img1: First image tensor
            img2: Second image tensor

        Returns:
            Tuple of (embedding1, embedding2)
        """
        embedding1 = self.forward_once(img1)
        embedding2 = self.forward_once(img2)
        return embedding1, embedding2


class WriterVerifier:
    """
    Production-grade writer verification system
    Uses centroid-based multi-baseline comparison with voting
    Optimized for CPU performance
    """

    # Verification thresholds (tuned for real-world handwriting variability)
    CONFIRM_THRESHOLD = 0.60  # >= 0.60 = Same writer (realistic for handwriting)
    FLAG_THRESHOLD = 0.35     # < 0.35 = Different writer (proportional adjustment)
    OUTLIER_THRESHOLD = 0.25  # Extreme outlier threshold
    MAX_OUTLIER_RATIO = 0.25  # Flag if >25% patches are outliers

    def __init__(
        self,
        model_path: Optional[Path] = None,
        device: str = 'cpu',  # Default to CPU for production
        embedding_size: int = 128,
        use_torchscript: bool = False
    ):
        """
        Initialize writer verifier with CPU optimizations

        Args:
            model_path: Path to pretrained model weights (optional)
            device: 'cuda', 'cpu', or 'auto' for automatic detection
            embedding_size: Size of embedding vectors (128 or 64)
            use_torchscript: Export to TorchScript for faster inference
        """
        # Set device
        if device == 'auto':
            self.device = torch.device('cuda' if torch.cuda.is_available() else 'cpu')
        else:
            self.device = torch.device(device)

        logger.info(f"WriterVerifier using device: {self.device}")

        # Initialize model
        self.model = SiameseNetworkMobileV3(
            embedding_size=embedding_size,
            pretrained=True
        )
        self.model.to(self.device)
        self.model.eval()  # Set to evaluation mode

        # Load pretrained weights if provided
        if model_path and model_path.exists():
            try:
                self.model.load_state_dict(
                    torch.load(model_path, map_location=self.device)
                )
                logger.info(f"Loaded pretrained weights from {model_path}")
            except Exception as e:
                logger.warning(f"Failed to load weights: {e}, using pretrained MobileNet")

        # TorchScript optimization
        if use_torchscript:
            try:
                example_input = torch.randn(1, 3, 224, 224).to(self.device)
                self.model = torch.jit.trace(self.model.forward_once, example_input)
                logger.info("Model converted to TorchScript for faster inference")
            except Exception as e:
                logger.warning(f"TorchScript conversion failed: {e}")

        # Image preprocessing (same as MobileNetV3 training)
        self.transform = transforms.Compose([
            transforms.Resize((224, 224)),
            transforms.Grayscale(num_output_channels=3),  # Convert to 3-channel
            transforms.ToTensor(),
            transforms.Normalize(
                mean=[0.485, 0.456, 0.406],
                std=[0.229, 0.224, 0.225]
            )
        ])

        logger.info("WriterVerifier initialized successfully")

    def _load_and_preprocess(self, image_input) -> torch.Tensor:
        """
        Load and preprocess image for the network

        Args:
            image_input: Path to image file OR numpy array

        Returns:
            Preprocessed image tensor [1, 3, 224, 224]

        Raises:
            SiameseWriterVerificationError: If image loading fails
        """
        try:
            # Handle different input types
            if isinstance(image_input, (str, Path)):
                # Load from file
                image = Image.open(image_input).convert('L')
            elif isinstance(image_input, np.ndarray):
                # Convert numpy array to PIL
                image = Image.fromarray(image_input).convert('L')
            else:
                raise SiameseWriterVerificationError(
                    f"Unsupported image type: {type(image_input)}"
                )

            # Apply transforms
            image_tensor = self.transform(image)

            # Add batch dimension
            image_tensor = image_tensor.unsqueeze(0)

            return image_tensor.to(self.device)

        except Exception as e:
            raise SiameseWriterVerificationError(f"Failed to load image: {str(e)}")

    def compute_embedding(self, image_input) -> np.ndarray:
        """
        Compute embedding for a single image

        Args:
            image_input: Image path or numpy array

        Returns:
            Embedding vector as numpy array
        """
        try:
            image_tensor = self._load_and_preprocess(image_input)

            with torch.no_grad():
                embedding = self.model.forward_once(image_tensor)

            return embedding.cpu().numpy().flatten()

        except Exception as e:
            raise SiameseWriterVerificationError(f"Embedding computation failed: {e}")

    def compute_centroid(self, baseline_inputs: List) -> np.ndarray:
        """
        Compute centroid (mean embedding) from multiple baseline samples

        Args:
            baseline_inputs: List of image paths or numpy arrays

        Returns:
            Centroid embedding vector

        Raises:
            SiameseWriterVerificationError: If computation fails
        """
        try:
            if len(baseline_inputs) == 0:
                raise SiameseWriterVerificationError("No baseline samples provided")

            embeddings = []
            for baseline in baseline_inputs:
                embedding = self.compute_embedding(baseline)
                embeddings.append(embedding)

            # Calculate mean (centroid)
            centroid = np.mean(embeddings, axis=0)

            # Normalize centroid
            centroid = centroid / np.linalg.norm(centroid)

            logger.info(f"Computed centroid from {len(baseline_inputs)} baselines")
            return centroid

        except Exception as e:
            raise SiameseWriterVerificationError(f"Centroid computation failed: {e}")

    def calculate_similarity(
        self,
        embedding1: np.ndarray,
        embedding2: np.ndarray
    ) -> float:
        """
        Calculate cosine similarity between two embeddings

        Args:
            embedding1: First embedding vector
            embedding2: Second embedding vector

        Returns:
            Similarity score (0-1, higher = more similar)
        """
        # Cosine similarity (embeddings are already normalized)
        similarity = np.dot(embedding1, embedding2)

        # Clip to [0, 1] range
        similarity = np.clip(similarity, 0.0, 1.0)

        return float(similarity)

    def verify_patches_against_centroid(
        self,
        patches: List[np.ndarray],
        centroid: np.ndarray,
        show_progress: bool = False
    ) -> Dict:
        """
        Verify multiple patches against baseline centroid using voting

        Args:
            patches: List of image patches (numpy arrays)
            centroid: Baseline centroid embedding
            show_progress: Log progress for each patch

        Returns:
            Dict with verification results including median score and voting stats
        """
        try:
            similarities = []
            start_time = time.time()

            for i, patch in enumerate(patches):
                # Compute patch embedding
                patch_embedding = self.compute_embedding(patch)

                # Calculate similarity with centroid
                similarity = self.calculate_similarity(patch_embedding, centroid)
                similarities.append(similarity)

                if show_progress and (i + 1) % 10 == 0:
                    logger.info(f"Processed {i + 1}/{len(patches)} patches")

            # Calculate statistics
            median_score = float(np.median(similarities))
            mean_score = float(np.mean(similarities))
            min_score = float(np.min(similarities))
            max_score = float(np.max(similarities))
            std_score = float(np.std(similarities))

            # Count outliers (extreme low scores)
            outliers = [s for s in similarities if s < self.OUTLIER_THRESHOLD]
            outlier_ratio = len(outliers) / len(similarities)

            # Make decision based on median + outlier ratio
            if median_score >= self.CONFIRM_THRESHOLD and outlier_ratio < self.MAX_OUTLIER_RATIO:
                verified = True
                confidence = 'verified'
                decision = f'Identity confirmed (median={median_score:.3f})'

            elif median_score < self.FLAG_THRESHOLD or outlier_ratio >= self.MAX_OUTLIER_RATIO:
                verified = False
                confidence = 'flagged'
                if outlier_ratio >= self.MAX_OUTLIER_RATIO:
                    decision = f'Too many outliers ({outlier_ratio:.1%}) - likely different writer'
                else:
                    decision = f'Different writer detected (median={median_score:.3f})'

            else:
                verified = False
                confidence = 'uncertain'
                decision = f'Manual review required (median={median_score:.3f})'

            elapsed_time = time.time() - start_time

            logger.info(f"Verification complete: {confidence} (median={median_score:.3f}, "
                       f"{len(patches)} patches in {elapsed_time:.2f}s)")

            return {
                'verified': verified,
                'confidence': confidence,
                'median_score': median_score,
                'mean_score': mean_score,
                'min_score': min_score,
                'max_score': max_score,
                'std_score': std_score,
                'patch_count': len(patches),
                'outlier_count': len(outliers),
                'outlier_ratio': outlier_ratio,
                'individual_scores': similarities,
                'decision': decision,
                'processing_time': elapsed_time,
                'flagged': not verified,
                'method': 'mobilenet_v3_centroid_voting'
            }

        except Exception as e:
            logger.error(f"Patch verification failed: {e}")
            raise SiameseWriterVerificationError(f"Verification failed: {e}")

    def verify_assignment(
        self,
        assignment_patches: List[np.ndarray],
        baseline_images: List,
        min_baselines: int = 3
    ) -> Dict:
        """
        Complete verification pipeline for multi-page assignment

        Args:
            assignment_patches: List of patches extracted from assignment PDF
            baseline_images: List of baseline image paths or arrays (3-5 samples)
            min_baselines: Minimum number of baselines required

        Returns:
            Dict with comprehensive verification results

        Raises:
            SiameseWriterVerificationError: If verification fails
        """
        try:
            # Validate inputs
            if len(assignment_patches) == 0:
                raise SiameseWriterVerificationError("No patches provided from assignment")

            if len(baseline_images) < min_baselines:
                return {
                    'verified': False,
                    'confidence': 'insufficient_baselines',
                    'median_score': 0.0,
                    'decision': f'Insufficient baselines (need {min_baselines}, have {len(baseline_images)})',
                    'baseline_count': len(baseline_images),
                    'patch_count': len(assignment_patches),
                    'flagged': True
                }

            logger.info(f"Verifying assignment: {len(assignment_patches)} patches "
                       f"against {len(baseline_images)} baselines")

            # Step 1: Compute baseline centroid
            centroid = self.compute_centroid(baseline_images)

            # Step 2: Verify patches against centroid
            result = self.verify_patches_against_centroid(
                patches=assignment_patches,
                centroid=centroid,
                show_progress=len(assignment_patches) > 50
            )

            # Add baseline info
            result['baseline_count'] = len(baseline_images)
            result['threshold_used'] = f'>{self.CONFIRM_THRESHOLD} (confirm), <{self.FLAG_THRESHOLD} (flag)'

            return result

        except SiameseWriterVerificationError:
            raise
        except Exception as e:
            logger.error(f"Assignment verification failed: {e}")
            raise SiameseWriterVerificationError(f"Verification failed: {e}")


# Convenience function for quick verification
def verify_pdf_assignment(
    assignment_patches: List[np.ndarray],
    baseline_paths: List[Path],
    model_path: Optional[Path] = None
) -> Dict:
    """
    Quick function to verify PDF assignment against baselines

    Args:
        assignment_patches: Patches from assignment PDF
        baseline_paths: Paths to baseline images
        model_path: Optional path to pretrained model

    Returns:
        Verification result dict
    """
    verifier = WriterVerifier(model_path=model_path, device='cpu')
    return verifier.verify_assignment(assignment_patches, baseline_paths)

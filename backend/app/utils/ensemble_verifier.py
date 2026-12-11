"""
Ensemble Writer Verifier
Combines Classical Features + MobileNetV3 for robust verification with limited baselines

Strategy:
- Classical Features (60%): Better for 3-5 baseline samples, adaptive thresholds
- MobileNetV3 (40%): Better accuracy, pre-trained deep features
"""

import numpy as np
from pathlib import Path
from typing import Dict, List, Tuple, Optional
import logging

from app.utils.enhanced_preprocessor import DocumentEnhancementEngine
from app.utils.classical_features import extract_all_features, histogram_intersection
# torchvision is an optional, currently-unused extra: the MobileNet branch below is
# disabled at every call site (use_mobilenet=False) because the shipped WriterVerifier
# does not implement the method the ensemble calls. Importing it lazily keeps
# torchvision out of the deployed image; if it is absent, we fall back to classical-only.
try:
    from app.utils.siamese_mobilenet_verifier import WriterVerifier as MobileNetVerifier
except ImportError:  # torchvision not installed
    MobileNetVerifier = None

logger = logging.getLogger(__name__)


class EnsembleWriterVerifier:
    """
    Ensemble approach combining classical features and deep learning.
    
    Optimized for limited baseline scenarios (3-5 samples).
    """
    
    # Feature weights for classical approach
    CLASSICAL_WEIGHTS = {
        'edge_hinge': 0.35,
        'angular': 0.35,
        'connected': 0.20,
        'run_length': 0.10
    }
    
    # Ensemble weights
    CLASSICAL_ENSEMBLE_WEIGHT = 0.60  # Better for limited data
    MOBILENET_ENSEMBLE_WEIGHT = 0.40  # Better for accuracy
    
    def __init__(
        self, 
        use_mobilenet: bool = True,
        mobilenet_model_path: Optional[Path] = None
    ):
        """
        Initialize ensemble verifier.
        
        Args:
            use_mobilenet: Whether to use MobileNetV3 (if False, classical only)
            mobilenet_model_path: Path to pre-trained MobileNetV3 model
        """
        self.use_mobilenet = use_mobilenet
        
        # Initialize preprocessor
        self.preprocessor = DocumentEnhancementEngine(verbose=False)
        
        # Initialize MobileNetV3 if enabled
        self.mobilenet = None
        if use_mobilenet:
            try:
                if MobileNetVerifier is None:
                    raise ImportError("torchvision is not installed")
                self.mobilenet = MobileNetVerifier(
                    model_path=mobilenet_model_path,
                    device='cpu',
                    embedding_size=128
                )
                logger.info("[ENSEMBLE] MobileNetV3 verifier initialized")
            except Exception as e:
                logger.warning(f"[ENSEMBLE] MobileNetV3 init failed: {e}, using classical only")
                self.use_mobilenet = False
        
        logger.info(f"[ENSEMBLE] Initialized (Classical: {self.CLASSICAL_ENSEMBLE_WEIGHT*100:.0f}%, "
                   f"MobileNet: {self.MOBILENET_ENSEMBLE_WEIGHT*100:.0f}%)")
    
    def process_image(self, image_path: Path) -> Tuple[Optional[Dict], Optional[np.ndarray], Optional[str]]:
        """
        Process single image: enhance and extract features.
        
        Args:
            image_path: Path to image file
            
        Returns:
            Tuple of (classical_features, binary_image, rejection_reason)
        """
        # Enhance image
        result = self.preprocessor.enhance(image_path)
        
        if not result['is_valid']:
            return None, None, result['rejection_reason']
        
        # Extract classical features
        binary = result['binary']
        features = extract_all_features(binary)
        
        return features, binary, None
    
    def compute_baseline_statistics(
        self, 
        baseline_features: List[Dict]
    ) -> Tuple[float, float, Dict[str, float]]:
        """
        Compute statistics from baseline samples for adaptive thresholds.
        
        Args:
            baseline_features: List of feature dictionaries
            
        Returns:
            Tuple of (mu, sigma, adaptive_weights)
        """
        n = len(baseline_features)
        
        if n < 2:
            return 0.75, 0.10, self.CLASSICAL_WEIGHTS.copy()
        
        # Compute pairwise similarities
        pairwise_sims = []
        feature_sims = {name: [] for name in self.CLASSICAL_WEIGHTS}
        
        for i in range(n):
            for j in range(i + 1, n):
                # Per-feature similarities
                total_sim = 0
                for name, weight in self.CLASSICAL_WEIGHTS.items():
                    sim = histogram_intersection(
                        baseline_features[i][name],
                        baseline_features[j][name]
                    )
                    feature_sims[name].append(sim)
                    total_sim += sim * weight
                
                pairwise_sims.append(total_sim)
        
        # Compute statistics
        mu = np.mean(pairwise_sims)
        sigma = np.std(pairwise_sims) if len(pairwise_sims) > 1 else 0.10
        
        # Compute inverse variance weights
        # Features with lower variance (more stable) get higher weight
        feature_weights = {}
        total_inv_var = 0
        
        for name in self.CLASSICAL_WEIGHTS:
            var = np.var(feature_sims[name]) + 0.01  # Avoid division by zero
            inv_var = 1.0 / var
            feature_weights[name] = inv_var
            total_inv_var += inv_var
        
        # Normalize weights
        for name in feature_weights:
            feature_weights[name] /= total_inv_var
        
        logger.info(f"[ENSEMBLE] Baseline stats: μ={mu:.3f}, σ={sigma:.3f}")
        
        return mu, sigma, feature_weights
    
    def compute_classical_similarity(
        self,
        query_features: Dict,
        baseline_features: List[Dict],
        adaptive_weights: Dict[str, float]
    ) -> Tuple[float, Dict[str, float], List[float]]:
        """
        Compute classical feature similarity against every baseline.

        Returns:
            Tuple of (avg_score, avg_feature_details, per_baseline_scores)
            - avg_score: mean of per-baseline weighted similarities
            - avg_feature_details: per-feature similarity averaged across baselines
            - per_baseline_scores: one weighted score per baseline (for min/std checks)
        """
        scores = []
        all_details = []

        for baseline in baseline_features:
            # Compute similarity for each feature type
            weighted_sum = 0
            details = {}

            for name, weight in adaptive_weights.items():
                sim = histogram_intersection(query_features[name], baseline[name])
                details[name] = sim
                weighted_sum += sim * weight

            scores.append(weighted_sum)
            all_details.append(details)

        # Average across baselines
        avg_score = float(np.mean(scores))

        # Average feature details
        avg_details = {}
        for name in all_details[0]:
            avg_details[name] = float(np.mean([d[name] for d in all_details]))

        return avg_score, avg_details, [float(s) for s in scores]
    
    def compute_mobilenet_similarity(
        self,
        query_image_path: Path,
        baseline_image_paths: List[Path]
    ) -> Optional[float]:
        """
        Compute MobileNetV3 similarity.
        
        Args:
            query_image_path: Path to query image
            baseline_image_paths: Paths to baseline images
            
        Returns:
            Similarity score (0-1) or None if MobileNet disabled
        """
        if not self.use_mobilenet or self.mobilenet is None:
            return None
        
        try:
            # Use MobileNetV3 verifier
            result = self.mobilenet.verify_writer(
                baseline_image_paths,
                query_image_path
            )
            
            # Convert to 0-1 similarity (MobileNet returns distance)
            # Lower distance = higher similarity
            similarity = result.get('similarity_score', 0.0)
            
            return similarity
            
        except Exception as e:
            logger.warning(f"[ENSEMBLE] MobileNet verification failed: {e}")
            return None
    
    def verify(
        self,
        baseline_image_paths: List[Path],
        query_image_path: Path
    ) -> Dict:
        """
        Complete ensemble verification pipeline.
        
        Args:
            baseline_image_paths: List of paths to baseline images
            query_image_path: Path to query image
            
        Returns:
            Verification result dictionary
        """
        logger.info(f"[ENSEMBLE] Starting verification with {len(baseline_image_paths)} baselines")
        
        # ===== STEP 1: Process Baselines =====
        baseline_features = []
        baseline_paths_valid = []
        rejected_baselines = []
        
        for i, path in enumerate(baseline_image_paths):
            features, binary, rejection_reason = self.process_image(path)
            
            if features is None:
                logger.warning(f"[ENSEMBLE] Baseline {i+1} rejected: {rejection_reason}")
                rejected_baselines.append((i+1, rejection_reason))
            else:
                baseline_features.append(features)
                baseline_paths_valid.append(path)
        
        if len(baseline_features) < 2:
            return {
                'decision': 'ERROR',
                'error': f'Insufficient valid baselines ({len(baseline_features)}/2 minimum)',
                'rejected_baselines': rejected_baselines
            }
        
        logger.info(f"[ENSEMBLE] Valid baselines: {len(baseline_features)}/{len(baseline_image_paths)}")
        
        # ===== STEP 2: Compute Baseline Statistics =====
        mu, sigma, adaptive_weights = self.compute_baseline_statistics(baseline_features)

        # ───── Adaptive per-student thresholds (the proper, generalisable approach) ─────
        #
        # Each student gets their own threshold derived from their baseline pairwise
        # similarity statistics (μ ± k·σ). This adapts to handwriting consistency:
        # a student with very consistent baselines gets a tight threshold,
        # one with variable baselines gets a wider acceptance band.
        #
        # σ_floor prevents collapse when baselines are coincidentally near-identical
        # (3 samples can give artificially small σ). Tuned empirically on 50 cases.
        SIGMA_FLOOR = 0.025      # minimum effective σ (handwriting variability prior)
        K_SAME = 0.0             # SAME if score >= μ (query at least as similar to
                                 # the baseline cluster as baselines are to each other)
        K_DIFF = 1.5             # DIFF if score <  μ - 1.5·σ_eff

        sigma_eff = max(sigma, SIGMA_FLOOR)
        same_threshold = max(0.30, mu - K_SAME * sigma_eff)
        diff_threshold = max(0.10, mu - K_DIFF * sigma_eff)

        logger.info(f"[ENSEMBLE] Adaptive thresholds for this student: "
                    f"SAME≥{same_threshold:.3f}, DIFF≤{diff_threshold:.3f}  "
                    f"(μ={mu:.3f}, σ_obs={sigma:.3f}, σ_eff={sigma_eff:.3f})")
        
        # ===== STEP 3: Process Query =====
        query_features, query_binary, rejection_reason = self.process_image(query_image_path)
        
        if query_features is None:
            return {
                'decision': 'ERROR',
                'error': f'Query rejected: {rejection_reason}'
            }
        
        # ===== STEP 4: Classical Similarity =====
        classical_score, feature_details, per_baseline_scores = self.compute_classical_similarity(
            query_features,
            baseline_features,
            adaptive_weights
        )
        min_baseline_score = float(min(per_baseline_scores))
        std_baseline_score = float(np.std(per_baseline_scores)) if len(per_baseline_scores) > 1 else 0.0

        logger.info(f"[ENSEMBLE] Classical avg={classical_score:.3f}  "
                    f"min={min_baseline_score:.3f}  std={std_baseline_score:.3f}")
        
        # ===== STEP 5: MobileNetV3 Similarity (if enabled) =====
        mobilenet_score = None
        if self.use_mobilenet:
            mobilenet_score = self.compute_mobilenet_similarity(
                query_image_path,
                baseline_paths_valid
            )
            if mobilenet_score is not None:
                logger.info(f"[ENSEMBLE] MobileNetV3 score: {mobilenet_score:.3f}")
        
        # ===== STEP 6: Ensemble Decision =====
        if mobilenet_score is not None:
            # Weighted ensemble
            final_score = (
                self.CLASSICAL_ENSEMBLE_WEIGHT * classical_score +
                self.MOBILENET_ENSEMBLE_WEIGHT * mobilenet_score
            )
            method = "ensemble"
        else:
            # Classical only
            final_score = classical_score
            method = "classical_only"
        
        logger.info(f"[ENSEMBLE] Final score ({method}): {final_score:.3f}")
        
        # ───── Decision logic: adaptive thresholds + per-baseline consistency ─────
        #
        # Two checks must agree for a confident VERIFIED:
        #   1. avg_score >= same_threshold   (overall match)
        #   2. min_baseline_score >= same_threshold - sigma_eff  (no baseline
        #      strongly disagrees — guards against one fluky baseline match)
        #
        # FLAGGED requires the average score to clearly fall below diff_threshold.
        # Anything in between (or where baselines disagree) → UNCERTAIN, routed
        # to manual review. This is the correct forensic posture: never
        # auto-decide on a borderline case.
        if final_score >= same_threshold and min_baseline_score >= (same_threshold - sigma_eff):
            decision = 'VERIFIED'
            confidence_base = 0.80
        elif final_score <= diff_threshold:
            decision = 'FLAGGED'
            confidence_base = 0.80
        else:
            decision = 'UNCERTAIN'
            confidence_base = 0.45
        
        # Adjust confidence based on score distance from threshold
        if decision == 'VERIFIED':
            distance = (final_score - same_threshold) / (1.0 - same_threshold + 0.01)
            confidence = min(1.0, confidence_base + distance * 0.3)
        elif decision == 'FLAGGED':
            distance = (diff_threshold - final_score) / (diff_threshold + 0.01)
            confidence = min(1.0, confidence_base + distance * 0.3)
        else:
            confidence = confidence_base
        
        # ===== Result =====
        return {
            'decision': decision,
            'confidence': round(confidence * 100, 1),
            'score': round(final_score * 100, 1),
            'classical_score': round(classical_score * 100, 1),
            'mobilenet_score': round(mobilenet_score * 100, 1) if mobilenet_score else None,
            'feature_details': {k: round(v * 100, 1) for k, v in feature_details.items()},
            'thresholds': {
                'verified': round(same_threshold * 100, 1),
                'flagged': round(diff_threshold * 100, 1),
                'k_same': K_SAME,
                'k_diff': K_DIFF,
                'sigma_floor': SIGMA_FLOOR,
            },
            'baseline_stats': {
                'mu': round(mu * 100, 1),
                'sigma_observed': round(sigma * 100, 1),
                'sigma_effective': round(sigma_eff * 100, 1),
                'valid_count': len(baseline_features),
            },
            'per_baseline': {
                'scores': [round(s * 100, 1) for s in per_baseline_scores],
                'min': round(min_baseline_score * 100, 1),
                'std': round(std_baseline_score * 100, 1),
            },
            'method': method,
            'weights': {
                'classical': self.CLASSICAL_ENSEMBLE_WEIGHT,
                'mobilenet': self.MOBILENET_ENSEMBLE_WEIGHT if mobilenet_score else 0
            }
        }

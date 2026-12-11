"""
Classical Handwriting Features Extraction
Implements research-based features for writer verification with limited baseline data

Features:
1. Edge-Hinge Features - Edge direction relationships
2. Angular Histogram - Stroke angle distribution
3. Connected Components - Character shape statistics
4. Run-Length - Ink/white space patterns
"""

import numpy as np
import cv2
from skimage.measure import label, regionprops
from typing import Dict
import logging

logger = logging.getLogger(__name__)


def extract_edge_hinge(binary: np.ndarray, n_directions: int = 12) -> np.ndarray:
    """
    Extract edge-hinge features based on edge direction relationships.
    
    Edge-hinge features capture the relationship between edge directions
    at neighboring pixels, which is characteristic of writing style.
    
    Args:
        binary: Binary image (ink = white, background = black)
        n_directions: Number of direction bins (default: 12)
        
    Returns:
        Flattened histogram of edge-hinge relationships
    """
    # Compute gradients
    gx = cv2.Sobel(binary.astype(float), cv2.CV_64F, 1, 0, ksize=3)
    gy = cv2.Sobel(binary.astype(float), cv2.CV_64F, 0, 1, ksize=3)
    
    magnitude = np.sqrt(gx**2 + gy**2)
    direction = np.arctan2(gy, gx)
    
    # Edge mask (significant gradients only)
    edge_mask = magnitude > 20
    
    # Quantize directions
    dir_quantized = ((direction + np.pi) / (2 * np.pi) * n_directions).astype(int)
    dir_quantized = np.clip(dir_quantized, 0, n_directions - 1)
    
    # Initialize hinge histogram
    hinge_hist = np.zeros((n_directions, n_directions))
    edge_y, edge_x = np.where(edge_mask)
    
    if len(edge_y) < 100:
        logger.warning("[CLASSICAL_FEATURES] Insufficient edge pixels for edge-hinge")
        return hinge_hist.flatten()
    
    # Sample edges (for computational efficiency)
    n_samples = min(len(edge_y), 1500)
    np.random.seed(42)
    indices = np.random.choice(len(edge_y), n_samples, replace=False)
    
    # Compute hinge relationships
    for idx in indices:
        y, x = edge_y[idx], edge_x[idx]
        
        # Check 5x5 neighborhood
        for dy1 in range(-2, 3):
            for dx1 in range(-2, 3):
                if dy1 == 0 and dx1 == 0:
                    continue
                    
                ny1, nx1 = y + dy1, x + dx1
                if 0 <= ny1 < binary.shape[0] and 0 <= nx1 < binary.shape[1]:
                    if edge_mask[ny1, nx1]:
                        dir1 = dir_quantized[ny1, nx1]
                        
                        # Check second neighbor
                        for dy2 in range(-2, 3):
                            for dx2 in range(-2, 3):
                                if (dy2 == 0 and dx2 == 0) or (dy2 == dy1 and dx2 == dx1):
                                    continue
                                    
                                ny2, nx2 = y + dy2, x + dx2
                                if 0 <= ny2 < binary.shape[0] and 0 <= nx2 < binary.shape[1]:
                                    if edge_mask[ny2, nx2]:
                                        dir2 = dir_quantized[ny2, nx2]
                                        if dir2 > dir1:
                                            hinge_hist[dir1, dir2] += 1
    
    # Normalize
    total = np.sum(hinge_hist)
    if total > 0:
        hinge_hist = hinge_hist / total
    
    return hinge_hist.flatten()


def extract_angular(binary: np.ndarray, n_bins: int = 16) -> np.ndarray:
    """
    Extract angular histogram of stroke directions.
    
    Captures the distribution of writing angles, which is characteristic
    of individual writing style (slant, pressure, etc.)
    
    Args:
        binary: Binary image
        n_bins: Number of angle bins (default: 16)
        
    Returns:
        Normalized angular histogram
    """
    # Compute gradients
    gx = cv2.Sobel(binary.astype(float), cv2.CV_64F, 1, 0, ksize=3)
    gy = cv2.Sobel(binary.astype(float), cv2.CV_64F, 0, 1, ksize=3)
    
    magnitude = np.sqrt(gx**2 + gy**2)
    angle = np.arctan2(gy, gx)
    
    # Mask significant gradients
    mask = magnitude > 20
    
    if np.sum(mask) < 100:
        logger.warning("[CLASSICAL_FEATURES] Insufficient gradients for angular histogram")
        return np.zeros(n_bins)
    
    # Compute histogram weighted by magnitude
    hist, _ = np.histogram(
        angle[mask], 
        bins=n_bins, 
        range=(-np.pi, np.pi), 
        weights=magnitude[mask]
    )
    
    # Normalize
    total = np.sum(hist)
    if total > 0:
        hist = hist / total
    
    return hist


def extract_connected(binary: np.ndarray, n_bins: int = 8) -> np.ndarray:
    """
    Extract connected component features.
    
    Analyzes shape characteristics of connected components (letters/strokes):
    - Area distribution
    - Aspect ratio
    - Solidity
    - Eccentricity
    
    Args:
        binary: Binary image
        n_bins: Number of bins per feature (default: 8)
        
    Returns:
        Concatenated histograms of component features
    """
    # Label connected components
    labeled = label(binary > 0)
    regions = regionprops(labeled)
    
    # Filter valid components (not too small or large)
    valid = [r for r in regions if 30 < r.area < 5000]
    
    if len(valid) < 5:
        logger.warning("[CLASSICAL_FEATURES] Insufficient connected components")
        return np.zeros(n_bins * 4)
    
    # Extract features (fast computation, avoid expensive convex hull)
    areas = [r.area for r in valid]
    aspects = [(r.bbox[2] - r.bbox[0]) / (r.bbox[3] - r.bbox[1] + 1) for r in valid]
    # Use extent instead of solidity (faster, no convex hull needed)
    extents = [r.extent for r in valid]
    eccens = [r.eccentricity for r in valid]
    
    # Compute histograms
    hists = []
    for data, rng in [
        (areas, (0, 2000)), 
        (aspects, (0, 4)), 
        (extents, (0, 1)),  # Using extent instead of solidity (faster)
        (eccens, (0, 1))
    ]:
        if len(data) > 0:
            hist, _ = np.histogram(data, bins=n_bins, range=rng, density=True)
            total = np.sum(hist)
            if total > 0:
                hist /= total
        else:
            hist = np.zeros(n_bins)
        hists.append(hist)
    
    return np.concatenate(hists)


def extract_runlength(binary: np.ndarray, max_run: int = 50, n_bins: int = 10) -> np.ndarray:
    """
    Extract run-length features.
    
    Analyzes horizontal and vertical runs of ink and white space,
    which captures writing density and spacing patterns.
    
    Args:
        binary: Binary image
        max_run: Maximum run length to consider
        n_bins: Number of bins
        
    Returns:
        Concatenated run-length histograms
    """
    def compute_runs(line, is_ink=False):
        """Compute run lengths in a line"""
        runs = []
        current_run = 0
        for pixel in line:
            if (is_ink and pixel > 0) or (not is_ink and pixel == 0):
                current_run += 1
            else:
                if current_run > 0:
                    runs.append(current_run)
                current_run = 0
        if current_run > 0:
            runs.append(current_run)
        return runs
    
    # Compute horizontal and vertical runs
    h_white, h_ink, v_white, v_ink = [], [], [], []
    
    # Horizontal runs
    for row in binary:
        h_white.extend(compute_runs(row, False))
        h_ink.extend(compute_runs(row, True))
    
    # Vertical runs
    for col_idx in range(binary.shape[1]):
        col = binary[:, col_idx]
        v_white.extend(compute_runs(col, False))
        v_ink.extend(compute_runs(col, True))
    
    # Create histograms
    bins = np.linspace(0, max_run, n_bins + 1)
    hists = []
    
    for runs in [h_white, h_ink, v_white, v_ink]:
        if runs:
            hist, _ = np.histogram(runs, bins=bins, density=True)
        else:
            hist = np.zeros(n_bins)
        total = np.sum(hist)
        if total > 0:
            hist /= total
        hists.append(hist)
    
    return np.concatenate(hists)


def histogram_intersection(h1: np.ndarray, h2: np.ndarray) -> float:
    """
    Compute histogram intersection similarity.
    
    Args:
        h1: First histogram
        h2: Second histogram
        
    Returns:
        Similarity score (0-1, higher = more similar)
    """
    h1 = np.array(h1).flatten()
    h2 = np.array(h2).flatten()
    
    # Normalize
    h1 = h1 / (np.sum(h1) + 1e-10)
    h2 = h2 / (np.sum(h2) + 1e-10)
    
    return np.sum(np.minimum(h1, h2))


def extract_all_features(binary: np.ndarray) -> Dict[str, np.ndarray]:
    """
    Extract all classical features from binary image.
    
    Args:
        binary: Binary image (ink = white, background = black)
        
    Returns:
        Dictionary of feature vectors
    """
    logger.info("[CLASSICAL_FEATURES] Extracting all feature types")
    
    features = {
        'edge_hinge': extract_edge_hinge(binary),
        'angular': extract_angular(binary),
        'connected': extract_connected(binary),
        'run_length': extract_runlength(binary)
    }
    
    # Log feature dimensions
    for name, feat in features.items():
        logger.debug(f"[CLASSICAL_FEATURES] {name}: {len(feat)} dimensions")
    
    return features

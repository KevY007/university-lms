"""
Test deterministic patch extraction
"""
import sys
sys.path.append('.')

from app.utils.pdf_processor import PDFProcessor
import cv2
import numpy as np

# Test with actual image
pdf = PDFProcessor(patches_per_page=16, patch_size=224)
img_path = 'data/course_uploads/37.jpeg'

print("Loading image...")
img = cv2.imread(img_path, cv2.IMREAD_GRAYSCALE)
print(f"Image shape: {img.shape}")

print("\nTest 1: Extract patches...")
patches1 = pdf.extract_patches(img)
print(f"Extracted {len(patches1)} patches")
print(f"First patch shape: {patches1[0].shape if patches1 else None}")

print("\nTest 2: Extract patches again (should be identical)...")
patches2 = pdf.extract_patches(img)
print(f"Extracted {len(patches2)} patches")

# Check if patches are identical
print(f"\n✓ Same number of patches: {len(patches1) == len(patches2)}")

if len(patches1) == len(patches2) and len(patches1) > 0:
    all_identical = True
    for i, (p1, p2) in enumerate(zip(patches1, patches2)):
        if not np.array_equal(p1, p2):
            all_identical = False
            print(f"✗ Patch {i} differs!")
            break
    
    if all_identical:
        print("✓ ALL PATCHES IDENTICAL - Deterministic extraction working!")
    else:
        print("✗ Patches differ - NOT deterministic")
else:
    print("✗ Different number of patches extracted")

# Test with baseline image
print("\n" + "="*60)
print("Testing with baseline image...")
baseline_path = 'data/preprocessed_baselines/3/sample_1_processed.jpg'
baseline_img = cv2.imread(baseline_path, cv2.IMREAD_GRAYSCALE)
if baseline_img is not None:
    print(f"Baseline shape: {baseline_img.shape}")
    b_patches1 = pdf.extract_patches(baseline_img)
    b_patches2 = pdf.extract_patches(baseline_img)
    print(f"Baseline patches: {len(b_patches1)} vs {len(b_patches2)}")
    
    if len(b_patches1) == len(b_patches2) and len(b_patches1) > 0:
        baseline_identical = all(np.array_equal(p1, p2) for p1, p2 in zip(b_patches1, b_patches2))
        print(f"✓ Baseline deterministic: {baseline_identical}")
else:
    print("✗ Baseline image not found")

print("\nTest complete!")

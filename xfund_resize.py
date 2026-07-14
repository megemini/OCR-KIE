#!/usr/bin/env python3
"""
Smart resize xFund dataset images using adaptive scaling.

Strategy:
  - Train split: hybrid algorithm (information density + SWT + bbox protection)
  - Val split:   simple proportional resize using per-language median scale from train

The hybrid algorithm analyses text density (foreground pixels / char count) and
stroke width (via distance transform) to determine the maximum safe downscale
factor while keeping text readable.

Usage:
    # Process both splits, overwrite original images
    python xfund_resize.py

    # Override max dimension cap
    python xfund_resize.py --max_dim 2048

    # Dry-run mode (print what would be done)
    python xfund_resize.py --dry_run
"""

import json
import os
import time
import math
import argparse
import statistics
from pathlib import Path
from collections import defaultdict

import cv2
import numpy as np

XFUND_DIR = Path(__file__).parent / "xfund" / "dataset"
LANGUAGES = ["zh", "de", "es", "fr", "it", "ja", "pt"]


# =========================================================================
#  Algorithm 1: information-density-based adaptive scaling
# =========================================================================

def algorithm_density(image, char_count=None, min_pixels_per_char=50,
                      margin_ratio=1.5, dark_text=True, min_scale=0.4,
                      bboxes=None, min_char_width=3, min_char_height=8):
    """
    Scale image based on text pixel density.

    Core idea (user's algorithm):
      1. Binarise and count foreground (text) pixels
      2. Compute average pixels per character from ground-truth char count
      3. Apply a margin to account for non-text foreground noise
      4. scale = sqrt(min_pixels_per_char / effective_pixels_per_char)
      5. Clamp with min_scale and bbox floor

    Returns:
        (scaled_image, scale, info_dict)
    """
    h, w = image.shape[:2]
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)

    # Binarise (assume dark text on light background)
    _, binary = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
    if not dark_text:
        binary = cv2.bitwise_not(binary)

    text_pixels = int(np.sum(binary == 255))
    total_pixels = h * w
    text_ratio = text_pixels / total_pixels

    # Estimate char count from connected components when GT is not available
    if char_count is None or char_count <= 0:
        kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (3, 3))
        cleaned = cv2.morphologyEx(binary, cv2.MORPH_OPEN, kernel)
        num_labels, labels, stats, centroids = cv2.connectedComponentsWithStats(
            cleaned, connectivity=8)
        areas = [stats[i, cv2.CC_STAT_AREA] for i in range(1, num_labels)
                 if stats[i, cv2.CC_STAT_AREA] > 20]
        if areas:
            avg_area = np.mean(areas)
            if avg_area > 400:
                char_count = max(1, int(sum(areas) / 200))
            else:
                char_count = max(1, len(areas))
        else:
            char_count = 1

    # Compute density-based scale
    avg_pixels_per_char = text_pixels / char_count if char_count > 0 else total_pixels

    # Dynamic margin: denser text = more aggressive scaling
    if text_ratio > 0.3:
        dynamic_margin = margin_ratio * 0.8
    elif text_ratio > 0.1:
        dynamic_margin = margin_ratio * 1.0
    else:
        dynamic_margin = margin_ratio * 1.4

    effective_pixels_per_char = avg_pixels_per_char / dynamic_margin
    scale_density = 1.0
    if effective_pixels_per_char > 0:
        scale_density = math.sqrt(min_pixels_per_char / effective_pixels_per_char)

    # Bbox floor: protect very thin characters (punctuation etc.)
    scale_floor = 0.0
    if bboxes and len(bboxes) > 0:
        min_bbox_w = min(b[2] - b[0] for b in bboxes if b[2] > b[0])
        min_bbox_h = min(b[3] - b[1] for b in bboxes if b[3] > b[1])
        need_protect_w = min_bbox_w < min_char_width * 2
        need_protect_h = min_bbox_h < min_char_height * 2
        floor_w = (1.0 / min_bbox_w) if (min_bbox_w > 0 and need_protect_w) else 0.0
        floor_h = (min_char_height / 2 / min_bbox_h) if (min_bbox_h > 0 and need_protect_h) else 0.0
        scale_floor = max(floor_w, floor_h)

    # Fuse
    scale = max(scale_density, scale_floor)
    scale = max(scale, min_scale)
    scale = min(scale, 1.0)

    # Round to multiple of 32
    new_w = max(32, int(w * scale))
    new_h = max(32, int(h * scale))
    new_w = (new_w // 32) * 32
    new_h = (new_h // 32) * 32
    scale_actual = new_w / w

    resized = cv2.resize(image, (new_w, new_h), interpolation=cv2.INTER_AREA)

    info = {
        "algorithm": "density",
        "scale": round(scale_actual, 4),
        "new_size": (new_w, new_h),
        "text_pixels": text_pixels,
        "char_count": char_count,
        "avg_pixels_per_char": round(avg_pixels_per_char, 2),
        "text_ratio": round(text_ratio, 4),
    }
    return resized, scale_actual, info


# =========================================================================
#  Algorithm 2: stroke-width-based adaptive scaling (SWT via distance
#  transform)
# =========================================================================

def algorithm_swt(image, target_stroke_width=4.0, dark_text=True, min_scale=0.4):
    """
    Scale image based on approximate stroke width.

    Uses distance transform as a fast proxy for Stroke Width Transform.
    The distance from each foreground pixel to the nearest background pixel
    approximates half the stroke width.

    For high-resolution scanned documents, SWT-based scaling tends to be
    conservative (scale close to 1.0) because stroke widths are already
    adequate.  It can detect unusually thin strokes in some images.

    Returns:
        (scaled_image, scale, info_dict)
    """
    h, w = image.shape[:2]
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)

    _, binary = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
    if not dark_text:
        binary = cv2.bitwise_not(binary)

    # Morph open to remove isolated noise
    kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (3, 3))
    cleaned = cv2.morphologyEx(binary, cv2.MORPH_OPEN, kernel)

    # Distance transform
    dist = cv2.distanceTransform(cleaned, cv2.DIST_L2, 5)
    text_mask = cleaned > 0
    stroke_radii = dist[text_mask]

    if len(stroke_radii) == 0:
        return image.copy(), 1.0, {"algorithm": "swt", "error": "no text detected"}

    stroke_widths = stroke_radii * 2

    # Multi-percentile statistics
    p10 = float(np.percentile(stroke_widths, 10))
    p50 = float(np.percentile(stroke_widths, 50))

    # Scale = target / actual, take most conservative estimate
    scale_p50 = target_stroke_width / p50 if p50 > 0 else 1.0
    scale_p10 = target_stroke_width / p10 if p10 > 0 else 1.0
    scale = min(scale_p50, scale_p10, 1.0)
    scale = max(scale, min_scale)

    new_w = max(32, int(w * scale))
    new_h = max(32, int(h * scale))
    new_w = (new_w // 32) * 32
    new_h = (new_h // 32) * 32
    scale_actual = new_w / w

    resized = cv2.resize(image, (new_w, new_h), interpolation=cv2.INTER_AREA)

    info = {
        "algorithm": "swt",
        "scale": round(scale_actual, 4),
        "new_size": (new_w, new_h),
        "median_stroke_width": round(p50, 2),
        "p10_stroke_width": round(p10, 2),
    }
    return resized, scale_actual, info


# =========================================================================
#  Algorithm 3: hybrid (density + SWT + bbox)
# =========================================================================

def algorithm_hybrid(image, char_count=None, bboxes=None,
                     min_pixels_per_char=50, margin_ratio=1.5,
                     target_stroke_width=4.0, dark_text=True, min_scale=0.4,
                     min_char_width=3, min_char_height=8, max_dim=None):
    """
    Hybrid adaptive scaling combining all three safeguards.

    Strategy:
      1. Compute density-based scale (uses GT char count + text pixels)
      2. Compute SWT-based scale  (uses stroke width distribution)
      3. Take the more conservative of the two
      4. Apply bbox floor (protect thin punctuation)
      5. Apply min_scale floor (prevent over-shrinking on sparse docs)
      6. Apply max_dim cap (optional, max allowed pixel dimension)

    This is the recommended algorithm for production use.

    Returns:
        (scaled_image, scale, info_dict)
    """
    h, w = image.shape[:2]

    # 1. Density
    _, s1, i1 = algorithm_density(
        image, char_count=char_count, bboxes=bboxes,
        min_pixels_per_char=min_pixels_per_char, margin_ratio=margin_ratio,
        dark_text=dark_text, min_scale=min_scale,
        min_char_width=min_char_width, min_char_height=min_char_height)

    # 2. SWT
    _, s2, i2 = algorithm_swt(
        image, target_stroke_width=target_stroke_width,
        dark_text=dark_text, min_scale=min_scale)

    # 3. Take the more conservative (smaller) scale
    scale = min(s1, s2)

    # 4. Bbox floor (recomputed here for the final result)
    scale_floor = 0.0
    if bboxes and len(bboxes) > 0:
        min_bbox_w = min(b[2] - b[0] for b in bboxes if b[2] > b[0])
        min_bbox_h = min(b[3] - b[1] for b in bboxes if b[3] > b[1])
        need_w = min_bbox_w < min_char_width * 2
        need_h = min_bbox_h < min_char_height * 2
        fw = (1.0 / min_bbox_w) if (min_bbox_w > 0 and need_w) else 0.0
        fh = (min_char_height / 2 / min_bbox_h) if (min_bbox_h > 0 and need_h) else 0.0
        scale_floor = max(fw, fh)
    scale = max(scale, scale_floor)

    # 5. Min scale
    scale = max(scale, min_scale)

    # 6. Max dimension cap
    if max_dim is not None and max_dim > 0:
        cap_scale = max_dim / max(w, h)
        scale = min(scale, cap_scale)

    scale = min(scale, 1.0)

    new_w = max(32, int(w * scale))
    new_h = max(32, int(h * scale))
    new_w = (new_w // 32) * 32
    new_h = (new_h // 32) * 32
    scale_actual = new_w / w

    resized = cv2.resize(image, (new_w, new_h), interpolation=cv2.INTER_AREA)

    info = {
        "algorithm": "hybrid",
        "scale": round(scale_actual, 4),
        "new_size": (new_w, new_h),
        "density_scale": round(s1, 4),
        "swt_scale": round(s2, 4),
        "scale_floor": round(scale_floor, 4),
    }
    return resized, scale_actual, info


# =========================================================================
#  Data helpers
# =========================================================================

def count_chars(doc):
    """Count all characters (including punctuation) in an xfund document."""
    return sum(len(e.get("text", "")) for e in doc["document"])


def extract_bboxes(doc):
    """Extract all word-level bounding boxes from an xfund document."""
    bboxes = []
    for e in doc["document"]:
        if "words" in e and e["words"]:
            for w in e["words"]:
                bboxes.append(w["box"])
        elif "box" in e:
            bboxes.append(e["box"])
    return bboxes


def simple_resize(image, scale):
    """Simple proportional resize with INTER_AREA interpolation."""
    h, w = image.shape[:2]
    nw = max(32, int(w * scale))
    nh = max(32, int(h * scale))
    nw = (nw // 32) * 32
    nh = (nh // 32) * 32
    if abs(nw - w) < 16:
        return image.copy(), 1.0
    return cv2.resize(image, (nw, nh), interpolation=cv2.INTER_AREA), nw / w


# =========================================================================
#  Main processing
# =========================================================================

def process_xfund(max_dim=2048, dry_run=False):
    """
    Process all xfund images:
      - Train: hybrid algorithm
      - Val:   simple proportional resize using median hybrid scale per language
    """
    results = []
    train_scales = defaultdict(list)  # lang -> list of scales

    # ---- Phase 1: process training images with hybrid algorithm ----
    print("=" * 70)
    print("Phase 1: processing TRAIN split with hybrid algorithm")
    print("=" * 70)

    for lang in LANGUAGES:
        json_path = XFUND_DIR / f"{lang}.train.json"
        with open(json_path, "r", encoding="utf-8") as f:
            data = json.load(f)

        docs = data["documents"]
        print(f"\n  [{lang}] {len(docs)} training images")

        lang_stats = []

        for doc in docs:
            doc_id = doc["id"]
            char_count = count_chars(doc)
            bboxes = extract_bboxes(doc)
            img_path = Path(doc["id"] + ".jpg")
            full_path = XFUND_DIR / f"{lang}.train" / img_path

            if not full_path.exists():
                print(f"    ! missing: {full_path}")
                continue

            image = cv2.imread(str(full_path))
            if image is None:
                print(f"    ! cannot read: {full_path}")
                continue

            orig_h, orig_w = image.shape[:2]
            orig_size_kb = os.path.getsize(full_path) / 1024

            t0 = time.perf_counter()
            resized, scale, info = algorithm_hybrid(
                image, char_count=char_count, bboxes=bboxes, max_dim=max_dim)
            elapsed = time.perf_counter() - t0

            train_scales[lang].append(scale)

            new_h, new_w = resized.shape[:2]
            reduction = (1 - (new_w * new_h) / (orig_w * orig_h)) * 100

            if not dry_run:
                cv2.imwrite(str(full_path), resized)

            new_size_kb = os.path.getsize(full_path) / 1024 if not dry_run else 0

            lang_stats.append({
                "doc_id": doc_id,
                "scale": scale,
                "orig_size": f"{orig_w}x{orig_h}",
                "new_size": f"{new_w}x{new_h}",
                "reduction_pct": round(reduction, 1),
                "orig_kb": round(orig_size_kb, 1),
                "new_kb": round(new_size_kb, 1),
                "time_sec": round(elapsed, 4),
            })

        # Per-language summary
        scales = train_scales[lang]
        if scales:
            lang_median = statistics.median(scales)
            print(f"    median scale: {lang_median:.3f} | "
                  f"range: {min(scales):.3f} - {max(scales):.3f}")

        results.extend(lang_stats)

    # ---- Phase 2: process val images with simple resize ----
    print("\n" + "=" * 70)
    print("Phase 2: processing VAL split with proportional resize")
    print("(using per-language median scale from training)")
    print("=" * 70)

    for lang in LANGUAGES:
        lang_median = statistics.median(train_scales[lang]) if train_scales[lang] else 0.5

        json_path = XFUND_DIR / f"{lang}.val.json"
        with open(json_path, "r", encoding="utf-8") as f:
            data = json.load(f)

        docs = data["documents"]
        print(f"\n  [{lang}] {len(docs)} validation images | "
              f"using median scale {lang_median:.3f}")

        val_stats = []

        for doc in docs:
            doc_id = doc["id"]
            img_path = Path(doc["id"] + ".jpg")
            full_path = XFUND_DIR / f"{lang}.val" / img_path

            if not full_path.exists():
                print(f"    ! missing: {full_path}")
                continue

            image = cv2.imread(str(full_path))
            if image is None:
                print(f"    ! cannot read: {full_path}")
                continue

            orig_h, orig_w = image.shape[:2]
            orig_size_kb = os.path.getsize(full_path) / 1024

            # Apply max_dim cap to median scale as well
            if max_dim and max_dim > 0:
                cap = max_dim / max(orig_w, orig_h)
                scale = min(lang_median, cap)
            else:
                scale = lang_median

            t0 = time.perf_counter()
            resized, actual_scale = simple_resize(image, scale)
            elapsed = time.perf_counter() - t0

            if actual_scale < 0.98 and not dry_run:
                cv2.imwrite(str(full_path), resized)

            new_h, new_w = resized.shape[:2]
            reduction = (1 - (new_w * new_h) / (orig_w * orig_h)) * 100
            new_size_kb = os.path.getsize(full_path) / 1024 if not dry_run else 0

            val_stats.append({
                "doc_id": doc_id,
                "scale": round(actual_scale, 4),
                "orig_size": f"{orig_w}x{orig_h}",
                "new_size": f"{new_w}x{new_h}",
                "reduction_pct": round(reduction, 1),
                "orig_kb": round(orig_size_kb, 1),
                "new_kb": round(new_size_kb, 1),
                "time_sec": round(elapsed, 4),
            })

        results.extend(val_stats)

    return results, dict(train_scales)


def print_summary(results, train_scales, dry_run):
    """Print experiment summary."""
    print("\n" + "=" * 70)
    print("SUMMARY")
    print("=" * 70)

    # Per-language median scales
    print(f"\nPer-language median scales (from training set):")
    for lang in LANGUAGES:
        scales = train_scales.get(lang, [])
        if scales:
            print(f"  {lang}: {len(scales)} images, median scale = {statistics.median(scales):.3f}")
        else:
            print(f"  {lang}: no data")

    # Overall timing
    total_time = sum(r["time_sec"] for r in results)
    total_images = len(results)
    print(f"\nTotal images processed: {total_images}")
    print(f"Total time: {total_time:.1f}s")
    print(f"Avg time per image: {total_time / total_images:.3f}s" if total_images > 0 else "")

    if dry_run:
        print("\n*** DRY RUN - no images were modified ***")


def main():
    parser = argparse.ArgumentParser(
        description="Smart resize xFund dataset images using adaptive scaling.")
    parser.add_argument("--max_dim", type=int, default=2048,
                        help="Max allowed width or height in pixels (default: 2048)")
    parser.add_argument("--dry_run", action="store_true",
                        help="Print what would be done without modifying images")
    args = parser.parse_args()

    print(f"xFund smart resize")
    print(f"  max_dim: {args.max_dim}")
    print(f"  dry_run: {args.dry_run}")

    if not XFUND_DIR.exists():
        print(f"Error: xfund dataset not found at {XFUND_DIR}")
        return

    results, train_scales = process_xfund(max_dim=args.max_dim, dry_run=args.dry_run)
    print_summary(results, train_scales, args.dry_run)


if __name__ == "__main__":
    main()

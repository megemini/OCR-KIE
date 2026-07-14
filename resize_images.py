#!/usr/bin/env python3
"""Resize images based on max dimension threshold.

For OCR tasks, large images consume significant VRAM. This script resizes
images that exceed a maximum width or height threshold while preserving
aspect ratio.

Usage:
    # Overwrite original images (default)
    python resize_images.py --input train.jsonl

    # Save to separate directory
    python resize_images.py --input train.jsonl --output_dir resized_images
"""

import json
import os
import argparse
from PIL import Image


def resize_image(image_path, max_dim):
    """Resize image if it exceeds max dimension, preserving aspect ratio.
    
    Args:
        image_path: Path to image
        max_dim: Maximum width or height
    
    Returns:
        bool: True if image was resized
    """
    try:
        img = Image.open(image_path)
        width, height = img.size
        
        # Check if resize is needed
        if width <= max_dim and height <= max_dim:
            return False
        
        # Calculate new dimensions preserving aspect ratio
        if width > height:
            new_width = max_dim
            new_height = int(height * (max_dim / width))
        else:
            new_height = max_dim
            new_width = int(width * (max_dim / height))
        
        # Resize and save
        resized_img = img.resize((new_width, new_height), Image.Resampling.LANCZOS)
        resized_img.save(image_path, quality=95)
        
        return True
        
    except Exception as e:
        print(f"  Error processing {image_path}: {e}")
        return False


def main():
    parser = argparse.ArgumentParser(
        description='Resize images exceeding max dimension threshold'
    )
    parser.add_argument(
        '-i', '--input',
        required=True,
        help='Input JSONL file'
    )
    parser.add_argument(
        '--images_dir',
        default='.',
        help='Base directory for images (default: current directory)'
    )
    parser.add_argument(
        '--max_dim',
        type=int,
        default=2048,
        help='Maximum width or height in pixels (default: 2048)'
    )
    
    args = parser.parse_args()
    
    print(f"Processing: {args.input}")
    print(f"Max dimension: {args.max_dim}px")
    print(f"Mode: Overwrite original images")
    
    resized_count = 0
    skipped_count = 0
    error_count = 0
    
    with open(args.input, 'r', encoding='utf-8') as f:
        for line_num, line in enumerate(f, 1):
            line = line.strip()
            if not line:
                continue
            
            try:
                record = json.loads(line)
            except json.JSONDecodeError:
                continue
            
            image_url = record['image_info'][0]['image_url']
            
            # Construct full image path
            clean_path = image_url.lstrip('./')
            full_image_path = os.path.join(args.images_dir, clean_path)
            
            if os.path.exists(full_image_path):
                if resize_image(full_image_path, args.max_dim):
                    resized_count += 1
                else:
                    skipped_count += 1
            else:
                error_count += 1
            
            if line_num % 1000 == 0:
                print(f"  Processed {line_num} records...")
    
    print(f"\n=== Summary ===")
    print(f"Total records: {line_num}")
    print(f"Images resized: {resized_count}")
    print(f"Images skipped (< {args.max_dim}px): {skipped_count}")
    print(f"Images not found: {error_count}")


if __name__ == '__main__':
    main()

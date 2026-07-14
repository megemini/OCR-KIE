#!/usr/bin/env python3
"""Convert PNG images to JPG format and update JSONL files.

This script converts all PNG images in the dataset to JPG format,
deletes the original PNG files, and updates the JSONL files to
reference the new JPG files.

Usage:
    python convert_to_jpg.py
"""

import os
import json
from PIL import Image


def convert_png_to_jpg(png_path):
    """Convert a PNG image to JPG format.
    
    Args:
        png_path: Path to PNG file
    
    Returns:
        str: Path to new JPG file, or None if failed
    """
    try:
        jpg_path = png_path.rsplit('.', 1)[0] + '.jpg'
        
        # Open PNG and convert to RGB (JPG doesn't support alpha channel)
        img = Image.open(png_path)
        if img.mode in ('RGBA', 'LA', 'P'):
            img = img.convert('RGB')
        
        # Save as JPG
        img.save(jpg_path, 'JPEG', quality=95)
        
        # Delete original PNG
        os.remove(png_path)
        
        return jpg_path
    except Exception as e:
        print(f"  Error converting {png_path}: {e}")
        return None


def update_jsonl_urls(jsonl_file):
    """Update image URLs in JSONL file from .png to .jpg.
    
    Args:
        jsonl_file: Path to JSONL file
    
    Returns:
        int: Number of records updated
    """
    updated_count = 0
    
    with open(jsonl_file, 'r', encoding='utf-8') as f:
        lines = f.readlines()
    
    with open(jsonl_file, 'w', encoding='utf-8') as f:
        for line in lines:
            line = line.strip()
            if not line:
                continue
            
            try:
                record = json.loads(line)
                # Update image URL from .png to .jpg
                for img_info in record.get('image_info', []):
                    if 'image_url' in img_info:
                        old_url = img_info['image_url']
                        if old_url.endswith('.png'):
                            new_url = old_url[:-4] + '.jpg'
                            img_info['image_url'] = new_url
                            updated_count += 1
                
                f.write(json.dumps(record, ensure_ascii=False) + '\n')
            except json.JSONDecodeError:
                f.write(line + '\n')
    
    return updated_count


def main():
    # Find all PNG files
    png_files = []
    for root, dirs, files in os.walk('.'):
        for file in files:
            if file.endswith('.png'):
                png_files.append(os.path.join(root, file))
    
    print(f"Found {len(png_files)} PNG files to convert")
    
    # Convert PNG to JPG
    converted = 0
    for png_file in png_files:
        jpg_path = convert_png_to_jpg(png_file)
        if jpg_path:
            converted += 1
    
    print(f"Converted {converted} files to JPG")
    
    # Update JSONL files
    jsonl_files = ['train.jsonl', 'test.jsonl', 'train_expanded.jsonl']
    total_updated = 0
    
    for jsonl_file in jsonl_files:
        if os.path.exists(jsonl_file):
            updated = update_jsonl_urls(jsonl_file)
            print(f"Updated {updated} URLs in {jsonl_file}")
            total_updated += updated
    
    print(f"\n=== Summary ===")
    print(f"PNG files converted: {converted}")
    print(f"JSONL URLs updated: {total_updated}")


if __name__ == '__main__':
    main()

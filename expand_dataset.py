#!/usr/bin/env python3
"""Expand dataset by generating additional records with random field subsets.

Each original record generates N additional entries by randomly selecting
a subset of fields from the extracted data. This helps increase dataset
diversity and improves model generalization.

Usage:
    python expand_dataset.py --input train.jsonl --output train_expanded.jsonl --extend 3

Output:
    - Original record: All fields included
    - Extended records: Random subset of fields (1 to N fields per record)
"""

import json
import argparse
import random


def randomly_select_fields(data_dict):
    """Randomly select a subset of fields from the data.
    
    Args:
        data_dict: Dictionary of fields to select from
    
    Returns:
        list: List of selected keys
    """
    all_keys = list(data_dict.keys())
    if not all_keys:
        return []
    
    # Randomly select 1 to len(all_keys) fields
    num_fields = random.randint(1, len(all_keys))
    selected_keys = random.sample(all_keys, num_fields)
    return selected_keys


def generate_mask_text(selected_keys, data_dict=None):
    """Generate mask text from selected keys with type-aware placeholders.
    
    - Single values (str, int, float, bool) -> ""
    - list of strings -> []
    - list of dicts -> [{"key": "", ...}, ...]
    - dict (nested JSON) -> {}
    
    Args:
        selected_keys: List of selected keys
        data_dict: Original data to inspect value types
    
    Returns:
        str: Mask text in format "OCR:{...}"
    """
    mask_dict = {}
    
    for key in selected_keys:
        if data_dict and key in data_dict:
            value = data_dict[key]
            if isinstance(value, dict):
                mask_dict[key] = {}
            elif isinstance(value, list):
                if value and isinstance(value[0], dict):
                    mask_dict[key] = [generate_nested_mask(value[0])]
                else:
                    mask_dict[key] = []
            else:
                mask_dict[key] = ""
        else:
            mask_dict[key] = ""
    
    json_str = json.dumps(mask_dict, ensure_ascii=False)
    return f"OCR:{json_str}"


def generate_no_mask_text(selected_keys, data_dict):
    """Generate no-mask text from selected keys with actual values.
    
    Args:
        selected_keys: List of selected keys
        data_dict: Original data with actual values
    
    Returns:
        str: JSON string with selected fields and their values
    """
    result_dict = {}
    for key in selected_keys:
        if key in data_dict:
            result_dict[key] = data_dict[key]
    return json.dumps(result_dict, ensure_ascii=False)


def generate_structured_mask(data_dict):
    """Generate mask text that preserves structure but hides values.
    
    For nested fields, keep the structure but hide the final values.
    For lists containing dicts, preserve the structure with ... indicator.
    """
    if not isinstance(data_dict, dict):
        return "OCR:{}"
    
    mask_dict = {}
    for key, value in data_dict.items():
        if isinstance(value, dict):
            mask_dict[key] = generate_nested_mask(value)
        elif isinstance(value, list):
            if value and isinstance(value[0], dict):
                mask_dict[key] = [generate_nested_mask(value[0])]
            else:
                mask_dict[key] = []
        else:
            mask_dict[key] = ""
    
    return f"OCR:{json.dumps(mask_dict, ensure_ascii=False)}"


def generate_nested_mask(data_dict):
    """Generate mask for nested dict structure."""
    if not isinstance(data_dict, dict):
        return ""
    
    mask_dict = {}
    for key, value in data_dict.items():
        if isinstance(value, dict):
            mask_dict[key] = generate_nested_mask(value)
        elif isinstance(value, list):
            if value and isinstance(value[0], dict):
                mask_dict[key] = [generate_nested_mask(value[0])]
            else:
                mask_dict[key] = []
        else:
            mask_dict[key] = ""
    
    return mask_dict


def expand_dataset(input_file, output_file, extend_count=3, seed=42, include_structured=False):
    """Expand dataset by generating additional records with random field subsets.
    
    Args:
        input_file: Input JSONL file path
        output_file: Output JSONL file path
        extend_count: Number of additional entries to generate per record
        seed: Random seed for reproducibility
        include_structured: If True, add one structured mask record per original
    """
    random.seed(seed)
    
    total_original = 0
    total_extended = 0
    total_structured = 0
    
    with open(input_file, 'r', encoding='utf-8') as in_f, \
         open(output_file, 'w', encoding='utf-8') as out_f:
        
        for line_num, line in enumerate(in_f, 1):
            line = line.strip()
            if not line:
                continue
            
            try:
                record = json.loads(line)
            except json.JSONDecodeError as e:
                print(f"  Warning: Line {line_num}: JSON decode error: {e}")
                continue
            
            # Write the original record (all fields)
            out_f.write(json.dumps(record, ensure_ascii=False) + '\n')
            total_original += 1
            
            # Parse the no_mask text to get the data field
            no_mask_text = None
            for text_item in record['text_info']:
                if text_item.get('tag') == 'no_mask':
                    no_mask_text = text_item['text']
                    break
            
            if no_mask_text:
                try:
                    data_dict = json.loads(no_mask_text)
                except json.JSONDecodeError:
                    continue
                
                if not isinstance(data_dict, dict):
                    continue
                
                image_url = record['image_info'][0]['image_url']
                
                # Generate extended entries (only for non-empty dicts)
                if extend_count > 0 and data_dict:
                    for _ in range(extend_count):
                        selected_fields = randomly_select_fields(data_dict)
                        mask_text = generate_mask_text(selected_fields, data_dict)
                        no_mask_text_ext = generate_no_mask_text(selected_fields, data_dict)
                        
                        ext_record = {
                            "image_info": [
                                {
                                    "matched_text_index": 0,
                                    "image_url": image_url
                                }
                            ],
                            "text_info": [
                                {
                                    "text": mask_text,
                                    "tag": "mask"
                                },
                                {
                                    "text": no_mask_text_ext,
                                    "tag": "no_mask"
                                }
                            ]
                        }
                        
                        out_f.write(json.dumps(ext_record, ensure_ascii=False) + '\n')
                        total_extended += 1
                
                # Generate structured mask record if requested (for all dicts including empty)
                if include_structured:
                    structured_mask = generate_structured_mask(data_dict)
                    structured_record = {
                        "image_info": [
                            {
                                "matched_text_index": 0,
                                "image_url": image_url
                            }
                        ],
                        "text_info": [
                            {
                                "text": structured_mask,
                                "tag": "mask"
                            },
                            {
                                "text": no_mask_text,
                                "tag": "no_mask"
                            }
                        ]
                    }
                    out_f.write(json.dumps(structured_record, ensure_ascii=False) + '\n')
                    total_structured += 1
            
            if line_num % 1000 == 0:
                print(f"  Processed {line_num} records...")
    
    print(f"\n=== Summary ===")
    print(f"Original records: {total_original}")
    print(f"Extended records: {total_extended}")
    if total_structured > 0:
        print(f"Structured mask records: {total_structured}")
    print(f"Total records: {total_original + total_extended + total_structured}")
    print(f"Output: {output_file}")


def main():
    parser = argparse.ArgumentParser(
        description='Expand dataset by generating records with random field subsets'
    )
    parser.add_argument(
        '-i', '--input',
        required=True,
        help='Input JSONL file (e.g., train.jsonl)'
    )
    parser.add_argument(
        '-o', '--output',
        required=True,
        help='Output JSONL file (e.g., train_expanded.jsonl)'
    )
    parser.add_argument(
        '-e', '--extend',
        type=int,
        default=3,
        help='Number of additional entries per record (default: 3)'
    )
    parser.add_argument(
        '-s', '--seed',
        type=int,
        default=42,
        help='Random seed for reproducibility (default: 42)'
    )
    parser.add_argument(
        '--structured',
        action='store_true',
        help='Add one structured mask record per original (preserves full structure)'
    )
    
    args = parser.parse_args()
    
    print(f"Expanding dataset: {args.input} -> {args.output}")
    print(f"Extension count: {args.extend} entries per record")
    print(f"Random seed: {args.seed}")
    if args.structured:
        print(f"Structured mask: enabled")
    
    expand_dataset(args.input, args.output, args.extend, args.seed, args.structured)


if __name__ == '__main__':
    main()

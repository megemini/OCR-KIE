#!/usr/bin/env python3
"""Unified extraction script for all datasets.

Combines data from 7 datasets into train.jsonl and test.jsonl files.

Usage:
    python unified_extract.py
    python unified_extract.py --fixed_ratio 0.9
    python unified_extract.py --fixed_ratio 0.9 --prefix "/data/"
    python unified_extract.py --add_header_translation --remove_header
    python unified_extract.py --remove_other
"""

import json
import os
import argparse
import random


def adjust_to_fixed_ratio(train_records, test_records, train_ratio=0.9, seed=42):
    """Adjust train/test split to fixed ratio."""
    total = len(train_records) + len(test_records)
    all_records = train_records + test_records
    random.seed(seed)
    random.shuffle(all_records)
    new_train = all_records[:int(total * train_ratio)]
    new_test = all_records[int(total * train_ratio):]
    return new_train, new_test


def load_jsonl(file_path):
    """Load JSONL file and return list of records."""
    records = []
    with open(file_path, 'r', encoding='utf-8') as f:
        for line in f:
            line = line.strip()
            if line:
                records.append(json.loads(line))
    return records


def save_jsonl(records, file_path):
    """Save list of records to JSONL file."""
    with open(file_path, 'w', encoding='utf-8') as f:
        for record in records:
            f.write(json.dumps(record, ensure_ascii=False) + '\n')


def split_data(records, train_ratio=0.9, seed=42):
    """Split data into train and test sets."""
    random.seed(seed)
    shuffled = records.copy()
    random.shuffle(shuffled)
    split_idx = int(len(shuffled) * train_ratio)
    return shuffled[:split_idx], shuffled[split_idx:]


def generate_structured_mask(data_dict):
    """Generate mask text that preserves structure but hides values."""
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


def contains_chinese(text):
    """Check if text contains Chinese characters."""
    return any('\u4e00' <= c <= '\u9fff' for c in str(text))


def apply_header_translation(records, remove_header=False):
    """Remove original header field if translated version exists.
    
    Translations are already added at extraction time (process_xfund, process_sibr).
    This pass handles any remaining untranslated headers (fallback) and --remove_header dedup.
    
    Args:
        records: List of records
        remove_header: If True, remove original 'header' field when translation exists
    
    Returns:
        list: Updated records
    """
    translation_keys = set(HEADER_TRANSLATIONS.values())
    for record in records:
        for text_item in record['text_info']:
            if text_item.get('tag') == 'no_mask':
                try:
                    data_dict = json.loads(text_item['text'])
                    modified = False
                    
                    # Fallback: add 标题 if header has Chinese and no translation exists yet
                    if 'header' in data_dict and data_dict['header']:
                        if not translation_keys.intersection(data_dict):
                            header_text = str(data_dict['header'])
                            if contains_chinese(header_text):
                                data_dict['标题'] = data_dict['header']
                                modified = True
                    
                    # Remove header if translation already exists (avoid duplication)
                    if 'header' in data_dict and translation_keys.intersection(data_dict):
                        del data_dict['header']
                        modified = True
                    
                    if modified:
                        text_item['text'] = json.dumps(data_dict, ensure_ascii=False)
                except:
                    pass
    
    return records


HEADER_TRANSLATIONS = {
    'zh': '标题', 'de': 'Kopfzeile', 'es': 'Encabezado',
    'fr': 'En-tête', 'it': 'Intestazione', 'ja': 'ヘッダー', 'pt': 'Cabeçalho'
}


def normalize_list_fields(records):
    """Normalize list fields to strings joined by newline.
    
    Fields like 'header' and header translations may be lists in some datasets
    (xfund, SIBR) and strings in others. Convert lists to \n-joined strings.
    """
    list_fields = ['header'] + list(HEADER_TRANSLATIONS.values())
    for record in records:
        for text_item in record.get('text_info', []):
            if text_item.get('tag') == 'no_mask':
                try:
                    data_dict = json.loads(text_item['text'])
                    modified = False
                    for field in list_fields:
                        if field in data_dict and isinstance(data_dict[field], list):
                            data_dict[field] = '\n'.join(str(v) for v in data_dict[field])
                            modified = True
                    if modified:
                        text_item['text'] = json.dumps(data_dict, ensure_ascii=False)
                except:
                    pass
    return records


def apply_other_removal(records):
    """Remove 'other' field from records.
    
    Args:
        records: List of records
    
    Returns:
        list: Updated records
    """
    for record in records:
        for text_item in record['text_info']:
            if text_item.get('tag') == 'no_mask':
                try:
                    data_dict = json.loads(text_item['text'])
                    if 'other' in data_dict:
                        del data_dict['other']
                        text_item['text'] = json.dumps(data_dict, ensure_ascii=False)
                except:
                    pass
    
    return records


def apply_prefix(records, prefix):
    """Apply prefix to image URLs in records."""
    if not prefix:
        return records
    
    if not prefix.endswith('/'):
        prefix += '/'
    
    for record in records:
        if 'image_info' in record and record['image_info']:
            for img_info in record['image_info']:
                if 'image_url' in img_info:
                    img_info['image_url'] = prefix + img_info['image_url']
    
    return records


# Dataset processing functions
def process_fatura(data_dir, pseudo_path):
    """Process FATURA dataset."""
    print("Processing FATURA...")
    jsonl_file = os.path.join(data_dir, "FATURA", "extracted_invoices.jsonl")
    records = load_jsonl(jsonl_file)
    print(f"  Loaded {len(records)} records")
    return split_data(records)


def _extract_nested_qa(entities, entities_by_id):
    """Extract QA pairs preserving parent-child question nesting.
    
    Handles xfund linking format ([[q_id, a_id], ...]) and SIBR format
    ([{\"type\": \"inter\", \"id\": [q_id, a_id]}, ...]).
    """
    parent_to_children = {}
    entity_links = {}

    for entity in entities:
        if entity.get('label') != 'question':
            continue
        q_id = entity.get('id')
        if q_id is None:
            continue
        entity_links[q_id] = []

        for link in entity.get('linking', []):
            if isinstance(link, list) and len(link) == 2:
                first_id, second_id = link
            elif isinstance(link, dict):
                link_ids = link.get('id', [])
                if len(link_ids) == 2:
                    first_id, second_id = link_ids
                else:
                    continue
            else:
                continue

            entity_links[q_id].append((first_id, second_id))
            if first_id == q_id and second_id != q_id:
                parent_to_children.setdefault(q_id, [])
                if second_id not in parent_to_children[q_id]:
                    parent_to_children[q_id].append(second_id)

    child_question_ids = set()
    for q_id, children in parent_to_children.items():
        for child_id in children:
            if child_id in entities_by_id and entities_by_id[child_id].get('label') == 'question':
                child_question_ids.add(child_id)

    qa_pairs = {}
    for entity in entities:
        if entity.get('label') != 'question':
            continue
        q_id = entity.get('id')
        if q_id is None or q_id in child_question_ids:
            continue
        q_text = entity.get('text', '')

        linked_ids = [sid for fid, sid in entity_links.get(q_id, []) if fid == q_id]

        answer_ids = []
        child_q_ids = []
        for linked_id in linked_ids:
            if linked_id in entities_by_id:
                le = entities_by_id[linked_id]
                if le.get('label') == 'answer':
                    answer_ids.append(linked_id)
                elif le.get('label') == 'question':
                    child_q_ids.append(linked_id)

        answers = [entities_by_id[a_id]['text'] for a_id in answer_ids if a_id in entities_by_id]

        if child_q_ids:
            nested = {}
            for child_q_id in child_q_ids:
                child = entities_by_id[child_q_id]
                child_text = child.get('text', '')
                child_a_ids = [
                    sid for fid, sid in entity_links.get(child_q_id, [])
                    if fid == child_q_id and sid in entities_by_id and entities_by_id[sid].get('label') == 'answer'
                ]
                child_answers = [entities_by_id[a_id]['text'] for a_id in child_a_ids]
                nested[child_text] = child_answers[0] if len(child_answers) == 1 else "".join(child_answers) if child_answers else ""
            if answers:
                nested["_value"] = "".join(answers)
            qa_pairs[q_text] = nested
        elif answers:
            qa_pairs[q_text] = "".join(answers)
        else:
            qa_pairs[q_text] = ""

    return qa_pairs


def process_xfund(data_dir, pseudo_path):
    """Process xfund dataset."""
    print("Processing xfund...")
    dataset_dir = os.path.join(data_dir, "xfund", "dataset")
    train_records = []
    test_records = []
    languages = ['zh', 'de', 'es', 'fr', 'it', 'ja', 'pt']
    
    for lang in languages:
        for split, records_list in [("train", train_records), ("val", test_records)]:
            json_file = os.path.join(dataset_dir, f"{lang}.{split}.json")
            if not os.path.exists(json_file):
                continue
            
            with open(json_file, 'r', encoding='utf-8') as f:
                data = json.load(f)
            
            for doc in data.get('documents', []):
                doc_id = doc['id']
                extracted = {}
                entities = doc.get('document', [])
                entities_by_id = {e['id']: e for e in entities}
                
                headers = [e['text'] for e in entities if e.get('label') == 'header']
                if headers:
                    extracted['header'] = headers
                    header_key = HEADER_TRANSLATIONS.get(lang, 'header')
                    if header_key != 'header':
                        extracted[header_key] = headers
                
                qa_pairs = _extract_nested_qa(entities, entities_by_id)
                extracted.update(qa_pairs)
                image_url = f"path/to/{doc_id}.jpg" if pseudo_path else os.path.join(dataset_dir, f"{lang}.{split}", f"{doc_id}.jpg")
                
                records_list.append({
                    "image_info": [{"matched_text_index": 0, "image_url": image_url}],
                    "text_info": [
                        {"text": "OCR:{}", "tag": "mask"},
                        {"text": json.dumps(extracted, ensure_ascii=False), "tag": "no_mask"}
                    ]
                })
    
    print(f"  Train: {len(train_records)}, Test: {len(test_records)}")
    return train_records, test_records


def process_sroie(data_dir, pseudo_path):
    """Process SROIE dataset."""
    print("Processing SROIE...")
    base_dir = os.path.join(data_dir, "SROIE_2019_with_labels")
    train_records = []
    test_records = []
    
    for split, records_list in [("train", train_records), ("test", test_records)]:
        entities_dir = os.path.join(base_dir, split, "entities")
        if not os.path.exists(entities_dir):
            continue
        
        for filename in os.listdir(entities_dir):
            if filename.endswith('.txt'):
                with open(os.path.join(entities_dir, filename), 'r') as f:
                    extracted = json.load(f)
                
                doc_id = filename.replace('.txt', '')
                image_url = f"path/to/{doc_id}.jpg" if pseudo_path else os.path.join(base_dir, split, "img", f"{doc_id}.jpg")
                records_list.append({
                    "image_info": [{"matched_text_index": 0, "image_url": image_url}],
                    "text_info": [
                        {"text": "OCR:{}", "tag": "mask"},
                        {"text": json.dumps(extracted, ensure_ascii=False), "tag": "no_mask"}
                    ]
                })
    
    print(f"  Train: {len(train_records)}, Test: {len(test_records)}")
    return train_records, test_records


def process_wildreceipt(data_dir, pseudo_path):
    """Process wildreceipt dataset."""
    print("Processing wildreceipt...")
    base_dir = os.path.join(data_dir, "wildreceipt")
    CLASS_MAP = {1: "Store name", 3: "Store address", 5: "Phone", 7: "Date", 9: "Time", 11: "Item", 13: "Quantity", 15: "Price", 17: "Subtotal", 19: "Tax", 21: "Tips", 23: "Total"}
    train_records = []
    test_records = []
    
    for split, records_list in [("train", train_records), ("test", test_records)]:
        split_file = os.path.join(base_dir, f"{split}.txt")
        if not os.path.exists(split_file):
            continue
        
        with open(split_file, 'r') as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                
                record_data = json.loads(line)
                file_name = record_data.get("file_name", "")
                annotations = record_data.get("annotations", [])
                
                extracted = {}
                items = []
                current_item = {}
                
                for ann in annotations:
                    label = ann['label']
                    text = ann['text'].strip()
                    if not text or label == 0:
                        continue
                    if label == 11:
                        if current_item:
                            items.append(current_item)
                        current_item = {"item": text}
                    elif label == 13 and current_item:
                        current_item["quantity"] = text
                    elif label == 15 and current_item:
                        current_item["price"] = text
                    elif label in CLASS_MAP:
                        field = CLASS_MAP[label]
                        if field in extracted:
                            if isinstance(extracted[field], list):
                                if text not in extracted[field]:
                                    extracted[field].append(text)
                            else:
                                if extracted[field] != text:
                                    extracted[field] = [extracted[field], text]
                        else:
                            extracted[field] = text
                
                if current_item:
                    items.append(current_item)
                if items:
                    extracted["Items"] = items
                
                img_filename = os.path.basename(file_name)
                image_url = f"path/to/{img_filename}" if pseudo_path else os.path.join("wildreceipt", file_name)
                records_list.append({
                    "image_info": [{"matched_text_index": 0, "image_url": image_url}],
                    "text_info": [
                        {"text": "OCR:{}", "tag": "mask"},
                        {"text": json.dumps(extracted, ensure_ascii=False), "tag": "no_mask"}
                    ]
                })
    
    print(f"  Train: {len(train_records)}, Test: {len(test_records)}")
    return train_records, test_records


def process_cord(data_dir, pseudo_path):
    """Process CORD-v2 dataset."""
    print("Processing CORD-v2...")
    base_dir = os.path.join(data_dir, "cord-v2")
    train_records = []
    test_records = []
    
    for split, records_list in [("train", train_records), ("test", test_records)]:
        annotations_file = os.path.join(base_dir, split, "annotations.json")
        if not os.path.exists(annotations_file):
            continue
        
        with open(annotations_file, 'r') as f:
            data = json.load(f)
        
        for record in data:
            image_path = record.get("image_path", "")
            gt_parse = record.get("ground_truth", {}).get("gt_parse", {})
            extracted = {}
            
            menu_data = gt_parse.get("menu", [])
            if menu_data:
                extracted["menu"] = []
                menu_items = [menu_data] if isinstance(menu_data, dict) else menu_data
                for item in menu_items:
                    if isinstance(item, dict):
                        entry = {}
                        for k in ["nm", "cnt", "price", "unitprice", "sub"]:
                            if k in item:
                                entry[k] = item[k]
                        if entry:
                            extracted["menu"].append(entry)
            
            sub_total = gt_parse.get("sub_total", {})
            if sub_total:
                if isinstance(sub_total, dict):
                    extracted["sub_total"] = {k: v for k, v in sub_total.items() if v}
                elif isinstance(sub_total, list):
                    extracted["sub_total"] = [{k: v for k, v in item.items() if v} for item in sub_total if isinstance(item, dict)]
            
            total = gt_parse.get("total", {})
            if total:
                if isinstance(total, dict):
                    extracted["total"] = {k: v for k, v in total.items() if v}
                elif isinstance(total, list):
                    extracted["total"] = [{k: v for k, v in item.items() if v} for item in total if isinstance(item, dict)]
            
            img_filename = os.path.basename(image_path)
            image_url = f"path/to/{img_filename}" if pseudo_path else os.path.join("cord-v2", split, image_path)
            records_list.append({
                "image_info": [{"matched_text_index": 0, "image_url": image_url}],
                "text_info": [
                    {"text": "OCR:{}", "tag": "mask"},
                    {"text": json.dumps(extracted, ensure_ascii=False), "tag": "no_mask"}
                ]
            })
    
    print(f"  Train: {len(train_records)}, Test: {len(test_records)}")
    return train_records, test_records


def process_nutritional(data_dir, pseudo_path):
    """Process nutritional dataset."""
    print("Processing nutritional...")
    base_dir = os.path.join(data_dir, "nutritional-data-poie-1")
    train_records = []
    test_records = []
    
    for split, records_list in [("train", train_records), ("test", test_records)]:
        annotations_file = os.path.join(base_dir, split, "annotations.json")
        if not os.path.exists(annotations_file):
            continue
        
        with open(annotations_file, 'r') as f:
            data = json.load(f)
        
        for record in data:
            image_path = record.get("image_path", "")
            gt_parse = record.get("ground_truth", {}).get("gt_parse", [])
            extracted = {}
            
            nutrients = gt_parse if isinstance(gt_parse, list) else [gt_parse] if isinstance(gt_parse, dict) else []
            for nutrient in nutrients:
                if isinstance(nutrient, dict):
                    name = nutrient.get("nutrient", "")
                    unit = nutrient.get("unit", "")
                    value = nutrient.get("value", "")
                    if name:
                        extracted[name] = f"{value} {unit}".strip() if unit else value
            
            img_filename = os.path.basename(image_path)
            image_url = f"path/to/{img_filename}" if pseudo_path else os.path.join("nutritional-data-poie-1", split, image_path)
            records_list.append({
                "image_info": [{"matched_text_index": 0, "image_url": image_url}],
                "text_info": [
                    {"text": "OCR:{}", "tag": "mask"},
                    {"text": json.dumps(extracted, ensure_ascii=False), "tag": "no_mask"}
                ]
            })
    
    print(f"  Train: {len(train_records)}, Test: {len(test_records)}")
    return train_records, test_records


def process_sibr(data_dir, pseudo_path):
    """Process SIBR dataset."""
    print("Processing SIBR...")
    base_dir = os.path.join(data_dir, "SIBR")
    train_records = []
    test_records = []
    
    for split, records_list in [("train", train_records), ("test", test_records)]:
        split_file = os.path.join(base_dir, f"{split}.txt")
        if not os.path.exists(split_file):
            continue
        
        with open(split_file, 'r') as f:
            label_files = [line.strip() for line in f if line.strip()]
        
        for label_path in label_files:
            full_label_path = os.path.join(base_dir, label_path)
            if not os.path.exists(full_label_path):
                continue
            
            with open(full_label_path, 'r') as f:
                label_data = json.load(f)
            
            entities = label_data.get("form", label_data.get("entities", []))
            entities_by_id = {e['id']: e for e in entities}
            headers = [e['text'] for e in entities if e.get('label') == 'header']
            
            qa_pairs = _extract_nested_qa(entities, entities_by_id)
            extracted = {}
            if headers:
                extracted['header'] = headers
                if any(contains_chinese(h) for h in headers):
                    extracted['标题'] = headers
            extracted.update(qa_pairs)
            
            label_filename = os.path.basename(label_path)
            img_filename = label_filename.replace('.json', '.jpg')
            image_url = f"path/to/{img_filename}" if pseudo_path else os.path.join("SIBR", "images", img_filename)
            
            records_list.append({
                "image_info": [{"matched_text_index": 0, "image_url": image_url}],
                "text_info": [
                    {"text": "OCR:{}", "tag": "mask"},
                    {"text": json.dumps(extracted, ensure_ascii=False), "tag": "no_mask"}
                ]
            })
    
    print(f"  Train: {len(train_records)}, Test: {len(test_records)}")
    return train_records, test_records


def _is_empty_record(record):
    """Check if a record has empty no_mask data."""
    for text_item in record.get('text_info', []):
        if text_item.get('tag') == 'no_mask':
            try:
                data = json.loads(text_item['text'])
                return len(data) == 0
            except:
                return True
    return True


def main():
    parser = argparse.ArgumentParser(description="Unified extraction for all datasets")
    parser.add_argument("--data_dir", default=".", help="Base data directory")
    parser.add_argument("--pseudo_path", action="store_true", help="Use pseudo image paths")
    parser.add_argument("--output_dir", default=".", help="Output directory for train.jsonl and test.jsonl")
    parser.add_argument("--fixed_ratio", type=float, default=None, help="Force fixed train/test ratio (e.g., 0.9 for 9:1)")
    parser.add_argument("--prefix", default=None, help="Prefix to prepend to image URLs")
    parser.add_argument("--add_header_translation", action="store_true", help="(deprecated, translations applied by default)")
    parser.add_argument("--remove_header", action="store_true", help="Remove original 'header' field when translation exists")
    parser.add_argument("--remove_other", action="store_true", help="Remove 'other' field from records")
    
    args = parser.parse_args()
    
    all_train = []
    all_test = []
    
    # Process each dataset
    for process_func in [process_fatura, process_xfund, process_sroie, process_wildreceipt, process_cord, process_nutritional, process_sibr]:
        train, test = process_func(args.data_dir, args.pseudo_path)
        all_train.extend(train)
        all_test.extend(test)
    
    # Apply fixed ratio if requested
    if args.fixed_ratio is not None:
        train_ratio = args.fixed_ratio
        test_ratio = 1 - train_ratio
        print(f"\nApplying fixed ratio: {train_ratio:.1f}:{test_ratio:.1f}")
        print(f"Before: Train={len(all_train)}, Test={len(all_test)}")
        all_train, all_test = adjust_to_fixed_ratio(all_train, all_test, train_ratio)
        print(f"After:  Train={len(all_train)}, Test={len(all_test)}")
    
    # Apply prefix if provided
    if args.prefix:
        print(f"\nApplying prefix: {args.prefix}")
        all_train = apply_prefix(all_train, args.prefix)
        all_test = apply_prefix(all_test, args.prefix)
    
    # Normalize list fields (header, 标题) to \n-joined strings
    print(f"\nNormalizing list fields...")
    all_train = normalize_list_fields(all_train)
    all_test = normalize_list_fields(all_test)

    # Apply header translation fallback and dedup (only when --remove_header)
    print(f"\nApplying header translation...")
    all_train = apply_header_translation(all_train, args.remove_header)
    all_test = apply_header_translation(all_test, args.remove_header)
    
    # Apply other removal if requested
    if args.remove_other:
        print(f"\nRemoving 'other' field...")
        all_train = apply_other_removal(all_train)
        all_test = apply_other_removal(all_test)
    
    # Filter out records with empty no_mask
    print(f"\nFiltering out empty records...")
    before = len(all_train) + len(all_test)
    all_train = [r for r in all_train if not _is_empty_record(r)]
    all_test = [r for r in all_test if not _is_empty_record(r)]
    after = len(all_train) + len(all_test)
    if before > after:
        print(f"  Removed {before - after} empty records (train={len(all_train)}, test={len(all_test)})")

    # Fix image extensions for PNG/JPG mismatch (disk may differ from annotation)
    print(f"\nFixing image extensions...")
    for records in (all_train, all_test):
        for record in records:
            for img_info in record.get('image_info', []):
                url = img_info.get('image_url', '')
                if url and not os.path.exists(url):
                    base, ext = os.path.splitext(url)
                    for alt_ext in ('.png', '.jpg', '.jpeg'):
                        if alt_ext != ext:
                            alt_url = base + alt_ext
                            if os.path.exists(alt_url):
                                img_info['image_url'] = alt_url
                                break

    # Apply structured mask to test data
    print(f"\nApplying structured mask to test data...")
    for record in all_test:
        for text_item in record['text_info']:
            if text_item.get('tag') == 'no_mask':
                try:
                    data_dict = json.loads(text_item['text'])
                    structured_mask = generate_structured_mask(data_dict)
                    for mask_item in record['text_info']:
                        if mask_item.get('tag') == 'mask':
                            mask_item['text'] = structured_mask
                            break
                except:
                    pass
    
    # Save results
    train_file = os.path.join(args.output_dir, "train.jsonl")
    test_file = os.path.join(args.output_dir, "test.jsonl")
    
    save_jsonl(all_train, train_file)
    save_jsonl(all_test, test_file)
    
    print(f"\n=== Summary ===")
    print(f"Train records: {len(all_train)}")
    print(f"Test records: {len(all_test)}")
    print(f"Total records: {len(all_train) + len(all_test)}")
    print(f"\nOutput files:")
    print(f"  {train_file}")
    print(f"  {test_file}")


if __name__ == "__main__":
    main()

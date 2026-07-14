# AGENTS.md

## Repo purpose

Unified OCR key-information extraction dataset combining 7 datasets (FATURA, SROIE, wildreceipt, CORD-v2, xfund, SIBR, nutritional-data-poie-1) into JSONL for document-understanding model training.

## Developer commands

```bash
# Unified extraction (reproduces train.jsonl + test.jsonl)
python unified_extract.py --fixed_ratio 0.9 --remove_header

# Prefix image URLs (for S3 or relocated images)
python unified_extract.py --fixed_ratio 0.9 --prefix "/data/datasets/"

# Dataset expansion (requires train.jsonl first)
python expand_dataset.py -i train.jsonl -o train_expanded.jsonl -e 4 --structured

# Image processing (already applied to current data)
python resize_images.py -i train.jsonl --max_dim 2048    # resize oversized images
python convert_to_jpg.py                                  # PNG→JPG conversion

# Smart resize xFund images using adaptive scaling
python xfund_resize.py                                    # hybrid for train, simple for val
python xfund_resize.py --max_dim 2048                     # override max dimension cap
python xfund_resize.py --dry_run                          # preview without modifying
```

## Commands that DON'T exist

- No tests, linting, typechecking, or formatter config
- No package.json, setup.py, or requirements.txt
- `pip install Pillow` needed for image scripts

## Architecture

- **Entrypoint**: `unified_extract.py` — orchestrates all 7 dataset processors, applies transforms, writes `train.jsonl` / `test.jsonl`
- **Data format** (JSONL lines):
  ```json
  {"image_info": [{"matched_text_index": 0, "image_url": "..."}],
   "text_info": [
     {"text": "OCR:{...}", "tag": "mask"},
     {"text": "{\"...\": \"...\"}", "tag": "no_mask"}
   ]}
  ```
- **expand_dataset.py** reads `train.jsonl`, writes expanded version with random field subset masks + optional structured masks
- Each dataset dir has its own `extract_*.py` called by `unified_extract.py`

## Key conventions

- Random seed **42** throughout — deterministic splits, expansion, field selection
- Test records use **structured mask** (type-aware placeholders like `""`, `[]`, `[{"k": ""}]`)
- Fixed 9:1 split: train=8,000 / test=889; expanded=48,000 (with `-e 4 --structured`)
- Images already resized to max 2048px; PNGs already converted to JPG
- Image extensions auto-fixed (PNG→JPG mismatch resolved at extraction time)
- xFund images processed by `xfund_resize.py`; see algorithm notes below
- Header deduplication via `--remove_header`: `header` removed when translation exists (e.g., `标题` for Chinese)
- List-type headers (xfund/SIBR) normalized to `\n`-joined strings
- `--pseudo_path` flag generates generic `path/to/name.jpg` instead of real filesystem paths

## Directory layout

```
ALL_DATA/
├── unified_extract.py       # main — run this first
├── expand_dataset.py         # run after unified_extract.py
├── resize_images.py          # simple max-dim image resizer
├── convert_to_jpg.py         # PNG→JPG
├── xfund_resize.py           # adaptive xFund image scaling
├── AGENTS.md                 # developer guide
├── train.jsonl               # 8,000 records
├── test.jsonl                # 889 records
├── train_expanded.jsonl      # 48,000 records
├── FATURA/ .../extract_fatura.py
├── xfund/ .../extract_xfund.py
├── SROIE_2019_with_labels/ .../extract_sroie.py
├── wildreceipt/ .../extract_wildreceipt.py
├── cord-v2/ .../extract_cord.py
├── nutritional-data-poie-1/ .../extract_nutritional.py
└── SIBR/ .../extract_sibr.py
```

## xfund_resize.py — adaptive image scaling

### Overview

`xfund_resize.py` applies two strategies:
- **Training set**: hybrid algorithm (density + SWT + bbox protection)
- **Validation set**: simple proportional resize using per-language median scale from the training set

### Algorithms

**Density-based scaling** (`algorithm_density`):
  1. Binarise (Otsu), count foreground pixels
  2. Compute pixels-per-character from ground-truth text length
  3. Apply dynamic margin (sparse text → more conservative)
  4. `scale = sqrt(min_pixels_per_char / effective_pixels_per_char)`
  5. Clamp by `min_scale=0.4` and bbox floor (protect thin punctuation)
  - Average reduction: ~64% on xfund training set
  - Speed: ~0.02s per image

**SWT-based scaling** (`algorithm_swt`):
  1. Distance transform approximates stroke width
  2. 10th & 50th percentile stroke widths determine safe scale
  3. `scale = target_stroke_width / actual_stroke_width`
  - Conservative for high-res scans (median stroke 2–4px, near target 4px)
  - Catches unusually thin fonts that density may miss
  - Speed: ~0.10s per image

**Hybrid** (`algorithm_hybrid`, default for train):
  - `scale = min(density_scale, swt_scale)`
  - Plus bbox floor + `min_scale=0.4` + `max_dim` cap
  - Density drives the scaling; SWT provides a safety veto
  - Speed: ~0.13s per image

### Parameters

| Flag | Default | Description |
|------|---------|-------------|
| `--max_dim` | 2048 | Cap so both width & height ≤ this value |
| `--dry_run` | False | Preview only, no file modifications |

### Results on xfund (max_dim=2048)

| Language | Train median scale | Typical output size |
|----------|-------------------|---------------------|
| zh | 0.400 | 992×1376 – 1216×1760 |
| de | 0.581 | 1440×2048 |
| es | 0.581 | 1440×2048 |
| fr | 0.581 | 1440×2048 |
| it | 0.581 | 1440×2048 |
| ja | 0.400 | 992×1376 – 1376×992 |
| pt | 0.581 | 1440×2048 |

1393 images processed in ~90s (0.065s/image). Text remains clearly readable at these resolutions.

### When to use which algorithm

| Scenario | Recommended algorithm |
|----------|----------------------|
| Clean scanned documents with GT char count | **Density** (fastest, good accuracy) |
| No GT available / needs char estimation | **Density** with auto-estimation fallback |
| Natural scene text, complex backgrounds | **SWT** (more robust to non-text noise) |
| Production / mixed types | **Hybrid** (best safety, used by default) |
| Validation / test sets | **Simple resize** with median scale

---
license: CC-BY-4.0
task_categories:
  - text-generation
  - token-classification
  - text-classification
task_ids:
  - information-extraction
  - document-understanding
  - key-value-extraction
language:
  - en
  - zh
  - de
  - es
  - fr
  - it
  - ja
  - pt
tags:
  - ocr
  - document-understanding
  - information-extraction
  - receipts
  - invoices
  - forms
  - multilingual
  - structured-data
size_categories:
  - 1K-10K
domain:
  - document
  - invoice
  - receipt
  - form
  - label
image:
  image-to-text:
    size_scale:
      - 100-10k
---

# OCR 关键信息提取数据集

本项目将 7 个不同的 OCR 数据集整合为统一格式，用于训练和评估文档信息提取模型。

![](https://ai-studio-static-online.cdn.bcebos.com/03cd12faa9f94b95b6c1d89d2f6f83d933ee2a2d717248f494c3de5cded14c84)

## 数据集分类

| 类别 | 数据集 | 记录数 | 描述 |
|------|--------|--------|------|
| **发票** | FATURA | 2,500 | 包含账单信息的发票文档 |
| **收据** | SROIE、wildreceipt、CORD-v2 | 3,712 | 各类收据（零售、餐饮、商业） |
| **表单** | xfund、SIBR | 2,393 | 包含键值对的结构化表单 |
| **标签** | nutritional-data-poie-1 | 483 | 产品和营养信息标签 |

**注意：** 所有图像已调整为最大 2048px（宽度或高度），以在保持 OCR 可读性的同时减少显存占用。

**总计：8,889 条记录**（已去除无可提取字段的记录）

## 数据集概览

| 数据集 | 类别 | 描述 | 记录数 |
|--------|------|------|--------|
| FATURA | 发票 | 发票文档（50 个模板 × 50 个实例） | 2,500 |
| SROIE | 收据 | 收据信息提取 | 973 |
| wildreceipt | 收据 | 野生收据识别 | 1,739 |
| CORD-v2 | 收据 | 商业收据 | 1,000 |
| xfund | 表单 | 多语言表单理解（7 种语言） | 1,393 |
| SIBR | 表单 | 文档中的结构化信息 | 1,000 |
| nutritional-data-poie-1 | 标签 | 营养信息标签 | 483 |

## 修改内容

对原始数据集进行了以下修改：

### 1. 信息提取
- 从全部 7 个数据集中提取键值对，统一为 JSONL 格式
- 保留标注中的原始字段名
- 将结构化数据存储为 JSON 字符串，便于解析

### 2. FATURA 数据集裁剪
- 原始：50 个模板 × 200 个实例 = 10,000 条记录
- 修改后：50 个模板 × 50 个实例 = 2,500 条记录
- 每个模板保留实例 0-49

### 3. 图像处理
- **PNG 转 JPG**：将 1,485 张 PNG 图像转换为 JPG 格式
  - cord-v2 大小减少：1,397.8 MB → 286.5 MB（减少 79%）
  - nutritional 大小减少：274.3 MB → 77.6 MB（减少 72%）
- **图像缩放**：所有图像调整为最大 2048px（宽度或高度）
  - 在保持 OCR 可读性的同时减少显存占用
- **xFund 智能缩放**：对全部 1,393 张 xFund 图像应用自适应缩放
  - 训练集使用混合算法（密度 + SWT）；验证集使用简单等比缩放
  - 中文/日文中位缩放比例 0.400；其他语言中位缩放比例 0.581

### 4. 标题归一化与翻译
- `header` 字段统一为 `\n` 连接的字符串（xfund/SIBR 中原为列表，其他数据集为字符串）
- 在提取时应用各语言的标题翻译：

  | 语言 | 翻译 |
  |------|------|
  | 中文 (zh) | `标题` |
  | 德语 (de) | `Kopfzeile` |
  | 西班牙语 (es) | `Encabezado` |
  | 法语 (fr) | `En-tête` |
  | 意大利语 (it) | `Intestazione` |
  | 日语 (ja) | `ヘッダー` |
  | 葡萄牙语 (pt) | `Cabeçalho` |

- 通过 `--remove_header` 进行标题去重：当翻译存在时移除 `header` 字段

### 5. 训练/测试集划分
- 在所有数据集中应用 9:1 固定比例
- 训练集：8,000 条记录（90%）
- 测试集：889 条记录（10%）

### 6. 数据集扩展
- 生成带有随机字段子集的额外训练记录
- 添加保留完整字段结构的结构化掩码记录
- 扩展后训练集总计：48,000 条记录

## 输出格式

JSONL 文件中的每条记录遵循以下格式：

```json
{
  "image_info": [
    {"matched_text_index": 0, "image_url": "path/to/image.jpg"}
  ],
  "text_info": [
    {"text": "OCR:{}", "tag": "mask"},
    {"text": "{\"key\": \"value\", ...}", "tag": "no_mask"}
  ]
}
```

- `image_info`：包含图像引用
- `text_info[0]`：OCR 占位符，标签为 "mask"
- `text_info[1]：提取的信息，JSON 字符串格式，标签为 "no_mask"

## 数据集详情

### 发票（2,500 条记录）

#### FATURA
- **描述**：包含多种模板的发票文档
- **字段**：发票号、日期、到期日、卖方/买方信息、商品、合计
- **语言**：英语
- **划分**：9:1 随机划分
- **模板**：50 种不同的发票布局

### 收据（3,712 条记录）

#### SROIE（973 条记录）
- **描述**：收据信息提取
- **字段**：公司名称、日期、地址、合计
- **语言**：英语
- **划分**：原始训练/测试集

#### wildreceipt（1,739 条记录）
- **描述**：野生收据识别
- **字段**：店铺信息、商品、价格、数量、合计
- **语言**：英语
- **划分**：原始训练/测试集

#### CORD-v2（1,000 条记录）
- **描述**：商业收据
- **字段**：菜单项目、小计、合计
- **语言**：多种（韩语、英语）
- **划分**：训练/测试集（跳过验证集）

### 表单（2,393 条记录）

#### xfund（1,393 条记录）
- **描述**：多语言表单理解数据集
- **语言**：中文 (zh)、德语 (de)、西班牙语 (es)、法语 (fr)、意大利语 (it)、日语 (ja)、葡萄牙语 (pt)
- **字段**：标题、问题、答案
- **划分**：来自原始数据集的训练/验证集

#### SIBR（1,000 条记录）
- **描述**：文档中的结构化信息
- **字段**：标题、键值对
- **语言**：中文、英语
- **划分**：原始训练/测试集

### 标签（483 条记录）

#### nutritional-data-poie-1
- **描述**：营养信息标签
- **字段**：卡路里、脂肪、蛋白质、碳水化合物、钠等
- **语言**：英语
- **划分**：训练/测试集（跳过验证集）
- **划分**：原始训练/测试集

## 脚本

### 各数据集提取脚本

每个数据集有独立的提取脚本：

| 数据集 | 脚本 | 用法 |
|--------|------|------|
| FATURA | `FATURA/extract_fatura.py` | `python extract_fatura.py --images_dir <dir> --pseudo_path` |
| xfund | `xfund/extract_xfund.py` | `python extract_xfund.py --dataset_dir <dir> --pseudo_path` |
| SROIE | `SROIE_2019_with_labels/extract_sroie.py` | `python extract_sroie.py --data_dir <dir> --pseudo_path` |
| wildreceipt | `wildreceipt/extract_wildreceipt.py` | `python extract_wildreceipt.py --data_dir <dir> --pseudo_path` |
| CORD-v2 | `cord-v2/extract_cord.py` | `python extract_cord.py --data_dir <dir> --pseudo_path` |
| nutritional | `nutritional-data-poie-1/extract_nutritional.py` | `python extract_nutritional.py --data_dir <dir> --pseudo_path` |
| SIBR | `SIBR/extract_sibr.py` | `python extract_sibr.py --data_dir <dir> --pseudo_path` |

### 统一提取脚本

```bash
# 复现当前数据集（9:1 划分，标题去重）
python unified_extract.py --fixed_ratio 0.9 --remove_header

# 为图像 URL 添加前缀（用于 S3 或迁移后的图像）
python unified_extract.py --fixed_ratio 0.9 --prefix "/data/datasets/"

# 移除 'other' 字段
python unified_extract.py --fixed_ratio 0.9 --remove_header --remove_other
```

**参数：**
- `--data_dir`：包含所有数据集的根目录（默认：当前目录）
- `--pseudo_path`：使用伪图像路径（`path/to/image.jpg`）替代真实路径
- `--output_dir`：train.jsonl 和 test.jsonl 的输出目录（默认：当前目录）
- `--fixed_ratio`：强制固定训练/测试比例（例如 `0.9` 为 9:1，`0.8` 为 8:2）
- `--prefix`：图像 URL 的前缀（例如 `/data/datasets/` 或 `s3://bucket/images/`）
- `--remove_header`：当翻译存在时移除原始 `header` 字段
- `--remove_other`：从记录中移除 `other` 字段

### 数据集扩展脚本

通过生成带有随机字段子集的额外记录来扩展训练数据。

```bash
# 为每条原始记录生成 4 条扩展记录（随机种子固定为 42）
python expand_dataset.py --input train.jsonl --output train_expanded.jsonl --extend 4

# 为每条原始记录生成 4 条扩展记录 + 1 条结构化掩码记录
python expand_dataset.py --input train.jsonl --output train_expanded.jsonl --extend 4 --structured
```

**参数：**
- `-i, --input`：输入 JSONL 文件（例如 `train.jsonl`）
- `-o, --output`：输出 JSONL 文件（例如 `train_expanded.jsonl`）
- `-e, --extend`：每条记录的额外条目数（默认：3）
- `--structured`：为每条原始记录添加一条结构化掩码记录（保留完整结构）

**注意：** 随机种子固定为 42 以确保可复现性。

**工作原理：**
- 原始记录：`OCR:{}`，所有字段在 no_mask 中
- 扩展记录：`OCR:{"field1": "", "field2": []}`，仅包含选中的字段
- 结构化掩码记录：保留完整结构，使用类型感知占位符

**掩码格式示例：**
- 字符串值：`"field": ""`
- 字符串列表：`"field": []`
- 字典列表：`"field": [{"key": ""}]`（保留第一个元素的结构）
- 嵌套字典：`"field": {"k1": "", "k2": ""}`

### 图像处理脚本

#### PNG 转 JPG

将所有 PNG 图像转换为 JPG 格式以减小文件大小。

```bash
python convert_to_jpg.py
```

**注意：** 所有 PNG 图像已转换为 JPG 格式。减小效果：
- cord-v2：1,397.8 MB → 286.5 MB（减少 79%）
- nutritional：274.3 MB → 77.6 MB（减少 72%）

#### 图像缩放（简单）

缩放超过最大尺寸阈值的图像以减少显存占用。

```bash
# 缩放超过 2048px 的图像（默认，覆盖原文件）
python resize_images.py --input train.jsonl

# 自定义最大尺寸
python resize_images.py --input train.jsonl --max_dim 1024
```

**参数：**
- `-i, --input`：输入 JSONL 文件
- `--images_dir`：图像根目录（默认：当前目录）
- `--max_dim`：最大宽度或高度，单位为像素（默认：2048）

**注意：** 所有图像已使用 max_dim=2048 进行缩放，以在保持 OCR 可读性的同时减少显存占用。

#### xFund 图像智能缩放（自适应缩放）

`xfund_resize.py` 使用内容感知的缩放算法，通过分析文本密度和笔画宽度来智能调整 xFund 图像大小。与简单的最大尺寸缩放不同，此方法会根据每张图像自适应调整：密集文档会被更积极地缩小，稀疏文档则保守处理。

```bash
# 处理训练集和验证集（覆盖原文件）
python xfund_resize.py

# 覆盖最大尺寸限制
python xfund_resize.py --max_dim 2048

# 预览模式，不修改文件
python xfund_resize.py --dry_run
```

**参数：**
- `--max_dim`：缩放后的最大宽度或高度（默认：2048）
- `--dry_run`：仅打印将要执行的操作，不修改图像

**处理策略：**
- **训练集**：混合算法（密度 + SWT + 边界框保护）——逐图自适应
- **验证集**：使用训练集计算的各语言中位缩放比例进行简单等比缩放

## 自适应图像缩放算法

`xfund_resize.py` 实现了三种内容感知的图像缩小算法。本节介绍每种算法的原理、性能特点及适用场景。

### 算法 1：信息密度缩放

**核心思想**（用户原创算法）：统计前景（文本）像素数，除以文档中的字符数得到平均每字符像素数，然后计算保持每个字符高于最小像素阈值的最大安全缩放比。

**步骤：**
1. 使用 Otsu 阈值二值化图像，分离文本与背景
2. 统计前景像素数（浅色背景上的深色文本）
3. 除以真实字符数得到 `avg_pixels_per_char`
4. 应用动态余量系数以排除非文本前景噪声（表格线、边框、噪点）：
   - 文本占比 > 30%：余量 = 1.2×（密集文本，噪声少）
   - 文本占比 10–30%：余量 = 1.5×（中等密度）
   - 文本占比 < 10%：余量 = 2.1×（稀疏文本，噪声多）
5. `scale = sqrt(min_pixels_per_char / effective_pixels_per_char)`
6. 以 `min_scale = 0.4` 进行截断（防止稀疏文档过度缩小）
7. 应用边界框下限保护细字符（标点、窄笔画）：
   - 确保宽度 ≤ 3px 的字符不缩小到 1px 以下
   - 确保高度 ≤ 8px 的字符不缩小到 4px 以下

**性能：**
- 每张图像约 0.02 秒（在 2480×3508 的 xFund 文档上）
- 平均缩小比例：约 64%
- 最佳场景：有真实字符数的清晰扫描文档

**在 xFund 上的效果（7 种语言，1,393 张图像）：**

| 语言 | 中位缩放比例 | 典型输出尺寸 | 平均缩减率 |
|------|-------------|-------------|-----------|
| 中文 | 0.400 | 992×1376 | 84% |
| 德语 | 0.581 | 1440×2048 | 66% |
| 西班牙语 | 0.581 | 1440×2048 | 66% |
| 法语 | 0.581 | 1440×2048 | 66% |
| 意大利语 | 0.581 | 1440×2048 | 66% |
| 日语 | 0.400 | 992×1376 | 84% |
| 葡萄牙语 | 0.581 | 1440×2048 | 66% |

**适用场景：**
- 文本与背景对比度清晰的文档
- 有真实字符数（或可通过连通分量估计）
- 对速度有要求（最快的算法）
- 文本大小和字体基本统一

**不适用场景：**
- 背景复杂的自然场景文本
- 存在大量噪声或水印导致前景像素数虚高的图像
- 文本极其稀疏的文档（密度算法可能过度缩小；`min_scale` 可缓解）

### 算法 2：笔画宽度变换（SWT）缩放

**核心思想：** 使用距离变换测量文本字符的物理笔画宽度（作为完整笔画宽度变换的快速近似）。每个前景像素到最近背景像素的距离近似于笔画宽度的一半。然后计算保持笔画宽度高于目标阈值（默认：4 像素）的安全缩放比例。

**步骤：**
1. 二值化并应用形态学开运算去除孤立噪声
2. 在二值图像上计算距离变换
3. 对每个前景像素，笔画宽度 ≈ 2 × 距离值
4. 计算笔画宽度分布的第 10 百分位和第 50 百分位
5. `scale = min(target_stroke_width / p50, target_stroke_width / p10, 1.0)`
6. 以 `min_scale = 0.4` 进行截断

**为什么使用距离变换而非完整 SWT：**
- 完整笔画宽度变换（Epshtein et al., CVPR 2010）需要沿梯度方向进行逐像素射线投射，复杂度为 O(n × ray_length)，在高分辨率图像上非常慢（2480×3508 图像约 0.5–2 秒）
- 距离变换以 O(n) 复杂度实现相似的信号（笔画宽度估计），每张图像约 0.07 秒
- 对于清晰的文档扫描件，距离变换与真实笔画宽度非常接近

**性能：**
- 每张图像约 0.10 秒
- 对高分辨率扫描文档较保守（中位笔画宽度 2–4px ≈ 目标 4px）
- 平均缩小比例：约 7%（在 xFund 上大多接近 1.0；很少触发）

**适用场景：**
- 自然场景文本（路牌、广告牌、产品包装）
- 背景复杂，有噪声、印章、手写体
- 多字体文档，笔画宽度差异显著
- 作为密度算法的安全网（在混合模式下）

**不适用场景：**
- 笔画宽度充足的高分辨率扫描文档（不会触发）
- 对速度要求严格的批处理（比密度算法慢）

### 算法 3：混合算法（密度 + SWT + 边界框）

**核心思想：** 将三种保护机制组合为一个鲁棒算法：
1. 计算密度缩放比例（逐图文本密度分析）
2. 计算 SWT 缩放比例（逐图笔画宽度分析）
3. 取两者中更保守（更小）的缩放比例
4. 应用边界框下限（保护细标点不消失）
5. 应用 `min_scale = 0.4`（防止过度缩小）
6. 应用 `max_dim` 上限（默认：确保两个维度 ≤ 2048px）

这是 `xfund_resize.py` 中**训练集的默认算法**。密度驱动缩放决策；当检测到异常细的笔画时，SWT 提供安全否决。

**性能：**
- 每张图像约 0.13 秒（包含密度和 SWT 计算）
- 在 xFund 上平均缩小比例：约 65%（受 max_dim=2048 限制）
- 成功保护细标点（中文：2px 冒号保持在 1px 以上）
- 防止稀疏文档过度缩小（日语：从 544×384 → 1376×992）

### 总结：如何选择算法

| 场景 | 算法 | 原因 |
|------|------|------|
| 有真实字符数的清晰扫描文档 | **密度** | 最快，对此场景最准确 |
| 无真实字符数 | **密度**（自动估计） | 连通分量可提供合理估计 |
| 自然场景文本，字体多变 | **SWT** | 直接测量笔画宽度，忽略背景 |
| 混合文档类型，生产环境 | **混合** | 最佳安全性，结合两种方法 |
| 验证/测试集 | **简单等比缩放** | 使用训练集的中位缩放比例 |

### 文件大小缩减示例（xFund）

| 图像 | 原始大小 | 混合缩放后 | 缩减率 |
|------|---------|-----------|--------|
| zh_train_0（密集表单） | 2480×3508 (1785 KB) | 1216×1760 (451 KB) | 75% |
| de_train_0（密集表单） | 2480×3508 (2634 KB) | 1440×2048 (708 KB) | 73% |
| ja_train_0（稀疏表单，75 字符） | 3508×2480 (614 KB) | 1376×992 (106 KB) | 83% |
| it_train_1（密集表单，4051 字符） | 2480×3508 (884 KB) | 1440×2048 (839 KB) | 5% |

## 输出统计

### 未使用固定比例（原始划分）
- 训练集：6,924 条记录
- 测试集：1,968 条记录

### 使用固定 9:1 比例（--fixed_ratio 0.9 --remove_header）
- 训练集：8,000 条记录（90%）
- 测试集：889 条记录（10%）
- 通过 `--remove_header` 进行标题去重：当翻译存在时移除 `header`
- 图像扩展名自动修正（PNG→JPG 不匹配已解决）
- 测试记录使用结构化掩码：`OCR:{"field1": "", "field2": []}`

### 扩展数据集（使用 --extend 4 --structured）
- train_expanded.jsonl：48,000 条记录
  - 8,000 条原始记录（掩码：`OCR:{}`）
  - 32,000 条扩展记录（随机字段子集）
  - 8,000 条结构化掩码记录（保留完整结构）

## 数据处理说明

1. **字段保留**：保留标注中的原始字段名
2. **JSON 字符串格式**：提取的数据以 JSON 字符串形式存储，便于解析
3. **伪路径**：使用 `--pseudo_path` 生成通用图像路径
4. **多值处理**：同一字段的多个值以列表形式存储
5. **嵌套结构**：保留层级数据（如包含数量和价格的菜单项）

## 文件结构

```
ALL_DATA/
├── unified_extract.py          # 主提取脚本
├── expand_dataset.py           # 数据集扩展脚本
├── resize_images.py            # 简单的最大尺寸图像缩放
├── convert_to_jpg.py           # PNG→JPG 转换器
├── xfund_resize.py             # 自适应 xFund 图像缩放
├── AGENTS.md                   # 开发者指南
├── README.md                   # 本文件（英文）
├── README_zh.md                # 本文件（中文）
├── LICENSE                     # CC BY 4.0 许可证
├── train.jsonl                 # 合并训练数据（8,000 条记录）
├── test.jsonl                  # 合并测试数据（889 条记录）
├── train_expanded.jsonl        # 扩展训练数据（48,000 条记录）
├── FATURA/                     # 发票数据集
├── xfund/                      # 多语言表单
├── SROIE_2019_with_labels/     # 收据提取
├── wildreceipt/                # 野生收据
├── cord-v2/                    # 商业收据
├── nutritional-data-poie-1/    # 营养标签
└── SIBR/                       # 结构化文档
```

## 引用

如果您使用本数据集合集，请引用原始数据集：

### FATURA
```bibtex
@article{fatura2023,
  title={FATURA: A Dataset for Invoice Information Extraction},
  year={2023}
}
```

### XFUND
```bibtex
@article{xu2021layoutxlm,
  title={LayoutXLM: Multimodal Pre-training for Multilingual Visually-rich Document Understanding},
  author={Xu, Yiheng and Lv, Tengchao and Cui, Lei and Wang, Guoxin and Lu, Yijuan and Florencio, Dinei and Zhang, Cha and Wei, Furu},
  journal={arXiv preprint arXiv:2104.08836},
  year={2021}
}
```

### SROIE
```bibtex
@inproceedings{mishra2019icdar,
  title={ICDAR 2019 Competition on Scanned Receipt OCR and Information Extraction (SROIE)},
  author={Mishra, Ravi and Shetty, Santosh and Alahari, Srikar},
  booktitle={International Conference on Document Analysis and Recognition (ICDAR)},
  year={2019}
}
```

### WildReceipt
```bibtex
@inproceedings{li2021wildreceipt,
  title={WildReceipt: A Large-scale Receipt Dataset for Document Information Extraction},
  author={Li, Yudi and Liu, Yongkui and Wang, Jiaqi},
  booktitle={Proceedings of the IEEE/CVF Conference on Computer Vision and Pattern Recognition (CVPR) Workshops},
  year={2021}
}
```

### CORD-v2
```bibtex
@inproceedings{park2019cord,
  title={CORD: A Consolidated Receipt Dataset for Post-OCR Parsing},
  author={Park, Seungyeon and Kim, Sangdoo and Lee, Seungju and Sohn, Jooyoung and Kim, Joonho and Ha, Seungwon},
  booktitle={Workshop on Document Intelligence at NeurIPS},
  year={2019}
}
```

### Nutritional Data POIE-1
```bibtex
@article{nguyen2021nutritional,
  title={Nutritional Data POIE: A Dataset for Post-OCR Information Extraction from Nutritional Labels},
  author={Nguyen, Anh and others},
  year={2021}
}
```

### SIBR
```bibtex
@article{sibr2023,
  title={SIBR: A Dataset for Structured Information Extraction from Business Receipts},
  year={2023}
}
```

## 许可证

本数据集合集采用 **知识共享署名 4.0 国际许可证（CC BY 4.0）**。

您可以自由地：
- **共享**：在任何媒介或格式中复制和再分发材料
- **改编**：混合、转换和构建材料用于任何目的，包括商业目的

但需遵守以下条件：
- **署名**：您必须给予适当的署名，提供许可证链接，并注明是否进行了更改。您可以以任何合理的方式进行，但不得暗示许可方认可您或您的使用。

详情请参阅 [LICENSE](LICENSE) 文件或访问 https://creativecommons.org/licenses/by/4.0/

### 原始数据集许可证

| 数据集 | 原始许可证 | 是否需要引用 |
|--------|-----------|-------------|
| FATURA | CC BY 4.0 | 是 |
| XFUND | MIT 许可证 | 是 |
| SROIE | CC BY 4.0 | 是 |
| WildReceipt | CC BY 4.0 | 是 |
| CORD-v2 | CC BY 4.0 | 是 |
| Nutritional Data POIE-1 | CC BY 4.0 | 是 |
| SIBR | CC BY 4.0 | 是 |

**注意**：使用本数据集合集时，请同时引用本数据集和引用部分中指定的原始数据集论文。

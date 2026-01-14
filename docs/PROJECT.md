# Snap2Shapes 项目文档

> 将 PNG 截图转换为可编辑矢量图形（PPT/AI）

---

## 1. 项目目标

**输入**：PNG 截图（信息图、结构图、流程图风格）

**输出**：可编辑的跨渲染器结构（PPT 可直接编辑），满足：
- 容器、节点、文本、线/箭头都是可编辑图元
- 复杂 icon/插画/照片保留为图片
- 简单 icon 尽量矢量化为线段组
- ≥80% 可用：用户只需少量调整即可复刻成功

**约束**：当前阶段 **不依赖 VLM**（可选增强）

---

## 2. 输出规范（MCD 交集能力）

MCD = Minimum Common Denominator，跨 PPT/Illustrator 等渲染器稳定可表达的最小交集。

### 2.1 Primitives（图元）

| 类型 | 说明 | IR type |
|------|------|---------|
| 矩形 | 基本矩形 | `rect` |
| 圆角矩形 | 带 cornerRadius | `roundRect` |
| 椭圆/圆 | 基于长短轴 | `ellipse` |
| 文本 | 可编辑文本框 | `text` |
| 线段/折线 | 静态线条 | `line` |
| 箭头 | 带箭头的线 | `arrow` |
| 图片 | 裁剪区域 | `imageCrop` |

### 2.2 Style（样式）

| 属性 | 说明 |
|------|------|
| `fill.color` | 填充色（纯色） |
| `fill.opacity` | 填充透明度 |
| `stroke.color` | 描边色 |
| `stroke.width` | 描边宽度 |
| `stroke.opacity` | 描边透明度 |
| `cornerRadius` | 圆角半径 |
| `arrow.start/end` | 箭头样式（none/triangle） |
| `font.*` | 字体样式（size/color/bold/italic/align） |

### 2.3 Role（语义角色）

| 角色 | 说明 | z-index |
|------|------|---------|
| `container` | 容器：分栏外框、分区框 | 最底层 |
| `node` | 节点：色块卡片、步骤块 | 中层 |
| (无) | 线/箭头/文本 | 最上层 |

---

## 3. IR（中间表示）

IR 是跨渲染器结构的载体，定义在 `snap2shapes/ir/schema.py`。

### 3.1 核心数据结构

```python
class Element(BaseModel):
    id: str                    # 唯一标识
    type: ElementType          # text/rect/ellipse/line/arrow...
    bbox: BBox                 # 边界框 {x, y, w, h}
    rotation: float = 0        # 旋转角度
    z: int = 0                 # 层级
    role: str | None           # container/node
    style: ElementStyle        # 样式
    text: str | None           # 文本内容
    points: list[Point] | None # 折线点
    confidence: float          # 置信度

class IRDocument(BaseModel):
    version: str = "1.0"
    width: int                 # 画布宽度
    height: int                # 画布高度
    elements: list[Element]    # 元素列表
```

### 3.2 "可编辑"的定义

| 元素 | 可编辑能力 |
|------|-----------|
| 容器/节点 | 改填充色、描边、圆角；移动/缩放 |
| 文本 | 编辑文字；保持字号/颜色/对齐 |
| 线/箭头 | 移动/改颜色/粗细；折线段数尽量少 |
| 图片 | 移动/缩放 |

---

## 4. 架构设计

### 4.1 Pipeline 总览

```
┌─────────────────────────────────────────────────────────────────────┐
│                        Snap2Shapes Pipeline                          │
├─────────────────────────────────────────────────────────────────────┤
│                                                                      │
│  📷 PNG ──► 🔧 预处理 ──► 分级识别 ──► 🔗 合并结构化 ──► 📤 输出     │
│                              │                                       │
│                              ▼                                       │
│                   ┌──────────────────────┐                          │
│                   │  1. OCR 文字识别      │                          │
│                   │  2. Inpaint 去字      │                          │
│                   │  3. Shape 形状检测    │                          │
│                   │  4. Line 线段检测     │                          │
│                   │  5. Arrow 箭头检测    │                          │
│                   └──────────────────────┘                          │
│                                                                      │
└─────────────────────────────────────────────────────────────────────┘
```

### 4.2 分级识别策略

核心思想：**先识别的元素 mask 掉，避免干扰后续识别**

```
Stage 1: OCR → text_mask
         ↓
Stage 2: Inpaint(text_mask) → text_free_image
         ↓
Stage 3: ShapeDetect → shapes + shape_mask
         ↓
Stage 4: Inpaint(shape_mask) → shape_free_image
         ↓
Stage 5: LineDetect → lines
         ↓
Stage 6: Merge & Snap → final IR
```

### 4.3 模块划分

```
snap2shapes/
├── ir/                  # IR 定义
│   └── schema.py        # Element, BBox, Style 等
│
├── detect/              # 检测器（可插拔）
│   ├── ocr.py           # OCR 检测器
│   ├── shape.py         # 形状检测器 [待实现]
│   ├── line.py          # 线段检测器 [待实现]
│   └── arrow.py         # 箭头检测器 [待实现]
│
├── geometry/            # 几何处理
│   ├── line_merger.py   # 线段合并
│   └── shape_dedup.py   # 形状去重
│
├── pipeline/            # 流程编排
│   ├── config.py        # 配置定义
│   └── orchestrator.py  # 主流程
│
├── render/              # 渲染器
│   ├── debug/           # Debug PNG
│   └── ppt/             # PowerPoint
│
├── eval/                # 评估模块 [待实现]
│
└── utils/               # 工具函数
    └── inpaint.py       # 图像修复
```

---

## 5. 各模块职责

### 5.1 OCR 模块 (`detect/ocr.py`)

**输入**：原始图片
**输出**：
- `text_elements`: 文字元素列表
- `text_mask`: 文字区域掩码

**当前实现**：EasyOCR
**问题**：
- 中文支持待优化
- 文字样式（颜色/粗体）未提取

### 5.2 Inpaint 模块 (`utils/inpaint.py`)

**输入**：图片 + mask
**输出**：修复后的图片

**当前实现**：OpenCV Telea/NS
**问题**：
- 复杂背景效果差
- 大面积修复有瑕疵

### 5.3 Shape 检测模块（`pipeline/orchestrator._detect_shapes`）

**输入**：去除文字后的图片
**输出**：
- `shape_elements`: 形状元素列表
- `shape_mask`: 形状区域掩码

**当前实现**：OpenCV 轮廓检测
**问题**：⚠️ 核心问题
- 只检测填充区域，描边形状漏检
- 颜色采样从边缘取，可能取到描边色

### 5.4 Line 检测模块（`pipeline/orchestrator._detect_lines`）

**输入**：去除形状后的图片
**输出**：`line_elements`

**当前实现**：Hough 变换
**问题**：
- 线段碎片多
- 箭头未区分

### 5.5 合并模块 (`geometry/`)

**LineMerger**：
- 共线合并
- 端点吸附

**ShapeDeduplicator**：
- IoU 去重

### 5.6 渲染模块 (`render/`)

**DebugRenderer**：输出 Debug PNG，可视化所有元素
**PPTRenderer**：输出可编辑 PPTX

---

## 6. 难度分级

| Level | 描述 | 特征 |
|-------|------|------|
| L0 | 干净模板 | 无噪声/遮挡/小目标 |
| L1 | 色块丰富 | 多色、透明、细描边 |
| L2 | 遮挡场景 | 文字压线、节点压线 |
| L3 | 几何细节 | 小箭头头、细线、圆角 |
| L4 | 截图噪声 | 缩放、压缩、模糊 |
| L5 | 简单 Icon | 线段组 icon |

---

## 7. 评估指标

### 7.1 核心指标（M0）

| 指标 | 说明 | 目标 |
|------|------|------|
| Container/Node 召回率 | 容器/节点是否识别 | >80% |
| TextBlock 覆盖率 | 文本是否合理合并 | >90% |
| 断线率 | 跨遮挡线是否连通 | <20% |
| 碎段数 | 每条逻辑连线的段数 | <3 |
| 端点落点正确率 | 端点是否落在节点边界 | >70% |

### 7.2 可解释性输出

每次运行必须输出：
- `*_ir.json`: IR 结构
- `*_debug.png`: 可视化结果
- `*_metrics.json`: 量化指标
- 中间调试图（-d 模式）

---

## 8. 使用方式

### CLI

```bash
# 基本用法
python main.py process input.png

# 输出 PPTX
python main.py process input.png --pptx

# Debug 模式（输出中间图）
python main.py process input.png -d

# 指定输出目录
python main.py process input.png -o output/
```

### 输出文件

```
output/
├── input_ir.json        # IR 结构
├── input_debug.png      # 可视化
├── input.pptx           # 可编辑 PPT
├── input_metrics.json   # 指标
└── (debug 模式下)
    ├── input_text_mask.png
    ├── input_no_text.png
    ├── input_shape_mask.png
    └── input_no_shapes.png
```

---

## 9. 项目文件说明

| 文件 | 说明 |
|------|------|
| `main.py` | CLI 入口 |
| `ir_schema.py` | IR 定义（指向 snap2shapes） |
| `renderer_*.py` | 渲染器（指向 snap2shapes） |
| `snap2shapes/` | 核心库 |
| `tools/` | 工具脚本 |
| `data/` | 测试数据 |
| `output/` | 输出目录 |
| `docs/` | 文档 |


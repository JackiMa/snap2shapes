# 目标图元与样式定义

> MCD (Minimum Common Denominator) = PowerPoint / Illustrator / Figma / Draw.io 的交集

---

## 1. 图元类型 (Primitives)

### 1.1 基础形状

| Type | 描述 | PPT | AI | Figma | Draw.io |
|------|------|:---:|:--:|:-----:|:-------:|
| `rect` | 矩形 | ✅ | ✅ | ✅ | ✅ |
| `roundRect` | 圆角矩形 | ✅ | ✅ | ✅ | ✅ |
| `ellipse` | 椭圆/圆 | ✅ | ✅ | ✅ | ✅ |
| `triangle` | 三角形 | ✅ | ✅ | ✅ | ✅ |
| `diamond` | 菱形 | ✅ | ✅ | ✅ | ✅ |
| `hexagon` | 六边形 | ✅ | ✅ | ✅ | ✅ |
| `parallelogram` | 平行四边形 | ✅ | ✅ | ✅ | ✅ |

### 1.2 线条

| Type | 描述 | PPT | AI | Figma | Draw.io |
|------|------|:---:|:--:|:-----:|:-------:|
| `line` | 直线段 | ✅ | ✅ | ✅ | ✅ |
| `polyline` | 折线 | ✅ | ✅ | ✅ | ✅ |
| `arrow` | 箭头线 | ✅ | ✅ | ✅ | ✅ |
| `connector` | 连接线（自动避障）| ✅ | ❌ | ❌ | ✅ |

### 1.3 文本

| Type | 描述 | PPT | AI | Figma | Draw.io |
|------|------|:---:|:--:|:-----:|:-------:|
| `text` | 文本框 | ✅ | ✅ | ✅ | ✅ |

### 1.4 复合元素

| Type | 描述 | 说明 |
|------|------|------|
| `imageCrop` | 图片区域 | icon/插画/照片 |
| `group` | 编组 | 多元素组合 |

---

## 2. 样式属性 (Styles)

### 2.1 填充 (Fill)

| 属性 | 类型 | 范围 | 说明 |
|------|------|------|------|
| `fill.type` | enum | `solid`/`none` | 填充类型（暂不支持渐变） |
| `fill.color` | hex | `#RRGGBB` | 填充颜色 |
| `fill.opacity` | float | 0-1 | 填充透明度 |

### 2.2 描边 (Stroke)

| 属性 | 类型 | 范围 | 说明 |
|------|------|------|------|
| `stroke.color` | hex | `#RRGGBB` | 描边颜色 |
| `stroke.width` | float | 0.5-10 px | 描边宽度 |
| `stroke.opacity` | float | 0-1 | 描边透明度 |
| `stroke.dash` | enum | `solid`/`dashed`/`dotted` | 线型 |

### 2.3 圆角 (Corner)

| 属性 | 类型 | 范围 | 说明 |
|------|------|------|------|
| `cornerRadius` | float | 0-50 px | 圆角半径 |

### 2.4 箭头 (Arrow)

| 属性 | 类型 | 范围 | 说明 |
|------|------|------|------|
| `arrow.start` | enum | `none`/`triangle`/`circle` | 起点箭头 |
| `arrow.end` | enum | `none`/`triangle`/`circle` | 终点箭头 |

### 2.5 文字 (Font)

| 属性 | 类型 | 范围 | 说明 |
|------|------|------|------|
| `font.size` | int | 8-72 pt | 字号 |
| `font.color` | hex | `#RRGGBB` | 字体颜色 |
| `font.weight` | enum | `normal`/`bold` | 粗细 |
| `font.style` | enum | `normal`/`italic` | 斜体 |
| `font.align` | enum | `left`/`center`/`right` | 对齐 |

---

## 3. 语义角色 (Roles)

| 角色 | 描述 | z-index | 典型特征 |
|------|------|---------|---------|
| `container` | 容器/分区框 | 0-10 | 大面积、可能有边框、内含子元素 |
| `node` | 节点/卡片 | 10-20 | 中等大小、填充色块、可能有文字 |
| `connector` | 连接元素 | 20-30 | 线/箭头，连接节点 |
| `label` | 标签文字 | 30-40 | 文字元素 |
| `icon` | 图标 | 15-25 | 小图像或简单图形组 |

---

## 4. 合成数据生成策略

### 4.1 难度分级

| Level | 描述 | 特征 |
|-------|------|------|
| L0 | 单元素 | 单个形状，无遮挡，纯色背景 |
| L1 | 多元素 | 多个形状，无遮挡，有文字 |
| L2 | 简单遮挡 | 形状重叠，线穿过形状 |
| L3 | 复杂遮挡 | 文字在线上，节点在容器内 |
| L4 | 真实模拟 | 模拟截图噪声、抗锯齿、模糊 |

### 4.2 生成参数

```python
SynthConfig:
  canvas_size: (800, 600) | (1920, 1080) | (A4)
  background: "white" | "light_gray" | "gradient"
  
  shapes:
    count: 1-20
    types: ["rect", "roundRect", "ellipse", "diamond"]
    sizes: (50, 50) - (400, 300)
    fill_colors: random from palette
    stroke_colors: random | same as fill (darker)
    stroke_widths: 0 | 1 | 2 | 3
    corner_radius: 0 | 5 | 10 | 20
    
  lines:
    count: 0-15
    types: ["line", "polyline", "arrow"]
    styles: ["solid", "dashed"]
    widths: 1 | 2 | 3
    arrow_types: ["none", "triangle"]
    
  texts:
    count: 0-30
    sizes: 10 | 12 | 14 | 16 | 18 | 24
    colors: random | black | white
    languages: ["en", "zh"]
    
  layout:
    mode: "random" | "grid" | "flowchart" | "hierarchy"
    overlap_probability: 0.0 - 0.5
```

### 4.3 输出格式

每个生成的样本包含：
- `image.png`: 渲染图像
- `label.json`: 标注（COCO 格式）
- `ir.json`: IR 中间表示（用于验证渲染器）

---

## 5. 模型训练方案

### 5.1 候选架构

| 方案 | 模型 | 优点 | 缺点 |
|------|------|------|------|
| A | YOLOv8 | 快速、易用、检测效果好 | 不输出精细mask |
| B | Mask R-CNN | 输出 mask、可分割 | 较慢 |
| C | DETR | 端到端、无 anchor | 训练慢 |
| D | SAM + 分类头 | 精细分割 | 需要 prompt |

### 5.2 推荐方案

**阶段一**：YOLOv8 检测 + 后处理
- 检测 bounding box + class
- 后处理拟合几何参数（精确形状、颜色）

**阶段二**：加入分割头
- 对需要精细边界的元素（如 icon）使用分割

### 5.3 训练数据需求

| Level | 数量 | 用途 |
|-------|------|------|
| L0 | 1000 | 基础能力验证 |
| L1 | 5000 | 多元素场景 |
| L2-L4 | 10000+ | 复杂场景 |

---

## 6. 实现计划

1. **数据生成器** (`tools/ppt_synth/`)
   - 生成 PPT → 导出 PNG + JSON
   - 或直接 Python 渲染 + 标注

2. **模型训练** (`tools/train/`)
   - 基于 ultralytics/yolov8
   - 自定义数据集格式转换

3. **推理集成** (`snap2shapes/detect/ml_detector.py`)
   - 加载模型
   - 输出 Element 列表


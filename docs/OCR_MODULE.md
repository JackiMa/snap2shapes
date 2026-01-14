# OCR 模块文档

## 概述

Snap2Shapes OCR 模块提供智能文字识别能力，支持：

- ✅ 中英文识别
- ✅ 自动旋转检测与矫正（±90°、180°）
- ✅ 极小字检测与放大处理
- ✅ 可疑区域标记（检测到但无法识别）
- ✅ 置信度评估

## 能力评估

### 准确率

| 场景 | 准确率 | 状态 |
|------|--------|------|
| 中文（≥12px） | 96%+ | ✅ |
| 英文（≥12px） | 95%+ | ✅ |
| 数字/符号 | 100% | ✅ |
| 旋转文字（±90°） | 100% | ✅ |
| 旋转文字（±45°） | 100% | ✅ |
| 小字（12-18px） | 100% | ✅ |
| 极小字（10px） | ~67% | ⚠️ |
| 极小字（8px） | ~33% | ⚠️ |

### 鲁棒性

| 特性 | 支持 |
|------|------|
| 不同字体颜色 | ✅ |
| 不同背景颜色 | ✅ |
| 不同字体 | ✅ |
| 中英混合 | ✅ |
| 旋转矫正 | ✅ |
| 极小字检测 | ⚠️ 部分支持 |

## 使用方法

### 基础使用

```python
from PIL import Image
from snap2shapes.ocr import SmartOCR

# 加载图片
image = Image.open("document.png").convert("RGB")

# 创建 SmartOCR 实例
ocr = SmartOCR()

# 识别
results = ocr.detect(image)

# 处理结果
for r in results:
    if r.is_suspicious:
        print(f"可疑区域: ({r.x:.0f}, {r.y:.0f}) {r.w:.0f}x{r.h:.0f}")
    else:
        print(f"文字: {r.text} (置信度: {r.confidence:.2f})")
        
        # 检查是否经过特殊处理
        if r.was_rotated:
            print(f"  - 经过旋转矫正")
        if r.was_scaled:
            print(f"  - 经过放大处理")
```

### 配置参数

```python
ocr = SmartOCR(config={
    "min_confidence": 0.3,      # 最小置信度阈值
    "retry_confidence": 0.5,    # 重试时的置信度阈值
    "min_height": 15,           # 最小高度（低于此值触发放大）
    "scale_factor": 2.0,        # 默认放大倍数
    "padding": 10,              # 裁剪区域边距
})
```

### 获取统计信息

```python
results = ocr.detect(image)
stats = ocr.get_stats()

print(f"检测区域总数: {stats['total_regions']}")
print(f"识别文字数: {stats['detected_texts']}")
print(f"可疑区域数: {stats['suspicious_regions']}")
print(f"放大处理数: {stats['scaled_regions']}")
print(f"旋转矫正数: {stats['rotated_regions']}")
```

## 核心组件

### SmartOCR

主要入口类，整合所有功能：

```python
class SmartOCR:
    def detect(self, image: Image.Image) -> list[OCRResult]:
        """智能检测文字"""
        pass
    
    def get_stats(self) -> dict:
        """获取统计信息"""
        pass
```

### OCRResult

检测结果数据类：

```python
@dataclass
class OCRResult:
    text: str           # 识别文本
    x: float            # 左上角 x
    y: float            # 左上角 y  
    w: float            # 宽度
    h: float            # 高度
    confidence: float   # 置信度 (0-1)
    angle: float        # 检测到的旋转角度
    is_suspicious: bool # 是否是可疑区域
    was_scaled: bool    # 是否经过放大
    was_rotated: bool   # 是否经过旋转矫正
```

### TextRegionDetector

文字区域检测器（仅检测位置，不识别内容）：

```python
from snap2shapes.ocr import TextRegionDetector

detector = TextRegionDetector(backend="craft")  # 或 "morphology"
regions = detector.detect(image)

for region in regions:
    print(f"区域: ({region.x}, {region.y}) {region.w}x{region.h}")
    print(f"  旋转角度: {region.angle}°")
    print(f"  需要特殊处理: {region.needs_special_handling}")
```

### AngleEstimator

角度估计器：

```python
from snap2shapes.ocr import AngleEstimator

estimator = AngleEstimator()

# 估计精确角度
angle = estimator.estimate(image)

# 估计离散角度（0, 90, 180, 270）
discrete_angle = estimator.estimate_discrete(image)
```

## 处理流程

```
输入图片
    ↓
[1] 整图 OCR ─────────────────────┐
    ↓                              │
[2] 检测文字区域                     │
    ↓                              │
[3] 识别率太低？                     │
    ├─ 是 → 尝试旋转（90°/-90°/180°）│
    │       选择最佳结果              │
    └─ 否 ─────────────────────────┤
    ↓                              │
[4] 预放大扫描                       │
    找出极小字                       │
    ↓                              │
[5] 处理未匹配区域                   │
    ├─ 旋转区域 → 多角度尝试          │
    └─ 小字区域 → 放大处理            │
    ↓                              │
[6] 合并所有结果 ←─────────────────┘
    ↓
[7] 标记可疑区域
    （检测到但无法识别）
    ↓
输出结果
```

## 测试数据

测试数据位于 `data/` 目录：

| 目录 | 说明 |
|------|------|
| `data/ocr_a4_exam/` | A4 尺寸综合测试（5 个难度级别） |
| `data/ocr_rotation_test/` | 旋转测试（0°~180°） |
| `data/ocr_tiny_test/` | 极小字测试（8px~36px） |
| `data/ocr_exam/` | 单题测试集 |
| `data/ocr_test/` | 基础测试集 |

## 测试脚本

| 脚本 | 功能 |
|------|------|
| `tools/ocr_test/ocr_capability_test.py` | 完整能力测试 |
| `tools/ocr_test/test_rotation_handling.py` | 旋转处理测试 |
| `tools/ocr_test/test_tiny_text.py` | 极小字测试 |
| `tools/ocr_test/adaptive_ocr.py` | 自适应策略测试 |

运行测试：

```bash
cd D:\workspace\Snap2Shapes
python tools/ocr_test/ocr_capability_test.py
python tools/ocr_test/test_rotation_handling.py
python tools/ocr_test/test_tiny_text.py
```

## 已知限制

1. **极小字（<10px）**：识别率较低，因为放大后仍然模糊
2. **艺术字体**：可能无法识别
3. **手写体**：不支持
4. **GPU 加速**：AMD GPU 暂不支持，仅 NVIDIA CUDA

## 后续优化方向

1. **模型优化**：尝试更小字体专用模型
2. **GPU 加速**：ONNX 转换 + DirectML
3. **多模型融合**：对低置信度区域使用多个 OCR 引擎投票

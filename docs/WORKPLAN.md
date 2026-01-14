# Snap2Shapes 工作计划

> 模块化调试计划，按优先级逐个击破

---

## 当前状态

**整体评价**：Pipeline 基本跑通，但检测效果差，需要逐模块优化。

**主要问题**：
1. ⚠️ 形状检测只能检测填充区域，描边形状漏检
2. ⚠️ 颜色采样错误（取边缘色而非填充色）
3. ⚠️ 箭头未区分（全部输出为 line）
4. 线段碎片较多

---

## 模块调试计划

按依赖关系和优先级排序，**每个模块独立调试到可用再进入下一个**。

### 模块依赖图

```
                    ┌─────────────┐
                    │ M0: OCR     │ ← 当前基本可用
                    └──────┬──────┘
                           │
                    ┌──────▼──────┐
                    │ M1: Inpaint │ ← 当前基本可用
                    └──────┬──────┘
                           │
        ┌──────────────────┼──────────────────┐
        │                  │                  │
┌───────▼───────┐  ┌───────▼───────┐  ┌───────▼───────┐
│ M2: 填充形状   │  │ M3: 描边形状   │  │ M4: 线段检测   │
│   [基本可用]   │  │   [待实现]    │  │   [待优化]    │
└───────┬───────┘  └───────┬───────┘  └───────┬───────┘
        │                  │                  │
        └──────────────────┼──────────────────┘
                           │
                    ┌──────▼──────┐
                    │ M5: 箭头检测 │ ← 待实现
                    └──────┬──────┘
                           │
                    ┌──────▼──────┐
                    │ M6: 合并优化 │ ← 待优化
                    └─────────────┘
```

---

## M0: OCR 模块

**状态**: ✅ 基本可用

**当前实现**: EasyOCR

**测试命令**:
```bash
python -c "from snap2shapes.detect.ocr import OCRDetector; d = OCRDetector(); print(d.detect('data/pretrain/png/sample_00000.png'))"
```

**已知问题**:
- [ ] 中文支持需切换 PaddleOCR
- [ ] 文字颜色未提取
- [ ] 文字加粗/斜体未识别

**优化方向**:
- 从 bbox 区域采样文字颜色
- 考虑使用 PaddleOCR 替代

**验收标准**:
- 文字位置准确率 >90%
- 文字内容准确率 >80%

---

## M1: Inpaint 模块

**状态**: ✅ 基本可用

**当前实现**: OpenCV Telea

**测试命令**:
```bash
python -c "
from snap2shapes.utils.inpaint import inpaint_region
from snap2shapes.detect.ocr import OCRDetector
import cv2
import numpy as np

img = cv2.imread('data/pretrain/png/sample_00000.png')
ocr = OCRDetector()
_, mask = ocr.detect_with_mask(img)
result = inpaint_region(img, mask)
cv2.imwrite('output/test_inpaint.png', result)
print('Saved to output/test_inpaint.png')
"
```

**已知问题**:
- [ ] 大面积修复有明显瑕疵
- [ ] 复杂背景效果差

**验收标准**:
- 文字区域修复后不影响形状检测
- 无明显伪影

---

## M2: 填充形状检测

**状态**: ⚠️ 需要优化

**当前实现**: OpenCV 轮廓检测（HSV 饱和度阈值）

**问题分析**:
1. 只检测高饱和度区域 → 浅色/白色填充漏检
2. 边缘采样颜色 → 可能采到描边色或背景色
3. 圆度判别阈值固定 → 可能误判

**测试命令**:
```bash
python main.py process data/pretrain/png/sample_00000.png -d
# 检查 output/sample_00000_shape_mask.png
```

**优化方向**:
1. 改用多阈值策略（高饱和 + 低饱和白/灰/黑）
2. 颜色采样从形状中心区域取
3. 增加形状类型判别（矩形 vs 圆角矩形）

**验收标准**:
- 填充形状召回率 >80%
- 颜色识别准确率 >90%
- 类型识别准确率 >80%

---

## M3: 描边形状检测 ⭐ 核心问题

**状态**: ❌ 待实现

**问题描述**:
当前只检测填充区域，描边矩形/椭圆（空心）完全漏检。

**技术方案**:

### 方案 A: 边缘检测 + 轮廓闭合
```python
# 1. Canny 边缘检测
edges = cv2.Canny(gray, 50, 150)

# 2. 形态学闭合（连接断开的边缘）
kernel = np.ones((3, 3), np.uint8)
closed = cv2.morphologyEx(edges, cv2.MORPH_CLOSE, kernel)

# 3. 查找轮廓
contours, _ = cv2.findContours(closed, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

# 4. 过滤：面积 + 形状判别
for cnt in contours:
    area = cv2.contourArea(cnt)
    if area < min_area:
        continue
    # 判断是否为矩形/椭圆...
```

### 方案 B: Hough 检测 + 几何组合
```python
# 检测直线和椭圆
lines = cv2.HoughLinesP(edges, ...)
ellipses = detect_ellipses(edges)

# 将直线组合成矩形
rectangles = combine_lines_to_rectangles(lines)
```

### 方案 C: 颜色边缘检测
```python
# 1. 检测与背景色差异大的像素
diff = np.abs(img.astype(float) - bg_color)
mask = np.max(diff, axis=2) > threshold

# 2. 在 mask 上查找轮廓
```

**建议**：先尝试方案 A，如果效果不好再尝试方案 C。

**测试用例**:
- `sample_00001.png`: 有描边椭圆
- 新建测试用例：只有描边的矩形

**验收标准**:
- 描边形状召回率 >70%
- 区分填充/描边准确率 >80%

---

## M4: 线段检测

**状态**: ⚠️ 需要优化

**当前实现**: Hough 变换

**问题分析**:
1. 线段碎片多（同一条线被检测成多段）
2. 与形状边缘重叠
3. 无法区分线和箭头

**优化方向**:
1. 提高 Hough 参数阈值
2. 线段合并算法优化
3. 去除与形状边缘重叠的线段

**测试命令**:
```bash
python main.py process data/pretrain/png/sample_00002.png -d
# 检查线段数量和位置
```

**验收标准**:
- 每条逻辑线段 ≤2 段
- 误检率 <20%

---

## M5: 箭头检测

**状态**: ❌ 待实现

**技术方案**:

### 方案 A: 端点形态分析
```python
# 1. 对每条线段的端点区域做分析
# 2. 检测是否有三角形结构

def detect_arrowhead(line, image):
    endpoint = line.points[-1]  # 或 line.points[0]
    roi = crop_around_point(image, endpoint, size=20)
    
    # 检测三角形
    contours = find_contours(roi)
    for cnt in contours:
        if is_triangle(cnt):
            return True
    return False
```

### 方案 B: 模板匹配
```python
# 用箭头头模板匹配
arrow_templates = load_arrow_templates()
for template in arrow_templates:
    matches = cv2.matchTemplate(image, template, cv2.TM_CCOEFF_NORMED)
    # 匹配到的位置与线段端点关联
```

### 方案 C: 小模型检测
- 训练 YOLO 检测 arrowhead
- 与线段端点匹配

**建议**：先尝试方案 A。

**验收标准**:
- 箭头检测召回率 >70%
- 方向识别准确率 >80%

---

## M6: 合并优化

**状态**: ⚠️ 需要优化

**当前实现**:
- LineMerger: 共线合并 + 端点吸附
- ShapeDeduplicator: IoU 去重

**优化方向**:
1. 线段跨遮挡连接（被文字/形状遮挡的线段）
2. 正交折线识别
3. 层级归属（哪些元素属于哪个容器）

**验收标准**:
- 碎段率下降 50%
- 层级归属准确率 >70%

---

## 测试样例

### 现有样例

| 文件 | 内容 | 用于测试 |
|------|------|----------|
| sample_00000.png | 4个矩形 + 1条线 | 填充形状、线段 |
| sample_00001.png | 2个椭圆 + 连线 | 椭圆检测 |
| sample_00002.png | 复杂流程图 | 线段合并 |
| sample_00003.png | 多形状 | 综合测试 |
| sample_00004.png | 混合图形 | 综合测试 |

### 需要新增的测试样例

- [ ] 纯描边矩形
- [ ] 纯描边椭圆
- [ ] 描边 + 填充混合
- [ ] 带箭头的线
- [ ] 白色填充形状

---

## 开发流程

每个模块按以下流程调试：

```
1. 查看当前效果
   python main.py process <test_image> -d
   
2. 分析问题
   检查中间输出图（mask、inpaint 后等）
   
3. 修改代码
   编辑对应模块
   
4. 验证效果
   重新运行，对比前后效果
   
5. 更新文档
   在此文件记录进展
```

---

## 进度记录

### 2026-01-10

- [x] Pipeline 基本可用
- [x] OCR + Inpaint 可用
- [x] 填充形状检测基本可用
- [x] 椭圆识别（圆度判别）
- [x] 形状去重（IoU）
- [x] 线段合并基础版
- [ ] 描边形状检测 ← 下一步
- [ ] 箭头检测

---

## 下一步行动

**立即开始**: M3 描边形状检测

1. 先用 sample_00001.png 测试当前效果
2. 实现边缘检测 + 轮廓闭合方案
3. 验证描边椭圆能否被检测
4. 扩展到描边矩形

**预估时间**: 2-3 小时


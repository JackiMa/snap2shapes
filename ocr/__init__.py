"""
Snap2Shapes OCR 模块

提供智能 OCR 识别能力：
- 自动旋转检测与矫正（支持 ±90°、180°）
- 极小字检测与放大处理
- 可疑区域标记
- 多后端支持（EasyOCR、PaddleOCR）

使用示例：
    from snap2shapes.ocr import SmartOCR
    
    ocr = SmartOCR()
    results = ocr.detect(image)
    
    for r in results:
        if r.is_suspicious:
            print(f"可疑区域: ({r.x}, {r.y})")
        else:
            print(f"识别: {r.text} (置信度: {r.confidence:.2f})")
"""

from snap2shapes.detect.smart_ocr import SmartOCR, OCRResult
from snap2shapes.detect.text_region_detector import TextRegionDetector, TextRegion, AngleEstimator
from snap2shapes.detect.ocr import OCRDetector, create_ocr_detector

__all__ = [
    "SmartOCR",
    "OCRResult",
    "TextRegionDetector",
    "TextRegion",
    "AngleEstimator",
    "OCRDetector",
    "create_ocr_detector",
]

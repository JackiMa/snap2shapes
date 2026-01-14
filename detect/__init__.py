"""
检测器模块（可插拔设计）

各检测器负责从图像中识别特定类型的元素：
- ocr: 文字识别（EasyOCR / PaddleOCR）
- shape: 形状检测（矩形、圆角矩形、椭圆、菱形）
- container: 容器检测（大色块、分组框）
- arrowhead: 箭头头检测与方向判断
- icon: 简单图标检测

所有检测器实现统一接口 BaseDetector
"""

from .base import BaseDetector

__all__ = ["BaseDetector"]

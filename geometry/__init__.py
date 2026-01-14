"""
几何处理模块

负责线段检测、合并、端点处理等几何操作：
- line_detect: 线段检测（Hough / HAWP / L-CNN）
- merger: 线段合并器（共线合并、跨遮挡合并）
- snap: 端点吸附（snap to shape boundary）
- align: 对齐矫正（水平/垂直对齐检测）
"""

from .line_merger import (
    LineMergeConfig,
    merge_and_snap_lines,
    remove_duplicate_lines,
    merge_collinear_lines,
)
from .shape_dedup import remove_duplicate_shapes

__all__ = [
    "LineMergeConfig",
    "merge_and_snap_lines",
    "remove_duplicate_lines",
    "merge_collinear_lines",
    "remove_duplicate_shapes",
]
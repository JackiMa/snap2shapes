"""
线段合并器

负责：
1. 去除重复线段
2. 共线线段合并
3. 端点吸附到形状边界
"""

import math
import numpy as np
from typing import Optional
from dataclasses import dataclass

from snap2shapes.ir.schema import Element, ElementType, Point


@dataclass
class LineMergeConfig:
    """合并器配置"""
    duplicate_distance: float = 5.0  # 重复线段判定距离
    collinear_angle: float = 5.0  # 共线角度阈值（度）
    collinear_gap: float = 15.0  # 共线合并最大间隙
    snap_distance: float = 10.0  # 端点吸附距离


def get_line_points(element: Element) -> tuple[tuple[float, float], tuple[float, float]]:
    """获取线段端点"""
    if element.points and len(element.points) >= 2:
        return (element.points[0].x, element.points[0].y), (element.points[-1].x, element.points[-1].y)
    else:
        # 从 bbox 推断
        bbox = element.bbox
        return (bbox.x, bbox.y + bbox.h / 2), (bbox.x + bbox.w, bbox.y + bbox.h / 2)


def point_distance(p1: tuple[float, float], p2: tuple[float, float]) -> float:
    """两点距离"""
    return math.sqrt((p1[0] - p2[0]) ** 2 + (p1[1] - p2[1]) ** 2)


def line_angle(p1: tuple[float, float], p2: tuple[float, float]) -> float:
    """线段角度（弧度）"""
    dx = p2[0] - p1[0]
    dy = p2[1] - p1[1]
    return math.atan2(dy, dx)


def angle_diff(a1: float, a2: float) -> float:
    """角度差（取最小差值，考虑方向相反的情况）"""
    diff = abs(a1 - a2)
    diff = min(diff, math.pi - diff)  # 考虑相反方向
    diff = min(diff, abs(diff - math.pi))
    return diff


def lines_are_duplicate(elem1: Element, elem2: Element, threshold: float) -> bool:
    """判断两条线段是否重复（几乎完全重叠）"""
    p1_start, p1_end = get_line_points(elem1)
    p2_start, p2_end = get_line_points(elem2)
    
    # 检查端点距离（考虑方向可能相反）
    dist1 = point_distance(p1_start, p2_start) + point_distance(p1_end, p2_end)
    dist2 = point_distance(p1_start, p2_end) + point_distance(p1_end, p2_start)
    
    min_dist = min(dist1, dist2)
    return min_dist < threshold * 2


def point_to_line_distance(point: tuple[float, float], 
                           line_start: tuple[float, float], 
                           line_end: tuple[float, float]) -> float:
    """计算点到直线的距离（使用无限延长线）"""
    x0, y0 = point
    x1, y1 = line_start
    x2, y2 = line_end
    
    # 直线方程：(y2-y1)x - (x2-x1)y + (x2-x1)y1 - (y2-y1)x1 = 0
    # 即：ax + by + c = 0
    a = y2 - y1
    b = x1 - x2
    c = (x2 - x1) * y1 - (y2 - y1) * x1
    
    denom = math.sqrt(a * a + b * b)
    if denom < 1e-6:  # 退化为点
        return point_distance(point, line_start)
    
    return abs(a * x0 + b * y0 + c) / denom


def lines_are_collinear(elem1: Element, elem2: Element, 
                        angle_threshold: float, gap_threshold: float,
                        line_distance_threshold: float = 15.0) -> bool:
    """判断两条线段是否共线且接近
    
    检查条件：
    1. 角度相近（方向相同或相反）
    2. 端点间隙不超过阈值
    3. 【新增】两条线段在同一条直线上（点到直线距离检查）
    """
    p1_start, p1_end = get_line_points(elem1)
    p2_start, p2_end = get_line_points(elem2)
    
    # 检查角度
    angle1 = line_angle(p1_start, p1_end)
    angle2 = line_angle(p2_start, p2_end)
    
    if angle_diff(angle1, angle2) > math.radians(angle_threshold):
        return False
    
    # 检查端点间隙
    gaps = [
        point_distance(p1_end, p2_start),
        point_distance(p1_start, p2_end),
        point_distance(p1_end, p2_end),
        point_distance(p1_start, p2_start),
    ]
    min_gap = min(gaps)
    
    if min_gap > gap_threshold:
        return False
    
    # 【关键检查】验证两条线段是否真的在同一直线上
    # 计算线段2的端点到线段1所在直线的距离
    dist1 = point_to_line_distance(p2_start, p1_start, p1_end)
    dist2 = point_to_line_distance(p2_end, p1_start, p1_end)
    
    # 两个端点都应该接近直线
    max_dist = max(dist1, dist2)
    
    return max_dist < line_distance_threshold


def merge_two_lines(elem1: Element, elem2: Element) -> Element:
    """合并两条共线线段"""
    p1_start, p1_end = get_line_points(elem1)
    p2_start, p2_end = get_line_points(elem2)
    
    # 收集所有端点
    all_points = [p1_start, p1_end, p2_start, p2_end]
    
    # 找到最远的两个点作为新线段端点
    max_dist = 0
    best_pair = (all_points[0], all_points[1])
    for i in range(len(all_points)):
        for j in range(i + 1, len(all_points)):
            dist = point_distance(all_points[i], all_points[j])
            if dist > max_dist:
                max_dist = dist
                best_pair = (all_points[i], all_points[j])
    
    # 创建合并后的元素
    new_points = [Point(x=best_pair[0][0], y=best_pair[0][1]), 
                  Point(x=best_pair[1][0], y=best_pair[1][1])]
    
    # 更新 bbox
    xs = [p[0] for p in best_pair]
    ys = [p[1] for p in best_pair]
    
    merged = elem1.model_copy()
    merged.points = new_points
    merged.bbox.x = min(xs)
    merged.bbox.y = min(ys)
    merged.bbox.w = max(max(xs) - min(xs), 1)
    merged.bbox.h = max(max(ys) - min(ys), 1)
    merged.confidence = max(elem1.confidence, elem2.confidence)
    
    return merged


def remove_duplicate_lines(elements: list[Element], threshold: float = 5.0) -> list[Element]:
    """去除重复线段"""
    line_elements = [e for e in elements if e.type in (ElementType.LINE, ElementType.ARROW)]
    other_elements = [e for e in elements if e.type not in (ElementType.LINE, ElementType.ARROW)]
    
    if not line_elements:
        return elements
    
    # 标记要保留的线段
    keep = [True] * len(line_elements)
    
    for i in range(len(line_elements)):
        if not keep[i]:
            continue
        for j in range(i + 1, len(line_elements)):
            if not keep[j]:
                continue
            if lines_are_duplicate(line_elements[i], line_elements[j], threshold):
                # 保留置信度更高的
                if line_elements[j].confidence > line_elements[i].confidence:
                    keep[i] = False
                else:
                    keep[j] = False
    
    filtered_lines = [e for e, k in zip(line_elements, keep) if k]
    return other_elements + filtered_lines


def merge_collinear_lines(elements: list[Element], config: LineMergeConfig) -> list[Element]:
    """合并共线线段"""
    line_elements = [e for e in elements if e.type in (ElementType.LINE, ElementType.ARROW)]
    other_elements = [e for e in elements if e.type not in (ElementType.LINE, ElementType.ARROW)]
    
    if len(line_elements) < 2:
        return elements
    
    # 迭代合并
    merged = True
    while merged:
        merged = False
        new_lines = []
        used = [False] * len(line_elements)
        
        for i in range(len(line_elements)):
            if used[i]:
                continue
            
            current = line_elements[i]
            
            for j in range(i + 1, len(line_elements)):
                if used[j]:
                    continue
                
                if lines_are_collinear(current, line_elements[j], 
                                       config.collinear_angle, config.collinear_gap):
                    current = merge_two_lines(current, line_elements[j])
                    used[j] = True
                    merged = True
            
            new_lines.append(current)
            used[i] = True
        
        line_elements = new_lines
    
    return other_elements + line_elements


def snap_line_to_shapes(line: Element, shapes: list[Element], snap_distance: float) -> Element:
    """将线段端点吸附到最近的形状边界"""
    if not shapes or not line.points or len(line.points) < 2:
        return line
    
    line = line.model_copy()
    new_points = list(line.points)
    
    for point_idx in [0, -1]:  # 检查首尾端点
        point = new_points[point_idx]
        px, py = point.x, point.y
        
        best_snap = None
        best_dist = snap_distance
        
        for shape in shapes:
            bbox = shape.bbox
            
            # 计算到四条边的距离
            # 左边
            dist_left = abs(px - bbox.x)
            if bbox.y <= py <= bbox.y + bbox.h and dist_left < best_dist:
                best_dist = dist_left
                best_snap = (bbox.x, py)
            
            # 右边
            dist_right = abs(px - (bbox.x + bbox.w))
            if bbox.y <= py <= bbox.y + bbox.h and dist_right < best_dist:
                best_dist = dist_right
                best_snap = (bbox.x + bbox.w, py)
            
            # 上边
            dist_top = abs(py - bbox.y)
            if bbox.x <= px <= bbox.x + bbox.w and dist_top < best_dist:
                best_dist = dist_top
                best_snap = (px, bbox.y)
            
            # 下边
            dist_bottom = abs(py - (bbox.y + bbox.h))
            if bbox.x <= px <= bbox.x + bbox.w and dist_bottom < best_dist:
                best_dist = dist_bottom
                best_snap = (px, bbox.y + bbox.h)
        
        if best_snap:
            new_points[point_idx] = Point(x=best_snap[0], y=best_snap[1])
    
    line.points = new_points
    
    # 更新 bbox
    xs = [p.x for p in new_points]
    ys = [p.y for p in new_points]
    line.bbox.x = min(xs)
    line.bbox.y = min(ys)
    line.bbox.w = max(max(xs) - min(xs), 1)
    line.bbox.h = max(max(ys) - min(ys), 1)
    
    return line


def merge_and_snap_lines(elements: list[Element], config: Optional[LineMergeConfig] = None) -> list[Element]:
    """完整的线段合并与吸附流程"""
    if config is None:
        config = LineMergeConfig()
    
    # 1. 去重
    elements = remove_duplicate_lines(elements, config.duplicate_distance)
    
    # 2. 共线合并
    elements = merge_collinear_lines(elements, config)
    
    # 3. 端点吸附
    shapes = [e for e in elements if e.type in (ElementType.RECT, ElementType.ROUND_RECT, ElementType.ELLIPSE)]
    lines = [e for e in elements if e.type in (ElementType.LINE, ElementType.ARROW)]
    others = [e for e in elements if e not in shapes and e not in lines]
    
    snapped_lines = [snap_line_to_shapes(line, shapes, config.snap_distance) for line in lines]
    
    return others + shapes + snapped_lines

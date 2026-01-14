"""
形状去重器

去除重复检测的形状（bbox 几乎相同的形状只保留一个）
"""

from snap2shapes.ir.schema import Element, ElementType


def bbox_iou(elem1: Element, elem2: Element) -> float:
    """计算两个元素 bbox 的 IoU"""
    b1 = elem1.bbox
    b2 = elem2.bbox
    
    # 计算交集
    x1 = max(b1.x, b2.x)
    y1 = max(b1.y, b2.y)
    x2 = min(b1.x + b1.w, b2.x + b2.w)
    y2 = min(b1.y + b1.h, b2.y + b2.h)
    
    if x2 <= x1 or y2 <= y1:
        return 0.0
    
    inter_area = (x2 - x1) * (y2 - y1)
    
    # 计算并集
    area1 = b1.w * b1.h
    area2 = b2.w * b2.h
    union_area = area1 + area2 - inter_area
    
    return inter_area / union_area if union_area > 0 else 0.0


def remove_duplicate_shapes(elements: list[Element], iou_threshold: float = 0.9) -> list[Element]:
    """去除重复形状
    
    Args:
        elements: 元素列表
        iou_threshold: IoU 阈值，超过此值认为是重复
        
    Returns:
        去重后的元素列表
    """
    shape_types = {ElementType.RECT, ElementType.ROUND_RECT, ElementType.ELLIPSE}
    
    shapes = [e for e in elements if e.type in shape_types]
    others = [e for e in elements if e.type not in shape_types]
    
    if not shapes:
        return elements
    
    # 标记要保留的形状
    keep = [True] * len(shapes)
    
    for i in range(len(shapes)):
        if not keep[i]:
            continue
        for j in range(i + 1, len(shapes)):
            if not keep[j]:
                continue
            
            iou = bbox_iou(shapes[i], shapes[j])
            if iou > iou_threshold:
                # 保留置信度更高的
                if shapes[j].confidence > shapes[i].confidence:
                    keep[i] = False
                else:
                    keep[j] = False
    
    filtered_shapes = [s for s, k in zip(shapes, keep) if k]
    return others + filtered_shapes

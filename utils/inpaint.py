"""
图像修复（Inpaint）工具

用于移除文字/形状后填补空白区域
"""

import numpy as np
from PIL import Image
import cv2


def inpaint_region(
    image: Image.Image,
    mask: Image.Image,
    method: str = "telea",
    radius: int = 5
) -> Image.Image:
    """修复图像的遮罩区域
    
    Args:
        image: 原始图像
        mask: 遮罩（白色区域需要修复）
        method: 修复方法 ("telea" | "ns" | "color_fill")
        radius: 修复半径
        
    Returns:
        修复后的图像
    """
    # 转换为 numpy
    img_array = np.array(image.convert("RGB"))
    mask_array = np.array(mask.convert("L"))
    
    if method == "telea":
        # Telea 算法（基于快速行进）
        result = cv2.inpaint(
            img_array, mask_array, 
            inpaintRadius=radius, 
            flags=cv2.INPAINT_TELEA
        )
    elif method == "ns":
        # Navier-Stokes 算法
        result = cv2.inpaint(
            img_array, mask_array,
            inpaintRadius=radius,
            flags=cv2.INPAINT_NS
        )
    elif method == "color_fill":
        # 简单颜色填充（用周围主色）
        result = color_fill_inpaint(img_array, mask_array)
    else:
        raise ValueError(f"Unknown inpaint method: {method}")
    
    return Image.fromarray(result)


def color_fill_inpaint(
    img_array: np.ndarray,
    mask_array: np.ndarray
) -> np.ndarray:
    """简单的颜色填充修复
    
    用遮罩周围的平均颜色填充
    """
    result = img_array.copy()
    
    # 找到遮罩区域的轮廓
    contours, _ = cv2.findContours(
        mask_array, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE
    )
    
    for contour in contours:
        # 获取边界框
        x, y, w, h = cv2.boundingRect(contour)
        
        # 扩展边界框用于采样颜色
        expand = 10
        x1 = max(0, x - expand)
        y1 = max(0, y - expand)
        x2 = min(img_array.shape[1], x + w + expand)
        y2 = min(img_array.shape[0], y + h + expand)
        
        # 获取边界区域
        border_mask = np.zeros_like(mask_array[y1:y2, x1:x2])
        cv2.rectangle(border_mask, (0, 0), (x2-x1, y2-y1), 255, expand)
        
        # 排除已有遮罩
        region_mask = mask_array[y1:y2, x1:x2]
        sample_mask = border_mask & (~region_mask)
        
        if np.sum(sample_mask) > 0:
            # 计算采样区域的平均颜色
            region = img_array[y1:y2, x1:x2]
            avg_color = np.mean(region[sample_mask > 0], axis=0).astype(np.uint8)
        else:
            # 如果没有可采样区域，用白色
            avg_color = np.array([255, 255, 255], dtype=np.uint8)
        
        # 填充
        result[mask_array > 0] = avg_color
    
    return result


def dilate_mask(mask: Image.Image, kernel_size: int = 5) -> Image.Image:
    """膨胀遮罩
    
    Args:
        mask: 原始遮罩
        kernel_size: 膨胀核大小
        
    Returns:
        膨胀后的遮罩
    """
    mask_array = np.array(mask.convert("L"))
    
    kernel = cv2.getStructuringElement(
        cv2.MORPH_ELLIPSE, (kernel_size, kernel_size)
    )
    dilated = cv2.dilate(mask_array, kernel, iterations=1)
    
    return Image.fromarray(dilated)


def erode_mask(mask: Image.Image, kernel_size: int = 3) -> Image.Image:
    """腐蚀遮罩"""
    mask_array = np.array(mask.convert("L"))
    
    kernel = cv2.getStructuringElement(
        cv2.MORPH_ELLIPSE, (kernel_size, kernel_size)
    )
    eroded = cv2.erode(mask_array, kernel, iterations=1)
    
    return Image.fromarray(eroded)

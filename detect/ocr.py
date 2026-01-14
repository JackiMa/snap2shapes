"""
OCR 检测器

支持 EasyOCR 和 PaddleOCR 后端
"""

from pathlib import Path
from typing import Optional
import numpy as np
from PIL import Image

from snap2shapes.ir import Element
from snap2shapes.ir.schema import (
    ElementType, BBox, Style, FontStyle,
    create_text_element
)
from snap2shapes.detect.base import BaseDetector


class OCRDetector(BaseDetector):
    """OCR 文字检测器"""
    
    def __init__(self, config: dict | None = None):
        super().__init__(config)
        self._reader = None
        self._backend = self.config.get("backend", "easyocr")
        self._languages = self.config.get("languages", ["ch_sim", "en"])
        self._confidence_threshold = self.config.get("confidence_threshold", 0.5)
    
    @property
    def name(self) -> str:
        return f"OCR-{self._backend}"
    
    @property
    def supported_types(self) -> list[str]:
        return ["text"]
    
    def _init_reader(self):
        """懒加载 OCR 引擎"""
        if self._reader is not None:
            return
        
        if self._backend == "easyocr":
            import easyocr
            self._reader = easyocr.Reader(self._languages, gpu=False)
        elif self._backend == "paddleocr":
            from paddleocr import PaddleOCR
            self._reader = PaddleOCR(use_angle_cls=True, lang='ch')
        else:
            raise ValueError(f"Unknown OCR backend: {self._backend}")
    
    def detect(self, image: Image.Image) -> list[Element]:
        """执行 OCR 检测"""
        self._init_reader()
        
        # 转换为 numpy
        img_array = np.array(image)
        
        if self._backend == "easyocr":
            return self._detect_easyocr(img_array)
        elif self._backend == "paddleocr":
            return self._detect_paddleocr(img_array)
        else:
            return []
    
    def _detect_easyocr(self, img_array: np.ndarray) -> list[Element]:
        """使用 EasyOCR 检测"""
        results = self._reader.readtext(img_array)
        
        elements = []
        for i, (bbox_points, text, confidence) in enumerate(results):
            if confidence < self._confidence_threshold:
                continue
            
            # EasyOCR 返回 4 个角点 [[x1,y1], [x2,y1], [x2,y2], [x1,y2]]
            x_coords = [p[0] for p in bbox_points]
            y_coords = [p[1] for p in bbox_points]
            
            x = min(x_coords)
            y = min(y_coords)
            w = max(x_coords) - x
            h = max(y_coords) - y
            
            # 估算字号
            font_size = max(12, min(h * 0.8, 48))
            
            elem = create_text_element(
                id=f"ocr_text_{i}",
                x=x, y=y, w=w, h=h,
                text=text,
                font_size=font_size,
                font_color="#000000",
                confidence=confidence,
                z=30
            )
            elements.append(elem)
        
        return elements
    
    def _detect_paddleocr(self, img_array: np.ndarray) -> list[Element]:
        """使用 PaddleOCR 检测"""
        result = self._reader.ocr(img_array, cls=True)
        
        elements = []
        if result and result[0]:
            for i, line in enumerate(result[0]):
                bbox_points, (text, confidence) = line
                
                if confidence < self._confidence_threshold:
                    continue
                
                x_coords = [p[0] for p in bbox_points]
                y_coords = [p[1] for p in bbox_points]
                
                x = min(x_coords)
                y = min(y_coords)
                w = max(x_coords) - x
                h = max(y_coords) - y
                
                font_size = max(12, min(h * 0.8, 48))
                
                elem = create_text_element(
                    id=f"ocr_text_{i}",
                    x=x, y=y, w=w, h=h,
                    text=text,
                    font_size=font_size,
                    font_color="#000000",
                    confidence=confidence,
                    z=30
                )
                elements.append(elem)
        
        return elements
    
    def detect_with_mask(self, image: Image.Image) -> tuple[list[Element], Image.Image]:
        """检测文字并返回文字遮罩
        
        Returns:
            (elements, mask): 检测到的元素和文字区域遮罩
        """
        elements = self.detect(image)
        
        # 创建遮罩
        mask = Image.new('L', image.size, 0)
        
        if elements:
            from PIL import ImageDraw
            draw = ImageDraw.Draw(mask)
            dilate = self.config.get("mask_dilate", 5)
            
            for elem in elements:
                bbox = elem.bbox
                # 膨胀遮罩区域
                x1 = max(0, bbox.x - dilate)
                y1 = max(0, bbox.y - dilate)
                x2 = min(image.width, bbox.x + bbox.w + dilate)
                y2 = min(image.height, bbox.y + bbox.h + dilate)
                draw.rectangle([x1, y1, x2, y2], fill=255)
        
        return elements, mask


def create_ocr_detector(backend: str = "easyocr", **kwargs) -> OCRDetector:
    """创建 OCR 检测器的便捷函数"""
    config = {"backend": backend, **kwargs}
    return OCRDetector(config)

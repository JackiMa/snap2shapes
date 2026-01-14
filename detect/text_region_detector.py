"""
文字区域检测器

功能：
1. 检测图像中所有疑似文字区域（即使无法识别内容）
2. 估计每个区域的旋转角度
3. 评估区域是否需要特殊处理（太小/旋转）

支持后端：
- CRAFT (EasyOCR 内置) - 更准确
- 形态学方法 (OpenCV) - 更快
"""

import numpy as np
from PIL import Image
from dataclasses import dataclass
from typing import Optional
import cv2


@dataclass
class TextRegion:
    """文字区域"""
    x: float           # 左上角 x
    y: float           # 左上角 y
    w: float           # 宽度
    h: float           # 高度
    angle: float       # 估计的旋转角度 (度)
    confidence: float  # 检测置信度
    
    # 四个角点 (用于旋转矩形)
    points: Optional[list] = None
    
    @property
    def is_rotated(self) -> bool:
        """是否旋转（超过 15 度）"""
        return abs(self.angle) > 15
    
    @property
    def is_vertical(self) -> bool:
        """是否接近垂直（±90度）"""
        return 75 < abs(self.angle) < 105
    
    @property
    def is_small(self) -> bool:
        """是否太小（高度 < 20px）"""
        return self.h < 20
    
    @property
    def is_tiny(self) -> bool:
        """是否极小（高度 < 12px）"""
        return self.h < 12
    
    @property
    def needs_special_handling(self) -> bool:
        """是否需要特殊处理"""
        return self.is_rotated or self.is_small
    
    @property
    def center(self) -> tuple:
        """中心点"""
        return (self.x + self.w / 2, self.y + self.h / 2)
    
    def to_dict(self) -> dict:
        return {
            "x": self.x, "y": self.y, "w": self.w, "h": self.h,
            "angle": self.angle, "confidence": self.confidence,
            "is_rotated": self.is_rotated, "is_small": self.is_small,
        }


class TextRegionDetector:
    """文字区域检测器"""
    
    def __init__(self, backend: str = "craft", config: dict = None):
        """
        Args:
            backend: "craft" 或 "morphology"
            config: 配置参数
        """
        self.backend = backend
        self.config = config or {}
        self._craft_detector = None
    
    def detect(self, image: Image.Image) -> list[TextRegion]:
        """检测所有文字区域
        
        Returns:
            list[TextRegion]: 检测到的文字区域列表
        """
        if self.backend == "craft":
            return self._detect_craft(image)
        elif self.backend == "morphology":
            return self._detect_morphology(image)
        else:
            raise ValueError(f"Unknown backend: {self.backend}")
    
    def _detect_craft(self, image: Image.Image) -> list[TextRegion]:
        """使用 CRAFT 检测（EasyOCR 内置）"""
        
        # 懒加载 CRAFT 检测器
        if self._craft_detector is None:
            import easyocr
            # EasyOCR Reader 内置 CRAFT 检测器
            self._craft_detector = easyocr.Reader(
                ['ch_sim', 'en'], 
                gpu=False,
                detector=True,
                recognizer=False  # 只检测，不识别
            )
        
        img_array = np.array(image)
        
        # 使用 detect 方法只获取边界框
        # EasyOCR 的 detect 返回 (horizontal_list, free_list)
        # horizontal_list: 水平文字框
        # free_list: 自由角度文字框
        try:
            horizontal_list, free_list = self._craft_detector.detect(img_array)
        except Exception as e:
            print(f"CRAFT detection error: {e}")
            return []
        
        regions = []
        
        # 处理水平文字框 [[x_min, x_max, y_min, y_max], ...]
        if horizontal_list and len(horizontal_list) > 0:
            for box in horizontal_list[0] if isinstance(horizontal_list[0], list) else horizontal_list:
                if len(box) >= 4:
                    x_min, x_max, y_min, y_max = box[:4]
                    region = TextRegion(
                        x=float(x_min),
                        y=float(y_min),
                        w=float(x_max - x_min),
                        h=float(y_max - y_min),
                        angle=0.0,
                        confidence=0.9,
                    )
                    regions.append(region)
        
        # 处理自由角度文字框 [[[x1,y1], [x2,y2], [x3,y3], [x4,y4]], ...]
        if free_list and len(free_list) > 0:
            for points in free_list[0] if isinstance(free_list[0], list) and len(free_list[0]) > 0 and isinstance(free_list[0][0], list) else free_list:
                if len(points) >= 4:
                    pts = np.array(points, dtype=np.float32)
                    
                    # 计算最小外接旋转矩形
                    rect = cv2.minAreaRect(pts)
                    center, (w, h), angle = rect
                    
                    # 修正角度（OpenCV 的角度定义）
                    if w < h:
                        angle = angle - 90
                        w, h = h, w
                    
                    # 计算边界框
                    x_coords = [p[0] for p in points]
                    y_coords = [p[1] for p in points]
                    
                    region = TextRegion(
                        x=float(min(x_coords)),
                        y=float(min(y_coords)),
                        w=float(max(x_coords) - min(x_coords)),
                        h=float(max(y_coords) - min(y_coords)),
                        angle=float(angle),
                        confidence=0.8,
                        points=[[float(p[0]), float(p[1])] for p in points],
                    )
                    regions.append(region)
        
        return regions
    
    def _detect_morphology(self, image: Image.Image) -> list[TextRegion]:
        """使用形态学方法检测（更快，精度稍低）"""
        
        img_array = np.array(image)
        
        # 转灰度
        if len(img_array.shape) == 3:
            gray = cv2.cvtColor(img_array, cv2.COLOR_RGB2GRAY)
        else:
            gray = img_array
        
        # 边缘检测
        edges = cv2.Canny(gray, 50, 150)
        
        # 膨胀操作连接文字
        kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (15, 3))
        dilated = cv2.dilate(edges, kernel, iterations=2)
        
        # 查找轮廓
        contours, _ = cv2.findContours(dilated, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        
        regions = []
        
        for contour in contours:
            area = cv2.contourArea(contour)
            if area < 100:  # 过滤太小的区域
                continue
            
            # 最小外接旋转矩形
            rect = cv2.minAreaRect(contour)
            center, (w, h), angle = rect
            
            # 确保 w > h
            if w < h:
                angle = angle - 90
                w, h = h, w
            
            # 过滤不合理的宽高比
            aspect_ratio = w / h if h > 0 else 0
            if aspect_ratio < 0.5 or aspect_ratio > 50:
                continue
            
            # 边界框
            x, y, bw, bh = cv2.boundingRect(contour)
            
            region = TextRegion(
                x=float(x),
                y=float(y),
                w=float(bw),
                h=float(bh),
                angle=float(angle),
                confidence=0.7,
            )
            regions.append(region)
        
        return regions


class AngleEstimator:
    """角度估计器
    
    使用多种方法估计文字的旋转角度
    """
    
    def estimate(self, image: Image.Image, region: TextRegion = None) -> float:
        """估计图像（或区域）中文字的旋转角度
        
        Returns:
            angle: 估计的角度（度），正值为逆时针
        """
        
        # 如果指定了区域，先裁剪
        if region:
            img = image.crop((
                int(region.x),
                int(region.y),
                int(region.x + region.w),
                int(region.y + region.h)
            ))
        else:
            img = image
        
        img_array = np.array(img)
        
        # 方法1：霍夫变换检测直线
        angle_hough = self._estimate_hough(img_array)
        
        # 方法2：最小面积矩形
        angle_rect = self._estimate_minrect(img_array)
        
        # 综合判断
        # 如果两种方法结果接近，取平均
        if abs(angle_hough - angle_rect) < 10:
            return (angle_hough + angle_rect) / 2
        
        # 否则选择更可信的
        # 霍夫变换对清晰文字更准确
        return angle_hough if abs(angle_hough) > 5 else angle_rect
    
    def _estimate_hough(self, img_array: np.ndarray) -> float:
        """使用霍夫变换估计角度"""
        
        if len(img_array.shape) == 3:
            gray = cv2.cvtColor(img_array, cv2.COLOR_RGB2GRAY)
        else:
            gray = img_array
        
        edges = cv2.Canny(gray, 50, 150, apertureSize=3)
        
        # 霍夫直线检测
        lines = cv2.HoughLines(edges, 1, np.pi / 180, threshold=50)
        
        if lines is None or len(lines) == 0:
            return 0.0
        
        # 收集角度
        angles = []
        for line in lines[:20]:  # 只取前20条
            rho, theta = line[0]
            angle = (theta * 180 / np.pi) - 90  # 转换为度
            
            # 归一化到 [-90, 90]
            while angle > 90:
                angle -= 180
            while angle < -90:
                angle += 180
            
            angles.append(angle)
        
        if not angles:
            return 0.0
        
        # 使用中位数（更鲁棒）
        return float(np.median(angles))
    
    def _estimate_minrect(self, img_array: np.ndarray) -> float:
        """使用最小外接矩形估计角度"""
        
        if len(img_array.shape) == 3:
            gray = cv2.cvtColor(img_array, cv2.COLOR_RGB2GRAY)
        else:
            gray = img_array
        
        # 二值化
        _, binary = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
        
        # 查找非零点
        points = cv2.findNonZero(binary)
        
        if points is None or len(points) < 5:
            return 0.0
        
        # 最小外接旋转矩形
        rect = cv2.minAreaRect(points)
        angle = rect[2]
        
        # 修正角度
        if rect[1][0] < rect[1][1]:
            angle = angle - 90
        
        return float(angle)
    
    def estimate_discrete(self, image: Image.Image) -> int:
        """估计离散角度（0, 90, 180, 270）
        
        适用于检测大角度旋转
        """
        
        img_array = np.array(image.convert('L'))
        
        # 尝试不同角度，看哪个方向的水平边缘最多
        best_angle = 0
        best_score = 0
        
        for angle in [0, 90, 180, 270]:
            if angle == 0:
                rotated = img_array
            else:
                center = (img_array.shape[1] // 2, img_array.shape[0] // 2)
                M = cv2.getRotationMatrix2D(center, angle, 1.0)
                rotated = cv2.warpAffine(img_array, M, (img_array.shape[1], img_array.shape[0]))
            
            # 计算水平边缘强度
            sobel_x = cv2.Sobel(rotated, cv2.CV_64F, 1, 0, ksize=3)
            sobel_y = cv2.Sobel(rotated, cv2.CV_64F, 0, 1, ksize=3)
            
            # 水平边缘占比
            horizontal_score = np.sum(np.abs(sobel_y)) / (np.sum(np.abs(sobel_x)) + 1)
            
            if horizontal_score > best_score:
                best_score = horizontal_score
                best_angle = angle
        
        return best_angle


def test_detector():
    """测试检测器"""
    import sys
    import io
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
    
    from pathlib import Path
    
    print("=" * 60)
    print("文字区域检测器测试")
    print("=" * 60)
    
    # 测试图片
    test_img = Path("data/ocr_a4_exam/L2_medium.png")
    if not test_img.exists():
        print(f"测试图片不存在: {test_img}")
        return
    
    img = Image.open(test_img).convert("RGB")
    print(f"图片尺寸: {img.size}")
    
    # CRAFT 检测
    print("\n--- CRAFT 检测 ---")
    detector = TextRegionDetector(backend="craft")
    regions = detector.detect(img)
    
    print(f"检测到 {len(regions)} 个区域")
    
    # 统计
    rotated = sum(1 for r in regions if r.is_rotated)
    small = sum(1 for r in regions if r.is_small)
    tiny = sum(1 for r in regions if r.is_tiny)
    needs_handling = sum(1 for r in regions if r.needs_special_handling)
    
    print(f"  旋转区域: {rotated}")
    print(f"  小字区域: {small}")
    print(f"  极小字区域: {tiny}")
    print(f"  需特殊处理: {needs_handling}")
    
    # 显示部分区域
    print("\n前10个区域:")
    for r in regions[:10]:
        flags = []
        if r.is_rotated:
            flags.append(f"旋转{r.angle:.0f}度")
        if r.is_tiny:
            flags.append("极小")
        elif r.is_small:
            flags.append("小")
        flag_str = f" [{', '.join(flags)}]" if flags else ""
        print(f"  ({r.x:.0f}, {r.y:.0f}) {r.w:.0f}x{r.h:.0f}{flag_str}")
    
    # 形态学检测对比
    print("\n--- 形态学检测 ---")
    detector2 = TextRegionDetector(backend="morphology")
    regions2 = detector2.detect(img)
    print(f"检测到 {len(regions2)} 个区域")
    
    # 角度估计测试
    print("\n--- 角度估计 ---")
    estimator = AngleEstimator()
    
    # 对整图估计
    angle = estimator.estimate(img)
    print(f"整图角度估计: {angle:.1f}度")
    
    # 对旋转区域估计
    for r in regions[:5]:
        if r.w > 30 and r.h > 10:
            angle = estimator.estimate(img, r)
            print(f"  区域 ({r.x:.0f},{r.y:.0f}): {angle:.1f}度")


if __name__ == "__main__":
    test_detector()

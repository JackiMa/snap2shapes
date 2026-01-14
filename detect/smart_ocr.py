"""
智能 OCR Pipeline

核心流程：
1. 文字区域检测 → 找出所有疑似文字区域
2. 角度估计 → 估计每个区域的旋转角度
3. 预处理 → 对需要的区域进行放大/旋转矫正
4. OCR 识别 → 逐区域或整图识别
5. 结果合并 → 合并所有识别结果

特点：
- 能检测到极小字（即使识别不出来也会标记）
- 支持 ±90° 旋转自动矫正
- 自适应放大策略
"""

import numpy as np
from PIL import Image
from dataclasses import dataclass, field
from typing import Optional
import cv2

from snap2shapes.ir import Element
from snap2shapes.ir.schema import create_text_element
from snap2shapes.detect.text_region_detector import TextRegionDetector, TextRegion, AngleEstimator


@dataclass
class OCRResult:
    """OCR 结果"""
    text: str
    x: float
    y: float
    w: float
    h: float
    confidence: float
    angle: float = 0           # 检测到的旋转角度
    is_suspicious: bool = False  # 是否是可疑区域（检测到但识别失败）
    was_scaled: bool = False     # 是否经过放大处理
    was_rotated: bool = False    # 是否经过旋转矫正
    
    @property
    def font_size_estimate(self) -> float:
        """估计字号"""
        return max(12, self.h * 0.8)
    
    def to_element(self, idx: int) -> Element:
        """转换为 IR Element"""
        return create_text_element(
            id=f"smart_ocr_{idx}",
            x=self.x, y=self.y, w=self.w, h=self.h,
            text=self.text,
            font_size=self.font_size_estimate,
            font_color="#000000",
            confidence=self.confidence,
            z=30,
        )


class SmartOCR:
    """智能 OCR
    
    工作流程：
    1. 检测所有文字区域
    2. 对每个区域评估是否需要特殊处理
    3. 整图 OCR 获取基础结果
    4. 对特殊区域进行增强处理
    5. 合并结果
    """
    
    def __init__(self, config: dict = None):
        self.config = config or {}
        
        # 配置参数
        self.min_confidence = self.config.get("min_confidence", 0.3)
        self.retry_confidence = self.config.get("retry_confidence", 0.5)
        self.min_height = self.config.get("min_height", 15)
        self.scale_factor = self.config.get("scale_factor", 2.0)
        self.padding = self.config.get("padding", 10)
        
        # 组件
        self._region_detector = None
        self._angle_estimator = None
        self._ocr_reader = None
        
        # 统计
        self.stats = {
            "total_regions": 0,
            "detected_texts": 0,
            "suspicious_regions": 0,
            "scaled_regions": 0,
            "rotated_regions": 0,
        }
    
    def _init_components(self):
        """懒加载组件"""
        if self._region_detector is None:
            self._region_detector = TextRegionDetector(backend="craft")
        if self._angle_estimator is None:
            self._angle_estimator = AngleEstimator()
        if self._ocr_reader is None:
            import easyocr
            self._ocr_reader = easyocr.Reader(['ch_sim', 'en'], gpu=False)
    
    def detect(self, image: Image.Image, enable_prescan: bool = True) -> list[OCRResult]:
        """智能检测
        
        Args:
            image: PIL Image
            enable_prescan: 是否启用预放大扫描（用于检测极小字）
            
        Returns:
            list[OCRResult]: 检测结果列表
        """
        self._init_components()
        self._reset_stats()
        
        # Step 1: 先尝试整图 OCR（不旋转）
        base_results = self._ocr_full_image(image)
        
        # Step 2: 检测所有文字区域
        regions = self._region_detector.detect(image)
        self.stats["total_regions"] = len(regions)
        
        # Step 3: 如果整图 OCR 结果太少，尝试检测是否需要旋转
        global_angle = 0
        if len(base_results) < len(regions) * 0.3:  # 识别率太低
            # 尝试不同旋转角度
            best_results = base_results
            best_count = len(base_results)
            
            for angle in [90, -90, 180]:
                rotated = self._rotate_image(image, angle)
                results = self._ocr_full_image(rotated)
                
                if len(results) > best_count:
                    best_count = len(results)
                    best_results = results
                    global_angle = angle
                    # 更新坐标到原图坐标系
                    for r in best_results:
                        r.was_rotated = True
                        r.angle = angle
            
            base_results = best_results
            self.stats["rotated_regions"] = 1 if global_angle != 0 else 0
        
        # Step 4: 预放大扫描（用于检测极小字）
        if enable_prescan:
            prescan_results = self._prescan_for_tiny_text(image, base_results)
            base_results.extend(prescan_results)
        
        # Step 5: 找出需要特殊处理的区域（低置信度或未匹配）
        unmatched_regions = self._find_unmatched_regions(regions, base_results)
        
        # Step 6: 对未匹配区域进行增强处理（放大/旋转）
        enhanced_results = []
        for region in unmatched_regions:
            result = self._process_region(image, region, global_angle)
            if result:
                enhanced_results.append(result)
        
        # Step 7: 合并结果
        all_results = base_results + enhanced_results
        
        # Step 8: 标记可疑区域（检测到但无法识别）
        suspicious = self._mark_suspicious_regions(regions, all_results)
        all_results.extend(suspicious)
        
        self.stats["detected_texts"] = len(base_results) + len(enhanced_results)
        self.stats["suspicious_regions"] = len(suspicious)
        
        return all_results
    
    def _prescan_for_tiny_text(
        self, 
        image: Image.Image, 
        existing_results: list[OCRResult]
    ) -> list[OCRResult]:
        """预放大扫描，检测极小字
        
        策略：将图像放大后扫描，找出原图未检测到的文字
        对于较小的图片放大更多
        """
        # 根据图片大小决定放大倍数
        # 小图放大更多以检测极小字
        min_dim = min(image.width, image.height)
        if min_dim < 300:
            scale = 3.0
        elif min_dim < 600:
            scale = 2.5
        else:
            scale = 2.0
        
        new_size = (int(image.width * scale), int(image.height * scale))
        scaled_image = image.resize(new_size, Image.Resampling.LANCZOS)
        
        # OCR 扫描
        scaled_results = self._ocr_full_image(scaled_image)
        
        new_results = []
        
        for sr in scaled_results:
            # 坐标映射回原图
            orig_x = sr.x / scale
            orig_y = sr.y / scale
            orig_w = sr.w / scale
            orig_h = sr.h / scale
            
            # 检查是否与已有结果重叠
            is_new = True
            for er in existing_results:
                iou = self._calculate_iou(
                    (orig_x, orig_y, orig_w, orig_h),
                    (er.x, er.y, er.w, er.h)
                )
                if iou > 0.3:
                    is_new = False
                    break
            
            if is_new and sr.confidence > self.min_confidence:
                new_results.append(OCRResult(
                    text=sr.text,
                    x=orig_x, y=orig_y, w=orig_w, h=orig_h,
                    confidence=sr.confidence,
                    was_scaled=True,
                ))
        
        self.stats["scaled_regions"] = len(new_results)
        return new_results
    
    def _reset_stats(self):
        """重置统计"""
        self.stats = {
            "total_regions": 0,
            "detected_texts": 0,
            "suspicious_regions": 0,
            "scaled_regions": 0,
            "rotated_regions": 0,
        }
    
    def _detect_global_rotation(self, image: Image.Image, regions: list[TextRegion]) -> float:
        """检测整图旋转角度"""
        
        # 如果有多个区域，看大多数区域的角度
        if len(regions) >= 3:
            angles = [r.angle for r in regions if abs(r.angle) > 5]
            if angles:
                return float(np.median(angles))
        
        # 使用角度估计器
        discrete_angle = self._angle_estimator.estimate_discrete(image)
        if discrete_angle != 0:
            return float(discrete_angle)
        
        return 0.0
    
    def _rotate_image(self, image: Image.Image, angle: float) -> Image.Image:
        """旋转图像"""
        # 处理 90 度倍数的旋转
        if abs(angle - 90) < 5:
            return image.rotate(-90, expand=True)
        elif abs(angle + 90) < 5:
            return image.rotate(90, expand=True)
        elif abs(angle - 180) < 5 or abs(angle + 180) < 5:
            return image.rotate(180, expand=True)
        elif abs(angle) < 5:
            return image
        
        # 任意角度旋转
        return image.rotate(-angle, expand=True, fillcolor='white')
    
    def _ocr_full_image(self, image: Image.Image) -> list[OCRResult]:
        """整图 OCR"""
        img_array = np.array(image)
        results = self._ocr_reader.readtext(img_array)
        
        ocr_results = []
        for bbox_points, text, confidence in results:
            if confidence < self.min_confidence:
                continue
            
            x_coords = [p[0] for p in bbox_points]
            y_coords = [p[1] for p in bbox_points]
            
            ocr_results.append(OCRResult(
                text=text,
                x=float(min(x_coords)),
                y=float(min(y_coords)),
                w=float(max(x_coords) - min(x_coords)),
                h=float(max(y_coords) - min(y_coords)),
                confidence=float(confidence),
            ))
        
        return ocr_results
    
    def _find_unmatched_regions(
        self, 
        regions: list[TextRegion], 
        results: list[OCRResult]
    ) -> list[TextRegion]:
        """找出未被 OCR 覆盖的区域"""
        
        unmatched = []
        
        for region in regions:
            # 检查是否有 OCR 结果覆盖此区域
            matched = False
            for result in results:
                iou = self._calculate_iou(
                    (region.x, region.y, region.w, region.h),
                    (result.x, result.y, result.w, result.h)
                )
                if iou > 0.3:
                    matched = True
                    break
            
            if not matched and (region.is_small or region.is_rotated):
                unmatched.append(region)
        
        return unmatched
    
    def _calculate_iou(self, box1: tuple, box2: tuple) -> float:
        """计算 IoU"""
        x1, y1, w1, h1 = box1
        x2, y2, w2, h2 = box2
        
        xi1 = max(x1, x2)
        yi1 = max(y1, y2)
        xi2 = min(x1 + w1, x2 + w2)
        yi2 = min(y1 + h1, y2 + h2)
        
        inter_area = max(0, xi2 - xi1) * max(0, yi2 - yi1)
        
        box1_area = w1 * h1
        box2_area = w2 * h2
        union_area = box1_area + box2_area - inter_area
        
        return inter_area / union_area if union_area > 0 else 0
    
    def _process_region(
        self, 
        image: Image.Image, 
        region: TextRegion,
        global_angle: float = 0
    ) -> Optional[OCRResult]:
        """处理单个区域"""
        
        # 裁剪区域
        x1 = max(0, int(region.x - self.padding))
        y1 = max(0, int(region.y - self.padding))
        x2 = min(image.width, int(region.x + region.w + self.padding))
        y2 = min(image.height, int(region.y + region.h + self.padding))
        
        roi = image.crop((x1, y1, x2, y2))
        
        was_scaled = False
        was_rotated = False
        
        # 如果区域旋转，先矫正
        if region.is_rotated or region.is_vertical:
            # 尝试多个角度
            best_result = None
            best_confidence = 0
            
            for angle in [0, -region.angle, -90, 90, -global_angle]:
                if abs(angle) < 1:
                    rotated_roi = roi
                else:
                    rotated_roi = roi.rotate(-angle, expand=True, fillcolor='white')
                
                # 识别
                results = self._ocr_reader.readtext(np.array(rotated_roi))
                
                if results:
                    conf = max(r[2] for r in results)
                    if conf > best_confidence:
                        best_confidence = conf
                        best_result = results
                        was_rotated = (abs(angle) > 1)
            
            if best_result and best_confidence > self.retry_confidence:
                text = best_result[0][1]
                self.stats["rotated_regions"] += 1
                return OCRResult(
                    text=text,
                    x=region.x, y=region.y, w=region.w, h=region.h,
                    confidence=best_confidence,
                    angle=region.angle,
                    was_rotated=was_rotated,
                )
        
        # 如果区域太小，放大后识别
        if region.is_small or region.is_tiny:
            # 根据高度决定放大倍数，目标是让高度达到 ~30px
            target_height = 30
            scale = max(self.scale_factor, target_height / region.h if region.h > 0 else 3.0)
            scale = min(scale, 5.0)  # 最多放大 5 倍
            
            new_size = (int(roi.width * scale), int(roi.height * scale))
            if new_size[0] > 0 and new_size[1] > 0:
                roi_scaled = roi.resize(new_size, Image.Resampling.LANCZOS)
                
                results = self._ocr_reader.readtext(np.array(roi_scaled))
                
                if results:
                    best = max(results, key=lambda r: r[2])
                    if best[2] > self.retry_confidence:
                        self.stats["scaled_regions"] += 1
                        return OCRResult(
                            text=best[1],
                            x=region.x, y=region.y, w=region.w, h=region.h,
                            confidence=best[2],
                            was_scaled=True,
                        )
        
        return None
    
    def _mark_suspicious_regions(
        self, 
        regions: list[TextRegion], 
        results: list[OCRResult]
    ) -> list[OCRResult]:
        """标记可疑区域（检测到但未识别）"""
        
        suspicious = []
        
        for region in regions:
            # 跳过太小的区域
            if region.w < 10 or region.h < 5:
                continue
            
            # 检查是否有结果覆盖
            covered = False
            for result in results:
                iou = self._calculate_iou(
                    (region.x, region.y, region.w, region.h),
                    (result.x, result.y, result.w, result.h)
                )
                if iou > 0.3:
                    covered = True
                    break
            
            if not covered:
                suspicious.append(OCRResult(
                    text="[?]",  # 标记为可疑
                    x=region.x, y=region.y, w=region.w, h=region.h,
                    confidence=0.0,
                    angle=region.angle,
                    is_suspicious=True,
                ))
        
        return suspicious
    
    def get_stats(self) -> dict:
        """获取统计信息"""
        return self.stats.copy()


def test_smart_ocr():
    """测试智能 OCR"""
    import sys
    import io
    import time
    from pathlib import Path
    
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
    
    print("=" * 70)
    print("智能 OCR 测试")
    print("=" * 70)
    
    # 测试图片
    test_images = [
        "data/ocr_a4_exam/L2_medium.png",
        "data/ocr_a4_exam/L4_extreme.png",
    ]
    
    smart_ocr = SmartOCR()
    
    for img_path in test_images:
        path = Path(img_path)
        if not path.exists():
            print(f"  跳过: {path}")
            continue
        
        print(f"\n--- {path.name} ---")
        
        img = Image.open(path).convert("RGB")
        
        start = time.time()
        results = smart_ocr.detect(img)
        elapsed = (time.time() - start) * 1000
        
        stats = smart_ocr.get_stats()
        
        print(f"  耗时: {elapsed:.0f}ms")
        print(f"  区域总数: {stats['total_regions']}")
        print(f"  识别文字: {stats['detected_texts']}")
        print(f"  可疑区域: {stats['suspicious_regions']}")
        print(f"  放大处理: {stats['scaled_regions']}")
        print(f"  旋转矫正: {stats['rotated_regions']}")
        
        # 统计结果
        normal = [r for r in results if not r.is_suspicious]
        suspicious = [r for r in results if r.is_suspicious]
        
        print(f"\n  正常识别: {len(normal)} 个")
        for r in normal[:5]:
            flags = []
            if r.was_scaled:
                flags.append("放大")
            if r.was_rotated:
                flags.append("旋转")
            flag_str = f" [{','.join(flags)}]" if flags else ""
            print(f"    [{r.confidence:.2f}] {r.text[:20]}{flag_str}")
        
        if suspicious:
            print(f"\n  可疑区域: {len(suspicious)} 个")
            for r in suspicious[:5]:
                print(f"    ({r.x:.0f},{r.y:.0f}) {r.w:.0f}x{r.h:.0f} angle={r.angle:.0f}")


if __name__ == "__main__":
    test_smart_ocr()

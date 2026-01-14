"""
Pipeline 编排器

负责端到端流程的执行：
1. OCR 识别文字 → text_mask
2. Inpaint 去字 → text_free_image
3. 形状检测（色块/轮廓）→ shape_mask
4. 线段检测（Hough/LSD）
5. 合并与后处理
6. 构建 IR
"""

from pathlib import Path
from typing import Optional
from dataclasses import dataclass, field
import time
import numpy as np
import cv2

from PIL import Image, ImageDraw

from snap2shapes.ir import IRDocument, Element
from snap2shapes.ir.schema import (
    Canvas, ElementType, BBox, Style, Color, StrokeStyle, FontStyle,
    create_text_element, create_rect_element, create_line_element,
)
from snap2shapes.pipeline.config import PipelineConfig
from snap2shapes.detect.ocr import OCRDetector
from snap2shapes.utils.inpaint import inpaint_region, dilate_mask
from snap2shapes.geometry import LineMergeConfig, merge_and_snap_lines, remove_duplicate_shapes


@dataclass
class PipelineResult:
    """Pipeline 执行结果"""
    ir: IRDocument
    debug_images: dict[str, Image.Image] = field(default_factory=dict)
    metrics: dict[str, float] = field(default_factory=dict)
    timing: dict[str, float] = field(default_factory=dict)
    errors: list[str] = field(default_factory=list)
    
    @property
    def success(self) -> bool:
        return len(self.errors) == 0


class Pipeline:
    """端到端处理流程"""
    
    def __init__(self, config: PipelineConfig | None = None):
        """
        Args:
            config: 流程配置，为 None 时使用默认配置
        """
        self.config = config or PipelineConfig.default()
        self._ocr_detector: Optional[OCRDetector] = None
    
    def _get_ocr_detector(self) -> OCRDetector:
        """懒加载 OCR 检测器"""
        if self._ocr_detector is None:
            self._ocr_detector = OCRDetector({
                "backend": self.config.ocr.backend,
                "languages": self.config.ocr.languages,
                "confidence_threshold": self.config.ocr.confidence_threshold,
                "mask_dilate": self.config.mask.text_mask_dilate,
            })
        return self._ocr_detector
    
    def process(self, image_path: str | Path) -> PipelineResult:
        """处理单张图片
        
        Args:
            image_path: 输入图片路径
            
        Returns:
            处理结果
        """
        timing = {}
        errors = []
        debug_images = {}
        
        print("=" * 60)
        print("[*] Snap2Shapes Pipeline")
        print("=" * 60)
        
        # 0. 加载图片
        print(f"\n[LOAD] {image_path}")
        start = time.time()
        try:
            image = Image.open(image_path).convert("RGB")
            original_size = image.size
            print(f"       Size: {image.width}x{image.height}")
        except Exception as e:
            return PipelineResult(
                ir=self._empty_ir(),
                errors=[f"Failed to load image: {e}"]
            )
        timing["load_image"] = time.time() - start
        
        # 1. 预处理（标准化尺寸）
        start = time.time()
        image, scale_info = self._preprocess(image)
        timing["preprocess"] = time.time() - start
        
        # 2. OCR 识别文字
        print("\n[STAGE 1] OCR Detection")
        start = time.time()
        text_elements, text_mask = self._detect_text(image)
        timing["ocr"] = time.time() - start
        print(f"           Found {len(text_elements)} text elements ({timing['ocr']:.2f}s)")
        if text_mask is not None:
            debug_images["text_mask"] = text_mask
        
        # 3. 文字移除 + 修复（inpaint）
        print("\n[STAGE 2] Text Inpainting")
        start = time.time()
        image_no_text = self._remove_text(image, text_mask)
        timing["inpaint"] = time.time() - start
        print(f"           Done ({timing['inpaint']:.2f}s)")
        debug_images["no_text"] = image_no_text
        
        # 4. 形状检测
        print("\n[STAGE 3] Shape Detection")
        start = time.time()
        shape_elements, shape_mask = self._detect_shapes(image_no_text)
        timing["shape_detect"] = time.time() - start
        print(f"           Found {len(shape_elements)} shapes ({timing['shape_detect']:.2f}s)")
        if shape_mask is not None:
            debug_images["shape_mask"] = shape_mask
        
        # 5. 线段检测
        print("\n[STAGE 4] Line Detection")
        start = time.time()
        image_no_shapes = self._remove_shapes(image_no_text, shape_mask)
        line_elements = self._detect_lines(image_no_shapes, text_mask, shape_mask)
        timing["line_detect"] = time.time() - start
        print(f"           Found {len(line_elements)} lines ({timing['line_detect']:.2f}s)")
        debug_images["no_shapes"] = image_no_shapes
        
        # 6. 合并与后处理
        print("\n[STAGE 5] Merge & Snap")
        start = time.time()
        all_elements = text_elements + shape_elements + line_elements
        # 先去重形状
        all_elements = remove_duplicate_shapes(all_elements)
        # 再合并线段
        all_elements = self._merge_and_snap(all_elements, shape_elements)
        timing["merge"] = time.time() - start
        print(f"           Final: {len(all_elements)} elements ({timing['merge']:.2f}s)")
        
        # 7. 构建 IR
        ir = IRDocument(
            version="2.0",
            canvas=Canvas(width=image.width, height=image.height),
            elements=all_elements
        )
        
        # 8. 计算指标
        metrics = self._compute_metrics(ir, image)
        
        print("\n" + "=" * 60)
        print("[OK] Pipeline complete!")
        print("=" * 60)
        
        return PipelineResult(
            ir=ir,
            debug_images=debug_images,
            metrics=metrics,
            timing=timing,
            errors=errors
        )
    
    def _empty_ir(self) -> IRDocument:
        """返回空 IR"""
        return IRDocument(
            version="2.0",
            canvas=Canvas(width=self.config.canvas_width, height=self.config.canvas_height),
            elements=[]
        )
    
    def _preprocess(self, image: Image.Image) -> tuple[Image.Image, dict]:
        """预处理图片（当前直接返回原图，后续可加标准化）"""
        return image, {"scale": 1.0}
    
    def _detect_text(self, image: Image.Image) -> tuple[list[Element], Optional[Image.Image]]:
        """OCR 识别文字，返回元素列表和文字遮罩"""
        try:
            detector = self._get_ocr_detector()
            elements, mask = detector.detect_with_mask(image)
            
            # 膨胀遮罩
            if mask is not None and self.config.mask.text_mask_dilate > 0:
                mask = dilate_mask(mask, self.config.mask.text_mask_dilate)
            
            return elements, mask
        except Exception as e:
            print(f"[WARN] OCR failed: {e}")
            import traceback
            traceback.print_exc()
            return [], None
    
    def _remove_text(self, image: Image.Image, text_mask: Optional[Image.Image]) -> Image.Image:
        """移除文字并修复"""
        if text_mask is None:
            return image
        
        # 检查遮罩是否有内容
        mask_array = np.array(text_mask)
        if np.sum(mask_array) == 0:
            return image
        
        try:
            return inpaint_region(image, text_mask, method="telea", radius=5)
        except Exception as e:
            print(f"[WARN] Inpaint failed: {e}")
            return image
    
    def _detect_shapes(self, image: Image.Image) -> tuple[list[Element], Optional[Image.Image]]:
        """检测形状（矩形/椭圆）
        
        策略：
        1. 先检测饱和色块区域（填充形状）
        2. 使用 Hough Circle 检测圆形/椭圆
        3. 用圆度（circularity）区分椭圆和矩形
        """
        from snap2shapes.ir.schema import create_ellipse_element
        
        img_array = np.array(image)
        img_bgr = cv2.cvtColor(img_array, cv2.COLOR_RGB2BGR)
        height, width = img_bgr.shape[:2]
        
        elements = []
        elem_id = 0
        
        # 创建形状遮罩
        shape_mask = Image.new('L', (width, height), 0)
        mask_draw = ImageDraw.Draw(shape_mask)
        
        # 转换到 HSV 空间
        hsv = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2HSV)
        saturation = hsv[:, :, 1]
        value = hsv[:, :, 2]
        
        # 检测饱和色块（填充形状）
        color_mask = (saturation > 20) & (value > 50) & (value < 250)
        color_mask = color_mask.astype(np.uint8) * 255
        
        # 闭运算填充小孔
        kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
        color_mask = cv2.morphologyEx(color_mask, cv2.MORPH_CLOSE, kernel)
        
        # 查找轮廓（使用 RETR_LIST 获取所有轮廓，包括嵌套）
        contours, _ = cv2.findContours(color_mask, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
        
        min_area = self.config.shape_detect.min_area
        
        for cnt in contours:
            area = cv2.contourArea(cnt)
            if area < min_area:
                continue
            
            perimeter = cv2.arcLength(cnt, True)
            if perimeter == 0:
                continue
            
            x, y, w, h = cv2.boundingRect(cnt)
            
            # 计算圆度 (circularity)
            # 圆 ≈ 1.0, 矩形 ≈ 0.785
            circularity = 4 * np.pi * area / (perimeter * perimeter) if perimeter > 0 else 0
            
            # 计算填充率
            rect_area = w * h
            fill_ratio = area / rect_area if rect_area > 0 else 0
            
            # 采样颜色
            roi = img_bgr[y:y+h, x:x+w]
            mask_roi = color_mask[y:y+h, x:x+w]
            if np.sum(mask_roi) > 0:
                mean_color = cv2.mean(roi, mask=mask_roi)[:3]
                hex_color = "#{:02x}{:02x}{:02x}".format(
                    int(mean_color[2]), int(mean_color[1]), int(mean_color[0])
                )
            else:
                hex_color = "#808080"
            
            # 判断形状类型
            # circularity > 0.78 且填充率高 → 椭圆
            is_ellipse = circularity > 0.78 and fill_ratio > 0.6 and len(cnt) >= 5
            
            # 判断是 node 还是 container
            is_container = (area > 50000 and fill_ratio < 0.5) or (w > width * 0.7 or h > height * 0.7)
            role = "container" if is_container else "node"
            z = 5 if is_container else 10
            
            # 创建元素
            if is_ellipse:
                elem = create_ellipse_element(
                    id=f"shape_{elem_id}",
                    x=float(x), y=float(y), w=float(w), h=float(h),
                    fill_color=hex_color if fill_ratio > 0.4 else None,
                    stroke_color=hex_color,
                    stroke_width=2,
                    confidence=min(circularity, 0.95),
                    z=z,
                    role=role,
                )
            else:
                elem = create_rect_element(
                    id=f"shape_{elem_id}",
                    x=float(x), y=float(y), w=float(w), h=float(h),
                    fill_color=hex_color if fill_ratio > 0.5 else None,
                    stroke_color=hex_color,
                    stroke_width=2,
                    confidence=min(fill_ratio + 0.3, 0.95),
                    z=z,
                    role=role,
                )
            elements.append(elem)
            elem_id += 1
            
            # 更新遮罩
            if is_ellipse:
                mask_draw.ellipse([x, y, x+w, y+h], fill=255)
            else:
                mask_draw.rectangle([x, y, x+w, y+h], fill=255)
        
        return elements, shape_mask
    
    def _remove_shapes(self, image: Image.Image, shape_mask: Optional[Image.Image]) -> Image.Image:
        """移除形状区域"""
        if shape_mask is None:
            return image
        
        mask_array = np.array(shape_mask)
        if np.sum(mask_array) == 0:
            return image
        
        try:
            # 膨胀遮罩
            if self.config.mask.shape_mask_dilate > 0:
                shape_mask = dilate_mask(shape_mask, self.config.mask.shape_mask_dilate)
            return inpaint_region(image, shape_mask, method="telea", radius=3)
        except Exception as e:
            print(f"[WARN] Shape removal failed: {e}")
            return image
    
    def _detect_lines(self, image: Image.Image, text_mask, shape_mask) -> list[Element]:
        """检测线段"""
        img_array = np.array(image)
        gray = cv2.cvtColor(img_array, cv2.COLOR_RGB2GRAY)
        
        elements = []
        elem_id = 0
        
        # 边缘检测
        edges = cv2.Canny(gray, 50, 150, apertureSize=3)
        
        # 使用概率霍夫变换检测线段
        min_length = self.config.line_detect.min_length
        lines = cv2.HoughLinesP(
            edges,
            rho=1,
            theta=np.pi / 180,
            threshold=50,
            minLineLength=min_length,
            maxLineGap=10
        )
        
        if lines is None:
            return []
        
        # 合并遮罩用于过滤
        combined_mask = None
        if text_mask is not None or shape_mask is not None:
            w, h = image.size
            combined_mask = np.zeros((h, w), dtype=np.uint8)
            if text_mask is not None:
                combined_mask = np.maximum(combined_mask, np.array(text_mask))
            if shape_mask is not None:
                combined_mask = np.maximum(combined_mask, np.array(shape_mask))
        
        for line in lines:
            x1, y1, x2, y2 = line[0]
            
            # 计算长度
            length = np.sqrt((x2 - x1) ** 2 + (y2 - y1) ** 2)
            if length < min_length:
                continue
            
            # 检查是否在遮罩区域内（如果线段大部分在遮罩内，跳过）
            if combined_mask is not None:
                # 采样线段上的点
                num_samples = max(int(length / 5), 2)
                inside_count = 0
                for i in range(num_samples):
                    t = i / (num_samples - 1)
                    px = int(x1 + t * (x2 - x1))
                    py = int(y1 + t * (y2 - y1))
                    px = max(0, min(px, combined_mask.shape[1] - 1))
                    py = max(0, min(py, combined_mask.shape[0] - 1))
                    if combined_mask[py, px] > 0:
                        inside_count += 1
                
                # 如果超过 70% 在遮罩内，跳过
                if inside_count / num_samples > 0.7:
                    continue
            
            elem = create_line_element(
                id=f"line_{elem_id}",
                points=[(float(x1), float(y1)), (float(x2), float(y2))],
                stroke_color="#000000",
                stroke_width=2,
                confidence=0.7,
                z=20,
            )
            elements.append(elem)
            elem_id += 1
        
        return elements
    
    def _merge_and_snap(self, elements: list[Element], shapes: list[Element]) -> list[Element]:
        """合并线段、端点吸附
        
        步骤：
        1. 去除重复线段
        2. 共线线段合并
        3. 端点吸附到形状边界
        """
        config = LineMergeConfig(
            duplicate_distance=self.config.merge.collinear_distance_threshold,
            collinear_angle=self.config.merge.collinear_angle_threshold,
            collinear_gap=self.config.merge.collinear_distance_threshold,
            snap_distance=self.config.merge.snap_distance,
        )
        return merge_and_snap_lines(elements, config)
    
    def _compute_metrics(self, ir: IRDocument, image: Image.Image) -> dict:
        """计算评估指标"""
        elements = ir.elements
        
        shape_count = sum(1 for e in elements if e.type.value in ["rect", "roundRect", "ellipse"])
        text_count = sum(1 for e in elements if e.type.value == "text")
        line_count = sum(1 for e in elements if e.type.value in ["line", "arrow"])
        container_count = sum(1 for e in elements if getattr(e, "role", None) == "container")
        node_count = sum(1 for e in elements if getattr(e, "role", None) == "node")
        
        return {
            "element_count": len(elements),
            "shape_count": shape_count,
            "text_count": text_count,
            "line_count": line_count,
            "container_count": container_count,
            "node_count": node_count,
        }
    
    def save_results(self, result: PipelineResult, output_dir: str | Path, base_name: str):
        """保存处理结果
        
        Args:
            result: Pipeline 执行结果
            output_dir: 输出目录
            base_name: 文件基础名（不含扩展名）
        """
        from snap2shapes.render.debug import DebugRenderer
        from snap2shapes.render.ppt import PPTRenderer
        import json
        
        output_dir = Path(output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)
        
        # 保存 IR JSON
        if self.config.output.save_ir:
            ir_path = output_dir / f"{base_name}_ir.json"
            with open(ir_path, "w", encoding="utf-8") as f:
                f.write(result.ir.model_dump_json(indent=2))
            print(f"[SAVE] IR: {ir_path}")
        
        # 渲染 Debug 图
        if self.config.output.render_debug:
            debug_renderer = DebugRenderer(result.ir, show_confidence=True)
            debug_img = debug_renderer.render()
            debug_path = output_dir / f"{base_name}_debug.png"
            debug_img.save(debug_path)
            print(f"[SAVE] Debug: {debug_path}")
        
        # 渲染 PPT
        if self.config.output.render_ppt:
            ppt_renderer = PPTRenderer(result.ir)
            ppt_renderer.render()
            ppt_path = output_dir / f"{base_name}.pptx"
            ppt_renderer.save(ppt_path)
        
        # 保存指标
        if self.config.output.save_metrics:
            metrics_path = output_dir / f"{base_name}_metrics.json"
            with open(metrics_path, "w", encoding="utf-8") as f:
                json.dump({
                    "metrics": result.metrics,
                    "timing": result.timing,
                    "errors": result.errors,
                    "config": self.config.model_dump(),
                }, f, indent=2, ensure_ascii=False)
            print(f"[SAVE] Metrics: {metrics_path}")
        
        # 保存中间调试图
        if self.config.debug_mode:
            for name, img in result.debug_images.items():
                if img is not None:
                    debug_path = output_dir / f"{base_name}_{name}.png"
                    img.save(debug_path)
                    print(f"[SAVE] Debug image: {debug_path}")

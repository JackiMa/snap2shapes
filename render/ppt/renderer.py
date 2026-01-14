"""
PPT Renderer - 将 IR 渲染为 PowerPoint 文件

使用 python-pptx 库生成可编辑的 PPT 文件
"""

from pathlib import Path
from typing import Optional
import io

from pptx import Presentation
from pptx.util import Pt
from pptx.enum.shapes import MSO_SHAPE, MSO_CONNECTOR
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.dml.color import RGBColor
from pptx.oxml import parse_xml

from snap2shapes.ir import IRDocument, Element
from snap2shapes.ir.schema import ElementType
from snap2shapes.render.base import BaseRenderer


# ============================================================
# 标准 PPT 尺寸 (16:9)
# ============================================================
STANDARD_PPT_WIDTH = 12801600   # EMU
STANDARD_PPT_HEIGHT = 7200900   # EMU


# ============================================================
# 工具函数
# ============================================================

def hex_to_rgb(hex_color: str) -> RGBColor:
    """将 #RRGGBB 转换为 RGBColor"""
    hex_color = hex_color.lstrip('#')
    if len(hex_color) != 6:
        return RGBColor(0, 0, 0)
    r = int(hex_color[0:2], 16)
    g = int(hex_color[2:4], 16)
    b = int(hex_color[4:6], 16)
    return RGBColor(r, g, b)


def px_to_emu(px: float, dpi: float = 96) -> int:
    """像素转 EMU"""
    return int(px * 9525)


# ============================================================
# PPT 渲染器
# ============================================================

class PPTRenderer(BaseRenderer):
    """PowerPoint 渲染器"""
    
    def __init__(self, ir: IRDocument, scale_to_standard: bool = True):
        super().__init__(ir)
        self.prs: Optional[Presentation] = None
        self.slide = None
        self.scale_to_standard = scale_to_standard
        self.scale_factor = 1.0
        
    def render(self) -> Presentation:
        """渲染 IR 到 PowerPoint"""
        self.prs = Presentation()
        
        # 计算缩放因子
        original_width_emu = px_to_emu(self.ir.canvas.width)
        original_height_emu = px_to_emu(self.ir.canvas.height)
        
        if self.scale_to_standard:
            scale_w = STANDARD_PPT_WIDTH / original_width_emu
            scale_h = STANDARD_PPT_HEIGHT / original_height_emu
            self.scale_factor = min(scale_w, scale_h)
            
            self.prs.slide_width = STANDARD_PPT_WIDTH
            self.prs.slide_height = STANDARD_PPT_HEIGHT
            
            print(f"[PPT] Canvas: {self.ir.canvas.width}x{self.ir.canvas.height} px")
            print(f"[PPT] Scale factor: {self.scale_factor:.3f}")
        else:
            self.prs.slide_width = original_width_emu
            self.prs.slide_height = original_height_emu
            self.scale_factor = 1.0
        
        blank_layout = self.prs.slide_layouts[6]
        self.slide = self.prs.slides.add_slide(blank_layout)
        
        for element in self.sorted_elements():
            self._render_element(element)
        
        return self.prs
    
    def _scale_px(self, px: float) -> int:
        """缩放像素值并转换为 EMU"""
        return int(px * 9525 * self.scale_factor)
    
    def _scale_pt(self, px_size: float) -> float:
        """缩放像素字号到 Pt"""
        pt_size = px_size / 1.333
        scaled_pt = pt_size * self.scale_factor
        return max(scaled_pt, 8)
    
    def _render_element(self, element: Element):
        """渲染单个元素"""
        if element.type == ElementType.TEXT:
            self._render_text(element)
        elif element.type == ElementType.RECT:
            self._render_rect(element)
        elif element.type == ElementType.ROUND_RECT:
            self._render_round_rect(element)
        elif element.type == ElementType.ELLIPSE:
            self._render_ellipse(element)
        elif element.type == ElementType.LINE:
            self._render_line(element)
        elif element.type == ElementType.ARROW:
            self._render_arrow(element)
        else:
            print(f"[WARN] Unsupported element type: {element.type}")
    
    def _render_text(self, element: Element):
        """渲染文本框"""
        bbox = element.bbox
        left = self._scale_px(bbox.x)
        top = self._scale_px(bbox.y)
        width = self._scale_px(bbox.w)
        height = int(self._scale_px(bbox.h) * 1.2)
        
        textbox = self.slide.shapes.add_textbox(left, top, width, height)
        tf = textbox.text_frame
        tf.word_wrap = False
        tf.auto_size = None
        tf.anchor = MSO_ANCHOR.MIDDLE
        
        p = tf.paragraphs[0]
        
        font_size = 24
        font_color = "#000000"
        is_bold = False
        is_italic = False
        align = "left"
        
        if element.style and element.style.font:
            font = element.style.font
            if font.size:
                font_size = self._scale_pt(font.size)
            if font.color:
                font_color = font.color
            is_bold = font.bold
            is_italic = font.italic
            align = font.align or "left"
        
        if align == "center":
            p.alignment = PP_ALIGN.CENTER
        elif align == "right":
            p.alignment = PP_ALIGN.RIGHT
        else:
            p.alignment = PP_ALIGN.LEFT
        
        run = p.add_run()
        run.text = element.text or ""
        
        run.font.size = Pt(font_size)
        run.font.color.rgb = hex_to_rgb(font_color)
        run.font.bold = is_bold
        run.font.italic = is_italic
        run.font.name = "Microsoft YaHei"
        
        textbox.fill.background()
        textbox.line.fill.background()
    
    def _render_rect(self, element: Element):
        """渲染矩形"""
        bbox = element.bbox
        left = self._scale_px(bbox.x)
        top = self._scale_px(bbox.y)
        width = self._scale_px(bbox.w)
        height = self._scale_px(bbox.h)
        
        shape = self.slide.shapes.add_shape(
            MSO_SHAPE.RECTANGLE,
            left, top, width, height
        )
        
        self._apply_shape_style(shape, element)
    
    def _render_round_rect(self, element: Element):
        """渲染圆角矩形"""
        bbox = element.bbox
        left = self._scale_px(bbox.x)
        top = self._scale_px(bbox.y)
        width = self._scale_px(bbox.w)
        height = self._scale_px(bbox.h)
        
        shape = self.slide.shapes.add_shape(
            MSO_SHAPE.ROUNDED_RECTANGLE,
            left, top, width, height
        )
        
        self._apply_shape_style(shape, element)
    
    def _render_ellipse(self, element: Element):
        """渲染椭圆/圆形"""
        bbox = element.bbox
        left = self._scale_px(bbox.x)
        top = self._scale_px(bbox.y)
        width = self._scale_px(bbox.w)
        height = self._scale_px(bbox.h)
        
        shape = self.slide.shapes.add_shape(
            MSO_SHAPE.OVAL,
            left, top, width, height
        )
        
        self._apply_shape_style(shape, element)
    
    def _render_line(self, element: Element):
        """渲染直线/折线"""
        if not element.points or len(element.points) < 2:
            bbox = element.bbox
            x1, y1 = bbox.x, bbox.y
            x2, y2 = bbox.x + bbox.w, bbox.y + bbox.h
            points = [(x1, y1), (x2, y2)]
        else:
            points = [(p.x, p.y) for p in element.points]
        
        stroke_color = "#800080"
        stroke_width = 2
        if element.style and element.style.stroke:
            stroke_color = element.style.stroke.color
            stroke_width = element.style.stroke.width
        
        scaled_stroke_width = max(stroke_width * self.scale_factor, 1)
        
        for i in range(len(points) - 1):
            x1, y1 = points[i]
            x2, y2 = points[i + 1]
            
            try:
                connector = self.slide.shapes.add_connector(
                    MSO_CONNECTOR.STRAIGHT,
                    self._scale_px(x1), self._scale_px(y1),
                    self._scale_px(x2), self._scale_px(y2)
                )
                connector.line.color.rgb = hex_to_rgb(stroke_color)
                connector.line.width = Pt(scaled_stroke_width)
            except Exception as e:
                print(f"[WARN] Line segment failed: {e}")
    
    def _render_arrow(self, element: Element):
        """渲染箭头"""
        if not element.points or len(element.points) < 2:
            bbox = element.bbox
            x1, y1 = bbox.x, bbox.y
            x2, y2 = bbox.x + bbox.w, bbox.y + bbox.h
        else:
            x1, y1 = element.points[0].x, element.points[0].y
            x2, y2 = element.points[-1].x, element.points[-1].y
        
        stroke_color = "#000000"
        stroke_width = 2
        if element.style and element.style.stroke:
            stroke_color = element.style.stroke.color
            stroke_width = element.style.stroke.width
        
        scaled_stroke_width = max(stroke_width * self.scale_factor, 1)
        
        try:
            connector = self.slide.shapes.add_connector(
                MSO_CONNECTOR.STRAIGHT,
                self._scale_px(x1), self._scale_px(y1),
                self._scale_px(x2), self._scale_px(y2)
            )
            connector.line.color.rgb = hex_to_rgb(stroke_color)
            connector.line.width = Pt(scaled_stroke_width)
            
            line = connector.line
            line._ln.append(parse_xml(
                '<a:tailEnd type="triangle" xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"/>'
            ))
        except Exception as e:
            print(f"[WARN] Arrow rendering failed: {e}")
    
    def _apply_shape_style(self, shape, element: Element):
        """应用形状样式"""
        if not element.style:
            return
        
        if element.style.fill:
            fill_color = element.style.fill.color
            shape.fill.solid()
            shape.fill.fore_color.rgb = hex_to_rgb(fill_color)
        else:
            shape.fill.background()
        
        if element.style.stroke:
            stroke = element.style.stroke
            shape.line.color.rgb = hex_to_rgb(stroke.color)
            scaled_width = stroke.width * self.scale_factor
            shape.line.width = Pt(max(scaled_width, 0.5))
        else:
            shape.line.fill.background()
    
    def save(self, output_path: str | Path) -> Path:
        """保存 PPT 文件"""
        if self.prs is None:
            raise RuntimeError("Must call render() before save()")
        
        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        self.prs.save(str(output_path))
        print(f"[SAVE] PPT saved to: {output_path}")
        return output_path
    
    def to_bytes(self) -> bytes:
        """返回 PPT 文件的字节内容"""
        if self.prs is None:
            raise RuntimeError("Must call render() before to_bytes()")
        
        buffer = io.BytesIO()
        self.prs.save(buffer)
        return buffer.getvalue()


# ============================================================
# 便捷函数
# ============================================================

def render_ir_to_pptx(ir: IRDocument, output_path: str | Path, scale_to_standard: bool = True) -> Path:
    """将 IR 渲染为 PPT 文件"""
    renderer = PPTRenderer(ir, scale_to_standard=scale_to_standard)
    renderer.render()
    return renderer.save(output_path)


def render_ir_to_pptx_bytes(ir: IRDocument, scale_to_standard: bool = True) -> bytes:
    """将 IR 渲染为 PPT 字节内容"""
    renderer = PPTRenderer(ir, scale_to_standard=scale_to_standard)
    renderer.render()
    return renderer.to_bytes()


# ============================================================
# 测试
# ============================================================

if __name__ == "__main__":
    import sys
    import json
    
    if len(sys.argv) > 1:
        ir_path = sys.argv[1]
        output_path = sys.argv[2] if len(sys.argv) > 2 else "output/test.pptx"
        
        with open(ir_path, "r", encoding="utf-8") as f:
            data = json.load(f)
        
        ir = IRDocument(**data)
        render_ir_to_pptx(ir, output_path)
        print(f"Elements rendered: {len(ir.elements)}")
    else:
        from snap2shapes.ir.schema import create_sample_ir
        
        ir = create_sample_ir()
        render_ir_to_pptx(ir, "output/sample.pptx")
        print(f"Sample PPT created with {len(ir.elements)} elements")

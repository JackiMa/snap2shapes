"""
Debug Renderer - PIL 仿真渲染器

将 IR 渲染成图片，用于快速调试和验证。
可以和原图叠加对比，验证识别效果。
"""

import math
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

from snap2shapes.ir import IRDocument, Element
from snap2shapes.ir.schema import ElementType, Color
from snap2shapes.render.base import BaseRenderer


# ============================================================
# 颜色处理
# ============================================================

def parse_color(color_str: str, opacity: float = 1.0) -> tuple:
    """解析颜色字符串为RGBA元组"""
    color_str = color_str.lstrip('#')
    if len(color_str) == 6:
        r, g, b = int(color_str[0:2], 16), int(color_str[2:4], 16), int(color_str[4:6], 16)
    elif len(color_str) == 3:
        r, g, b = int(color_str[0]*2, 16), int(color_str[1]*2, 16), int(color_str[2]*2, 16)
    else:
        r, g, b = 0, 0, 0
    a = int(opacity * 255)
    return (r, g, b, a)


def get_fill_color(element: Element) -> tuple | None:
    """获取填充颜色"""
    if element.style.fill:
        return parse_color(element.style.fill.color, element.style.fill.opacity)
    return None


def get_stroke_color(element: Element) -> tuple:
    """获取描边颜色"""
    if element.style.stroke:
        return parse_color(element.style.stroke.color, element.style.stroke.opacity)
    return (0, 0, 0, 255)


def get_stroke_width(element: Element) -> float:
    """获取描边宽度"""
    if element.style.stroke:
        return element.style.stroke.width
    return 1.0


# ============================================================
# 字体处理
# ============================================================

# 中文字体候选列表（按优先级）
CHINESE_FONTS = [
    "C:/Windows/Fonts/msyh.ttc",      # 微软雅黑
    "C:/Windows/Fonts/simhei.ttf",    # 黑体
    "C:/Windows/Fonts/simsun.ttc",    # 宋体
    "msyh.ttc",
    "simhei.ttf",
    "/usr/share/fonts/truetype/droid/DroidSansFallbackFull.ttf",  # Linux
    "/System/Library/Fonts/PingFang.ttc",  # macOS
]


def get_chinese_font(size: int) -> ImageFont.FreeTypeFont:
    """获取支持中文的字体"""
    for font_path in CHINESE_FONTS:
        try:
            return ImageFont.truetype(font_path, size)
        except (OSError, IOError):
            continue
    # 最后尝试 arial
    try:
        return ImageFont.truetype("arial.ttf", size)
    except:
        return ImageFont.load_default()


# ============================================================
# 渲染函数
# ============================================================

def render_text(draw: ImageDraw.ImageDraw, element: Element, fonts: dict):
    """渲染文本元素"""
    if not element.text:
        return
    
    bbox = element.bbox
    font_style = element.style.font
    
    # 获取字体
    font_size = int(font_style.size) if font_style else 14
    font = fonts.get(font_size)
    if not font:
        font = get_chinese_font(font_size)
        fonts[font_size] = font
    
    # 颜色
    color = font_style.color if font_style else "#000000"
    text_color = parse_color(color)[:3]  # RGB only for text
    
    # 计算文本位置（简单居中）
    text_bbox = draw.textbbox((0, 0), element.text, font=font)
    text_w = text_bbox[2] - text_bbox[0]
    text_h = text_bbox[3] - text_bbox[1]
    
    align = font_style.align if font_style else "left"
    if align == "center":
        x = bbox.x + (bbox.w - text_w) / 2
    elif align == "right":
        x = bbox.x + bbox.w - text_w
    else:
        x = bbox.x
    
    y = bbox.y + (bbox.h - text_h) / 2
    
    draw.text((x, y), element.text, fill=text_color, font=font)


def render_rect(draw: ImageDraw.ImageDraw, element: Element):
    """渲染矩形"""
    bbox = element.bbox
    coords = [bbox.x, bbox.y, bbox.x + bbox.w, bbox.y + bbox.h]
    
    fill = get_fill_color(element)
    stroke = get_stroke_color(element)
    width = int(get_stroke_width(element))
    
    # 圆角矩形
    corner_radius = element.style.cornerRadius if element.style.cornerRadius else 0
    
    if corner_radius > 0 and element.type == ElementType.ROUND_RECT:
        draw.rounded_rectangle(coords, radius=corner_radius, fill=fill, outline=stroke, width=width)
    else:
        draw.rectangle(coords, fill=fill, outline=stroke, width=width)


def render_ellipse(draw: ImageDraw.ImageDraw, element: Element):
    """渲染椭圆"""
    bbox = element.bbox
    coords = [bbox.x, bbox.y, bbox.x + bbox.w, bbox.y + bbox.h]
    
    fill = get_fill_color(element)
    stroke = get_stroke_color(element)
    width = int(get_stroke_width(element))
    
    draw.ellipse(coords, fill=fill, outline=stroke, width=width)


def render_line(draw: ImageDraw.ImageDraw, element: Element):
    """渲染直线或折线（polyline）"""
    stroke = get_stroke_color(element)
    width = int(get_stroke_width(element))
    
    if element.points and len(element.points) >= 2:
        # 多点 polyline
        points = [(p.x, p.y) for p in element.points]
        
        if len(points) == 2:
            # 普通直线
            draw.line(points, fill=stroke, width=width)
        else:
            # 多点折线/曲线
            for i in range(len(points) - 1):
                draw.line([points[i], points[i+1]], fill=stroke, width=width)
    else:
        # 从 bbox 推断
        bbox = element.bbox
        x1, y1 = bbox.x, bbox.y + bbox.h / 2
        x2, y2 = bbox.x + bbox.w, bbox.y + bbox.h / 2
        draw.line([(x1, y1), (x2, y2)], fill=stroke, width=width)


def render_arrow(draw: ImageDraw.ImageDraw, element: Element):
    """渲染箭头（线+三角形）"""
    if element.points and len(element.points) >= 2:
        x1, y1 = element.points[0].x, element.points[0].y
        x2, y2 = element.points[1].x, element.points[1].y
    else:
        bbox = element.bbox
        x1, y1 = bbox.x, bbox.y + bbox.h / 2
        x2, y2 = bbox.x + bbox.w, bbox.y + bbox.h / 2
    
    stroke = get_stroke_color(element)
    width = int(get_stroke_width(element))
    
    # 画线
    draw.line([(x1, y1), (x2, y2)], fill=stroke, width=width)
    
    # 画箭头
    arrow_style = element.style.arrow
    arrow_size = max(10, width * 4)
    
    if arrow_style and arrow_style.end == "triangle":
        draw_arrow_head(draw, x1, y1, x2, y2, arrow_size, stroke)
    
    if arrow_style and arrow_style.start == "triangle":
        draw_arrow_head(draw, x2, y2, x1, y1, arrow_size, stroke)


def draw_arrow_head(draw: ImageDraw.ImageDraw, x1: float, y1: float, x2: float, y2: float, size: float, color: tuple):
    """在(x2, y2)处画箭头头部"""
    angle = math.atan2(y2 - y1, x2 - x1)
    
    # 箭头两翼的角度
    angle1 = angle + math.pi * 5 / 6
    angle2 = angle - math.pi * 5 / 6
    
    # 箭头顶点
    p1 = (x2 + size * math.cos(angle1), y2 + size * math.sin(angle1))
    p2 = (x2 + size * math.cos(angle2), y2 + size * math.sin(angle2))
    
    draw.polygon([(x2, y2), p1, p2], fill=color)


def render_element(draw: ImageDraw.ImageDraw, element: Element, fonts: dict):
    """渲染单个元素"""
    if element.type == ElementType.TEXT:
        render_text(draw, element, fonts)
    elif element.type in (ElementType.RECT, ElementType.ROUND_RECT):
        render_rect(draw, element)
    elif element.type == ElementType.ELLIPSE:
        render_ellipse(draw, element)
    elif element.type == ElementType.LINE:
        render_line(draw, element)
    elif element.type == ElementType.ARROW:
        render_arrow(draw, element)
    # IMAGE_CROP 暂不处理


# ============================================================
# 渲染器类
# ============================================================

class DebugRenderer(BaseRenderer):
    """Debug 渲染器"""
    
    def __init__(
        self,
        ir: IRDocument,
        background_color: str = "#FFFFFF",
        show_confidence: bool = False,
        low_confidence_threshold: float = 0.7
    ):
        super().__init__(ir)
        self.background_color = background_color
        self.show_confidence = show_confidence
        self.low_confidence_threshold = low_confidence_threshold
        self._result: Image.Image | None = None
    
    def render(self) -> Image.Image:
        """渲染 IR 到 PIL Image"""
        # 创建画布
        width = int(self.ir.canvas.width)
        height = int(self.ir.canvas.height)
        img = Image.new('RGBA', (width, height), parse_color(self.background_color))
        draw = ImageDraw.Draw(img)
        
        # 字体缓存
        fonts = {}
        
        # 按 z-order 排序渲染
        for element in self.sorted_elements():
            # 低置信度标记
            if self.show_confidence and element.confidence < self.low_confidence_threshold:
                bbox = element.bbox
                draw.rectangle(
                    [bbox.x - 2, bbox.y - 2, bbox.x + bbox.w + 2, bbox.y + bbox.h + 2],
                    outline=(255, 200, 0, 200),
                    width=2
                )
            
            render_element(draw, element, fonts)
        
        self._result = img
        return img
    
    def save(self, output_path: str | Path) -> Path:
        """保存渲染结果"""
        if self._result is None:
            self.render()
        
        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        self._result.save(output_path)
        print(f"[DEBUG] Saved to: {output_path}")
        return output_path


# ============================================================
# 便捷函数
# ============================================================

def render_ir(
    ir: IRDocument,
    background_color: str = "#FFFFFF",
    show_confidence: bool = False,
    low_confidence_threshold: float = 0.7
) -> Image.Image:
    """将 IR 渲染成图片（便捷函数）"""
    renderer = DebugRenderer(
        ir,
        background_color=background_color,
        show_confidence=show_confidence,
        low_confidence_threshold=low_confidence_threshold
    )
    return renderer.render()


def render_comparison(
    ir: IRDocument,
    original_image_path: str | Path,
    opacity: float = 0.5
) -> Image.Image:
    """渲染 IR 并与原图叠加对比"""
    ir_img = render_ir(ir, background_color="#FFFFFF")
    
    original = Image.open(original_image_path).convert('RGBA')
    
    if original.size != ir_img.size:
        original = original.resize(ir_img.size, Image.Resampling.LANCZOS)
    
    ir_img_with_alpha = ir_img.copy()
    ir_img_with_alpha.putalpha(int(255 * opacity))
    
    result = Image.alpha_composite(original, ir_img_with_alpha)
    return result


def render_side_by_side(
    ir: IRDocument,
    original_image_path: str | Path | None = None,
    gap: int = 20
) -> Image.Image:
    """渲染原图和 IR 并排显示"""
    ir_img = render_ir(ir, background_color="#F5F5F5")
    
    if original_image_path:
        original = Image.open(original_image_path).convert('RGBA')
        if original.size != ir_img.size:
            original = original.resize(ir_img.size, Image.Resampling.LANCZOS)
        
        total_width = original.width + gap + ir_img.width
        result = Image.new('RGBA', (total_width, max(original.height, ir_img.height)), (240, 240, 240, 255))
        result.paste(original, (0, 0))
        result.paste(ir_img, (original.width + gap, 0))
        
        draw = ImageDraw.Draw(result)
        try:
            font = ImageFont.truetype("arial.ttf", 16)
        except:
            font = ImageFont.load_default()
        draw.text((10, 10), "Original", fill=(100, 100, 100), font=font)
        draw.text((original.width + gap + 10, 10), "Reconstructed", fill=(100, 100, 100), font=font)
        
        return result
    else:
        return ir_img


def save_render(ir: IRDocument, output_path: str | Path, **kwargs):
    """渲染并保存到文件"""
    img = render_ir(ir, **kwargs)
    Path(output_path).parent.mkdir(parents=True, exist_ok=True)
    img.save(output_path)
    print(f"Saved: {output_path}")


# ============================================================
# 命令行测试
# ============================================================

if __name__ == "__main__":
    from snap2shapes.ir.schema import create_sample_ir
    
    print("=" * 60)
    print("[*] Debug Renderer Test")
    print("=" * 60)
    
    sample_ir = create_sample_ir()
    print(f"\nCanvas: {sample_ir.canvas.width} x {sample_ir.canvas.height}")
    print(f"Elements: {len(sample_ir.elements)}")
    
    renderer = DebugRenderer(sample_ir, show_confidence=True)
    img = renderer.render()
    
    output_path = Path("output")
    output_path.mkdir(exist_ok=True)
    
    renderer.save(output_path / "debug_render_test.png")
    
    with open(output_path / "debug_render_test.json", "w", encoding="utf-8") as f:
        f.write(sample_ir.model_dump_json(indent=2))
    print(f"[OK] Saved IR to: {output_path / 'debug_render_test.json'}")

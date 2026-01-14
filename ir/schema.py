"""
IR Schema - 中间表示规范

定义截图重建的统一数据格式，所有渲染器都基于这个格式工作。
"""

from typing import Optional, Literal
from pydantic import BaseModel, Field
from enum import Enum


# ============================================================
# 基础类型
# ============================================================

class ElementType(str, Enum):
    """支持的元素类型"""
    TEXT = "text"
    RECT = "rect"
    ROUND_RECT = "roundRect"
    ELLIPSE = "ellipse"
    LINE = "line"
    ARROW = "arrow"
    IMAGE_CROP = "imageCrop"


class BBox(BaseModel):
    """边界框"""
    x: float = Field(..., description="左上角x坐标")
    y: float = Field(..., description="左上角y坐标")
    w: float = Field(..., description="宽度")
    h: float = Field(..., description="高度")


class Color(BaseModel):
    """颜色"""
    color: str = Field(..., description="颜色值，如 #RRGGBB")
    opacity: float = Field(default=1.0, ge=0.0, le=1.0, description="透明度 0-1")


class StrokeStyle(BaseModel):
    """描边样式"""
    color: str = Field(default="#000000", description="描边颜色")
    width: float = Field(default=1.0, description="描边宽度(px)")
    opacity: float = Field(default=1.0, ge=0.0, le=1.0)


class FontStyle(BaseModel):
    """字体样式"""
    family: Optional[str] = Field(default=None, description="字体族")
    size: float = Field(default=14, description="字号(px)")
    color: str = Field(default="#000000", description="字体颜色")
    bold: bool = Field(default=False)
    italic: bool = Field(default=False)
    align: Literal["left", "center", "right"] = Field(default="left")


class ArrowStyle(BaseModel):
    """箭头样式"""
    start: Literal["none", "triangle"] = Field(default="none")
    end: Literal["none", "triangle"] = Field(default="none")


class Style(BaseModel):
    """元素样式（统一别名）"""
    fill: Optional[Color] = Field(default=None, description="填充")
    stroke: Optional[StrokeStyle] = Field(default=None, description="描边")
    font: Optional[FontStyle] = Field(default=None, description="字体(text专用)")
    arrow: Optional[ArrowStyle] = Field(default=None, description="箭头样式(line/arrow专用)")
    cornerRadius: Optional[float] = Field(default=None, description="圆角半径(roundRect专用)")


# 保持向后兼容的别名
ElementStyle = Style


class Point(BaseModel):
    """坐标点"""
    x: float
    y: float


# ============================================================
# 元素定义
# ============================================================

class Element(BaseModel):
    """通用元素"""
    id: str = Field(..., description="唯一标识")
    type: ElementType = Field(..., description="元素类型")
    role: Optional[Literal["container", "node"]] = Field(
        default=None,
        description="元素语义角色：container(容器/分区/外框) 或 node(节点/内容块)。可选，用于层级/渲染策略与后处理。",
    )
    bbox: BBox = Field(..., description="边界框")
    rotation: float = Field(default=0, description="旋转角度(度)")
    z: int = Field(default=0, description="层级，越大越靠上")
    style: Style = Field(default_factory=Style)
    text: Optional[str] = Field(default=None, description="文本内容(text专用)")
    points: Optional[list[Point]] = Field(default=None, description="折线点(polyline专用)")
    confidence: float = Field(default=1.0, ge=0.0, le=1.0, description="置信度")


# ============================================================
# 画布和完整IR
# ============================================================

class Canvas(BaseModel):
    """画布信息"""
    width: float
    height: float


class SourceInfo(BaseModel):
    """原始图片信息"""
    original_width: int
    original_height: int
    processed_width: int
    processed_height: int
    scale_factor: float


class ModelInfo(BaseModel):
    """模型信息"""
    vendor: str = "local"
    name: str = "detector"
    prompt_version: str = "0.1"


class IRDocument(BaseModel):
    """完整的IR文档"""
    version: str = Field(default="2.0", description="IR版本")
    canvas: Canvas = Field(..., description="画布尺寸")
    source: Optional[SourceInfo] = Field(default=None, description="原图信息")
    model: Optional[ModelInfo] = Field(default=None, description="使用的模型")
    elements: list[Element] = Field(default_factory=list, description="所有元素")
    

# ============================================================
# 辅助函数
# ============================================================

def create_text_element(
    id: str,
    x: float, y: float, w: float, h: float,
    text: str,
    font_size: float = 14,
    font_color: str = "#000000",
    confidence: float = 1.0,
    z: int = 30,
    role: Optional[Literal["container", "node"]] = None,
) -> Element:
    """创建文本元素的便捷函数"""
    return Element(
        id=id,
        type=ElementType.TEXT,
        role=role,
        bbox=BBox(x=x, y=y, w=w, h=h),
        text=text,
        style=Style(
            font=FontStyle(size=font_size, color=font_color)
        ),
        confidence=confidence,
        z=z
    )


def create_rect_element(
    id: str,
    x: float, y: float, w: float, h: float,
    fill_color: Optional[str] = "#FFFFFF",
    stroke_color: str = "#000000",
    stroke_width: float = 2,
    confidence: float = 1.0,
    z: int = 10,
    role: Optional[Literal["container", "node"]] = None,
    round_rect: bool = False,
    corner_radius: float = 0,
) -> Element:
    """创建矩形元素的便捷函数"""
    return Element(
        id=id,
        type=ElementType.ROUND_RECT if round_rect else ElementType.RECT,
        role=role,
        bbox=BBox(x=x, y=y, w=w, h=h),
        style=Style(
            fill=Color(color=fill_color) if fill_color else None,
            stroke=StrokeStyle(color=stroke_color, width=stroke_width),
            cornerRadius=corner_radius if round_rect else None
        ),
        confidence=confidence,
        z=z
    )


def create_line_element(
    id: str,
    points: list[tuple[float, float]],
    stroke_color: str = "#000000",
    stroke_width: float = 2,
    confidence: float = 1.0,
    z: int = 20,
) -> Element:
    """创建线段/折线元素的便捷函数"""
    point_objs = [Point(x=x, y=y) for x, y in points]
    
    # 计算 bbox
    xs = [p[0] for p in points]
    ys = [p[1] for p in points]
    min_x, max_x = min(xs), max(xs)
    min_y, max_y = min(ys), max(ys)
    
    return Element(
        id=id,
        type=ElementType.LINE,
        bbox=BBox(x=min_x, y=min_y, w=max(max_x - min_x, 1), h=max(max_y - min_y, 1)),
        points=point_objs,
        style=Style(
            stroke=StrokeStyle(color=stroke_color, width=stroke_width)
        ),
        confidence=confidence,
        z=z
    )


def create_arrow_element(
    id: str,
    x1: float, y1: float, x2: float, y2: float,
    stroke_color: str = "#000000",
    stroke_width: float = 2,
    has_start_arrow: bool = False,
    has_end_arrow: bool = True,
    confidence: float = 1.0,
    z: int = 20,
    role: Optional[Literal["container", "node"]] = None,
) -> Element:
    """创建箭头元素的便捷函数"""
    # 用bbox表示线段范围
    min_x, max_x = min(x1, x2), max(x1, x2)
    min_y, max_y = min(y1, y2), max(y1, y2)
    
    return Element(
        id=id,
        type=ElementType.ARROW,
        role=role,
        bbox=BBox(x=min_x, y=min_y, w=max(max_x - min_x, 1), h=max(max_y - min_y, 1)),
        points=[Point(x=x1, y=y1), Point(x=x2, y=y2)],
        style=Style(
            stroke=StrokeStyle(color=stroke_color, width=stroke_width),
            arrow=ArrowStyle(
                start="triangle" if has_start_arrow else "none",
                end="triangle" if has_end_arrow else "none"
            )
        ),
        confidence=confidence,
        z=z
    )


def create_ellipse_element(
    id: str,
    x: float, y: float, w: float, h: float,
    fill_color: Optional[str] = "#FFFFFF",
    stroke_color: str = "#000000",
    stroke_width: float = 2,
    confidence: float = 1.0,
    z: int = 10,
    role: Optional[Literal["container", "node"]] = None,
) -> Element:
    """创建椭圆/圆形元素的便捷函数"""
    return Element(
        id=id,
        type=ElementType.ELLIPSE,
        role=role,
        bbox=BBox(x=x, y=y, w=w, h=h),
        style=Style(
            fill=Color(color=fill_color) if fill_color else None,
            stroke=StrokeStyle(color=stroke_color, width=stroke_width)
        ),
        confidence=confidence,
        z=z
    )


# ============================================================
# 示例和测试
# ============================================================

def create_sample_ir() -> IRDocument:
    """创建一个示例IR，用于测试渲染器"""
    return IRDocument(
        version="2.0",
        canvas=Canvas(width=800, height=600),
        elements=[
            # 标题
            create_text_element(
                id="title_1",
                x=300, y=30, w=200, h=40,
                text="System Architecture",
                font_size=24,
                font_color="#333333",
                z=40
            ),
            # 三个矩形框
            create_rect_element(
                id="box_1",
                x=100, y=150, w=150, h=80,
                fill_color="#E3F2FD",
                stroke_color="#1976D2",
                z=10,
                role="node"
            ),
            create_text_element(
                id="text_1",
                x=100, y=180, w=150, h=30,
                text="Frontend",
                font_size=16,
                z=30,
                role="node"
            ),
            create_rect_element(
                id="box_2",
                x=325, y=150, w=150, h=80,
                fill_color="#E8F5E9",
                stroke_color="#388E3C",
                z=10,
                role="node"
            ),
            create_text_element(
                id="text_2",
                x=325, y=180, w=150, h=30,
                text="Backend API",
                font_size=16,
                z=30,
                role="node"
            ),
            create_rect_element(
                id="box_3",
                x=550, y=150, w=150, h=80,
                fill_color="#FFF3E0",
                stroke_color="#F57C00",
                z=10,
                role="node"
            ),
            create_text_element(
                id="text_3",
                x=550, y=180, w=150, h=30,
                text="Database",
                font_size=16,
                z=30,
                role="node"
            ),
            # 箭头连接
            create_arrow_element(
                id="arrow_1",
                x1=250, y1=190, x2=325, y2=190,
                stroke_color="#666666",
                z=20
            ),
            create_arrow_element(
                id="arrow_2",
                x1=475, y1=190, x2=550, y2=190,
                stroke_color="#666666",
                z=20
            ),
            # 底部说明
            create_text_element(
                id="note_1",
                x=250, y=300, w=300, h=30,
                text="Data flows from left to right",
                font_size=12,
                font_color="#999999",
                z=30
            ),
        ]
    )


if __name__ == "__main__":
    # 测试：生成示例IR并输出JSON
    sample = create_sample_ir()
    print(sample.model_dump_json(indent=2))

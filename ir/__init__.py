"""
IR (Intermediate Representation) 模块

定义统一的中间表示格式，用于：
- 检测器输出 → IR
- IR → 渲染器输入
- IR → 评估比对

主要组件：
- schema: IR 数据结构定义（Pydantic models）
- validator: IR 校验器
- migration: 版本迁移工具
"""

from .schema import (
    IRDocument,
    Element,
    Style,
    create_rect_element,
    create_arrow_element,
    create_text_element,
    create_line_element,
    create_ellipse_element,
)

__all__ = [
    "IRDocument",
    "Element", 
    "Style",
    "create_rect_element",
    "create_arrow_element",
    "create_text_element",
    "create_line_element",
    "create_ellipse_element",
]

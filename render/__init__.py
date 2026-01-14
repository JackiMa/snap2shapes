"""
渲染器模块

负责将 IR 渲染为不同格式的输出：
- ppt/: PowerPoint 渲染器（输出 .pptx）
- debug/: 调试渲染器（输出 PNG，带分层可视化）

所有渲染器实现统一接口 BaseRenderer
"""

from .base import BaseRenderer

__all__ = ["BaseRenderer"]

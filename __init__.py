"""
Snap2Shapes: 截图 → 可编辑矢量图形（PPT/Illustrator）

核心模块：
- ir/: 中间表示（IR）定义与校验
- detect/: 检测器（OCR、形状、容器、箭头头等）
- geometry/: 几何处理（线段检测、合并、端点投影）
- pipeline/: 端到端流程编排
- render/: 渲染器（PPT、Debug）
- eval/: 评估与指标
- utils/: 工具函数
"""

__version__ = "2.0.0"

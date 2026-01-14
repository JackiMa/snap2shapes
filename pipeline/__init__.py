"""
Pipeline 编排模块

负责端到端流程的配置与执行：
- config: 配置定义（阈值、参数）
- orchestrator: 流程编排器
- stages: 各阶段实现（预处理、OCR、形状检测、线段处理、后处理）
"""

from .config import PipelineConfig
from .orchestrator import Pipeline

__all__ = ["PipelineConfig", "Pipeline"]

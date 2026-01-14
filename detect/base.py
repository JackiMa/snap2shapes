"""
检测器基类

定义所有检测器的统一接口
"""

from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any

from PIL import Image

from snap2shapes.ir import Element


class BaseDetector(ABC):
    """检测器基类"""
    
    def __init__(self, config: dict | None = None):
        """
        Args:
            config: 检测器配置
        """
        self.config = config or {}
    
    @abstractmethod
    def detect(self, image: Image.Image) -> list[Element]:
        """执行检测
        
        Args:
            image: 输入图像
            
        Returns:
            检测到的元素列表
        """
        pass
    
    @property
    @abstractmethod
    def name(self) -> str:
        """检测器名称"""
        pass
    
    @property
    def supported_types(self) -> list[str]:
        """支持检测的元素类型"""
        return []

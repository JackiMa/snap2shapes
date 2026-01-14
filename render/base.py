"""
渲染器基类

定义所有渲染器的统一接口
"""

from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any

from snap2shapes.ir import IRDocument


class BaseRenderer(ABC):
    """渲染器基类"""
    
    def __init__(self, ir: IRDocument):
        """
        Args:
            ir: IR 文档
        """
        self.ir = ir
    
    @abstractmethod
    def render(self) -> Any:
        """执行渲染
        
        Returns:
            渲染结果（具体类型由子类决定）
        """
        pass
    
    @abstractmethod
    def save(self, output_path: str | Path) -> Path:
        """保存渲染结果到文件
        
        Args:
            output_path: 输出文件路径
            
        Returns:
            保存的文件路径
        """
        pass
    
    def effective_z(self, element) -> int:
        """计算元素的有效 z-index
        
        container 角色的元素会被放到更低的层级
        """
        base_z = element.z if element.z is not None else 0
        if getattr(element, "role", None) == "container":
            return base_z - 1000
        return base_z
    
    def sorted_elements(self) -> list:
        """按有效 z-index 排序的元素列表"""
        return sorted(self.ir.elements, key=self.effective_z)

"""
Pipeline 配置

定义端到端流程的配置参数
"""

from pydantic import BaseModel, Field
from typing import Optional, Literal


class OCRConfig(BaseModel):
    """OCR 配置"""
    backend: Literal["easyocr", "paddleocr"] = Field(default="easyocr", description="OCR 后端")
    languages: list[str] = Field(default=["ch_sim", "en"], description="识别语言")
    confidence_threshold: float = Field(default=0.5, description="置信度阈值")
    detect_rotation: bool = Field(default=False, description="是否检测旋转文字")


class ShapeDetectConfig(BaseModel):
    """形状检测配置"""
    backend: Literal["yolo", "contour", "hybrid"] = Field(default="contour", description="检测后端")
    model_path: Optional[str] = Field(default=None, description="模型路径（如果使用 YOLO）")
    confidence_threshold: float = Field(default=0.5, description="置信度阈值")
    min_area: int = Field(default=100, description="最小面积（过滤噪声）")


class LineDetectConfig(BaseModel):
    """线段检测配置"""
    backend: Literal["hough", "lsd", "hawp"] = Field(default="hough", description="检测后端")
    min_length: float = Field(default=20, description="最小线段长度")
    merge_threshold: float = Field(default=10, description="合并距离阈值")
    angle_threshold: float = Field(default=5, description="共线角度阈值（度）")


class MaskConfig(BaseModel):
    """遮挡掩膜配置"""
    text_mask_dilate: int = Field(default=5, description="文字遮挡掩膜膨胀像素")
    shape_mask_dilate: int = Field(default=2, description="形状遮挡掩膜膨胀像素")


class MergeConfig(BaseModel):
    """合并器配置"""
    collinear_angle_threshold: float = Field(default=5, description="共线角度阈值（度）")
    collinear_distance_threshold: float = Field(default=15, description="共线距离阈值（像素）")
    snap_distance: float = Field(default=10, description="端点吸附距离（像素）")
    cross_mask_merge: bool = Field(default=True, description="是否允许跨遮挡合并")


class OutputConfig(BaseModel):
    """输出配置"""
    render_ppt: bool = Field(default=True, description="是否渲染 PPT")
    render_debug: bool = Field(default=True, description="是否渲染 Debug 图")
    save_ir: bool = Field(default=True, description="是否保存 IR JSON")
    save_metrics: bool = Field(default=True, description="是否保存指标 JSON")
    output_dir: str = Field(default="output", description="输出目录")


class PipelineConfig(BaseModel):
    """完整的 Pipeline 配置"""
    
    # 各阶段配置
    ocr: OCRConfig = Field(default_factory=OCRConfig)
    shape_detect: ShapeDetectConfig = Field(default_factory=ShapeDetectConfig)
    line_detect: LineDetectConfig = Field(default_factory=LineDetectConfig)
    mask: MaskConfig = Field(default_factory=MaskConfig)
    merge: MergeConfig = Field(default_factory=MergeConfig)
    output: OutputConfig = Field(default_factory=OutputConfig)
    
    # 全局配置
    canvas_width: int = Field(default=1920, description="标准化画布宽度")
    canvas_height: int = Field(default=1080, description="标准化画布高度")
    debug_mode: bool = Field(default=False, description="调试模式（输出更多中间结果）")
    
    @classmethod
    def from_yaml(cls, yaml_path: str) -> "PipelineConfig":
        """从 YAML 文件加载配置"""
        import yaml
        with open(yaml_path, "r", encoding="utf-8") as f:
            data = yaml.safe_load(f)
        return cls(**data)
    
    def to_yaml(self, yaml_path: str):
        """保存配置到 YAML 文件"""
        import yaml
        from pathlib import Path
        Path(yaml_path).parent.mkdir(parents=True, exist_ok=True)
        with open(yaml_path, "w", encoding="utf-8") as f:
            yaml.dump(self.model_dump(), f, allow_unicode=True, default_flow_style=False)
    
    @classmethod
    def default(cls) -> "PipelineConfig":
        """返回默认配置"""
        return cls()


# 预设配置
PRESET_FAST = PipelineConfig(
    shape_detect=ShapeDetectConfig(backend="contour"),
    line_detect=LineDetectConfig(backend="hough"),
    output=OutputConfig(render_debug=False, save_metrics=False)
)

PRESET_ACCURATE = PipelineConfig(
    shape_detect=ShapeDetectConfig(backend="yolo", confidence_threshold=0.3),
    line_detect=LineDetectConfig(backend="hawp"),
    debug_mode=True
)

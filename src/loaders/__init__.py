"""数据加载器模块

提供统一的数据加载接口，支持 CSV、Excel 等多种格式。
"""

from .unified_loader import UnifiedLoader

__all__ = ['UnifiedLoader']
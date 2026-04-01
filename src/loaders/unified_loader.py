"""统一数据加载器

根据文件扩展名自动选择合适的加载器。
"""

import os
from typing import Optional, List
import pandas as pd
from datetime import datetime

from .base_loader import BaseLoader
from .csv_loader import CSVLoader
from .excel_loader import ExcelLoader


class UnifiedLoader:
    """统一数据加载器

    根据文件扩展名自动选择加载器，支持 CSV、Excel 等格式。
    """

    # 支持的文件格式映射
    SUPPORTED_FORMATS = {
        '.csv': 'csv',
        '.xls': 'excel',
        '.xlsx': 'excel',
        '.xlsm': 'excel',
        '.xlsb': 'excel',
    }

    def __init__(self, config: Optional[dict] = None):
        """初始化统一加载器

        Args:
            config: 配置字典，包含各加载器的参数
        """
        self.config = config or {}

    def load(self, file_path: str) -> pd.DataFrame:
        """加载数据文件

        Args:
            file_path: 数据文件路径

        Returns:
            加载后的 DataFrame

        Raises:
            FileNotFoundError: 文件不存在
            ValueError: 不支持的文件格式
        """
        if not os.path.exists(file_path):
            raise FileNotFoundError(f"文件不存在: {file_path}")

        file_format = self._detect_format(file_path)
        loader = self._create_loader(file_path, file_format)

        df = loader.load()
        return df

    def _detect_format(self, file_path: str) -> str:
        """检测文件格式

        Args:
            file_path: 文件路径

        Returns:
            文件格式标识符

        Raises:
            ValueError: 不支持的文件格式
        """
        ext = os.path.splitext(file_path)[1].lower()
        file_format = self.SUPPORTED_FORMATS.get(ext)

        if file_format is None:
            supported = ', '.join(self.SUPPORTED_FORMATS.keys())
            raise ValueError(f"不支持的文件格式: {ext}，支持的格式: {supported}")

        return file_format

    def _create_loader(self, file_path: str, file_format: str) -> BaseLoader:
        """创建对应的加载器

        Args:
            file_path: 文件路径
            file_format: 文件格式标识符

        Returns:
            对应的加载器实例
        """
        if file_format == 'csv':
            csv_config = self.config.get('csv', {})
            return CSVLoader(
                file_path,
                delimiter=csv_config.get('delimiter'),
                encoding=csv_config.get('encoding'),
                skip_rows=csv_config.get('skip_rows', 0)
            )
        elif file_format == 'excel':
            excel_config = self.config.get('excel', {})
            return ExcelLoader(
                file_path,
                sheet_name=excel_config.get('sheet_name'),
                header_row=excel_config.get('header_row', 0),
                skip_rows=excel_config.get('skip_rows', 0)
            )
        else:
            raise ValueError(f"不支持的文件格式: {file_format}")

    @staticmethod
    def get_supported_extensions() -> List[str]:
        """获取支持的扩展名列表

        Returns:
            支持的文件扩展名列表
        """
        return list(UnifiedLoader.SUPPORTED_FORMATS.keys())

    @staticmethod
    def is_supported(file_path: str) -> bool:
        """检查文件是否被支持

        Args:
            file_path: 文件路径

        Returns:
            是否支持
        """
        ext = os.path.splitext(file_path)[1].lower()
        return ext in UnifiedLoader.SUPPORTED_FORMATS


def load_file(file_path: str, config: Optional[dict] = None) -> pd.DataFrame:
    """便捷函数：加载数据文件

    Args:
        file_path: 数据文件路径
        config: 配置字典

    Returns:
        加载后的 DataFrame
    """
    loader = UnifiedLoader(config)
    return loader.load(file_path)
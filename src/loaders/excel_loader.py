"""Excel 数据加载器

支持 xls 和 xlsx 格式的 Excel 文件加载。
"""

import os
from typing import Optional, List, Union
import pandas as pd
from datetime import datetime

from .base_loader import BaseLoader


class ExcelLoader(BaseLoader):
    """Excel 数据加载器"""

    def __init__(self, file_path: str, sheet_name: Optional[Union[str, int]] = None,
                 header_row: Optional[int] = 0, skip_rows: int = 0):
        """初始化 Excel 加载器

        Args:
            file_path: Excel 文件路径
            sheet_name: 工作表名称或索引，如果为 None 则读取第一个工作表
            header_row: 表头所在行索引（从0开始），如果为 None 则没有表头
            skip_rows: 跳过前 N 行（不包括表头）
        """
        super().__init__(file_path)
        self.sheet_name = sheet_name
        self.header_row = header_row
        self.skip_rows = skip_rows
        self._file_format: Optional[str] = None
        self._available_sheets: List[str] = []

    def load(self) -> pd.DataFrame:
        """加载 Excel 文件

        Returns:
            加载后的 DataFrame

        Raises:
            FileNotFoundError: 文件不存在
            ValueError: 文件格式错误或数据无效
        """
        if not os.path.exists(self.file_path):
            raise FileNotFoundError(f"Excel 文件不存在: {self.file_path}")

        self._load_time = datetime.now()

        # 检测文件格式
        self._file_format = self._detect_format()

        # 获取可用工作表
        self._available_sheets = self._get_sheet_names()

        # 确定要读取的工作表
        sheet = self._resolve_sheet_name()

        try:
            if self._file_format == 'xls':
                # 使用 xlrd 读取 xls 文件
                df = pd.read_excel(
                    self.file_path,
                    sheet_name=sheet,
                    header=self.header_row,
                    skiprows=self.skip_rows,
                    engine='xlrd'
                )
            else:
                # 使用 openpyxl 读取 xlsx 文件
                df = pd.read_excel(
                    self.file_path,
                    sheet_name=sheet,
                    header=self.header_row,
                    skiprows=self.skip_rows,
                    engine='openpyxl'
                )

            self._raw_df = df
            return df

        except Exception as e:
            raise ValueError(f"Excel 文件读取失败: {str(e)}")

    def _detect_format(self) -> str:
        """检测 Excel 文件格式

        Returns:
            'xls' 或 'xlsx'
        """
        ext = os.path.splitext(self.file_path)[1].lower()
        if ext == '.xls':
            return 'xls'
        elif ext in ['.xlsx', '.xlsm', '.xlsb']:
            return 'xlsx'
        else:
            raise ValueError(f"不支持的 Excel 文件格式: {ext}")

    def _get_sheet_names(self) -> List[str]:
        """获取所有工作表名称

        Returns:
            工作表名称列表
        """
        try:
            if self._file_format == 'xls':
                import xlrd
                workbook = xlrd.open_workbook(self.file_path)
                names = workbook.sheet_names()
                workbook.release_resources()
                return names
            else:
                import openpyxl
                workbook = openpyxl.load_workbook(self.file_path, read_only=True)
                names = workbook.sheetnames
                workbook.release_resources()
                return names
        except Exception:
            return []

    def _resolve_sheet_name(self) -> Union[str, int]:
        """解析工作表名称

        Returns:
            工作表名称或索引
        """
        if self.sheet_name is not None:
            return self.sheet_name

        # 默认返回第一个工作表
        if self._available_sheets:
            return self._available_sheets[0]

        return 0

    def get_file_format(self) -> Optional[str]:
        """获取文件格式

        Returns:
            'xls' 或 'xlsx'，如果尚未加载则返回 None
        """
        return self._file_format

    def get_available_sheets(self) -> List[str]:
        """获取可用工作表列表

        Returns:
            工作表名称列表
        """
        return self._available_sheets.copy()
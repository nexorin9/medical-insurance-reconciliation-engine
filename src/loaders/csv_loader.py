"""CSV 数据加载器

支持 CSV 文件的加载，自动检测分隔符和编码。
"""

import os
from typing import Optional, List
import pandas as pd
from datetime import datetime

from .base_loader import BaseLoader


class CSVLoader(BaseLoader):
    """CSV 数据加载器"""

    # 常用分隔符
    COMMON_DELIMITERS = [',', ';', '\t', '|']

    # 常用编码
    COMMON_ENCODINGS = ['utf-8', 'gbk', 'gb2312', 'utf-16', 'latin1']

    def __init__(self, file_path: str, delimiter: Optional[str] = None,
                 encoding: Optional[str] = None, skip_rows: int = 0):
        """初始化 CSV 加载器

        Args:
            file_path: CSV 文件路径
            delimiter: 分隔符，如果为 None 则自动检测
            encoding: 编码格式，如果为 None 则自动检测
            skip_rows: 跳过前 N 行（默认0）
        """
        super().__init__(file_path)
        self.delimiter = delimiter
        self.encoding = encoding
        self.skip_rows = skip_rows
        self._detected_delimiter: Optional[str] = None
        self._detected_encoding: Optional[str] = None

    def load(self) -> pd.DataFrame:
        """加载 CSV 文件

        Returns:
            加载后的 DataFrame

        Raises:
            FileNotFoundError: 文件不存在
            ValueError: 文件格式错误或数据无效
        """
        if not os.path.exists(self.file_path):
            raise FileNotFoundError(f"CSV 文件不存在: {self.file_path}")

        self._load_time = datetime.now()

        # 自动检测编码
        if self.encoding is None:
            self._detected_encoding = self._detect_encoding()
        else:
            self._detected_encoding = self.encoding

        # 自动检测分隔符
        if self.delimiter is None:
            self._detected_delimiter = self._detect_delimiter()
        else:
            self._detected_delimiter = self.delimiter

        try:
            # 尝试使用 pandas 读取
            df = pd.read_csv(
                self.file_path,
                delimiter=self._detected_delimiter,
                encoding=self._detected_encoding,
                skiprows=self.skip_rows,
                engine='python',
                on_bad_lines='warn'
            )

            self._raw_df = df
            return df

        except Exception as e:
            raise ValueError(f"CSV 文件读取失败: {str(e)}")

    def _detect_encoding(self) -> str:
        """自动检测文件编码

        Returns:
            检测到的编码格式
        """
        for encoding in self.COMMON_ENCODINGS:
            try:
                with open(self.file_path, 'r', encoding=encoding) as f:
                    # 尝试读取前几行
                    f.read(1024)
                return encoding
            except (UnicodeDecodeError, LookupError):
                continue

        # 默认返回 utf-8
        return 'utf-8'

    def _detect_delimiter(self) -> str:
        """自动检测分隔符

        Returns:
            检测到的分隔符
        """
        try:
            # 读取文件前几行
            with open(self.file_path, 'r', encoding=self._detected_encoding or 'utf-8') as f:
                sample_lines = [f.readline() for _ in range(5)]

            if not sample_lines:
                return ','

            # 统计每种分隔符的出现次数
            delimiter_counts = {}
            for delimiter in self.COMMON_DELIMITERS:
                counts = [line.count(delimiter) for line in sample_lines]
                delimiter_counts[delimiter] = sum(counts)

            # 返回出现次数最多的分隔符
            detected = max(delimiter_counts, key=delimiter_counts.get)
            return detected if delimiter_counts[detected] > 0 else ','

        except Exception:
            return ','

    def get_detected_encoding(self) -> Optional[str]:
        """获取检测到的编码格式

        Returns:
            检测到的编码，如果尚未加载则返回 None
        """
        return self._detected_encoding

    def get_detected_delimiter(self) -> Optional[str]:
        """获取检测到的分隔符

        Returns:
            检测到的分隔符，如果尚未加载则返回 None
        """
        return self._detected_delimiter
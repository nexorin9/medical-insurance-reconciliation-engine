"""数据加载器抽象基类

定义所有数据加载器的通用接口。
"""

from abc import ABC, abstractmethod
from typing import Optional, List
import pandas as pd
from datetime import datetime


class BaseLoader(ABC):
    """数据加载器抽象基类"""

    def __init__(self, file_path: str):
        """初始化加载器

        Args:
            file_path: 数据文件路径
        """
        self.file_path = file_path
        self._raw_df: Optional[pd.DataFrame] = None
        self._cleaned_df: Optional[pd.DataFrame] = None
        self._load_time: Optional[datetime] = None
        self._row_count: int = 0
        self._warning_messages: List[str] = []

    @abstractmethod
    def load(self) -> pd.DataFrame:
        """加载数据文件

        Returns:
            加载后的 DataFrame

        Raises:
            FileNotFoundError: 文件不存在
            ValueError: 文件格式错误或数据无效
        """
        pass

    def get_raw_dataframe(self) -> pd.DataFrame:
        """获取原始 DataFrame（在清洗之前）

        Returns:
            原始 DataFrame
        """
        if self._raw_df is None:
            self.load()
        return self._raw_df

    def get_dataframe(self) -> pd.DataFrame:
        """获取清洗后的 DataFrame

        Returns:
            清洗后的 DataFrame
        """
        if self._cleaned_df is None:
            self.load()
            self._cleaned_df = self._clean_data(self._raw_df)
        return self._cleaned_df

    def _clean_data(self, df: pd.DataFrame) -> pd.DataFrame:
        """数据清洗

        Args:
            df: 原始 DataFrame

        Returns:
            清洗后的 DataFrame
        """
        if df is None or df.empty:
            return df

        df = df.copy()

        # 去除空行（所有值都为空或NaN的行，或者是只有空白字符的行）
        original_count = len(df)

        # 检查是否整行都为空（NaN或只包含空白）
        def is_all_empty(row):
            return all(
                (pd.isna(v) or (isinstance(v, str) and v.strip() == ''))
                for v in row
            )

        mask = ~df.apply(is_all_empty, axis=1)
        df = df[mask]
        removed_count = original_count - len(df)
        if removed_count > 0:
            self._warning_messages.append(f"移除了 {removed_count} 个空行")

        # 去除完全重复的行
        if not df.empty:
            original_count = len(df)
            df = df.drop_duplicates()
            removed_count = original_count - len(df)
            if removed_count > 0:
                self._warning_messages.append(f"移除了 {removed_count} 个重复行")

        # 处理金额精度（保留2位小数）
        df = self._clean_amount_columns(df)

        # 处理日期格式
        df = self._clean_date_columns(df)

        # 处理字符串列（去除首尾空白）
        df = self._clean_string_columns(df)

        self._row_count = len(df)
        return df

    def _clean_amount_columns(self, df: pd.DataFrame) -> pd.DataFrame:
        """处理金额列精度

        识别金额相关列并保留2位小数。

        Args:
            df: DataFrame

        Returns:
            处理后的 DataFrame
        """
        amount_keywords = ['amount', 'fee', '金额', '费用', 'price', '单价', 'total', '总额', 'pay', '支付']

        for col in df.columns:
            col_lower = col.lower()
            if any(keyword in col_lower for keyword in amount_keywords):
                if df[col].dtype == 'object':
                    # 尝试转换为数值
                    try:
                        df[col] = pd.to_numeric(df[col], errors='coerce')
                    except Exception:
                        continue

                if pd.api.types.is_numeric_dtype(df[col]):
                    # 四舍五入到2位小数
                    df[col] = df[col].round(2)

        return df

    def _clean_date_columns(self, df: pd.DataFrame) -> pd.DataFrame:
        """处理日期列

        尝试识别并标准化日期格式。

        Args:
            df: DataFrame

        Returns:
            处理后的 DataFrame
        """
        date_keywords = ['date', '日期', 'time', '时间', 'datetime']

        for col in df.columns:
            col_lower = col.lower()
            if any(keyword in col_lower for keyword in date_keywords):
                if df[col].dtype == 'object':
                    try:
                        # 尝试解析常见日期格式
                        parsed = pd.to_datetime(df[col], errors='coerce')
                        if not parsed.isna().all():
                            df[col] = parsed.dt.strftime('%Y-%m-%d')
                            self._warning_messages.append(f"列 '{col}' 已转换为标准日期格式 YYYY-MM-DD")
                    except Exception:
                        continue

        return df

    def _clean_string_columns(self, df: pd.DataFrame) -> pd.DataFrame:
        """处理字符串列

        去除首尾空白。

        Args:
            df: DataFrame

        Returns:
            处理后的 DataFrame
        """
        for col in df.columns:
            if df[col].dtype == 'object':
                df[col] = df[col].apply(lambda x: x.strip() if isinstance(x, str) else x)

        return df

    def get_warnings(self) -> List[str]:
        """获取加载过程中的警告信息

        Returns:
            警告信息列表
        """
        return self._warning_messages.copy()

    def get_row_count(self) -> int:
        """获取加载的行数（清洗后）

        Returns:
            行数
        """
        return self._row_count

    def get_load_time(self) -> Optional[datetime]:
        """获取加载时间

        Returns:
            加载时间
        """
        return self._load_time
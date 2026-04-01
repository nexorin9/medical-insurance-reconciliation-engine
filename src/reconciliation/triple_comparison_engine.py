"""三账比对引擎

核心比对逻辑：以 patient_id + visit_id + item_code 为键，
横向比对 HIS 结算数据、医保平台回传数据、科室自付记录，计算差异率。
"""

from dataclasses import dataclass, field
from enum import Enum
from typing import Dict, List, Optional, Tuple, Any
import pandas as pd

from .comparison_key import ComparisonKey, generate_comparison_key_from_dict


class DiscrepancyType(Enum):
    """差异类型枚举"""
    # 完全一致：三方金额完全相同
    EXACT_MATCH = "EXACT_MATCH"
    # 小额差异：差异率 <= 阈值（如0.1%），可忽略
    MINOR_DIFF = "MINOR_DIFF"
    # 大额差异：差异率 > 阈值（如1%），需要关注
    MAJOR_DIFF = "MAJOR_DIFF"
    # 记录缺失：该记录在三账中的某一账或两账中不存在
    RECORD_MISSING = "RECORD_MISSING"
    # 记录多余：某一账中出现了其他账没有的记录
    RECORD_EXTRA = "RECORD_EXTRA"


class DataSource(Enum):
    """数据来源枚举"""
    HIS = "HIS"           # HIS结算数据
    INSURANCE = "INSURANCE"  # 医保平台回传
    SELF_PAY = "SELF_PAY"   # 科室自付


@dataclass
class ComparisonResult:
    """单条比对结果"""
    # 比对键
    key: ComparisonKey

    # 三账金额
    his_amount: Optional[float] = None
    insurance_amount: Optional[float] = None
    self_pay_amount: Optional[float] = None

    # 项目名称（来自各账本的记录）
    his_item_name: Optional[str] = None
    insurance_item_name: Optional[str] = None
    self_pay_item_name: Optional[str] = None

    # 项目编码（来自各账本）
    his_item_code: Optional[str] = None
    insurance_item_code: Optional[str] = None
    self_pay_item_code: Optional[str] = None

    # 诊断信息
    diagnosis: Optional[str] = None
    drg_code: Optional[str] = None
    department: Optional[str] = None

    # 数量
    quantity: Optional[float] = None

    # 差异金额
    diff_his_insurance: Optional[float] = None   # HIS - 医保
    diff_his_selfpay: Optional[float] = None     # HIS - 科室自付
    diff_insurance_selfpay: Optional[float] = None  # 医保 - 科室自付

    # 差异率（百分比）
    diff_rate_his_insurance: Optional[float] = None
    diff_rate_his_selfpay: Optional[float] = None
    diff_rate_insurance_selfpay: Optional[float] = None

    # 差异类型
    discrepancy_type: DiscrepancyType = DiscrepancyType.EXACT_MATCH

    # 涉及的账本缺失标记
    missing_from_his: bool = False
    missing_from_insurance: bool = False
    missing_from_self_pay: bool = False

    def to_dict(self) -> dict:
        """转换为字典"""
        return {
            'patient_id': self.key.patient_id,
            'visit_id': self.key.visit_id,
            'item_code': self.key.item_code,
            'his_amount': self.his_amount,
            'insurance_amount': self.insurance_amount,
            'self_pay_amount': self.self_pay_amount,
            'his_item_name': self.his_item_name,
            'insurance_item_name': self.insurance_item_name,
            'self_pay_item_name': self.self_pay_item_name,
            'his_item_code': self.his_item_code,
            'insurance_item_code': self.insurance_item_code,
            'self_pay_item_code': self.self_pay_item_code,
            'diagnosis': self.diagnosis,
            'drg_code': self.drg_code,
            'department': self.department,
            'quantity': self.quantity,
            'diff_his_insurance': self.diff_his_insurance,
            'diff_his_selfpay': self.diff_his_selfpay,
            'diff_insurance_selfpay': self.diff_insurance_selfpay,
            'diff_rate_his_insurance': self.diff_rate_his_insurance,
            'diff_rate_his_selfpay': self.diff_rate_his_selfpay,
            'diff_rate_insurance_selfpay': self.diff_rate_insurance_selfpay,
            'discrepancy_type': self.discrepancy_type.value,
            'missing_from_his': self.missing_from_his,
            'missing_from_insurance': self.missing_from_insurance,
            'missing_from_self_pay': self.missing_from_self_pay,
        }


@dataclass
class ComparisonSummary:
    """比对汇总统计"""
    total_records: int = 0
    exact_match_count: int = 0
    minor_diff_count: int = 0
    major_diff_count: int = 0
    record_missing_count: int = 0
    record_extra_count: int = 0

    total_diff_amount: float = 0.0
    his_insurance_diff_total: float = 0.0
    his_selfpay_diff_total: float = 0.0
    insurance_selfpay_diff_total: float = 0.0


class TripleComparisonEngine:
    """三账比对引擎

    以 patient_id + visit_id + item_code 为键，横向比对三账金额差异。
    """

    # 默认差异率阈值
    DEFAULT_MINOR_THRESHOLD = 0.1   # 0.1% 以下为可忽略差异
    DEFAULT_MAJOR_THRESHOLD = 1.0   # 1.0% 以上为重大差异

    def __init__(
        self,
        minor_threshold: float = DEFAULT_MINOR_THRESHOLD,
        major_threshold: float = DEFAULT_MAJOR_THRESHOLD
    ):
        """初始化比对引擎

        Args:
            minor_threshold: 小额差异阈值（百分比），默认0.1%
            major_threshold: 大额差异阈值（百分比），默认1.0%
        """
        self.minor_threshold = minor_threshold
        self.major_threshold = major_threshold

        # 三账数据缓存
        self._his_data: Dict[ComparisonKey, dict] = {}
        self._insurance_data: Dict[ComparisonKey, dict] = {}
        self._self_pay_data: Dict[ComparisonKey, dict] = {}

        # 比对结果
        self._results: List[ComparisonResult] = []
        self._summary: Optional[ComparisonSummary] = None

    def load_data(
        self,
        his_df: pd.DataFrame,
        insurance_df: pd.DataFrame,
        self_pay_df: pd.DataFrame
    ):
        """加载三账数据

        Args:
            his_df: HIS结算数据 DataFrame
            insurance_df: 医保平台回传 DataFrame
            self_pay_df: 科室自付 DataFrame
        """
        self._his_data = self._build_keyed_dict(his_df, 'his')
        self._insurance_data = self._build_keyed_dict(insurance_df, 'insurance')
        self._self_pay_data = self._build_keyed_dict(self_pay_df, 'self_pay')

    def _build_keyed_dict(self, df: pd.DataFrame, source: str) -> Dict[ComparisonKey, dict]:
        """将 DataFrame 转换为以 ComparisonKey 索引的字典

        Args:
            df: DataFrame
            source: 数据来源标识

        Returns:
            {ComparisonKey: record_dict}
        """
        result = {}

        # 金额字段映射
        amount_field = self._get_amount_field(df, source)

        for _, row in df.iterrows():
            key = generate_comparison_key_from_dict(row)
            if key is None:
                continue

            record = row.to_dict()
            record['_source'] = source
            record['_amount_field'] = amount_field

            # 存储时使用统一的金额字段名
            if amount_field != 'amount':
                record['amount'] = row.get(amount_field)

            result[key] = record

        return result

    def _get_amount_field(self, df: pd.DataFrame, source: str) -> str:
        """根据数据来源获取金额字段名

        Args:
            df: DataFrame
            source: 数据来源标识

        Returns:
            金额字段名
        """
        if 'total_amount' in df.columns:
            return 'total_amount'
        elif 'self_pay_amount' in df.columns:
            return 'self_pay_amount'
        elif 'amount' in df.columns:
            return 'amount'
        else:
            # 尝试查找任何包含 amount 的列
            for col in df.columns:
                if 'amount' in col.lower():
                    return col
            return 'amount'

    def compare(self) -> List[ComparisonResult]:
        """执行三账比对

        Returns:
            比对结果列表
        """
        self._results = []

        # 收集所有唯一键
        all_keys = set()
        all_keys.update(self._his_data.keys())
        all_keys.update(self._insurance_data.keys())
        all_keys.update(self._self_pay_data.keys())

        for key in all_keys:
            result = self._compare_key(key)
            if result:
                self._results.append(result)

        # 计算汇总
        self._summary = self._calculate_summary()

        return self._results

    def _compare_key(self, key: ComparisonKey) -> Optional[ComparisonResult]:
        """比对单个键

        Args:
            key: 比对键

        Returns:
            比对结果
        """
        his_record = self._his_data.get(key)
        insurance_record = self._insurance_data.get(key)
        self_pay_record = self._self_pay_data.get(key)

        # 提取金额
        his_amount = self._get_amount(his_record)
        insurance_amount = self._get_amount(insurance_record)
        self_pay_amount = self._get_amount(self_pay_record)

        # 检查缺失
        missing_his = his_record is None
        missing_insurance = insurance_record is None
        missing_self_pay = self_pay_record is None

        # 如果全都不存在（理论上不会发生），跳过
        if missing_his and missing_insurance and missing_self_pay:
            return None

        # 创建比对结果
        result = ComparisonResult(
            key=key,
            his_amount=his_amount,
            insurance_amount=insurance_amount,
            self_pay_amount=self_pay_amount,
            diagnosis=self._get_field(his_record, 'diagnosis'),
            drg_code=self._get_field(his_record, 'drg_code'),
            department=self._get_field(insurance_record, 'department'),
            quantity=self._get_field(his_record, 'quantity') or self._get_field(insurance_record, 'quantity'),
            missing_from_his=missing_his,
            missing_from_insurance=missing_insurance,
            missing_from_self_pay=missing_self_pay,
        )

        # 设置项目名称
        result.his_item_name = self._get_field(his_record, 'item_name')
        result.insurance_item_name = self._get_field(insurance_record, 'item_name')
        result.self_pay_item_name = self._get_field(self_pay_record, 'item_name')

        # 设置项目编码
        result.his_item_code = self._get_field(his_record, 'item_code')
        result.insurance_item_code = self._get_field(insurance_record, 'item_code')
        result.self_pay_item_code = self._get_field(self_pay_record, 'item_code')

        # 计算差异
        if not missing_his and not missing_insurance:
            result.diff_his_insurance = his_amount - insurance_amount
            result.diff_rate_his_insurance = self._calc_diff_rate(his_amount, insurance_amount)

        if not missing_his and not missing_self_pay:
            result.diff_his_selfpay = his_amount - self_pay_amount
            result.diff_rate_his_selfpay = self._calc_diff_rate(his_amount, self_pay_amount)

        if not missing_insurance and not missing_self_pay:
            result.diff_insurance_selfpay = insurance_amount - self_pay_amount
            result.diff_rate_insurance_selfpay = self._calc_diff_rate(insurance_amount, self_pay_amount)

        # 确定差异类型
        result.discrepancy_type = self._determine_discrepancy_type(
            result, missing_his, missing_insurance, missing_self_pay
        )

        return result

    def _get_amount(self, record: Optional[dict]) -> Optional[float]:
        """从记录中获取金额"""
        if record is None:
            return None
        amount = record.get('amount')
        if amount is not None:
            try:
                return float(amount)
            except (ValueError, TypeError):
                return None
        return None

    def _get_field(self, record: Optional[dict], field: str) -> Optional[str]:
        """从记录中获取字段值"""
        if record is None:
            return None
        value = record.get(field)
        return str(value) if value is not None else None

    def _calc_diff_rate(self, amount1: Optional[float], amount2: Optional[float]) -> Optional[float]:
        """计算差异率（百分比）

        Args:
            amount1: 金额1
            amount2: 金额2

        Returns:
            差异率百分比，如 1.5 表示 1.5%
        """
        if amount1 is None or amount2 is None:
            return None
        if amount1 == 0:
            return None if amount2 == 0 else 100.0
        return abs(amount1 - amount2) / abs(amount1) * 100.0

    def _determine_discrepancy_type(
        self,
        result: ComparisonResult,
        missing_his: bool,
        missing_insurance: bool,
        missing_self_pay: bool
    ) -> DiscrepancyType:
        """确定差异类型"""
        # 检查是否有任何记录缺失
        if missing_his or missing_insurance or missing_self_pay:
            return DiscrepancyType.RECORD_MISSING

        his_amount = result.his_amount
        insurance_amount = result.insurance_amount
        self_pay_amount = result.self_pay_amount

        # 如果任何金额为None，无法比较
        if his_amount is None or insurance_amount is None or self_pay_amount is None:
            return DiscrepancyType.RECORD_MISSING

        # 检查是否完全一致
        if his_amount == insurance_amount == self_pay_amount:
            return DiscrepancyType.EXACT_MATCH

        # 计算最大差异率
        max_diff_rate = 0.0
        if result.diff_rate_his_insurance is not None:
            max_diff_rate = max(max_diff_rate, result.diff_rate_his_insurance)
        if result.diff_rate_his_selfpay is not None:
            max_diff_rate = max(max_diff_rate, result.diff_rate_his_selfpay)
        if result.diff_rate_insurance_selfpay is not None:
            max_diff_rate = max(max_diff_rate, result.diff_rate_insurance_selfpay)

        # 根据阈值判断
        if max_diff_rate <= self.minor_threshold:
            return DiscrepancyType.MINOR_DIFF
        elif max_diff_rate > self.major_threshold:
            return DiscrepancyType.MAJOR_DIFF
        else:
            return DiscrepancyType.MINOR_DIFF

    def _calculate_summary(self) -> ComparisonSummary:
        """计算比对汇总"""
        summary = ComparisonSummary()

        for result in self._results:
            summary.total_records += 1

            if result.discrepancy_type == DiscrepancyType.EXACT_MATCH:
                summary.exact_match_count += 1
            elif result.discrepancy_type == DiscrepancyType.MINOR_DIFF:
                summary.minor_diff_count += 1
            elif result.discrepancy_type == DiscrepancyType.MAJOR_DIFF:
                summary.major_diff_count += 1
            elif result.discrepancy_type == DiscrepancyType.RECORD_MISSING:
                summary.record_missing_count += 1
            elif result.discrepancy_type == DiscrepancyType.RECORD_EXTRA:
                summary.record_extra_count += 1

            # 累加差异金额
            if result.diff_his_insurance is not None:
                summary.total_diff_amount += abs(result.diff_his_insurance)
                summary.his_insurance_diff_total += abs(result.diff_his_insurance)
            if result.diff_his_selfpay is not None:
                summary.total_diff_amount += abs(result.diff_his_selfpay)
                summary.his_selfpay_diff_total += abs(result.diff_his_selfpay)
            if result.diff_insurance_selfpay is not None:
                summary.total_diff_amount += abs(result.diff_insurance_selfpay)
                summary.insurance_selfpay_diff_total += abs(result.diff_insurance_selfpay)

        return summary

    def get_results(self) -> List[ComparisonResult]:
        """获取比对结果"""
        return self._results

    def get_summary(self) -> ComparisonSummary:
        """获取比对汇总"""
        return self._summary

    def get_results_dataframe(self) -> pd.DataFrame:
        """获取比对结果的 DataFrame"""
        data = [r.to_dict() for r in self._results]
        return pd.DataFrame(data)

    def get_anomalies(self) -> List[ComparisonResult]:
        """获取异常记录（排除完全一致）"""
        return [
            r for r in self._results
            if r.discrepancy_type != DiscrepancyType.EXACT_MATCH
        ]

    def get_major_discrepancies(self) -> List[ComparisonResult]:
        """获取重大差异记录"""
        return [
            r for r in self._results
            if r.discrepancy_type == DiscrepancyType.MAJOR_DIFF
        ]

    def get_missing_records(self) -> List[ComparisonResult]:
        """获取记录缺失的记录"""
        return [
            r for r in self._results
            if r.discrepancy_type == DiscrepancyType.RECORD_MISSING
        ]
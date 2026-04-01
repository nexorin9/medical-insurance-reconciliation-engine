"""差异归因引擎

基于比对结果和配置规则，自动推断差异原因：
- 接口翻译错误：HIS与医保平台的item_code不一致但item_name一致，或编码体系不同
- 平台计算差异：DRG权重更新导致费率变化，或医保平台四舍五入方式与HIS不同
- 录入失误：金额手工录入小数点错位、个位十位颠倒、数量录入错误
"""

from dataclasses import dataclass
from enum import Enum
from typing import Optional, List, Dict, Any
import re

from .comparison_key import ComparisonKey
from .triple_comparison_engine import ComparisonResult, DiscrepancyType


class AttributionType(Enum):
    """归因类型枚举"""
    # 接口翻译错误：HIS与医保平台的编码体系不一致
    INTERFACE_TRANSLATION_ERROR = "INTERFACE_TRANSLATION_ERROR"
    # 平台计算差异：DRG权重更新、费率变化、四舍五入差异
    PLATFORM_CALC_DIFF = "PLATFORM_CALC_DIFF"
    # 录入失误：手工录入错误
    DATA_ENTRY_ERROR = "DATA_ENTRY_ERROR"
    # 未知原因
    UNKNOWN = "UNKNOWN"


class AttributionConfidence(Enum):
    """归因置信度"""
    HIGH = "HIGH"     # 高置信度
    MEDIUM = "MEDIUM" # 中置信度
    LOW = "LOW"       # 低置信度


@dataclass
class AttributionResult:
    """归因结果"""
    # 比对键
    key: ComparisonKey

    # 归因类型
    attribution_type: AttributionType

    # 置信度
    confidence: AttributionConfidence

    # 归因说明
    reason: str

    # 详细信息
    details: Dict[str, Any]

    # 涉及的差异对：如 ["HIS vs 医保平台", "HIS vs 科室自付"]
    involved_pairs: List[str]

    def to_dict(self) -> dict:
        return {
            'patient_id': self.key.patient_id,
            'visit_id': self.key.visit_id,
            'item_code': self.key.item_code,
            'attribution_type': self.attribution_type.value,
            'confidence': self.confidence.value,
            'reason': self.reason,
            'details': self.details,
            'involved_pairs': self.involved_pairs,
        }


@dataclass
class AttributionSummary:
    """归因汇总统计"""
    total_anomalies: int = 0

    interface_error_count: int = 0
    platform_calc_count: int = 0
    data_entry_count: int = 0
    unknown_count: int = 0

    interface_error_amount: float = 0.0
    platform_calc_amount: float = 0.0
    data_entry_amount: float = 0.0
    unknown_amount: float = 0.0

    high_confidence_count: int = 0
    medium_confidence_count: int = 0
    low_confidence_count: int = 0


class AttributionEngine:
    """差异归因引擎

    基于规则自动推断差异原因。
    """

    def __init__(self):
        self._results: List[AttributionResult] = []
        self._summary: Optional[AttributionSummary] = None

    def analyze(self, comparison_results: List[ComparisonResult]) -> List[AttributionResult]:
        """分析比对结果，生成归因

        Args:
            comparison_results: 比对结果列表

        Returns:
            归因结果列表
        """
        self._results = []

        for result in comparison_results:
            # 只对有差异的记录进行归因
            if result.discrepancy_type == DiscrepancyType.EXACT_MATCH:
                continue

            attribution = self._analyze_single(result)
            if attribution:
                self._results.append(attribution)

        # 计算汇总
        self._summary = self._calculate_summary()

        return self._results

    def _analyze_single(self, result: ComparisonResult) -> Optional[AttributionResult]:
        """分析单条比对结果

        Args:
            result: 比对结果

        Returns:
            归因结果
        """
        involved_pairs = []

        # 判断涉及的差异对
        if self._has_significant_diff(result.diff_his_insurance, result.diff_rate_his_insurance):
            involved_pairs.append("HIS vs 医保平台")
        if self._has_significant_diff(result.diff_his_selfpay, result.diff_rate_his_selfpay):
            involved_pairs.append("HIS vs 科室自付")
        if self._has_significant_diff(result.diff_insurance_selfpay, result.diff_rate_insurance_selfpay):
            involved_pairs.append("医保平台 vs 科室自付")

        if not involved_pairs:
            return None

        # 获取差异金额
        diff_amount = self._get_max_diff_amount(result)

        # 优先检测：接口翻译错误（item_code不一致但item_name一致）
        if self._is_interface_translation_error(result):
            return AttributionResult(
                key=result.key,
                attribution_type=AttributionType.INTERFACE_TRANSLATION_ERROR,
                confidence=AttributionConfidence.HIGH,
                reason=self._build_interface_error_reason(result),
                details={
                    'his_item_code': result.his_item_code,
                    'insurance_item_code': result.insurance_item_code,
                    'item_name_match': True,
                    'diff_amount': diff_amount,
                },
                involved_pairs=involved_pairs,
            )

        # 检测：平台计算差异（DRG相关、金额差异小）
        if self._is_platform_calc_diff(result):
            return AttributionResult(
                key=result.key,
                attribution_type=AttributionType.PLATFORM_CALC_DIFF,
                confidence=AttributionConfidence.MEDIUM,
                reason=self._build_platform_calc_reason(result),
                details={
                    'drg_code': result.drg_code,
                    'diff_amount': diff_amount,
                    'diff_rate': self._get_max_diff_rate(result),
                },
                involved_pairs=involved_pairs,
            )

        # 检测：录入失误（金额差异大、有明显规律）
        if self._is_data_entry_error(result):
            return AttributionResult(
                key=result.key,
                attribution_type=AttributionType.DATA_ENTRY_ERROR,
                confidence=AttributionConfidence.HIGH,
                reason=self._build_data_entry_reason(result),
                details={
                    'error_type': self._detect_entry_error_type(result),
                    'diff_amount': diff_amount,
                    'diff_rate': self._get_max_diff_rate(result),
                },
                involved_pairs=involved_pairs,
            )

        # 无法确定原因
        confidence = AttributionConfidence.LOW if diff_amount < 100 else AttributionConfidence.MEDIUM
        return AttributionResult(
            key=result.key,
            attribution_type=AttributionType.UNKNOWN,
            confidence=confidence,
            reason="无法确定差异原因，建议人工复核",
            details={
                'diff_amount': diff_amount,
                'diff_rate': self._get_max_diff_rate(result),
            },
            involved_pairs=involved_pairs,
        )

    def _has_significant_diff(
        self,
        diff: Optional[float],
        diff_rate: Optional[float]
    ) -> bool:
        """判断是否有显著差异"""
        if diff is None or diff_rate is None:
            return False
        return abs(diff) > 0.01 and abs(diff_rate) > 0.1

    def _get_max_diff_amount(self, result: ComparisonResult) -> float:
        """获取最大差异金额"""
        amounts = []
        if result.diff_his_insurance is not None:
            amounts.append(abs(result.diff_his_insurance))
        if result.diff_his_selfpay is not None:
            amounts.append(abs(result.diff_his_selfpay))
        if result.diff_insurance_selfpay is not None:
            amounts.append(abs(result.diff_insurance_selfpay))
        return max(amounts) if amounts else 0.0

    def _get_max_diff_rate(self, result: ComparisonResult) -> Optional[float]:
        """获取最大差异率"""
        rates = []
        if result.diff_rate_his_insurance is not None:
            rates.append(abs(result.diff_rate_his_insurance))
        if result.diff_rate_his_selfpay is not None:
            rates.append(abs(result.diff_rate_his_selfpay))
        if result.diff_rate_insurance_selfpay is not None:
            rates.append(abs(result.diff_rate_insurance_selfpay))
        return max(rates) if rates else None

    def _is_interface_translation_error(self, result: ComparisonResult) -> bool:
        """判断是否为接口翻译错误

        接口翻译错误特征：
        - item_code不一致，但item_name一致
        - 差异金额通常与编码体系转换比例相关（如院内码转国码）
        """
        # 如果项目名称一致但编码不一致，可能是接口翻译问题
        if result.his_item_name and result.insurance_item_name:
            name_match = (
                result.his_item_name.strip() == result.insurance_item_name.strip()
                or self._normalize_item_name(result.his_item_name) == self._normalize_item_name(result.insurance_item_name)
            )
            code_mismatch = (
                result.his_item_code and result.insurance_item_code
                and result.his_item_code.strip() != result.insurance_item_code.strip()
            )

            if name_match and code_mismatch:
                return True

        # 或者检查HIS与医保的item_code有明显的体系差异（如前缀不同）
        if result.his_item_code and result.insurance_item_code:
            his_code = result.his_item_code.strip()
            ins_code = result.insurance_item_code.strip()

            # 常见情况：HIS用院内码（如"HX001"），医保用国码（如"Y01"）
            # 或者编码长度差异大
            if len(his_code) != len(ins_code):
                # 检查是否一个是另一个的变形（如加前缀、替换个别字符）
                if self._looks_like_code_mapping(his_code, ins_code):
                    return True

        return False

    def _normalize_item_name(self, name: str) -> str:
        """标准化项目名称（去除空格等，不应去除区分性内容）"""
        name = name.strip()
        # 只去除空格，不去除括号内容（会破坏区分性）
        name = re.sub(r'\s+', '', name)
        return name

    def _looks_like_code_mapping(self, code1: str, code2: str) -> bool:
        """判断两个编码是否可能是同一个项目的不同编码体系表示"""
        # 检查是否有共同的数字部分
        nums1 = re.findall(r'\d+', code1)
        nums2 = re.findall(r'\d+', code2)

        if nums1 and nums2:
            # 如果数字部分相同，可能是映射关系
            if nums1[0] == nums2[0] and len(nums1[0]) >= 3:
                return True

        # 检查是否有前缀替换关系（如 "Y" -> "H", "01" -> "001"）
        if len(code1) <= 10 and len(code2) <= 10:
            # 简单检查：两个编码长度差不超过2，且去掉数字后部分相似
            alpha1 = re.sub(r'\d+', '', code1)
            alpha2 = re.sub(r'\d+', '', code2)
            if alpha1 and alpha2 and (alpha1 in alpha2 or alpha2 in alpha1 or alpha1.lower() == alpha2.lower()):
                return True

        return False

    def _is_platform_calc_diff(self, result: ComparisonResult) -> bool:
        """判断是否为平台计算差异

        平台计算差异特征：
        - DRG相关（drg_code存在）
        - 差异率相对较小（通常<5%）
        - 金额差异与DRG权重更新或费率变化相关
        """
        max_rate = self._get_max_diff_rate(result)
        if max_rate is None:
            return False

        # DRG相关记录更可能是平台计算差异
        if result.drg_code:
            # DRG相关，差异率在0.1%-5%之间
            if 0.1 <= max_rate <= 5.0:
                return True

        # 非DRG但差异率较小且HIS金额与医保金额接近
        if not result.drg_code and 0.1 <= max_rate <= 2.0:
            # 检查是否是四舍五入导致的差异
            if self._is_rounding_issue(result):
                return True

        return False

    def _is_rounding_issue(self, result: ComparisonResult) -> bool:
        """判断是否为四舍五入导致的差异"""
        # 检查HIS vs 医保的差异是否是常见舍入误差
        if result.his_amount and result.insurance_amount:
            diff = abs(result.his_amount - result.insurance_amount)
            # 常见的舍入误差通常是0.01, 0.02, 0.05, 0.10等
            rounding_values = {0.01, 0.02, 0.05, 0.10, 0.50, 1.00}
            if diff in rounding_values:
                return True

            # 或者差异是0.5%或1%的HIS金额（典型的费率调整）
            if result.diff_rate_his_insurance:
                rate = result.diff_rate_his_insurance
                if abs(rate - 0.5) < 0.05 or abs(rate - 1.0) < 0.1:
                    return True

        return False

    def _is_data_entry_error(self, result: ComparisonResult) -> bool:
        """判断是否为录入失误

        录入失误特征：
        - 差异金额有明显规律（如小数点错位、个位十位颠倒）
        - 差异率可能较大
        - 无DRG相关
        """
        max_rate = self._get_max_diff_rate(result)
        if max_rate is None:
            return False

        # 大额差异（>5%）且非DRG相关，更可能是录入错误
        if max_rate > 5.0 and not result.drg_code:
            return True

        # 检查是否有明显的录入错误模式
        if self._detect_entry_error_type(result) != "UNKNOWN":
            return True

        return False

    def _detect_entry_error_type(self, result: ComparisonResult) -> str:
        """检测录入错误类型"""
        # 检查小数点错位（如 100.0 -> 10.0, 1000.0 -> 100.00）
        if result.his_amount and result.insurance_amount:
            his_val = result.his_amount
            ins_val = result.insurance_amount

            # 10倍关系（小数点错位）
            if his_val != 0 and ins_val != 0:
                ratio = max(his_val, ins_val) / min(his_val, ins_val)
                if 9.5 <= ratio <= 10.5:
                    return "小数点错位（10倍关系）"

                # 100倍关系
                if 95 <= ratio <= 105:
                    return "小数点错位（100倍关系）"

                # 个位十位颠倒（如 123.0 -> 132.0, 差9）
                if abs(his_val - ins_val) < 10 and abs(his_val - ins_val) >= 1:
                    diff = abs(his_val - ins_val)
                    # 检查是否是相邻两位数字颠倒（如 15 vs 51，差36，但如果是小数点后则差小）
                    if diff in {9, 90}:  # 典型的一位数颠倒（如15->51差36较大，但如果是10->01差9）
                        return "个位十位颠倒"

        return "UNKNOWN"

    def _build_interface_error_reason(self, result: ComparisonResult) -> str:
        """构建接口翻译错误说明"""
        if result.his_item_code and result.insurance_item_code:
            return (
                f"疑似接口翻译错误：HIS项目编码「{result.his_item_code}」与医保平台编码「{result.insurance_item_code}」不一致，"
                f"但项目名称一致或相似，可能为编码体系映射问题。"
                f"建议联系信息科核查接口映射表。"
            )
        return "疑似接口翻译错误：项目编码与医保平台不一致，建议核查接口映射表。"

    def _build_platform_calc_reason(self, result: ComparisonResult) -> str:
        """构建平台计算差异说明"""
        reasons = ["疑似平台计算差异"]

        if result.drg_code:
            reasons.append(f"DRG编码「{result.drg_code}」")

        max_rate = self._get_max_diff_rate(result)
        if max_rate:
            reasons.append(f"差异率{max_rate:.2f}%")

        reasons.append("可能原因：DRG权重更新导致费率变化、医保平台四舍五入方式与HIS不同等。")
        reasons.append("建议联系医保办核查费率版本和计算规则。")

        return "，".join(reasons)

    def _build_data_entry_reason(self, result: ComparisonResult) -> str:
        """构建录入失误说明"""
        error_type = self._detect_entry_error_type(result)
        diff_amount = self._get_max_diff_amount(result)

        reasons = [f"疑似录入失误（{error_type}）"]
        reasons.append(f"差异金额{diff_amount:.2f}元")

        if diff_amount >= 10000:
            reasons.append("影响金额较大，建议优先核查原始凭证。")
        elif diff_amount >= 1000:
            reasons.append("建议对对相关录入人员进行培训。")

        return "，".join(reasons)

    def _calculate_summary(self) -> AttributionSummary:
        """计算归因汇总"""
        summary = AttributionSummary()

        for result in self._results:
            summary.total_anomalies += 1

            diff_amount = result.details.get('diff_amount', 0.0)

            if result.attribution_type == AttributionType.INTERFACE_TRANSLATION_ERROR:
                summary.interface_error_count += 1
                summary.interface_error_amount += diff_amount
            elif result.attribution_type == AttributionType.PLATFORM_CALC_DIFF:
                summary.platform_calc_count += 1
                summary.platform_calc_amount += diff_amount
            elif result.attribution_type == AttributionType.DATA_ENTRY_ERROR:
                summary.data_entry_count += 1
                summary.data_entry_amount += diff_amount
            elif result.attribution_type == AttributionType.UNKNOWN:
                summary.unknown_count += 1
                summary.unknown_amount += diff_amount

            if result.confidence == AttributionConfidence.HIGH:
                summary.high_confidence_count += 1
            elif result.confidence == AttributionConfidence.MEDIUM:
                summary.medium_confidence_count += 1
            elif result.confidence == AttributionConfidence.LOW:
                summary.low_confidence_count += 1

        return summary

    def get_results(self) -> List[AttributionResult]:
        """获取归因结果"""
        return self._results

    def get_summary(self) -> AttributionSummary:
        """获取归因汇总"""
        return self._summary

    def get_results_by_type(self, attribution_type: AttributionType) -> List[AttributionResult]:
        """按归因类型筛选结果"""
        return [r for r in self._results if r.attribution_type == attribution_type]

    def get_high_confidence_results(self) -> List[AttributionResult]:
        """获取高置信度结果"""
        return [r for r in self._results if r.confidence == AttributionConfidence.HIGH]

    def get_results_dataframe(self):
        """获取归因结果的 DataFrame"""
        import pandas as pd
        data = [r.to_dict() for r in self._results]
        return pd.DataFrame(data)

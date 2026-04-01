"""多维度统计模块

实现多维度统计：
- 按科室/病区统计
- 按DRG大类统计
- 按归因类型统计
- 按时间段统计（可选）
"""

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Any
from collections import defaultdict

from .triple_comparison_engine import ComparisonResult, DiscrepancyType
from .attribution_engine import AttributionResult, AttributionType


@dataclass
class DepartmentStats:
    """科室统计"""
    department: str
    total_count: int = 0
    anomaly_count: int = 0
    total_diff_amount: float = 0.0
    by_discrepancy_type: Dict[str, int] = field(default_factory=dict)
    by_attribution_type: Dict[str, int] = field(default_factory=dict)


@dataclass
class DRGStats:
    """DRG统计"""
    drg_code: str
    drg_name: str
    total_count: int = 0
    anomaly_count: int = 0
    total_diff_amount: float = 0.0
    by_discrepancy_type: Dict[str, int] = field(default_factory=dict)
    by_attribution_type: Dict[str, int] = field(default_factory=dict)


@dataclass
class AttributionStats:
    """归因类型统计"""
    attribution_type: str
    count: int = 0
    total_amount: float = 0.0
    avg_diff_amount: float = 0.0
    high_confidence_count: int = 0
    medium_confidence_count: int = 0
    low_confidence_count: int = 0
    departments: List[str] = field(default_factory=list)
    drg_codes: List[str] = field(default_factory=list)


@dataclass
class MultiDimensionalStats:
    """多维度统计结果"""
    # 按科室统计
    by_department: Dict[str, DepartmentStats] = field(default_factory=dict)
    # 按DRG大类统计
    by_drg: Dict[str, DRGStats] = field(default_factory=dict)
    # 按归因类型统计
    by_attribution: Dict[str, AttributionStats] = field(default_factory=dict)
    # 时间趋势统计（按月份）
    by_month: Dict[str, Dict[str, Any]] = field(default_factory=dict)

    # 汇总
    total_anomalies: int = 0
    total_diff_amount: float = 0.0

    def get_top_departments(self, n: int = 10) -> List[DepartmentStats]:
        """获取异常金额排名前N的科室"""
        sorted_depts = sorted(
            self.by_department.values(),
            key=lambda x: x.total_diff_amount,
            reverse=True
        )
        return sorted_depts[:n]

    def get_top_drg(self, n: int = 10) -> List[DRGStats]:
        """获取异常金额排名前N的DRG"""
        sorted_drgs = sorted(
            self.by_drg.values(),
            key=lambda x: x.total_diff_amount,
            reverse=True
        )
        return sorted_drgs[:n]

    def get_department_summary(self) -> List[Dict[str, Any]]:
        """获取科室统计摘要（用于CLI/HTML）"""
        result = []
        for dept_stats in self.by_department.values():
            anomaly_rate = (
                dept_stats.anomaly_count / dept_stats.total_count * 100
                if dept_stats.total_count > 0 else 0
            )
            result.append({
                'department': dept_stats.department,
                'total_count': dept_stats.total_count,
                'anomaly_count': dept_stats.anomaly_count,
                'anomaly_rate': anomaly_rate,
                'total_diff_amount': dept_stats.total_diff_amount,
            })
        # 按异常金额排序
        result.sort(key=lambda x: x['total_diff_amount'], reverse=True)
        return result

    def get_drg_summary(self) -> List[Dict[str, Any]]:
        """获取DRG统计摘要（用于CLI/HTML）"""
        result = []
        for drg_stats in self.by_drg.values():
            anomaly_rate = (
                drg_stats.anomaly_count / drg_stats.total_count * 100
                if drg_stats.total_count > 0 else 0
            )
            result.append({
                'drg_code': drg_stats.drg_code,
                'drg_name': drg_stats.drg_name,
                'total_count': drg_stats.total_count,
                'anomaly_count': drg_stats.anomaly_count,
                'anomaly_rate': anomaly_rate,
                'total_diff_amount': drg_stats.total_diff_amount,
            })
        # 按异常金额排序
        result.sort(key=lambda x: x['total_diff_amount'], reverse=True)
        return result

    def get_attribution_summary(self) -> List[Dict[str, Any]]:
        """获取归因类型统计摘要（用于CLI/HTML）"""
        result = []
        for attr_stats in self.by_attribution.values():
            result.append({
                'attribution_type': attr_stats.attribution_type,
                'count': attr_stats.count,
                'total_amount': attr_stats.total_amount,
                'avg_diff_amount': attr_stats.avg_diff_amount,
                'high_confidence_count': attr_stats.high_confidence_count,
                'medium_confidence_count': attr_stats.medium_confidence_count,
                'low_confidence_count': attr_stats.low_confidence_count,
            })
        # 按金额排序
        result.sort(key=lambda x: x['total_amount'], reverse=True)
        return result


class StatisticsCalculator:
    """统计计算器"""

    def __init__(self):
        self._stats: Optional[MultiDimensionalStats] = None

    def calculate(
        self,
        comparison_results: List[ComparisonResult],
        attribution_results: List[AttributionResult]
    ) -> MultiDimensionalStats:
        """计算多维度统计

        Args:
            comparison_results: 比对结果列表
            attribution_results: 归因结果列表

        Returns:
            多维度统计结果
        """
        # 构建归因映射
        attribution_map = {
            (r.key.patient_id, r.key.visit_id, r.key.item_code): r
            for r in attribution_results
        }

        # 初始化统计结果
        stats = MultiDimensionalStats()

        # 按科室/DRG/归因类型分别统计
        department_stats: Dict[str, DepartmentStats] = defaultdict(
            lambda: DepartmentStats(department="未知科室")
        )
        drg_stats: Dict[str, DRGStats] = defaultdict(
            lambda: DRGStats(drg_code="未知", drg_name="未知DRG")
        )
        attribution_stats: Dict[str, AttributionStats] = defaultdict(
            lambda: AttributionStats(attribution_type="未知")
        )

        for result in comparison_results:
            # 获取关联的归因结果
            attr = attribution_map.get(
                (result.key.patient_id, result.key.visit_id, result.key.item_code)
            )

            # 计算最大差异金额
            max_diff_amount = self._get_max_diff_amount(result)
            max_diff_rate = self._get_max_diff_rate(result)

            # 判断是否是异常记录
            is_anomaly = result.discrepancy_type != DiscrepancyType.EXACT_MATCH

            # 科室统计
            dept = result.department or "未知科室"
            if dept not in department_stats:
                department_stats[dept] = DepartmentStats(department=dept)
            ds = department_stats[dept]
            ds.total_count += 1
            if is_anomaly:
                ds.anomaly_count += 1
                ds.total_diff_amount += max_diff_amount
                ds.by_discrepancy_type[result.discrepancy_type.value] = (
                    ds.by_discrepancy_type.get(result.discrepancy_type.value, 0) + 1
                )
                if attr:
                    ds.by_attribution_type[attr.attribution_type.value] = (
                        ds.by_attribution_type.get(attr.attribution_type.value, 0) + 1
                    )

            # DRG统计
            drg = result.drg_code or "未知"
            if drg not in drg_stats:
                drg_stats[drg] = DRGStats(drg_code=drg, drg_name=self._get_drg_name(drg))
            drg_s = drg_stats[drg]
            drg_s.total_count += 1
            if is_anomaly:
                drg_s.anomaly_count += 1
                drg_s.total_diff_amount += max_diff_amount
                drg_s.by_discrepancy_type[result.discrepancy_type.value] = (
                    drg_s.by_discrepancy_type.get(result.discrepancy_type.value, 0) + 1
                )
                if attr:
                    drg_s.by_attribution_type[attr.attribution_type.value] = (
                        drg_s.by_attribution_type.get(attr.attribution_type.value, 0) + 1
                    )

        # 归因类型统计
        for attr_result in attribution_results:
            at = attr_result.attribution_type.value
            if at not in attribution_stats:
                attribution_stats[at] = AttributionStats(attribution_type=at)
            at_s = attribution_stats[at]

            diff_amount = attr_result.details.get('diff_amount', 0.0)

            at_s.count += 1
            at_s.total_amount += diff_amount
            if at_s.count > 0:
                at_s.avg_diff_amount = at_s.total_amount / at_s.count

            if attr_result.confidence.value == "HIGH":
                at_s.high_confidence_count += 1
            elif attr_result.confidence.value == "MEDIUM":
                at_s.medium_confidence_count += 1
            elif attr_result.confidence.value == "LOW":
                at_s.low_confidence_count += 1

            # 记录涉及的科室和DRG
            key = (attr_result.key.patient_id, attr_result.key.visit_id, attr_result.key.item_code)
            for result in comparison_results:
                if (result.key.patient_id, result.key.visit_id, result.key.item_code) == key:
                    if result.department and result.department not in at_s.departments:
                        at_s.departments.append(result.department)
                    if result.drg_code and result.drg_code not in at_s.drg_codes:
                        at_s.drg_codes.append(result.drg_code)

        # 汇总
        stats.by_department = dict(department_stats)
        stats.by_drg = dict(drg_stats)
        stats.by_attribution = dict(attribution_stats)
        stats.total_anomalies = len([r for r in comparison_results
                                     if r.discrepancy_type != DiscrepancyType.EXACT_MATCH])
        stats.total_diff_amount = sum(
            r.details.get('diff_amount', 0.0) for r in attribution_results
        )

        self._stats = stats
        return stats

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

    def _get_drg_name(self, drg_code: str) -> str:
        """获取DRG名称（简化版）"""
        # 这里可以接入DRG字典，暂用代码作为名称
        return f"DRG-{drg_code}"

    def get_stats(self) -> Optional[MultiDimensionalStats]:
        """获取统计结果"""
        return self._stats
"""HTML报告生成器

使用 Jinja2 模板生成HTML报告，包含：
- 差异概览卡片
- ECharts可视化（差异分布饼图、金额差异柱状图）
- 归因分类汇总
- 差异明细表格
- 整改建议清单
"""

import os
from datetime import datetime
from pathlib import Path
from typing import List, Optional, Dict, Any

from jinja2 import Environment, FileSystemLoader, select_autoescape

from ..reconciliation.triple_comparison_engine import (
    ComparisonResult, ComparisonSummary, DiscrepancyType
)
from ..reconciliation.attribution_engine import (
    AttributionResult, AttributionSummary, AttributionType, AttributionConfidence
)
from ..reconciliation.statistics import MultiDimensionalStats


class HTMLGenerator:
    """HTML报告生成器

    生成包含可视化图表的HTML格式比对报告。
    """

    # 归因类型中文名称映射
    ATTRIBUTION_TYPE_NAMES = {
        AttributionType.INTERFACE_TRANSLATION_ERROR: "接口翻译错误",
        AttributionType.PLATFORM_CALC_DIFF: "平台计算差异",
        AttributionType.DATA_ENTRY_ERROR: "录入失误",
        AttributionType.UNKNOWN: "未知原因",
    }

    # 归因类型颜色映射（用于ECharts）
    ATTRIBUTION_TYPE_COLORS = {
        AttributionType.INTERFACE_TRANSLATION_ERROR: "#17a2b8",
        AttributionType.PLATFORM_CALC_DIFF: "#007bff",
        AttributionType.DATA_ENTRY_ERROR: "#e83e8c",
        AttributionType.UNKNOWN: "#6c757d",
    }

    def __init__(self, template_dir: Optional[str] = None):
        """初始化HTML生成器

        Args:
            template_dir: 模板目录路径，默认为 src/reporting/templates/
        """
        if template_dir is None:
            # 默认为 src/reporting/templates/
            template_dir = os.path.join(
                os.path.dirname(__file__), 'templates'
            )

        self.template_dir = template_dir
        self.env = Environment(
            loader=FileSystemLoader(template_dir),
            autoescape=select_autoescape(['html', 'xml'])
        )

    def generate(
        self,
        comparison_results: List[ComparisonResult],
        comparison_summary: ComparisonSummary,
        attribution_results: List[AttributionResult],
        attribution_summary: AttributionSummary,
        output_path: str,
        title: str = "医保三账比对报告",
        data_time_range: Optional[str] = None,
        stats: Optional[MultiDimensionalStats] = None
    ) -> str:
        """生成HTML报告

        Args:
            comparison_results: 比对结果列表
            comparison_summary: 比对汇总
            attribution_results: 归因结果列表
            attribution_summary: 归因汇总
            output_path: 输出HTML文件路径
            title: 报告标题
            data_time_range: 数据时间范围（可选）
            stats: 多维度统计结果（可选）

        Returns:
            生成的HTML文件路径
        """
        # 准备报告数据
        report_data = self._prepare_report_data(
            comparison_results,
            comparison_summary,
            attribution_results,
            attribution_summary,
            title,
            data_time_range,
            stats
        )

        # 渲染模板
        template = self.env.get_template('report_template.html')
        html_content = template.render(**report_data)

        # 确保输出目录存在
        output_dir = os.path.dirname(output_path)
        if output_dir:
            os.makedirs(output_dir, exist_ok=True)

        # 写入文件
        with open(output_path, 'w', encoding='utf-8') as f:
            f.write(html_content)

        return output_path

    def _prepare_report_data(
        self,
        comparison_results: List[ComparisonResult],
        comparison_summary: ComparisonSummary,
        attribution_results: List[AttributionResult],
        attribution_summary: AttributionSummary,
        title: str,
        data_time_range: Optional[str],
        stats: Optional[MultiDimensionalStats] = None
    ) -> Dict[str, Any]:
        """准备报告数据

        Returns:
            传递给模板的上下文数据字典
        """
        # 构建归因映射
        attribution_map = {
            (r.key.patient_id, r.key.visit_id, r.key.item_code): r
            for r in attribution_results
        }

        # 过滤异常记录（用于明细表）
        anomaly_results = [
            r for r in comparison_results
            if r.discrepancy_type != DiscrepancyType.EXACT_MATCH
        ]

        # 准备差异明细数据
        diff_details = []
        for result in anomaly_results:
            attr = attribution_map.get(
                (result.key.patient_id, result.key.visit_id, result.key.item_code)
            )
            diff_details.append(self._format_diff_detail(result, attr))

        # 计算异常率
        anomaly_rate = 0.0
        if comparison_summary.total_records > 0:
            anomaly_count = (
                comparison_summary.major_diff_count
                + comparison_summary.record_missing_count
                + comparison_summary.record_extra_count
            )
            anomaly_rate = anomaly_count / comparison_summary.total_records * 100

        # 准备ECharts图表数据
        pie_chart_data = self._prepare_pie_chart_data(attribution_summary)
        bar_chart_data = self._prepare_bar_chart_data(attribution_summary)
        diff_rate_distribution = self._prepare_diff_rate_distribution(comparison_results)

        # 归因类型汇总（用于表格）
        attribution_summary_rows = [
            {
                'type': '接口翻译错误',
                'type_key': AttributionType.INTERFACE_TRANSLATION_ERROR.value,
                'count': attribution_summary.interface_error_count,
                'amount': attribution_summary.interface_error_amount,
                'color': self.ATTRIBUTION_TYPE_COLORS[AttributionType.INTERFACE_TRANSLATION_ERROR]
            },
            {
                'type': '平台计算差异',
                'type_key': AttributionType.PLATFORM_CALC_DIFF.value,
                'count': attribution_summary.platform_calc_count,
                'amount': attribution_summary.platform_calc_amount,
                'color': self.ATTRIBUTION_TYPE_COLORS[AttributionType.PLATFORM_CALC_DIFF]
            },
            {
                'type': '录入失误',
                'type_key': AttributionType.DATA_ENTRY_ERROR.value,
                'count': attribution_summary.data_entry_count,
                'amount': attribution_summary.data_entry_amount,
                'color': self.ATTRIBUTION_TYPE_COLORS[AttributionType.DATA_ENTRY_ERROR]
            },
            {
                'type': '未知原因',
                'type_key': AttributionType.UNKNOWN.value,
                'count': attribution_summary.unknown_count,
                'amount': attribution_summary.unknown_amount,
                'color': self.ATTRIBUTION_TYPE_COLORS[AttributionType.UNKNOWN]
            },
        ]

        # 整改建议
        rectification_suggestions = self._prepare_rectification_suggestions(
            attribution_summary, attribution_results
        )

        # 多维度统计
        dept_stats = []
        drg_stats = []
        if stats:
            dept_stats = stats.get_department_summary()[:10]  # 限制前10
            drg_stats = stats.get_drg_summary()[:10]  # 限制前10

        return {
            'title': title,
            'generated_time': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
            'data_time_range': data_time_range or '未指定',

            # 概览卡片数据
            'total_records': comparison_summary.total_records,
            'exact_match_count': comparison_summary.exact_match_count,
            'minor_diff_count': comparison_summary.minor_diff_count,
            'major_diff_count': comparison_summary.major_diff_count,
            'record_missing_count': comparison_summary.record_missing_count,
            'anomaly_rate': anomaly_rate,
            'total_diff_amount': comparison_summary.total_diff_amount,
            'his_insurance_diff': comparison_summary.his_insurance_diff_total,
            'his_selfpay_diff': comparison_summary.his_selfpay_diff_total,
            'insurance_selfpay_diff': comparison_summary.insurance_selfpay_diff_total,

            # 归因汇总
            'attribution_summary_rows': attribution_summary_rows,
            'total_anomalies': attribution_summary.total_anomalies,

            # 图表数据
            'pie_chart_data': pie_chart_data,
            'bar_chart_data': bar_chart_data,
            'diff_rate_distribution': diff_rate_distribution,

            # 差异明细
            'diff_details': diff_details,
            'diff_details_json': self._to_json(diff_details),

            # 整改建议
            'rectification_suggestions': rectification_suggestions,

            # 多维度统计
            'dept_stats': dept_stats,
            'dept_stats_json': self._to_json(dept_stats),
            'drg_stats': drg_stats,
            'drg_stats_json': self._to_json(drg_stats),
            'has_statistics': stats is not None and len(dept_stats) > 0,
        }

    def _format_diff_detail(
        self,
        result: ComparisonResult,
        attr: Optional[AttributionResult]
    ) -> Dict[str, Any]:
        """格式化单条差异明细"""
        # 计算最大差异金额和差异率
        max_diff_amount = 0.0
        if result.diff_his_insurance is not None:
            max_diff_amount = max(max_diff_amount, abs(result.diff_his_insurance))
        if result.diff_his_selfpay is not None:
            max_diff_amount = max(max_diff_amount, abs(result.diff_his_selfpay))
        if result.diff_insurance_selfpay is not None:
            max_diff_amount = max(max_diff_amount, abs(result.diff_insurance_selfpay))

        max_diff_rate = 0.0
        if result.diff_rate_his_insurance is not None:
            max_diff_rate = max(max_diff_rate, abs(result.diff_rate_his_insurance))
        if result.diff_rate_his_selfpay is not None:
            max_diff_rate = max(max_diff_rate, abs(result.diff_rate_his_selfpay))
        if result.diff_rate_insurance_selfpay is not None:
            max_diff_rate = max(max_diff_rate, abs(result.diff_rate_insurance_selfpay))

        # 获取归因信息
        attr_type_name = ""
        attr_confidence = ""
        attr_reason = ""
        if attr:
            attr_type_name = self.ATTRIBUTION_TYPE_NAMES.get(
                attr.attribution_type, attr.attribution_type.value
            )
            attr_confidence = attr.confidence.value
            attr_reason = attr.reason

        return {
            'patient_id': result.key.patient_id or '-',
            'visit_id': result.key.visit_id or '-',
            'item_code': result.key.item_code or '-',
            'his_amount': result.his_amount,
            'insurance_amount': result.insurance_amount,
            'self_pay_amount': result.self_pay_amount,
            'diff_amount': max_diff_amount,
            'diff_rate': max_diff_rate,
            'discrepancy_type': result.discrepancy_type.value,
            'attr_type': attr.attribution_type.value if attr else '',
            'attr_type_name': attr_type_name,
            'attr_confidence': attr_confidence,
            'attr_reason': attr_reason,
            'department': result.department or '-',
            'diagnosis': result.diagnosis or '-',
            'drg_code': result.drg_code or '-',
        }

    def _prepare_pie_chart_data(self, summary: AttributionSummary) -> str:
        """准备饼图数据（归因类型分布）"""
        data = []
        if summary.interface_error_count > 0:
            data.append({
                'name': '接口翻译错误',
                'value': summary.interface_error_count,
                'color': self.ATTRIBUTION_TYPE_COLORS[AttributionType.INTERFACE_TRANSLATION_ERROR]
            })
        if summary.platform_calc_count > 0:
            data.append({
                'name': '平台计算差异',
                'value': summary.platform_calc_count,
                'color': self.ATTRIBUTION_TYPE_COLORS[AttributionType.PLATFORM_CALC_DIFF]
            })
        if summary.data_entry_count > 0:
            data.append({
                'name': '录入失误',
                'value': summary.data_entry_count,
                'color': self.ATTRIBUTION_TYPE_COLORS[AttributionType.DATA_ENTRY_ERROR]
            })
        if summary.unknown_count > 0:
            data.append({
                'name': '未知原因',
                'value': summary.unknown_count,
                'color': self.ATTRIBUTION_TYPE_COLORS[AttributionType.UNKNOWN]
            })
        return self._to_json(data)

    def _prepare_bar_chart_data(self, summary: AttributionSummary) -> str:
        """准备柱状图数据（各类归因金额）"""
        data = [
            {
                'name': '接口翻译错误',
                'value': summary.interface_error_amount,
                'color': self.ATTRIBUTION_TYPE_COLORS[AttributionType.INTERFACE_TRANSLATION_ERROR]
            },
            {
                'name': '平台计算差异',
                'value': summary.platform_calc_amount,
                'color': self.ATTRIBUTION_TYPE_COLORS[AttributionType.PLATFORM_CALC_DIFF]
            },
            {
                'name': '录入失误',
                'value': summary.data_entry_amount,
                'color': self.ATTRIBUTION_TYPE_COLORS[AttributionType.DATA_ENTRY_ERROR]
            },
            {
                'name': '未知原因',
                'value': summary.unknown_amount,
                'color': self.ATTRIBUTION_TYPE_COLORS[AttributionType.UNKNOWN]
            },
        ]
        return self._to_json(data)

    def _prepare_diff_rate_distribution(
        self,
        results: List[ComparisonResult]
    ) -> str:
        """准备差异率分布数据（用于直方图）"""
        # 分布区间：0-0.1%, 0.1-1%, 1-5%, 5-10%, >10%
        buckets = {
            '0-0.1%': 0,
            '0.1-1%': 0,
            '1-5%': 0,
            '5-10%': 0,
            '>10%': 0
        }

        for result in results:
            if result.discrepancy_type == DiscrepancyType.EXACT_MATCH:
                continue

            max_rate = 0.0
            if result.diff_rate_his_insurance is not None:
                max_rate = max(max_rate, abs(result.diff_rate_his_insurance))
            if result.diff_rate_his_selfpay is not None:
                max_rate = max(max_rate, abs(result.diff_rate_his_selfpay))
            if result.diff_rate_insurance_selfpay is not None:
                max_rate = max(max_rate, abs(result.diff_rate_insurance_selfpay))

            if max_rate < 0.1:
                buckets['0-0.1%'] += 1
            elif max_rate < 1.0:
                buckets['0.1-1%'] += 1
            elif max_rate < 5.0:
                buckets['1-5%'] += 1
            elif max_rate < 10.0:
                buckets['5-10%'] += 1
            else:
                buckets['>10%'] += 1

        data = [
            {'name': k, 'value': v}
            for k, v in buckets.items()
        ]
        return self._to_json(data)

    def _prepare_rectification_suggestions(
        self,
        summary: AttributionSummary,
        results: List[AttributionResult]
    ) -> List[Dict[str, Any]]:
        """准备整改建议"""
        suggestions = []

        def _calculate_priority(amount: float) -> str:
            """根据金额计算优先级：HIGH(>10000), MEDIUM(1000-10000), LOW(<1000)"""
            if amount > 10000:
                return "HIGH"
            elif amount >= 1000:
                return "MEDIUM"
            else:
                return "LOW"

        # 接口翻译错误建议
        if summary.interface_error_count > 0:
            priority = _calculate_priority(summary.interface_error_amount)
            suggestions.append({
                'category': '接口翻译错误',
                'priority': priority,
                'priority_color': '#dc3545' if priority == 'HIGH' else ('#ffc107' if priority == 'MEDIUM' else '#28a745'),
                'count': summary.interface_error_count,
                'amount': summary.interface_error_amount,
                'suggestion': '建议更新接口映射表，联系信息科核查编码体系对应关系。',
                'workload': '约2-4小时（取决于映射表规模）'
            })

        # 平台计算差异建议
        if summary.platform_calc_count > 0:
            priority = _calculate_priority(summary.platform_calc_amount)
            suggestions.append({
                'category': '平台计算差异',
                'priority': priority,
                'priority_color': '#dc3545' if priority == 'HIGH' else ('#ffc107' if priority == 'MEDIUM' else '#28a745'),
                'count': summary.platform_calc_count,
                'amount': summary.platform_calc_amount,
                'suggestion': '建议核查DRG费率版本，联系医保办确认计算规则和四舍五入方式。',
                'workload': '约1-2小时'
            })

        # 录入失误建议
        if summary.data_entry_count > 0:
            priority = _calculate_priority(summary.data_entry_amount)
            suggestions.append({
                'category': '录入失误',
                'priority': priority,
                'priority_color': '#dc3545' if priority == 'HIGH' else ('#ffc107' if priority == 'MEDIUM' else '#28a745'),
                'count': summary.data_entry_count,
                'amount': summary.data_entry_amount,
                'suggestion': '建议核查原始凭证，对相关录入人员进行培训，规范录入流程。',
                'workload': '约3-5小时（含人工核查）'
            })

        # 未知原因建议
        if summary.unknown_count > 0:
            priority = _calculate_priority(summary.unknown_amount)
            suggestions.append({
                'category': '未知原因',
                'priority': priority,
                'priority_color': '#dc3545' if priority == 'HIGH' else ('#ffc107' if priority == 'MEDIUM' else '#28a745'),
                'count': summary.unknown_count,
                'amount': summary.unknown_amount,
                'suggestion': '建议提交人工复核，保留原始凭证待查。',
                'workload': '待定（需人工介入）'
            })

        return suggestions

    def _to_json(self, data) -> str:
        """转换为JSON字符串（用于JavaScript）"""
        import json
        return json.dumps(data, ensure_ascii=False)
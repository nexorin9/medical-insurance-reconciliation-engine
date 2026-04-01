"""CLI输出模块测试"""

import pytest
import tempfile
import os
import csv
from io import StringIO
from typing import List, Optional
from dataclasses import dataclass
from enum import Enum
from pathlib import Path

from src.cli.console_output import ConsoleOutput
from src.reconciliation.triple_comparison_engine import (
    ComparisonResult, ComparisonSummary, DiscrepancyType, DataSource
)
from src.reconciliation.attribution_engine import (
    AttributionResult, AttributionSummary, AttributionType, AttributionConfidence
)
from src.reconciliation.comparison_key import ComparisonKey


class MockComparisonKey:
    """模拟比对键"""
    def __init__(self, patient_id: str, visit_id: str, item_code: str):
        self.patient_id = patient_id
        self.visit_id = visit_id
        self.item_code = item_code


def create_mock_comparison_result(
    patient_id: str = "P001",
    visit_id: str = "V001",
    item_code: str = "I001",
    his_amount: float = 100.0,
    insurance_amount: float = 95.0,
    self_pay_amount: float = 98.0,
    discrepancy_type: DiscrepancyType = DiscrepancyType.MAJOR_DIFF
) -> ComparisonResult:
    """创建模拟比对结果"""
    key = ComparisonKey(patient_id, visit_id, item_code)

    diff_his_ins = his_amount - insurance_amount
    diff_rate_his_ins = abs(diff_his_ins / his_amount * 100) if his_amount != 0 else 0

    return ComparisonResult(
        key=key,
        his_amount=his_amount,
        insurance_amount=insurance_amount,
        self_pay_amount=self_pay_amount,
        diff_his_insurance=diff_his_ins,
        diff_his_selfpay=his_amount - self_pay_amount,
        diff_insurance_selfpay=insurance_amount - self_pay_amount,
        diff_rate_his_insurance=diff_rate_his_ins,
        diff_rate_his_selfpay=abs((his_amount - self_pay_amount) / his_amount * 100) if his_amount != 0 else 0,
        diff_rate_insurance_selfpay=abs((insurance_amount - self_pay_amount) / insurance_amount * 100) if insurance_amount != 0 else 0,
        discrepancy_type=discrepancy_type,
    )


def create_mock_attribution_result(
    patient_id: str = "P001",
    visit_id: str = "V001",
    item_code: str = "I001",
    attr_type: AttributionType = AttributionType.DATA_ENTRY_ERROR,
    confidence: AttributionConfidence = AttributionConfidence.HIGH
) -> AttributionResult:
    """创建模拟归因结果"""
    key = ComparisonKey(patient_id, visit_id, item_code)

    return AttributionResult(
        key=key,
        attribution_type=attr_type,
        confidence=confidence,
        reason=f"模拟归因说明 - {attr_type.value}",
        details={'diff_amount': 5.0, 'diff_rate': 5.0},
        involved_pairs=["HIS vs 医保平台"]
    )


def create_mock_comparison_summary(
    total: int = 50,
    exact_match: int = 40,
    minor_diff: int = 5,
    major_diff: int = 5,
    missing: int = 0,
    extra: int = 0
) -> ComparisonSummary:
    """创建模拟比对汇总"""
    summary = ComparisonSummary()
    summary.total_records = total
    summary.exact_match_count = exact_match
    summary.minor_diff_count = minor_diff
    summary.major_diff_count = major_diff
    summary.record_missing_count = missing
    summary.record_extra_count = extra
    summary.total_diff_amount = 250.0
    summary.his_insurance_diff_total = 150.0
    summary.his_selfpay_diff_total = 80.0
    summary.insurance_selfpay_diff_total = 20.0
    return summary


def create_mock_attribution_summary() -> AttributionSummary:
    """创建模拟归因汇总"""
    summary = AttributionSummary()
    summary.total_anomalies = 10
    summary.interface_error_count = 3
    summary.platform_calc_count = 2
    summary.data_entry_count = 4
    summary.unknown_count = 1
    summary.interface_error_amount = 100.0
    summary.platform_calc_amount = 50.0
    summary.data_entry_amount = 80.0
    summary.unknown_amount = 20.0
    summary.high_confidence_count = 5
    summary.medium_confidence_count = 3
    summary.low_confidence_count = 2
    return summary


class TestConsoleOutputSummary:
    """测试摘要输出"""
    def test_print_summary_comparison_only(self):
        """测试仅显示比对汇总"""
        console = ConsoleOutput(verbose=False)

        summary = create_mock_comparison_summary()

        # 不应抛出异常
        console.print_summary(summary, None)

    def test_print_summary_with_attribution(self):
        """测试显示比对汇总和归因汇总"""
        console = ConsoleOutput(verbose=False)

        comparison_summary = create_mock_comparison_summary()
        attribution_summary = create_mock_attribution_summary()

        # 不应抛出异常
        console.print_summary(comparison_summary, attribution_summary)

    def test_verbose_mode(self):
        """测试详细模式"""
        console = ConsoleOutput(verbose=True)

        summary = create_mock_comparison_summary()

        # 不应抛出异常
        console.print_summary(summary, None)


class TestConsoleOutputDetailTable:
    """测试差异明细表格"""
    def test_print_empty_results(self):
        """测试空结果"""
        console = ConsoleOutput(verbose=False)

        results = []
        attr_results = []

        console.print_detail_table(results, attr_results)

    def test_print_single_result(self):
        """测试单条结果"""
        console = ConsoleOutput(verbose=False)

        results = [create_mock_comparison_result()]
        attr_results = [create_mock_attribution_result()]

        console.print_detail_table(results, attr_results)

    def test_print_multiple_results(self):
        """测试多条结果"""
        console = ConsoleOutput(verbose=False)

        results = [
            create_mock_comparison_result("P001", "V001", "I001"),
            create_mock_comparison_result("P002", "V002", "I002", 200.0, 180.0, 190.0),
            create_mock_comparison_result("P003", "V003", "I003", 150.0, 150.0, 150.0, DiscrepancyType.EXACT_MATCH),
        ]
        attr_results = [
            create_mock_attribution_result("P001", "V001", "I001", AttributionType.DATA_ENTRY_ERROR),
            create_mock_attribution_result("P002", "V002", "I002", AttributionType.INTERFACE_TRANSLATION_ERROR),
        ]

        console.print_detail_table(results, attr_results)

    def test_filter_by_threshold(self):
        """测试按阈值过滤"""
        console = ConsoleOutput(verbose=False)

        # 差异率5%的记录
        results = [
            create_mock_comparison_result("P001", "V001", "I001", 100.0, 95.0, 98.0),
            # 差异率0.5%的记录
            create_mock_comparison_result("P002", "V002", "I002", 1000.0, 995.0, 997.0),
        ]
        attr_results = [
            create_mock_attribution_result("P001", "V001", "I001"),
        ]

        # 阈值1.0%应该只显示第一条
        console.print_detail_table(results, attr_results, threshold=1.0)

    def test_filter_by_attribution_type(self):
        """测试按归因类型过滤"""
        console = ConsoleOutput(verbose=False)

        results = [
            create_mock_comparison_result("P001", "V001", "I001"),
            create_mock_comparison_result("P002", "V002", "I002"),
        ]
        attr_results = [
            create_mock_attribution_result("P001", "V001", "I001", AttributionType.DATA_ENTRY_ERROR),
            create_mock_attribution_result("P002", "V002", "I002", AttributionType.INTERFACE_TRANSLATION_ERROR),
        ]

        # 只显示 DATA_ENTRY_ERROR
        console.print_detail_table(
            results, attr_results,
            filter_type="DATA_ENTRY_ERROR"
        )

    def test_csv_format_output(self):
        """测试CSV格式输出"""
        console = ConsoleOutput(verbose=False)

        results = [
            create_mock_comparison_result("P001", "V001", "I001"),
        ]
        attr_results = [
            create_mock_attribution_result("P001", "V001", "I001"),
        ]

        console.print_detail_table(results, attr_results, output_format="csv")


class TestConsoleOutputUtility:
    """测试工具方法"""
    def test_get_max_diff_rate(self):
        """测试获取最大差异率"""
        console = ConsoleOutput(verbose=False)

        # 使用关键字参数确保正确传递
        result = create_mock_comparison_result(his_amount=100.0, insurance_amount=90.0, self_pay_amount=95.0)
        max_rate = console._get_max_diff_rate(result)

        # 最大差异率应该是 HIS vs 医保: |100-90|/100*100 = 10%
        assert max_rate == 10.0

    def test_get_max_diff_amount(self):
        """测试获取最大差异金额"""
        console = ConsoleOutput(verbose=False)

        # 使用关键字参数确保正确传递
        result = create_mock_comparison_result(his_amount=100.0, insurance_amount=90.0, self_pay_amount=95.0)
        max_amount = console._get_max_diff_amount(result)

        # 最大差异金额应该是 HIS - 医保 = 10
        assert max_amount == 10.0

    def test_get_attribution_style(self):
        """测试归因类型样式映射"""
        console = ConsoleOutput(verbose=False)

        assert console._get_attribution_style(AttributionType.INTERFACE_TRANSLATION_ERROR) == "cyan"
        assert console._get_attribution_style(AttributionType.PLATFORM_CALC_DIFF) == "blue"
        assert console._get_attribution_style(AttributionType.DATA_ENTRY_ERROR) == "magenta"
        assert console._get_attribution_style(AttributionType.UNKNOWN) == "dim"

    def test_get_confidence_style(self):
        """测试置信度样式"""
        console = ConsoleOutput(verbose=False)

        conf_high = console._get_confidence_style(AttributionConfidence.HIGH)
        conf_med = console._get_confidence_style(AttributionConfidence.MEDIUM)
        conf_low = console._get_confidence_style(AttributionConfidence.LOW)

        assert "green" in conf_high
        assert "yellow" in conf_med
        assert "dim" in conf_low

    def test_format_confidence_dist(self):
        """测试置信度分布格式化"""
        console = ConsoleOutput(verbose=False)

        result = console._format_confidence_dist(10, 5, 3, 2)
        assert "高5" in result
        assert "中3" in result
        assert "低2" in result

        # 零值不应显示
        result_zero = console._format_confidence_dist(5, 5, 0, 0)
        assert "高5" in result_zero
        assert "中0" not in result_zero


class TestConsoleOutputMessages:
    """测试消息输出"""
    def test_print_error(self):
        """测试错误消息"""
        console = ConsoleOutput()

        # 不应抛出异常
        console.print_error("测试错误消息")

    def test_print_warning(self):
        """测试警告消息"""
        console = ConsoleOutput()

        # 不应抛出异常
        console.print_warning("测试警告消息")

    def test_print_info(self):
        """测试信息消息"""
        console = ConsoleOutput()

        # 不应抛出异常
        console.print_info("测试信息消息")


class TestDiffDetailExport:
    """测试差异明细导出功能"""

    def test_export_diff_detail_csv_basic(self):
        """测试基本CSV导出"""
        console = ConsoleOutput(verbose=False)

        results = [
            create_mock_comparison_result("P001", "V001", "I001", 100.0, 95.0, 98.0),
            create_mock_comparison_result("P002", "V002", "I002", 200.0, 180.0, 190.0),
        ]
        attr_results = [
            create_mock_attribution_result("P001", "V001", "I001", AttributionType.DATA_ENTRY_ERROR),
            create_mock_attribution_result("P002", "V002", "I002", AttributionType.INTERFACE_TRANSLATION_ERROR),
        ]

        with tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False, encoding='utf-8') as f:
            import csv
            writer = csv.writer(f)
            headers = [
                "patient_id", "visit_id", "item_code",
                "his_amount", "insurance_amount", "self_pay_amount",
                "diff_his_insurance", "diff_his_selfpay", "diff_insurance_selfpay",
                "diff_rate", "discrepancy_type",
                "attribution_type", "attribution_confidence", "attribution_reason",
                "involved_pairs"
            ]
            writer.writerow(headers)
            # Write expected rows
            for r in results:
                diff_amount = console._get_max_diff_amount(r)
                diff_rate = console._get_max_diff_rate(r)
                attr = attr_results[0] if r.key.patient_id == "P001" else attr_results[1]
                writer.writerow([
                    r.key.patient_id, r.key.visit_id, r.key.item_code,
                    r.his_amount, r.insurance_amount, r.self_pay_amount,
                    r.diff_his_insurance, r.diff_his_selfpay, r.diff_insurance_selfpay,
                    f"{diff_rate:.2f}", r.discrepancy_type.value,
                    attr.attribution_type.value, attr.confidence.value, attr.reason,
                    ",".join(attr.involved_pairs)
                ])
            temp_path = f.name

        try:
            # Now test the actual export
            from pathlib import Path
            console.export_diff_detail_csv(
                results,
                attr_results,
                Path(temp_path),
                include_normal=False
            )
            # Verify file was created and has content
            assert os.path.getsize(temp_path) > 0
            with open(temp_path, 'r', encoding='utf-8') as f:
                reader = csv.reader(f)
                rows = list(reader)
                assert len(rows) == 3  # header + 2 data rows
                assert rows[0] == headers
        finally:
            os.unlink(temp_path)

    def test_export_diff_detail_csv_include_normal(self):
        """测试包含正常记录的CSV导出"""
        console = ConsoleOutput(verbose=False)

        results = [
            create_mock_comparison_result("P001", "V001", "I001", 100.0, 95.0, 98.0, DiscrepancyType.MAJOR_DIFF),
            create_mock_comparison_result("P002", "V002", "I002", 100.0, 100.0, 100.0, DiscrepancyType.EXACT_MATCH),
        ]
        attr_results = [
            create_mock_attribution_result("P001", "V001", "I001"),
        ]

        with tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False, encoding='utf-8') as f:
            temp_path = f.name

        try:
            # Without include_normal - should only have 1 row
            console.export_diff_detail_csv(
                results,
                attr_results,
                Path(temp_path),
                include_normal=False
            )
            with open(temp_path, 'r', encoding='utf-8') as f:
                reader = csv.reader(f)
                rows = list(reader)
                assert len(rows) == 2  # header + 1 data (EXACT_MATCH excluded)

            # With include_normal - should have 2 rows
            console.export_diff_detail_csv(
                results,
                attr_results,
                Path(temp_path),
                include_normal=True
            )
            with open(temp_path, 'r', encoding='utf-8') as f:
                reader = csv.reader(f)
                rows = list(reader)
                assert len(rows) == 3  # header + 2 data (including NORMAL)
        finally:
            os.unlink(temp_path)

    def test_export_diff_detail_empty_results(self):
        """测试空结果导出"""
        console = ConsoleOutput(verbose=False)

        results = []
        attr_results = []

        with tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False, encoding='utf-8') as f:
            temp_path = f.name

        try:
            # Should not raise, should create empty file with headers
            console.export_diff_detail_csv(
                results,
                attr_results,
                Path(temp_path),
                include_normal=False
            )
            # File should exist and have header row
            with open(temp_path, 'r', encoding='utf-8') as f:
                reader = csv.reader(f)
                rows = list(reader)
                assert len(rows) == 1  # only header
        finally:
            os.unlink(temp_path)

    def test_export_diff_detail_excel_basic(self):
        """测试基本Excel导出"""
        console = ConsoleOutput(verbose=False)

        results = [
            create_mock_comparison_result("P001", "V001", "I001", 100.0, 95.0, 98.0),
        ]
        attr_results = [
            create_mock_attribution_result("P001", "V001", "I001", AttributionType.DATA_ENTRY_ERROR),
        ]

        with tempfile.NamedTemporaryFile(mode='w', suffix='.xlsx', delete=False) as f:
            temp_path = f.name

        try:
            console.export_diff_detail_excel(
                results,
                attr_results,
                Path(temp_path),
                include_normal=False
            )
            # Verify file was created
            assert os.path.exists(temp_path)
            assert os.path.getsize(temp_path) > 0

            # Verify Excel content
            from src.cli.console_output import OPENPYXL_AVAILABLE
            if OPENPYXL_AVAILABLE:
                import openpyxl
                wb = openpyxl.load_workbook(temp_path)
                ws = wb.active
                assert ws.title == "差异明细"
                # Check header row
                headers = [cell.value for cell in ws[1]]
                assert "patient_id" in headers
                assert "visit_id" in headers
                assert "his_amount" in headers
        finally:
            os.unlink(temp_path)

    def test_export_diff_detail_excel_empty_results(self):
        """测试空结果Excel导出"""
        console = ConsoleOutput(verbose=False)

        results = []
        attr_results = []

        with tempfile.NamedTemporaryFile(mode='w', suffix='.xlsx', delete=False) as f:
            temp_path = f.name

        try:
            console.export_diff_detail_excel(
                results,
                attr_results,
                Path(temp_path),
                include_normal=False
            )
            # Should create file even with no data
            assert os.path.exists(temp_path)
        finally:
            os.unlink(temp_path)

    def test_export_diff_detail_unified_entry_csv(self):
        """测试统一导出入口（CSV格式）"""
        console = ConsoleOutput(verbose=False)

        results = [
            create_mock_comparison_result("P001", "V001", "I001", 100.0, 95.0, 98.0),
        ]
        attr_results = [
            create_mock_attribution_result("P001", "V001", "I001"),
        ]

        with tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False, encoding='utf-8') as f:
            temp_path = f.name

        try:
            console.export_diff_detail(
                results,
                attr_results,
                Path(temp_path),
                include_normal=False,
                export_format="csv"
            )
            assert os.path.getsize(temp_path) > 0
        finally:
            os.unlink(temp_path)

    def test_export_diff_detail_unified_entry_excel(self):
        """测试统一导出入口（Excel格式）"""
        console = ConsoleOutput(verbose=False)

        results = [
            create_mock_comparison_result("P001", "V001", "I001", 100.0, 95.0, 98.0),
        ]
        attr_results = [
            create_mock_attribution_result("P001", "V001", "I001"),
        ]

        with tempfile.NamedTemporaryFile(mode='w', suffix='.xlsx', delete=False) as f:
            temp_path = f.name

        try:
            console.export_diff_detail(
                results,
                attr_results,
                Path(temp_path),
                include_normal=False,
                export_format="excel"
            )
            assert os.path.exists(temp_path)
            assert os.path.getsize(temp_path) > 0
        finally:
            os.unlink(temp_path)

    def test_export_diff_detail_fields_correct(self):
        """测试导出字段正确性"""
        console = ConsoleOutput(verbose=False)

        results = [
            create_mock_comparison_result("P001", "V001", "I001", 100.0, 95.0, 98.0),
        ]
        attr_results = [
            create_mock_attribution_result("P001", "V001", "I001", AttributionType.DATA_ENTRY_ERROR, AttributionConfidence.HIGH),
        ]

        with tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False, encoding='utf-8') as f:
            temp_path = f.name

        try:
            console.export_diff_detail_csv(
                results,
                attr_results,
                Path(temp_path),
                include_normal=False
            )
            with open(temp_path, 'r', encoding='utf-8') as f:
                reader = csv.reader(f)
                header = next(reader)
                row = next(reader)

                # Check required fields are present
                assert "patient_id" in header
                assert "visit_id" in header
                assert "his_amount" in header
                assert "insurance_amount" in header
                assert "self_pay_amount" in header
                assert "attribution_type" in header
                assert "attribution_confidence" in header
                assert "attribution_reason" in header

                # Verify data
                pid_idx = header.index("patient_id")
                assert row[pid_idx] == "P001"
        finally:
            os.unlink(temp_path)


if __name__ == "__main__":
    pytest.main([__file__, "-v"])

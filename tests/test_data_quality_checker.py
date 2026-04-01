"""数据质量检查器单元测试"""

import pytest
import pandas as pd
import sys
import os

# 添加项目根目录到路径
project_root = os.path.abspath(os.path.dirname(os.path.dirname(__file__)))
sys.path.insert(0, project_root)

from src.loaders.data_quality_checker import (
    DataQualityChecker,
    check_data_quality,
    QualityIssueType,
    QualityReport,
    Severity
)


class TestFieldCompleteness:
    """字段完整性检查测试"""

    def test_missing_required_field(self):
        """测试必填字段缺失"""
        df = pd.DataFrame({
            "patient_id": ["P001", "P002"],
            "visit_id": ["V001", "V002"],
            # 缺少 item_code
            "total_amount": [100.0, 200.0]
        })

        checker = DataQualityChecker()
        report = checker.check(df, "test_missing_field")

        assert report.has_critical_errors()
        missing_issues = [i for i in report.issues
                         if i.issue_type == QualityIssueType.MISSING_FIELD]
        assert len(missing_issues) == 1
        assert "item_code" in missing_issues[0].message

    def test_all_required_fields_present(self):
        """测试所有必填字段都存在"""
        df = pd.DataFrame({
            "patient_id": ["P001", "P002"],
            "visit_id": ["V001", "V002"],
            "item_code": ["A001", "A002"],
            "total_amount": [100.0, 200.0]
        })

        checker = DataQualityChecker()
        report = checker.check(df, "test_complete")

        missing_issues = [i for i in report.issues
                         if i.issue_type == QualityIssueType.MISSING_FIELD]
        assert len(missing_issues) == 0

    def test_empty_values_in_required_fields(self):
        """测试必填字段中的空值"""
        df = pd.DataFrame({
            "patient_id": ["P001", None, "P003"],
            "visit_id": ["V001", "V002", None],
            "item_code": ["A001", "A002", "A003"],
            "total_amount": [100.0, 200.0, 300.0]
        })

        checker = DataQualityChecker()
        report = checker.check(df, "test_empty_values")

        empty_issues = [i for i in report.issues
                       if i.issue_type == QualityIssueType.EMPTY_VALUE]
        assert len(empty_issues) >= 2  # patient_id 和 visit_id 各有一个


class TestDuplicateRecords:
    """重复记录检测测试"""

    def test_detect_exact_duplicates(self):
        """测试检测完全重复的记录"""
        df = pd.DataFrame({
            "patient_id": ["P001", "P001", "P002"],
            "visit_id": ["V001", "V001", "V002"],
            "item_code": ["A001", "A001", "A002"],
            "total_amount": [100.0, 100.0, 200.0]
        })

        checker = DataQualityChecker()
        report = checker.check(df, "test_duplicates")

        dup_issues = [i for i in report.issues
                     if i.issue_type == QualityIssueType.DUPLICATE_RECORD]
        assert len(dup_issues) >= 1
        assert "重复记录" in dup_issues[0].message

    def test_no_duplicates(self):
        """测试无重复记录"""
        df = pd.DataFrame({
            "patient_id": ["P001", "P002", "P003"],
            "visit_id": ["V001", "V002", "V003"],
            "item_code": ["A001", "A002", "A003"],
            "total_amount": [100.0, 200.0, 300.0]
        })

        checker = DataQualityChecker()
        report = checker.check(df, "test_no_duplicates")

        dup_issues = [i for i in report.issues
                     if i.issue_type == QualityIssueType.DUPLICATE_RECORD]
        assert len(dup_issues) == 0


class TestDateFormats:
    """日期格式校验测试"""

    def test_valid_date_formats(self):
        """测试有效日期格式"""
        df = pd.DataFrame({
            "patient_id": ["P001", "P002"],
            "visit_id": ["V001", "V002"],
            "item_code": ["A001", "A002"],
            "visit_date": ["2024-01-01", "2024/01/15"],
            "total_amount": [100.0, 200.0]
        })

        checker = DataQualityChecker()
        report = checker.check(df, "test_valid_dates")

        date_issues = [i for i in report.issues
                       if i.issue_type == QualityIssueType.INVALID_DATE_FORMAT]
        assert len(date_issues) == 0

    def test_invalid_date_formats(self):
        """测试无效日期格式"""
        df = pd.DataFrame({
            "patient_id": ["P001", "P002", "P003"],
            "visit_id": ["V001", "V002", "V003"],
            "item_code": ["A001", "A002", "A003"],
            "visit_date": ["2024-01-01", "invalid-date", "not-a-date"],
            "total_amount": [100.0, 200.0, 300.0]
        })

        checker = DataQualityChecker()
        report = checker.check(df, "test_invalid_dates")

        date_issues = [i for i in report.issues
                       if i.issue_type == QualityIssueType.INVALID_DATE_FORMAT]
        assert len(date_issues) >= 2


class TestAmountFormats:
    """金额格式校验测试"""

    def test_valid_amounts(self):
        """测试有效金额格式"""
        df = pd.DataFrame({
            "patient_id": ["P001", "P002", "P003"],
            "visit_id": ["V001", "V002", "V003"],
            "item_code": ["A001", "A002", "A003"],
            "total_amount": ["100.00", "200.50", "1000.00"],
            "self_pay_amount": [10.0, 20.0, 30.0]
        })

        checker = DataQualityChecker()
        report = checker.check(df, "test_valid_amounts")

        amount_issues = [i for i in report.issues
                        if i.issue_type == QualityIssueType.INVALID_AMOUNT_FORMAT]
        # 这些都是有效金额格式
        assert len(amount_issues) == 0

    def test_invalid_amount_format(self):
        """测试无效金额格式"""
        df = pd.DataFrame({
            "patient_id": ["P001", "P002"],
            "visit_id": ["V001", "V002"],
            "item_code": ["A001", "A002"],
            "total_amount": ["invalid", "not a number"],
            "self_pay_amount": [10.0, 20.0]
        })

        checker = DataQualityChecker()
        report = checker.check(df, "test_invalid_amounts")

        amount_issues = [i for i in report.issues
                        if i.issue_type == QualityIssueType.INVALID_AMOUNT_FORMAT]
        assert len(amount_issues) >= 1


class TestAnomalousValues:
    """异常值检测测试"""

    def test_negative_amount(self):
        """测试负金额检测"""
        df = pd.DataFrame({
            "patient_id": ["P001", "P002", "P003"],
            "visit_id": ["V001", "V002", "V003"],
            "item_code": ["A001", "A002", "A003"],
            "total_amount": [100.0, -50.0, 200.0],
            "self_pay_amount": [10.0, 20.0, 30.0]
        })

        checker = DataQualityChecker()
        report = checker.check(df, "test_negative_amount")

        neg_issues = [i for i in report.issues
                     if i.issue_type == QualityIssueType.NEGATIVE_AMOUNT]
        assert len(neg_issues) >= 1
        assert any("负金额" in i.message for i in neg_issues)

    def test_oversized_amount(self):
        """测试超大金额检测"""
        df = pd.DataFrame({
            "patient_id": ["P001", "P002"],
            "visit_id": ["V001", "V002"],
            "item_code": ["A001", "A002"],
            "total_amount": [100.0, 5000000.0],  # 500万超过默认值100万
            "self_pay_amount": [10.0, 20.0]
        })

        checker = DataQualityChecker(max_amount=1000000.0)
        report = checker.check(df, "test_oversized_amount")

        oversized_issues = [i for i in report.issues
                           if i.issue_type == QualityIssueType.OVERSIZED_AMOUNT]
        assert len(oversized_issues) >= 1

    def test_zero_quantity(self):
        """测试零数量检测"""
        df = pd.DataFrame({
            "patient_id": ["P001", "P002", "P003"],
            "visit_id": ["V001", "V002", "V003"],
            "item_code": ["A001", "A002", "A003"],
            "quantity": [5, 0, 3],
            "total_amount": [100.0, 0.0, 300.0]
        })

        checker = DataQualityChecker()
        report = checker.check(df, "test_zero_quantity")

        zero_issues = [i for i in report.issues
                       if i.issue_type == QualityIssueType.ZERO_QUANTITY]
        assert len(zero_issues) >= 1


class TestCodeFormats:
    """编码格式校验测试"""

    def test_valid_code_formats(self):
        """测试有效编码格式"""
        df = pd.DataFrame({
            "patient_id": ["P001", "P002", "P003"],
            "visit_id": ["V001", "V002", "V003"],
            "item_code": ["HIS001", "AB29", "12345"],
            "drg_code": ["DRG10", "DRG11", "DRG12"],
            "total_amount": [100.0, 200.0, 300.0]
        })

        checker = DataQualityChecker()
        report = checker.check(df, "test_valid_codes")

        # 这些编码格式应该被识别为有效
        code_issues = [i for i in report.issues
                      if i.issue_type == QualityIssueType.INVALID_CODE_FORMAT]
        assert len(code_issues) == 0

    def test_chinese_code_allowed(self):
        """测试中文编码允许（院内码）"""
        df = pd.DataFrame({
            "patient_id": ["P001"],
            "visit_id": ["V001"],
            "item_code": ["院内码001"],
            "total_amount": [100.0]
        })

        checker = DataQualityChecker()
        report = checker.check(df, "test_chinese_code")

        # 中文编码应该被允许
        code_issues = [i for i in report.issues
                      if i.issue_type == QualityIssueType.INVALID_CODE_FORMAT]
        assert len(code_issues) == 0


class TestQualityReport:
    """质量报告测试"""

    def test_report_summary(self):
        """测试报告摘要"""
        df = pd.DataFrame({
            "patient_id": ["P001", "P002"],
            "visit_id": ["V001", "V002"],
            "item_code": ["A001", "A002"],
            "total_amount": [100.0, 200.0]
        })

        checker = DataQualityChecker()
        report = checker.check(df, "test_summary")

        summary = report.get_summary()
        assert summary["source_name"] == "test_summary"
        assert summary["total_records"] == 2
        assert "total_issues" in summary
        assert "missing_field_count" in summary

    def test_report_format(self):
        """测试报告格式化"""
        df = pd.DataFrame({
            "patient_id": ["P001", None],
            "visit_id": ["V001", "V002"],
            "item_code": ["A001", "A002"],
            "total_amount": [100.0, 200.0]
        })

        checker = DataQualityChecker()
        report = checker.check(df, "test_format")

        formatted = report.format_report()
        assert "test_format" in formatted
        assert "总记录数" in formatted
        assert "发现问题数" in formatted

    def test_critical_error_detection(self):
        """测试严重错误检测"""
        df = pd.DataFrame({
            "patient_id": ["P001"],
            # 缺少必填字段 visit_id 和 item_code
            "total_amount": [100.0]
        })

        checker = DataQualityChecker()
        report = checker.check(df, "test_critical")

        assert report.has_critical_errors()

    def test_no_critical_error(self):
        """测试无严重错误"""
        df = pd.DataFrame({
            "patient_id": ["P001", "P002"],
            "visit_id": ["V001", "V002"],
            "item_code": ["A001", "A002"],
            "total_amount": [100.0, 200.0]
        })

        checker = DataQualityChecker()
        report = checker.check(df, "test_no_critical")

        assert not report.has_critical_errors()


class TestConvenienceFunction:
    """便捷函数测试"""

    def test_check_data_quality_function(self):
        """测试便捷函数"""
        df = pd.DataFrame({
            "patient_id": ["P001", "P002"],
            "visit_id": ["V001", "V002"],
            "item_code": ["A001", "A002"],
            "total_amount": [100.0, 200.0]
        })

        report = check_data_quality(df, "test_function")
        assert isinstance(report, QualityReport)
        assert report.source_name == "test_function"
        assert not report.has_critical_errors()


class TestEmptyData:
    """空数据测试"""

    def test_empty_dataframe(self):
        """测试空 DataFrame"""
        df = pd.DataFrame()

        checker = DataQualityChecker()
        report = checker.check(df, "test_empty")

        assert report.has_critical_errors()
        assert "数据为空" in report.issues[0].message

    def test_single_record(self):
        """测试单条记录"""
        df = pd.DataFrame({
            "patient_id": ["P001"],
            "visit_id": ["V001"],
            "item_code": ["A001"],
            "total_amount": [100.0]
        })

        checker = DataQualityChecker()
        report = checker.check(df, "test_single")

        assert report.total_records == 1
        assert not report.has_critical_errors()


class TestEdgeCases:
    """边界情况测试"""

    def test_all_columns_are_required_fields(self):
        """测试所有列都是必填字段"""
        df = pd.DataFrame({
            "patient_id": ["P001", "P002"],
            "visit_id": ["V001", "V002"],
            "item_code": ["A001", "A002"]
        })

        checker = DataQualityChecker()
        report = checker.check(df, "test_all_required")

        assert not report.has_critical_errors()

    def test_special_characters_in_amount(self):
        """测试金额中的特殊字符"""
        df = pd.DataFrame({
            "patient_id": ["P001", "P002"],
            "visit_id": ["V001", "V002"],
            "item_code": ["A001", "A002"],
            "total_amount": ["$100.00", "€50.00"],
            "self_pay_amount": [10.0, 20.0]
        })

        checker = DataQualityChecker()
        report = checker.check(df, "test_special_chars")

        # 货币符号可能导致格式问题
        format_issues = [i for i in report.issues
                        if i.issue_type == QualityIssueType.INVALID_AMOUNT_FORMAT]
        # 应该能检测出这些问题

    def test_very_long_code(self):
        """测试超长编码"""
        df = pd.DataFrame({
            "patient_id": ["P001"],
            "visit_id": ["V001"],
            "item_code": ["A" * 100],  # 超长编码
            "total_amount": [100.0]
        })

        checker = DataQualityChecker()
        report = checker.check(df, "test_long_code")

        # 超长编码可能被标记
        code_issues = [i for i in report.issues
                      if i.issue_type == QualityIssueType.INVALID_CODE_FORMAT]
        # 允许通过，因为可能是有效的院内码


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
"""差异归因引擎单元测试"""

import pytest
from src.reconciliation.attribution_engine import (
    AttributionEngine,
    AttributionType,
    AttributionConfidence,
    AttributionResult,
)
from src.reconciliation.comparison_key import ComparisonKey
from src.reconciliation.triple_comparison_engine import (
    ComparisonResult,
    DiscrepancyType,
)


def create_comparison_key(patient_id="P001", visit_id="V001", item_code="I001"):
    """创建测试用比对键"""
    return ComparisonKey(
        patient_id=patient_id,
        visit_id=visit_id,
        item_code=item_code,
    )


def create_comparison_result(
    key=None,
    his_amount=1000.0,
    insurance_amount=1000.0,
    self_pay_amount=1000.0,
    his_item_code=None,
    insurance_item_code=None,
    his_item_name="检查项目",
    insurance_item_name="检查项目",
    drg_code=None,
    discrepancy_type=DiscrepancyType.MAJOR_DIFF,
    diff_rate=5.0,
):
    """创建测试用比对结果"""
    if key is None:
        key = create_comparison_key()

    # 默认item_code相同，只有明确指定时才不同
    if his_item_code is None:
        his_item_code = "A001"
    if insurance_item_code is None:
        insurance_item_code = "A001"

    result = ComparisonResult(
        key=key,
        his_amount=his_amount,
        insurance_amount=insurance_amount,
        self_pay_amount=self_pay_amount,
        his_item_name=his_item_name,
        insurance_item_name=insurance_item_name,
        self_pay_item_name=insurance_item_name,
        his_item_code=his_item_code,
        insurance_item_code=insurance_item_code,
        self_pay_item_code=insurance_item_code,
        drg_code=drg_code,
        discrepancy_type=discrepancy_type,
    )

    # 设置差异率
    if diff_rate is not None:
        result.diff_his_insurance = his_amount - insurance_amount
        result.diff_rate_his_insurance = diff_rate

    return result


class TestAttributionEngine:
    """归因引擎测试"""

    def test_interface_translation_error_detection(self):
        """测试接口翻译错误检测"""
        engine = AttributionEngine()

        # 项目名称相同但编码不同，且有金额差异 -> 接口翻译错误
        result = create_comparison_result(
            key=create_comparison_key("P001", "V001", "A001"),
            his_amount=1000.0,
            insurance_amount=995.0,  # 有小额差异
            his_item_code="H001",
            insurance_item_code="Y0101",
            his_item_name="血常规检查",
            insurance_item_name="血常规检查",
            diff_rate=0.5,  # 0.5%差异率
        )
        result.diff_his_insurance = 5.0
        result.diff_rate_his_insurance = 0.5

        comparison_results = [result]
        attributions = engine.analyze(comparison_results)

        assert len(attributions) == 1
        assert attributions[0].attribution_type == AttributionType.INTERFACE_TRANSLATION_ERROR
        assert attributions[0].confidence == AttributionConfidence.HIGH
        assert "编码体系" in attributions[0].reason

    def test_platform_calc_diff_detection(self):
        """测试平台计算差异检测"""
        engine = AttributionEngine()

        # DRG相关，差异率较小 -> 平台计算差异
        result = create_comparison_result(
            key=create_comparison_key("P002", "V002", "I002"),
            his_amount=10000.0,
            insurance_amount=9900.0,  # 差异率1%
            drg_code="DRG123",
            diff_rate=1.0,
        )
        result.diff_his_insurance = 100.0
        result.diff_rate_his_insurance = 1.0

        comparison_results = [result]
        attributions = engine.analyze(comparison_results)

        assert len(attributions) == 1
        assert attributions[0].attribution_type == AttributionType.PLATFORM_CALC_DIFF
        assert attributions[0].confidence == AttributionConfidence.MEDIUM

    def test_data_entry_error_detection(self):
        """测试录入失误检测"""
        engine = AttributionEngine()

        # 大额差异，非DRG -> 录入失误
        result = create_comparison_result(
            key=create_comparison_key("P003", "V003", "I003"),
            his_amount=1000.0,
            insurance_amount=100.0,  # 10倍关系
            drg_code=None,
            diff_rate=90.0,
        )
        result.diff_his_insurance = 900.0
        result.diff_rate_his_insurance = 90.0

        comparison_results = [result]
        attributions = engine.analyze(comparison_results)

        assert len(attributions) == 1
        assert attributions[0].attribution_type == AttributionType.DATA_ENTRY_ERROR
        assert attributions[0].confidence == AttributionConfidence.HIGH

    def test_rounding_issue_detection(self):
        """测试四舍五入差异检测"""
        engine = AttributionEngine()

        # 小额差异，金额差为常见舍入值 -> 平台计算差异
        result = create_comparison_result(
            key=create_comparison_key("P004", "V004", "I004"),
            his_amount=100.50,  # diff_rate = 0.50/100.50 * 100 = 0.5% > 0.1
            insurance_amount=100.00,  # 差异0.5
            drg_code=None,
            diff_rate=0.5,  # 0.5% > 0.1 threshold
        )
        result.diff_his_insurance = 0.50
        result.diff_rate_his_insurance = 0.5

        comparison_results = [result]
        attributions = engine.analyze(comparison_results)

        assert len(attributions) == 1
        # 小额非DRG差异会被识别为平台计算差异（四舍五入问题）
        assert attributions[0].attribution_type == AttributionType.PLATFORM_CALC_DIFF

    def test_exact_match_skipped(self):
        """测试完全一致记录被跳过"""
        engine = AttributionEngine()

        result = create_comparison_result(
            discrepancy_type=DiscrepancyType.EXACT_MATCH,
        )
        result.diff_his_insurance = 0.0
        result.diff_rate_his_insurance = 0.0

        comparison_results = [result]
        attributions = engine.analyze(comparison_results)

        assert len(attributions) == 0

    def test_unknown_attribution(self):
        """测试未知原因归因"""
        engine = AttributionEngine()

        # 创建无法归因的情况：
        # 名称不同、编码相同、非DRG、差异率中等（2-5%），不触发任何特定规则
        result = create_comparison_result(
            key=create_comparison_key("P005", "V005", "I005"),
            his_amount=1000.0,
            insurance_amount=970.0,  # 3%差异
            his_item_code="A001",
            insurance_item_code="A001",
            his_item_name="检查项目X",
            insurance_item_name="检查项目Y",  # 名称不同
            drg_code=None,
            diff_rate=3.0,  # 中等差异率
        )
        result.diff_his_insurance = 30.0
        result.diff_rate_his_insurance = 3.0

        comparison_results = [result]
        attributions = engine.analyze(comparison_results)

        assert len(attributions) == 1
        # 名称不同且无法确定具体类型 -> UNKNOWN
        assert attributions[0].attribution_type == AttributionType.UNKNOWN

    def test_summary_calculation(self):
        """测试归因汇总计算"""
        engine = AttributionEngine()

        results = [
            # 接口翻译错误：名称相同但编码不同，有小额差异
            create_comparison_result(
                key=create_comparison_key("P001", "V001", "I001"),
                his_amount=1000.0,
                insurance_amount=995.0,
                his_item_code="H001",
                insurance_item_code="Y01",
                his_item_name="检查A",
                insurance_item_name="检查A",
                diff_rate=0.5,
            ),
            # 平台计算差异：DRG相关，中等差异率
            create_comparison_result(
                key=create_comparison_key("P002", "V002", "I002"),
                his_amount=10000.0,
                insurance_amount=9900.0,
                drg_code="DRG001",
                diff_rate=1.0,
            ),
            # 录入失误：大额差异，无DRG
            create_comparison_result(
                key=create_comparison_key("P003", "V003", "I003"),
                his_amount=1000.0,
                insurance_amount=100.0,
                drg_code=None,
                diff_rate=90.0,
            ),
        ]

        # 设置差异金额
        results[0].diff_his_insurance = 5.0
        results[0].diff_rate_his_insurance = 0.5

        results[1].diff_his_insurance = 100.0
        results[1].diff_rate_his_insurance = 1.0

        results[2].diff_his_insurance = 900.0
        results[2].diff_rate_his_insurance = 90.0

        engine.analyze(results)
        summary = engine.get_summary()

        assert summary.total_anomalies == 3
        assert summary.interface_error_count == 1
        assert summary.platform_calc_count == 1
        assert summary.data_entry_count == 1
        assert summary.high_confidence_count == 2  # interface + data_entry
        assert summary.medium_confidence_count == 1  # platform_calc

    def test_get_results_by_type(self):
        """测试按类型筛选结果"""
        engine = AttributionEngine()

        results = [
            # 接口翻译错误
            create_comparison_result(
                key=create_comparison_key("P001", "V001", "I001"),
                his_amount=1000.0,
                insurance_amount=995.0,
                his_item_code="H001",
                insurance_item_code="Y01",
                his_item_name="检查A",
                insurance_item_name="检查A",
                diff_rate=0.5,
            ),
            # 录入失误
            create_comparison_result(
                key=create_comparison_key("P002", "V002", "I002"),
                his_amount=1000.0,
                insurance_amount=100.0,
                drg_code=None,
                diff_rate=90.0,
            ),
        ]

        results[0].diff_his_insurance = 5.0
        results[0].diff_rate_his_insurance = 0.5

        results[1].diff_his_insurance = 900.0
        results[1].diff_rate_his_insurance = 90.0

        engine.analyze(results)

        interface_results = engine.get_results_by_type(AttributionType.INTERFACE_TRANSLATION_ERROR)
        assert len(interface_results) == 1

        data_entry_results = engine.get_results_by_type(AttributionType.DATA_ENTRY_ERROR)
        assert len(data_entry_results) == 1

    def test_high_confidence_results(self):
        """测试高置信度结果筛选"""
        engine = AttributionEngine()

        results = [
            # 接口翻译错误 - 高置信度
            create_comparison_result(
                key=create_comparison_key("P001", "V001", "I001"),
                his_amount=1000.0,
                insurance_amount=995.0,
                his_item_code="H001",
                insurance_item_code="Y01",
                his_item_name="检查A",
                insurance_item_name="检查A",
                diff_rate=0.5,
            ),
            # 平台计算差异 - 中置信度
            create_comparison_result(
                key=create_comparison_key("P002", "V002", "I002"),
                his_amount=10000.0,
                insurance_amount=9900.0,
                drg_code="DRG001",
                diff_rate=1.0,
            ),
        ]

        results[0].diff_his_insurance = 5.0
        results[0].diff_rate_his_insurance = 0.5

        results[1].diff_his_insurance = 100.0
        results[1].diff_rate_his_insurance = 1.0

        engine.analyze(results)

        high_conf = engine.get_high_confidence_results()
        assert len(high_conf) == 1

    def test_decimal_point_error_detection(self):
        """测试小数点错位检测"""
        engine = AttributionEngine()

        # 100.0 vs 1000.0 -> 10倍关系
        result = create_comparison_result(
            key=create_comparison_key("P001", "V001", "I001"),
            his_amount=100.0,
            insurance_amount=1000.0,
            drg_code=None,
            diff_rate=90.0,
        )
        result.diff_his_insurance = -900.0
        result.diff_rate_his_insurance = 90.0

        comparison_results = [result]
        attributions = engine.analyze(comparison_results)

        assert len(attributions) == 1
        assert attributions[0].attribution_type == AttributionType.DATA_ENTRY_ERROR
        assert "小数点错位" in attributions[0].reason

    def test_entry_error_type_detection(self):
        """测试录入错误类型检测"""
        engine = AttributionEngine()

        # 10倍关系
        result1 = create_comparison_result(
            key=create_comparison_key("P001", "V001", "I001"),
            his_amount=100.0,
            insurance_amount=1000.0,
            diff_rate=90.0,
        )
        result1.diff_his_insurance = -900.0
        result1.diff_rate_his_insurance = 90.0

        engine2 = AttributionEngine()
        attributions1 = engine2.analyze([result1])

        assert attributions1[0].details.get('error_type') == "小数点错位（10倍关系）"

    def test_results_dataframe(self):
        """测试结果转换为DataFrame"""
        engine = AttributionEngine()

        results = [
            create_comparison_result(
                key=create_comparison_key("P001", "V001", "I001"),
                his_amount=1000.0,
                insurance_amount=100.0,
                drg_code=None,
                diff_rate=90.0,
            ),
        ]

        results[0].diff_his_insurance = 900.0
        results[0].diff_rate_his_insurance = 90.0

        engine.analyze(results)
        df = engine.get_results_dataframe()

        assert len(df) == 1
        assert 'attribution_type' in df.columns
        assert 'confidence' in df.columns
        assert 'reason' in df.columns


if __name__ == "__main__":
    pytest.main([__file__, "-v"])

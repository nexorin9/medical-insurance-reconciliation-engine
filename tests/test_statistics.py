"""多维度统计模块测试"""

import pytest
from src.reconciliation.statistics import (
    StatisticsCalculator, MultiDimensionalStats,
    DepartmentStats, DRGStats, AttributionStats
)
from src.reconciliation.triple_comparison_engine import (
    ComparisonResult, ComparisonSummary, DiscrepancyType, ComparisonKey
)
from src.reconciliation.attribution_engine import (
    AttributionResult, AttributionType, AttributionConfidence
)


@pytest.fixture
def sample_comparison_results():
    """创建示例比对结果"""
    results = []

    # 创建一些测试数据
    test_data = [
        # 科室1, DRG1, 有差异
        ("P001", "V001", "ITEM001", 1000.0, 900.0, None, "DRG001", "内科"),
        # 科室1, DRG1, 有差异
        ("P002", "V002", "ITEM002", 2000.0, 1800.0, 1900.0, "DRG001", "内科"),
        # 科室2, DRG2, 完全一致
        ("P003", "V003", "ITEM003", 3000.0, 3000.0, 3000.0, "DRG002", "外科"),
        # 科室2, DRG2, 有差异
        ("P004", "V004", "ITEM004", 1500.0, 1400.0, None, "DRG002", "外科"),
        # 科室3, DRG3, 有差异
        ("P005", "V005", "ITEM005", 5000.0, 4500.0, 4800.0, "DRG003", "儿科"),
    ]

    for i, (pid, vid, item, his_amt, ins_amt, sp_amt, drg, dept) in enumerate(test_data):
        key = ComparisonKey(patient_id=pid, visit_id=vid, item_code=item)

        diff_his_ins = his_amt - ins_amt if ins_amt is not None else None
        diff_his_sp = his_amt - sp_amt if sp_amt is not None else None
        diff_ins_sp = ins_amt - sp_amt if (ins_amt is not None and sp_amt is not None) else None

        diff_rate_his_ins = abs(diff_his_ins / his_amt * 100) if diff_his_ins is not None else None
        diff_rate_his_sp = abs(diff_his_sp / his_amt * 100) if diff_his_sp is not None else None
        diff_rate_ins_sp = abs(diff_ins_sp / ins_amt * 100) if diff_ins_sp is not None else None

        # 判断差异类型
        if his_amt == ins_amt == (sp_amt or ins_amt):
            disc_type = DiscrepancyType.EXACT_MATCH
        elif diff_rate_his_ins is not None and diff_rate_his_ins > 1.0:
            disc_type = DiscrepancyType.MAJOR_DIFF
        else:
            disc_type = DiscrepancyType.MINOR_DIFF

        result = ComparisonResult(
            key=key,
            his_amount=his_amt,
            insurance_amount=ins_amt,
            self_pay_amount=sp_amt,
            drg_code=drg,
            department=dept,
            diff_his_insurance=diff_his_ins,
            diff_his_selfpay=diff_his_sp,
            diff_insurance_selfpay=diff_ins_sp,
            diff_rate_his_insurance=diff_rate_his_ins,
            diff_rate_his_selfpay=diff_rate_his_sp,
            diff_rate_insurance_selfpay=diff_rate_ins_sp,
            discrepancy_type=disc_type,
        )
        results.append(result)

    return results


@pytest.fixture
def sample_attribution_results():
    """创建示例归因结果"""
    results = []

    test_data = [
        ("P001", "V001", "ITEM001", AttributionType.INTERFACE_TRANSLATION_ERROR, AttributionConfidence.HIGH, 100.0),
        ("P002", "V002", "ITEM002", AttributionType.PLATFORM_CALC_DIFF, AttributionConfidence.MEDIUM, 200.0),
        ("P004", "V004", "ITEM004", AttributionType.DATA_ENTRY_ERROR, AttributionConfidence.HIGH, 100.0),
        ("P005", "V005", "ITEM005", AttributionType.UNKNOWN, AttributionConfidence.LOW, 500.0),
    ]

    for pid, vid, item, attr_type, conf, diff_amt in test_data:
        key = ComparisonKey(patient_id=pid, visit_id=vid, item_code=item)
        result = AttributionResult(
            key=key,
            attribution_type=attr_type,
            confidence=conf,
            reason="测试归因",
            details={'diff_amount': diff_amt, 'diff_rate': 10.0},
            involved_pairs=["HIS vs 医保平台"],
        )
        results.append(result)

    return results


class TestStatisticsCalculator:
    """统计计算器测试"""

    def test_calculate_basic(self, sample_comparison_results, sample_attribution_results):
        """测试基本统计计算"""
        calc = StatisticsCalculator()
        stats = calc.calculate(sample_comparison_results, sample_attribution_results)

        assert stats is not None
        assert isinstance(stats, MultiDimensionalStats)

    def test_department_statistics(self, sample_comparison_results, sample_attribution_results):
        """测试科室统计"""
        calc = StatisticsCalculator()
        stats = calc.calculate(sample_comparison_results, sample_attribution_results)

        # 应该有3个科室
        assert len(stats.by_department) == 3
        assert "内科" in stats.by_department
        assert "外科" in stats.by_department
        assert "儿科" in stats.by_department

        # 检查内科统计
        dept_stats = stats.by_department["内科"]
        assert dept_stats.total_count == 2
        assert dept_stats.anomaly_count == 2
        assert dept_stats.total_diff_amount > 0

    def test_drg_statistics(self, sample_comparison_results, sample_attribution_results):
        """测试DRG统计"""
        calc = StatisticsCalculator()
        stats = calc.calculate(sample_comparison_results, sample_attribution_results)

        # 应该有3个DRG
        assert len(stats.by_drg) == 3
        assert "DRG001" in stats.by_drg
        assert "DRG002" in stats.by_drg
        assert "DRG003" in stats.by_drg

        # DRG001有2条记录，2条异常（两条记录的差异率都>1%）
        drg_stats = stats.by_drg["DRG001"]
        assert drg_stats.total_count == 2
        assert drg_stats.anomaly_count == 2  # P001和P002都是异常（P003完全一致但属于DRG002）

    def test_attribution_statistics(self, sample_comparison_results, sample_attribution_results):
        """测试归因类型统计"""
        calc = StatisticsCalculator()
        stats = calc.calculate(sample_comparison_results, sample_attribution_results)

        # 应该有4种归因类型（根据sample_attribution_results）
        assert len(stats.by_attribution) == 4
        assert AttributionType.INTERFACE_TRANSLATION_ERROR.value in stats.by_attribution
        assert AttributionType.PLATFORM_CALC_DIFF.value in stats.by_attribution
        assert AttributionType.DATA_ENTRY_ERROR.value in stats.by_attribution
        assert AttributionType.UNKNOWN.value in stats.by_attribution

        # 检查接口翻译错误统计
        attr_stats = stats.by_attribution[AttributionType.INTERFACE_TRANSLATION_ERROR.value]
        assert attr_stats.count == 1
        assert attr_stats.total_amount == 100.0
        assert attr_stats.high_confidence_count == 1

    def test_top_departments(self, sample_comparison_results, sample_attribution_results):
        """测试获取TOP科室"""
        calc = StatisticsCalculator()
        stats = calc.calculate(sample_comparison_results, sample_attribution_results)

        top_depts = stats.get_top_departments(n=2)
        assert len(top_depts) <= 2
        # 按异常金额排序，第一个应该是金额最高的
        if len(top_depts) >= 2:
            assert top_depts[0].total_diff_amount >= top_depts[1].total_diff_amount

    def test_top_drg(self, sample_comparison_results, sample_attribution_results):
        """测试获取TOP DRG"""
        calc = StatisticsCalculator()
        stats = calc.calculate(sample_comparison_results, sample_attribution_results)

        top_drgs = stats.get_top_drg(n=2)
        assert len(top_drgs) <= 2

    def test_department_summary(self, sample_comparison_results, sample_attribution_results):
        """测试科室统计摘要"""
        calc = StatisticsCalculator()
        stats = calc.calculate(sample_comparison_results, sample_attribution_results)

        summary = stats.get_department_summary()
        assert isinstance(summary, list)
        assert len(summary) == 3

        # 检查摘要字段
        for item in summary:
            assert 'department' in item
            assert 'total_count' in item
            assert 'anomaly_count' in item
            assert 'anomaly_rate' in item
            assert 'total_diff_amount' in item

        # 验证按金额排序
        amounts = [item['total_diff_amount'] for item in summary]
        assert amounts == sorted(amounts, reverse=True)

    def test_drg_summary(self, sample_comparison_results, sample_attribution_results):
        """测试DRG统计摘要"""
        calc = StatisticsCalculator()
        stats = calc.calculate(sample_comparison_results, sample_attribution_results)

        summary = stats.get_drg_summary()
        assert isinstance(summary, list)
        assert len(summary) == 3

        # 检查摘要字段
        for item in summary:
            assert 'drg_code' in item
            assert 'total_count' in item
            assert 'anomaly_count' in item
            assert 'total_diff_amount' in item

    def test_attribution_summary(self, sample_comparison_results, sample_attribution_results):
        """测试归因类型统计摘要"""
        calc = StatisticsCalculator()
        stats = calc.calculate(sample_comparison_results, sample_attribution_results)

        summary = stats.get_attribution_summary()
        assert isinstance(summary, list)

        # 检查摘要字段
        for item in summary:
            assert 'attribution_type' in item
            assert 'count' in item
            assert 'total_amount' in item
            assert 'avg_diff_amount' in item
            assert 'high_confidence_count' in item

    def test_empty_results(self):
        """测试空结果处理"""
        calc = StatisticsCalculator()
        stats = calc.calculate([], [])

        assert stats.total_anomalies == 0
        assert stats.total_diff_amount == 0.0
        assert len(stats.by_department) == 0
        assert len(stats.by_drg) == 0
        assert len(stats.by_attribution) == 0

    def test_total_anomalies(self, sample_comparison_results, sample_attribution_results):
        """测试异常总数统计"""
        calc = StatisticsCalculator()
        stats = calc.calculate(sample_comparison_results, sample_attribution_results)

        # 应该只有4条异常（排除完全一致的P003）
        assert stats.total_anomalies == 4
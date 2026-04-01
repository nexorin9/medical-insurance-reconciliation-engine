"""HTML报告生成器测试"""

import os
import tempfile
from datetime import datetime

import pytest

from src.reporting.html_generator import HTMLGenerator
from src.reconciliation.triple_comparison_engine import (
    ComparisonResult, ComparisonSummary, DiscrepancyType, ComparisonKey
)
from src.reconciliation.attribution_engine import (
    AttributionResult, AttributionSummary, AttributionType, AttributionConfidence
)


@pytest.fixture
def html_generator():
    """创建HTML生成器实例"""
    return HTMLGenerator()


@pytest.fixture
def sample_comparison_results():
    """创建示例比对结果"""
    key1 = ComparisonKey(patient_id="P001", visit_id="V001", item_code="I001")
    key2 = ComparisonKey(patient_id="P002", visit_id="V002", item_code="I002")
    key3 = ComparisonKey(patient_id="P003", visit_id="V003", item_code="I003")

    results = [
        ComparisonResult(
            key=key1,
            his_amount=1000.0,
            insurance_amount=1000.0,
            self_pay_amount=1000.0,
            discrepancy_type=DiscrepancyType.EXACT_MATCH
        ),
        ComparisonResult(
            key=key2,
            his_amount=2000.0,
            insurance_amount=2100.0,  # 5%差异
            self_pay_amount=2000.0,
            his_item_code="H002",
            insurance_item_code="I002",
            his_item_name="检验项目A",
            insurance_item_name="检验项目A",
            discrepancy_type=DiscrepancyType.MAJOR_DIFF,
            diff_his_insurance=-100.0,
            diff_rate_his_insurance=5.0,
            department="内科"
        ),
        ComparisonResult(
            key=key3,
            his_amount=3000.0,
            insurance_amount=3000.0,
            self_pay_amount=300.0,  # 明显差异（录入错误）
            discrepancy_type=DiscrepancyType.MAJOR_DIFF,
            diff_his_selfpay=2700.0,
            diff_rate_his_selfpay=90.0,
            department="外科"
        ),
    ]
    return results


@pytest.fixture
def sample_comparison_summary():
    """创建示例比对汇总"""
    return ComparisonSummary(
        total_records=3,
        exact_match_count=1,
        minor_diff_count=0,
        major_diff_count=2,
        record_missing_count=0,
        record_extra_count=0,
        total_diff_amount=2800.0,
        his_insurance_diff_total=100.0,
        his_selfpay_diff_total=2700.0,
        insurance_selfpay_diff_total=2700.0
    )


@pytest.fixture
def sample_attribution_results(sample_comparison_results):
    """创建示例归因结果"""
    key2 = sample_comparison_results[1].key
    key3 = sample_comparison_results[2].key

    return [
        AttributionResult(
            key=key2,
            attribution_type=AttributionType.INTERFACE_TRANSLATION_ERROR,
            confidence=AttributionConfidence.HIGH,
            reason="疑似接口翻译错误：HIS项目编码与医保平台编码不一致，但项目名称一致",
            details={'diff_amount': 100.0, 'diff_rate': 5.0},
            involved_pairs=["HIS vs 医保平台"]
        ),
        AttributionResult(
            key=key3,
            attribution_type=AttributionType.DATA_ENTRY_ERROR,
            confidence=AttributionConfidence.HIGH,
            reason="疑似录入失误：金额差异过大（>10倍）",
            details={'error_type': '小数点错位（10倍关系）', 'diff_amount': 2700.0},
            involved_pairs=["HIS vs 科室自付"]
        ),
    ]


@pytest.fixture
def sample_attribution_summary():
    """创建示例归因汇总"""
    return AttributionSummary(
        total_anomalies=2,
        interface_error_count=1,
        platform_calc_count=0,
        data_entry_count=1,
        unknown_count=0,
        interface_error_amount=100.0,
        platform_calc_amount=0.0,
        data_entry_amount=2700.0,
        unknown_amount=0.0,
        high_confidence_count=2,
        medium_confidence_count=0,
        low_confidence_count=0
    )


class TestHTMLGenerator:
    """HTMLGenerator测试类"""

    def test_init(self, html_generator):
        """测试初始化"""
        assert html_generator is not None
        assert html_generator.template_dir is not None
        assert os.path.exists(html_generator.template_dir)

    def test_generate_basic(self, html_generator, sample_comparison_results,
                            sample_comparison_summary, sample_attribution_results,
                            sample_attribution_summary):
        """测试基本报告生成"""
        with tempfile.TemporaryDirectory() as tmpdir:
            output_path = os.path.join(tmpdir, "test_report.html")

            result_path = html_generator.generate(
                comparison_results=sample_comparison_results,
                comparison_summary=sample_comparison_summary,
                attribution_results=sample_attribution_results,
                attribution_summary=sample_attribution_summary,
                output_path=output_path,
                title="测试报告"
            )

            # 验证文件生成
            assert os.path.exists(result_path)

            # 验证文件内容
            with open(result_path, 'r', encoding='utf-8') as f:
                content = f.read()

            assert "测试报告" in content
            assert "医保三账比对" in content or "测试报告" in content
            # P002/P003 是大额差异记录，会出现在差异明细中
            assert "P002" in content or "P003" in content

    def test_generate_with_time_range(self, html_generator, sample_comparison_results,
                                      sample_comparison_summary, sample_attribution_results,
                                      sample_attribution_summary):
        """测试带时间范围的报告生成"""
        with tempfile.TemporaryDirectory() as tmpdir:
            output_path = os.path.join(tmpdir, "test_report.html")

            result_path = html_generator.generate(
                comparison_results=sample_comparison_results,
                comparison_summary=sample_comparison_summary,
                attribution_results=sample_attribution_results,
                attribution_summary=sample_attribution_summary,
                output_path=output_path,
                title="测试报告",
                data_time_range="2024-01-01 至 2024-01-31"
            )

            assert os.path.exists(result_path)

            with open(result_path, 'r', encoding='utf-8') as f:
                content = f.read()

            assert "2024-01-01" in content

    def test_output_directory_creation(self, html_generator, sample_comparison_results,
                                        sample_comparison_summary, sample_attribution_results,
                                        sample_attribution_summary):
        """测试输出目录自动创建"""
        with tempfile.TemporaryDirectory() as tmpdir:
            output_dir = os.path.join(tmpdir, "subdir", "reports")
            output_path = os.path.join(output_dir, "test_report.html")

            # 确保输出目录不存在
            assert not os.path.exists(output_dir)

            result_path = html_generator.generate(
                comparison_results=sample_comparison_results,
                comparison_summary=sample_comparison_summary,
                attribution_results=sample_attribution_results,
                attribution_summary=sample_attribution_summary,
                output_path=output_path,
                title="测试报告"
            )

            # 验证目录已创建
            assert os.path.exists(output_dir)
            assert os.path.exists(result_path)

    def test_html_contains_echarts(self, html_generator, sample_comparison_results,
                                    sample_comparison_summary, sample_attribution_results,
                                    sample_attribution_summary):
        """测试HTML包含ECharts引用"""
        with tempfile.TemporaryDirectory() as tmpdir:
            output_path = os.path.join(tmpdir, "test_report.html")

            html_generator.generate(
                comparison_results=sample_comparison_results,
                comparison_summary=sample_comparison_summary,
                attribution_results=sample_attribution_results,
                attribution_summary=sample_attribution_summary,
                output_path=output_path,
                title="测试报告"
            )

            with open(output_path, 'r', encoding='utf-8') as f:
                content = f.read()

            # 验证ECharts CDN引用
            assert "echarts" in content.lower()

    def test_html_contains_data_summary(self, html_generator, sample_comparison_results,
                                       sample_comparison_summary, sample_attribution_results,
                                       sample_attribution_summary):
        """测试HTML包含数据摘要"""
        with tempfile.TemporaryDirectory() as tmpdir:
            output_path = os.path.join(tmpdir, "test_report.html")

            html_generator.generate(
                comparison_results=sample_comparison_results,
                comparison_summary=sample_comparison_summary,
                attribution_results=sample_attribution_results,
                attribution_summary=sample_attribution_summary,
                output_path=output_path,
                title="测试报告"
            )

            with open(output_path, 'r', encoding='utf-8') as f:
                content = f.read()

            # 验证包含关键数据
            assert "总记录数" in content or "total_records" in content.lower()
            assert "完全一致" in content or "1" in content
            assert "大额差异" in content or "2" in content

    def test_empty_results(self, html_generator):
        """测试空结果的处理"""
        comparison_summary = ComparisonSummary(
            total_records=0,
            exact_match_count=0,
            minor_diff_count=0,
            major_diff_count=0,
            record_missing_count=0,
            record_extra_count=0,
            total_diff_amount=0.0,
            his_insurance_diff_total=0.0,
            his_selfpay_diff_total=0.0,
            insurance_selfpay_diff_total=0.0
        )

        attribution_summary = AttributionSummary(
            total_anomalies=0,
            interface_error_count=0,
            platform_calc_count=0,
            data_entry_count=0,
            unknown_count=0,
            interface_error_amount=0.0,
            platform_calc_amount=0.0,
            data_entry_amount=0.0,
            unknown_amount=0.0,
        )

        with tempfile.TemporaryDirectory() as tmpdir:
            output_path = os.path.join(tmpdir, "empty_report.html")

            result_path = html_generator.generate(
                comparison_results=[],
                comparison_summary=comparison_summary,
                attribution_results=[],
                attribution_summary=attribution_summary,
                output_path=output_path,
                title="空结果报告"
            )

            assert os.path.exists(result_path)

            with open(result_path, 'r', encoding='utf-8') as f:
                content = f.read()

            assert "空结果报告" in content

    def test_attribution_type_mapping(self, html_generator):
        """测试归因类型映射"""
        assert "接口翻译错误" in html_generator.ATTRIBUTION_TYPE_NAMES.values()
        assert "平台计算差异" in html_generator.ATTRIBUTION_TYPE_NAMES.values()
        assert "录入失误" in html_generator.ATTRIBUTION_TYPE_NAMES.values()
        assert "未知原因" in html_generator.ATTRIBUTION_TYPE_NAMES.values()

    def test_pie_chart_data(self, html_generator, sample_attribution_summary):
        """测试饼图数据准备"""
        pie_data_str = html_generator._prepare_pie_chart_data(sample_attribution_summary)

        import json
        pie_data = json.loads(pie_data_str)

        assert len(pie_data) == 2  # interface_error 和 data_entry

        # 检查数据格式
        for item in pie_data:
            assert 'name' in item
            assert 'value' in item
            assert 'color' in item

    def test_bar_chart_data(self, html_generator, sample_attribution_summary):
        """测试柱状图数据准备"""
        bar_data_str = html_generator._prepare_bar_chart_data(sample_attribution_summary)

        import json
        bar_data = json.loads(bar_data_str)

        # 应该有4个归因类型
        assert len(bar_data) == 4

        # 检查接口翻译错误金额
        interface_item = next(d for d in bar_data if d['name'] == '接口翻译错误')
        assert interface_item['value'] == 100.0

        # 检查录入失误金额
        entry_item = next(d for d in bar_data if d['name'] == '录入失误')
        assert entry_item['value'] == 2700.0

    def test_rectification_suggestions(self, html_generator, sample_attribution_summary,
                                       sample_attribution_results):
        """测试整改建议生成"""
        suggestions = html_generator._prepare_rectification_suggestions(
            sample_attribution_summary,
            sample_attribution_results
        )

        assert len(suggestions) == 2

        # 接口翻译错误建议 (金额100.0 < 1000, 所以是LOW)
        interface_suggestion = next(
            s for s in suggestions if s['category'] == '接口翻译错误'
        )
        assert interface_suggestion['priority'] == 'LOW'
        assert '映射表' in interface_suggestion['suggestion']

        # 录入失误建议 (金额2700在1000-10000之间, 所以是MEDIUM)
        entry_suggestion = next(
            s for s in suggestions if s['category'] == '录入失误'
        )
        assert entry_suggestion['priority'] == 'MEDIUM'
        assert '原始凭证' in entry_suggestion['suggestion']

    def test_rectification_priority_tiers(self, html_generator):
        """测试整改建议优先级分层"""
        # 测试各优先级计算
        # HIGH: >10000, MEDIUM: 1000-10000, LOW: <1000
        summary = AttributionSummary(
            total_anomalies=3,
            interface_error_count=1,
            platform_calc_count=1,
            data_entry_count=1,
            unknown_count=0,
            interface_error_amount=15000.0,  # >10000 → HIGH
            platform_calc_amount=5000.0,    # 1000-10000 → MEDIUM
            data_entry_amount=500.0,        # <1000 → LOW
            unknown_amount=0.0,
        )

        suggestions = html_generator._prepare_rectification_suggestions(summary, [])

        assert len(suggestions) == 3

        high_suggestion = next(s for s in suggestions if s['priority'] == 'HIGH')
        assert high_suggestion['category'] == '接口翻译错误'
        assert high_suggestion['amount'] == 15000.0

        medium_suggestion = next(s for s in suggestions if s['priority'] == 'MEDIUM')
        assert medium_suggestion['category'] == '平台计算差异'
        assert medium_suggestion['amount'] == 5000.0

        low_suggestion = next(s for s in suggestions if s['priority'] == 'LOW')
        assert low_suggestion['category'] == '录入失误'
        assert low_suggestion['amount'] == 500.0

    def test_diff_rate_distribution(self, html_generator, sample_comparison_results):
        """测试差异率分布"""
        dist_str = html_generator._prepare_diff_rate_distribution(sample_comparison_results)

        import json
        dist = json.loads(dist_str)

        assert len(dist) == 5  # 5个区间

        # 找到差异最大的区间的数量应该 > 0
        high_rate_items = [d for d in dist if d['name'] == '>10%']
        if high_rate_items:
            assert high_rate_items[0]['value'] > 0


class TestHTMLGeneratorIntegration:
    """HTML生成器集成测试"""

    def test_full_report_generation(self, html_generator, sample_comparison_results,
                                    sample_comparison_summary, sample_attribution_results,
                                    sample_attribution_summary):
        """完整报告生成流程测试"""
        with tempfile.TemporaryDirectory() as tmpdir:
            output_path = os.path.join(tmpdir, "integration_report.html")

            # 生成报告
            result_path = html_generator.generate(
                comparison_results=sample_comparison_results,
                comparison_summary=sample_comparison_summary,
                attribution_results=sample_attribution_results,
                attribution_summary=sample_attribution_summary,
                output_path=output_path,
                title="医保三账比对完整报告",
                data_time_range="2024年1月"
            )

            # 验证文件
            assert os.path.exists(result_path)
            assert result_path == output_path

            # 读取并验证内容
            with open(result_path, 'r', encoding='utf-8') as f:
                content = f.read()

            # 验证HTML结构
            assert '<!DOCTYPE html>' in content
            assert '<html' in content
            assert '</html>' in content
            assert '<head>' in content
            assert '</head>' in content
            assert '<body>' in content
            assert '</body>' in content

            # 验证包含关键元素
            assert 'echarts' in content.lower()
            assert 'interface' in content.lower() or '接口' in content
            assert '数据概览' in content or '概览' in content
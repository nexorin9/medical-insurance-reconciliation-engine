"""三账比对引擎单元测试"""

import pytest
import pandas as pd
from src.reconciliation import (
    ComparisonKey,
    generate_comparison_key,
    TripleComparisonEngine,
    ComparisonResult,
    DiscrepancyType,
)


class TestComparisonKey:
    """比对键测试"""

    def test_generate_comparison_key(self):
        """测试生成比对键"""
        key = generate_comparison_key("P001", "V001", "ITEM001")
        assert key is not None
        assert key.patient_id == "P001"
        assert key.visit_id == "V001"
        assert key.item_code == "ITEM001"

    def test_generate_comparison_key_with_none(self):
        """测试空值返回None"""
        assert generate_comparison_key(None, "V001", "ITEM001") is None
        assert generate_comparison_key("P001", None, "ITEM001") is None
        assert generate_comparison_key("P001", "V001", None) is None

    def test_generate_comparison_key_with_whitespace(self):
        """测试空白字符处理"""
        key = generate_comparison_key(" P001 ", " V001 ", " ITEM001 ")
        assert key.patient_id == "P001"
        assert key.visit_id == "V001"
        assert key.item_code == "ITEM001"

    def test_comparison_key_equality(self):
        """测试比对键相等性"""
        key1 = ComparisonKey("P001", "V001", "ITEM001")
        key2 = ComparisonKey("P001", "V001", "ITEM001")
        key3 = ComparisonKey("P001", "V002", "ITEM001")

        assert key1 == key2
        assert key1 != key3

    def test_comparison_key_hash(self):
        """测试比对键哈希"""
        key1 = ComparisonKey("P001", "V001", "ITEM001")
        key2 = ComparisonKey("P001", "V001", "ITEM001")

        assert hash(key1) == hash(key2)

        # 可以作为字典键
        d = {key1: "value"}
        assert d[key2] == "value"

    def test_comparison_key_str(self):
        """测试比对键字符串表示"""
        key = ComparisonKey("P001", "V001", "ITEM001")
        assert str(key) == "P001_V001_ITEM001"


class TestTripleComparisonEngine:
    """三账比对引擎测试"""

    def create_his_df(self) -> pd.DataFrame:
        """创建HIS测试数据"""
        return pd.DataFrame([
            {'patient_id': 'P001', 'visit_id': 'V001', 'item_code': 'HIS001', 'item_name': '血常规', 'quantity': 1, 'total_amount': 100.0},
            {'patient_id': 'P001', 'visit_id': 'V001', 'item_code': 'HIS002', 'item_name': '尿常规', 'quantity': 1, 'total_amount': 50.0},
            {'patient_id': 'P002', 'visit_id': 'V002', 'item_code': 'HIS001', 'item_name': '血常规', 'quantity': 1, 'total_amount': 100.0},
        ])

    def create_insurance_df(self) -> pd.DataFrame:
        """创建医保平台测试数据"""
        return pd.DataFrame([
            {'patient_id': 'P001', 'visit_id': 'V001', 'item_code': 'HIS001', 'item_name': '血常规', 'quantity': 1, 'self_pay_amount': 100.0},
            {'patient_id': 'P001', 'visit_id': 'V001', 'item_code': 'HIS002', 'item_name': '尿常规', 'quantity': 1, 'self_pay_amount': 55.0},  # 差异5元
            {'patient_id': 'P002', 'visit_id': 'V002', 'item_code': 'HIS001', 'item_name': '血常规', 'quantity': 1, 'self_pay_amount': 100.0},  # P002在医保也存在
            {'patient_id': 'P003', 'visit_id': 'V003', 'item_code': 'HIS001', 'item_name': '血常规', 'quantity': 1, 'self_pay_amount': 100.0},  # 缺失HIS记录
        ])

    def create_self_pay_df(self) -> pd.DataFrame:
        """创建科室自付测试数据"""
        return pd.DataFrame([
            {'patient_id': 'P001', 'visit_id': 'V001', 'item_code': 'HIS001', 'item_name': '血常规', 'quantity': 1, 'total_amount': 100.0},
            {'patient_id': 'P001', 'visit_id': 'V001', 'item_code': 'HIS002', 'item_name': '尿常规', 'quantity': 1, 'total_amount': 48.0},  # 差异2元
            {'patient_id': 'P002', 'visit_id': 'V002', 'item_code': 'HIS001', 'item_name': '血常规', 'quantity': 1, 'total_amount': 105.0},  # 差异5元
        ])

    def test_exact_match_detection(self):
        """测试完全一致检测"""
        engine = TripleComparisonEngine()
        engine.load_data(
            self.create_his_df(),
            self.create_insurance_df(),
            self.create_self_pay_df()
        )
        results = engine.compare()

        # P001-V001-HIS001 应该完全一致
        exact_matches = [r for r in results if r.discrepancy_type == DiscrepancyType.EXACT_MATCH]
        assert len(exact_matches) == 1
        assert exact_matches[0].key.item_code == 'HIS001'

    def test_amount_difference_detection(self):
        """测试金额差异检测"""
        engine = TripleComparisonEngine()
        engine.load_data(
            self.create_his_df(),
            self.create_insurance_df(),
            self.create_self_pay_df()
        )
        results = engine.compare()

        # P001-V001-HIS002 有金额差异
        diff_records = [r for r in results if r.key.item_code == 'HIS002']
        assert len(diff_records) == 1
        record = diff_records[0]

        # HIS=50, 医保=55, 自付=48
        assert record.his_amount == 50.0
        assert record.insurance_amount == 55.0
        assert record.self_pay_amount == 48.0
        assert record.diff_his_insurance == -5.0
        assert record.diff_his_selfpay == 2.0
        assert record.diff_insurance_selfpay == 7.0

    def test_record_missing_detection(self):
        """测试记录缺失检测"""
        engine = TripleComparisonEngine()
        engine.load_data(
            self.create_his_df(),
            self.create_insurance_df(),
            self.create_self_pay_df()
        )
        results = engine.compare()

        # P003-V003-HIS001 只在医保平台存在，缺失HIS和自付记录
        missing_records = [r for r in results if r.discrepancy_type == DiscrepancyType.RECORD_MISSING]
        assert len(missing_records) >= 1

        # 验证P003-V003-HIS001确实只存在于医保平台
        p003_record = [r for r in results if r.key.patient_id == 'P003']
        assert len(p003_record) == 1
        assert p003_record[0].missing_from_his is True
        assert p003_record[0].missing_from_insurance is False
        assert p003_record[0].missing_from_self_pay is True

        # P002-V002-HIS001 在三账中都存在，只是自付金额不同（105 vs 100）
        p002_record = [r for r in results if r.key.patient_id == 'P002']
        assert len(p002_record) == 1
        assert p002_record[0].missing_from_his is False
        assert p002_record[0].missing_from_insurance is False
        assert p002_record[0].missing_from_self_pay is False
        # HIS=100, Insurance=100, Self-pay=105 -> 有差异但不全缺失
        assert p002_record[0].his_amount == 100.0
        assert p002_record[0].insurance_amount == 100.0
        assert p002_record[0].self_pay_amount == 105.0

    def test_diff_rate_calculation(self):
        """测试差异率计算"""
        engine = TripleComparisonEngine()
        engine.load_data(
            self.create_his_df(),
            self.create_insurance_df(),
            self.create_self_pay_df()
        )
        results = engine.compare()

        # P001-V001-HIS002: HIS=50, 医保=55, 自付=48
        record = [r for r in results if r.key.item_code == 'HIS002'][0]

        # 差异率计算
        assert record.diff_rate_his_insurance == pytest.approx(10.0)  # |50-55|/50*100 = 10%
        assert record.diff_rate_his_selfpay == pytest.approx(4.0)    # |50-48|/50*100 = 4%
        assert record.diff_rate_insurance_selfpay == pytest.approx(12.73, abs=0.01)  # |55-48|/55*100 = 12.73%

    def test_threshold_classification(self):
        """测试阈值分类"""
        engine = TripleComparisonEngine(minor_threshold=0.1, major_threshold=1.0)

        # 注入一个微量差异记录
        his_df = pd.DataFrame([
            {'patient_id': 'P001', 'visit_id': 'V001', 'item_code': 'HIS001', 'item_name': '测试', 'quantity': 1, 'total_amount': 10000.0},
        ])
        insurance_df = pd.DataFrame([
            {'patient_id': 'P001', 'visit_id': 'V001', 'item_code': 'HIS001', 'item_name': '测试', 'quantity': 1, 'self_pay_amount': 10005.0},  # 0.05% 差异
        ])
        self_pay_df = pd.DataFrame([
            {'patient_id': 'P001', 'visit_id': 'V001', 'item_code': 'HIS001', 'item_name': '测试', 'quantity': 1, 'total_amount': 10000.0},
        ])

        engine.load_data(his_df, insurance_df, self_pay_df)
        results = engine.compare()

        # 差异率0.05% < 0.1%，应归类为MINOR_DIFF
        assert len(results) == 1
        assert results[0].discrepancy_type == DiscrepancyType.MINOR_DIFF

    def test_summary_calculation(self):
        """测试汇总计算"""
        engine = TripleComparisonEngine()
        engine.load_data(
            self.create_his_df(),
            self.create_insurance_df(),
            self.create_self_pay_df()
        )
        engine.compare()
        summary = engine.get_summary()

        assert summary.total_records == 4  # 4个唯一键
        assert summary.exact_match_count == 1
        assert summary.major_diff_count >= 1

    def test_get_results_dataframe(self):
        """测试结果DataFrame导出"""
        engine = TripleComparisonEngine()
        engine.load_data(
            self.create_his_df(),
            self.create_insurance_df(),
            self.create_self_pay_df()
        )
        engine.compare()
        df = engine.get_results_dataframe()

        assert isinstance(df, pd.DataFrame)
        assert len(df) == 4
        assert 'patient_id' in df.columns
        assert 'his_amount' in df.columns
        assert 'insurance_amount' in df.columns
        assert 'discrepancy_type' in df.columns

    def test_get_anomalies(self):
        """测试获取异常记录"""
        engine = TripleComparisonEngine()
        engine.load_data(
            self.create_his_df(),
            self.create_insurance_df(),
            self.create_self_pay_df()
        )
        engine.compare()

        anomalies = engine.get_anomalies()
        # 排除完全一致的记录
        assert all(r.discrepancy_type != DiscrepancyType.EXACT_MATCH for r in anomalies)

    def test_major_discrepancies(self):
        """测试获取重大差异记录"""
        engine = TripleComparisonEngine()
        engine.load_data(
            self.create_his_df(),
            self.create_insurance_df(),
            self.create_self_pay_df()
        )
        engine.compare()

        major = engine.get_major_discrepancies()
        assert all(r.discrepancy_type == DiscrepancyType.MAJOR_DIFF for r in major)
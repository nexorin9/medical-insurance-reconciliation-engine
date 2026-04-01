"""字段映射模块单元测试"""

import pytest
import pandas as pd
import os
import tempfile
import yaml

from src.models.field_mapping import (
    FieldMapper,
    FieldMappingConfig,
    StandardFields,
    create_default_config
)


class TestStandardFields:
    """测试标准字段类"""

    def test_all_fields_returns_set(self):
        """测试 all_fields 返回集合"""
        fields = StandardFields.all_fields()
        assert isinstance(fields, set)
        assert len(fields) > 0

    def test_patient_id_constant(self):
        """测试患者ID常量"""
        assert StandardFields.PATIENT_ID == "patient_id"

    def test_standard_fields_contain_expected(self):
        """测试标准字段包含所有必需字段"""
        fields = StandardFields.all_fields()
        required = [
            StandardFields.PATIENT_ID,
            StandardFields.VISIT_ID,
            StandardFields.DIAGNOSIS,
            StandardFields.TOTAL_AMOUNT,
            StandardFields.DRG_CODE,
            StandardFields.ITEM_CODE,
            StandardFields.ITEM_NAME,
            StandardFields.QUANTITY,
            StandardFields.UNIT_PRICE,
        ]
        for field in required:
            assert field in fields


class TestFieldMappingConfig:
    """测试字段映射配置类"""

    def test_empty_config(self):
        """测试空配置"""
        config = FieldMappingConfig()
        assert config.aliases == {}
        # 标准字段在任何配置下都应该被识别
        assert config.get_standard_field("patient_id") == "patient_id"
        # 非标准字段在空配置下返回None
        assert config.get_standard_field("unknown_field") is None

    def test_add_alias(self):
        """测试添加别名"""
        config = FieldMappingConfig()
        config.add_alias(StandardFields.PATIENT_ID, "患者ID")

        assert "患者ID" in config.aliases[StandardFields.PATIENT_ID]
        assert config.get_standard_field("患者ID") == StandardFields.PATIENT_ID

    def test_alias_case_insensitive(self):
        """测试别名大小写不敏感"""
        config = FieldMappingConfig()
        config.add_alias(StandardFields.PATIENT_ID, "PatientID")

        assert config.get_standard_field("patientid") == StandardFields.PATIENT_ID
        assert config.get_standard_field("PATIENTID") == StandardFields.PATIENT_ID

    def test_standard_field_returns_self(self):
        """测试标准字段名直接返回"""
        config = FieldMappingConfig()
        assert config.get_standard_field("patient_id") == "patient_id"

    def test_unknown_field_returns_none(self):
        """测试未知字段返回None"""
        config = FieldMappingConfig()
        assert config.get_standard_field("unknown_field") is None

    def test_is_standard_field(self):
        """测试是否为标准字段"""
        config = FieldMappingConfig()
        assert config.is_standard_field("patient_id") is True
        assert config.is_standard_field("unknown") is False

    def test_from_yaml(self):
        """测试从YAML加载配置"""
        yaml_content = {
            'field_aliases': {
                'patient_id': ['患者ID', 'PID'],
                'visit_id': ['就诊ID']
            }
        }

        with tempfile.NamedTemporaryFile(mode='w', suffix='.yaml', delete=False, encoding='utf-8') as f:
            yaml.dump(yaml_content, f)
            temp_path = f.name

        try:
            config = FieldMappingConfig.from_yaml(temp_path)
            assert config.get_standard_field("患者ID") == "patient_id"
            assert config.get_standard_field("PID") == "patient_id"
            assert config.get_standard_field("就诊ID") == "visit_id"
        finally:
            os.unlink(temp_path)

    def test_to_yaml(self):
        """测试保存配置到YAML"""
        config = FieldMappingConfig()
        config.add_alias(StandardFields.PATIENT_ID, "患者ID")

        with tempfile.NamedTemporaryFile(mode='w', suffix='.yaml', delete=False, encoding='utf-8') as f:
            temp_path = f.name

        try:
            config.to_yaml(temp_path)
            with open(temp_path, 'r', encoding='utf-8') as f:
                loaded = yaml.safe_load(f)

            assert 'field_aliases' in loaded
            assert 'patient_id' in loaded['field_aliases']
            assert '患者ID' in loaded['field_aliases']['patient_id']
        finally:
            os.unlink(temp_path)


class TestFieldMapper:
    """测试字段映射器"""

    def test_map_dataframe_empty(self):
        """测试空DataFrame映射"""
        df = pd.DataFrame()
        mapper = FieldMapper()
        mapping = mapper.map_dataframe(df)
        assert mapping == {}

    def test_map_dataframe_with_aliases(self):
        """测试DataFrame列名映射"""
        df = pd.DataFrame(columns=['患者ID', '就诊ID', '总金额', '未知列'])

        config = create_default_config()
        mapper = FieldMapper(config)
        mapping = mapper.map_dataframe(df, source_name="test")

        assert mapping['患者ID'] == 'patient_id'
        assert mapping['就诊ID'] == 'visit_id'
        assert mapping['总金额'] == 'total_amount'
        assert '未知列' not in mapping  # 未映射的列不会出现在结果中

    def test_apply_mapping(self):
        """测试应用映射到DataFrame"""
        df = pd.DataFrame({
            '患者ID': ['P001', 'P002'],
            '总金额': [100.0, 200.0]
        })

        config = create_default_config()
        mapper = FieldMapper(config)
        df_mapped = mapper.apply_mapping(df, source_name="test")

        assert 'patient_id' in df_mapped.columns
        assert 'total_amount' in df_mapped.columns
        assert '患者ID' not in df_mapped.columns
        assert '总金额' not in df_mapped.columns

    def test_get_unmapped_fields(self):
        """测试获取未映射字段"""
        df = pd.DataFrame(columns=['患者ID', '未知字段1', '未知字段2'])

        config = FieldMappingConfig()
        config.add_alias(StandardFields.PATIENT_ID, "患者ID")
        mapper = FieldMapper(config)
        mapper.map_dataframe(df)

        unmapped = mapper.get_unmapped_fields()
        assert '未知字段1' in unmapped
        assert '未知字段2' in unmapped
        assert '患者ID' not in unmapped

    def test_get_mapping_report(self):
        """测试获取映射报告"""
        df = pd.DataFrame(columns=['患者ID', '未知字段'])
        config = create_default_config()
        mapper = FieldMapper(config)
        mapper.map_dataframe(df)

        report = mapper.get_mapping_report()
        assert "字段映射报告" in report
        assert "已映射字段数" in report


class TestCreateDefaultConfig:
    """测试默认配置工厂函数"""

    def test_create_default_config(self):
        """测试创建默认配置"""
        config = create_default_config()

        # 测试常见别名
        assert config.get_standard_field("患者ID") == "patient_id"
        assert config.get_standard_field("PID") == "patient_id"
        assert config.get_standard_field("就诊ID") == "visit_id"
        assert config.get_standard_field("总金额") == "total_amount"
        assert config.get_standard_field("项目编码") == "item_code"
        assert config.get_standard_field("科室") == "department"

    def test_default_config_has_all_standard_fields(self):
        """测试默认配置覆盖所有标准字段"""
        config = create_default_config()

        for field in StandardFields.all_fields():
            # 标准字段应该能识别自己
            assert config.get_standard_field(field) == field


if __name__ == '__main__':
    pytest.main([__file__, '-v'])

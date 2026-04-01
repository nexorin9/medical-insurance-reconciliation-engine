"""配置加载器单元测试"""

import pytest
import os
import tempfile
import yaml

from src.config.config_loader import (
    ConfigLoader,
    ReconciliationConfig,
    FieldMappingConfig,
    AttributionRuleConfig,
    ComparisonConfig,
    OutputConfig,
    load_config,
)


class TestFieldMappingConfig:
    """测试字段映射配置"""

    def test_empty_config(self):
        """测试空配置"""
        config = FieldMappingConfig()
        assert config.his_aliases == {}
        assert config.insurance_aliases == {}
        assert config.selfpay_aliases == {}

    def test_config_with_aliases(self):
        """测试带别名的配置"""
        config = FieldMappingConfig(
            his_aliases={'patient_id': ['患者ID', 'PID']}
        )
        assert 'patient_id' in config.his_aliases
        assert '患者ID' in config.his_aliases['patient_id']

    def test_to_dict(self):
        """测试转换为字典"""
        config = FieldMappingConfig(
            his_aliases={'patient_id': ['患者ID']}
        )
        d = config.to_dict()
        assert 'his_aliases' in d
        assert d['his_aliases']['patient_id'] == ['患者ID']


class TestAttributionRuleConfig:
    """测试归因规则配置"""

    def test_default_values(self):
        """测试默认值"""
        config = AttributionRuleConfig()
        assert config.interface_error_name_match_threshold == 0.8
        assert config.platform_calc_diff_rate_min == 0.1
        assert config.platform_calc_diff_rate_max == 5.0
        assert 0.01 in config.rounding_issue_values

    def test_custom_values(self):
        """测试自定义值"""
        config = AttributionRuleConfig(
            interface_error_name_match_threshold=0.9,
            platform_calc_diff_rate_min=0.5,
            platform_calc_diff_rate_max=10.0,
        )
        assert config.interface_error_name_match_threshold == 0.9
        assert config.platform_calc_diff_rate_min == 0.5
        assert config.platform_calc_diff_rate_max == 10.0

    def test_to_dict(self):
        """测试转换为字典"""
        config = AttributionRuleConfig()
        d = config.to_dict()
        assert 'interface_error_name_match_threshold' in d
        assert 'platform_calc_diff_rate_min' in d


class TestComparisonConfig:
    """测试比对配置"""

    def test_default_values(self):
        """测试默认值"""
        config = ComparisonConfig()
        assert config.key_fields == ['patient_id', 'visit_id', 'item_code']
        assert config.suspicious_diff_rate == 0.1
        assert config.major_diff_rate == 1.0
        assert config.amount_precision == 2

    def test_custom_values(self):
        """测试自定义值"""
        config = ComparisonConfig(
            key_fields=['patient_id', 'item_code'],
            suspicious_diff_rate=0.5,
            major_diff_rate=2.0,
        )
        assert config.key_fields == ['patient_id', 'item_code']
        assert config.suspicious_diff_rate == 0.5
        assert config.major_diff_rate == 2.0


class TestOutputConfig:
    """测试输出配置"""

    def test_default_values(self):
        """测试默认值"""
        config = OutputConfig()
        assert config.report_title == "医保三账比对报告"
        assert config.output_dir == "output"
        assert config.include_details is True
        assert config.cli_format == "table"

    def test_custom_values(self):
        """测试自定义值"""
        config = OutputConfig(
            report_title="自定义标题",
            output_dir="custom_output",
            cli_format="csv",
        )
        assert config.report_title == "自定义标题"
        assert config.output_dir == "custom_output"
        assert config.cli_format == "csv"


class TestReconciliationConfig:
    """测试完整配置类"""

    def test_empty_config(self):
        """测试空配置"""
        config = ReconciliationConfig()
        assert config.field_mapping is not None
        assert config.attribution_rules is not None
        assert config.comparison is not None
        assert config.output is not None

    def test_nested_configs(self):
        """测试嵌套配置"""
        field_config = FieldMappingConfig(
            his_aliases={'patient_id': ['患者ID']}
        )
        attr_config = AttributionRuleConfig(
            platform_calc_diff_rate_max=10.0
        )

        config = ReconciliationConfig(
            field_mapping=field_config,
            attribution_rules=attr_config,
        )
        assert config.field_mapping.his_aliases['patient_id'] == ['患者ID']
        assert config.attribution_rules.platform_calc_diff_rate_max == 10.0

    def test_to_dict(self):
        """测试转换为字典"""
        config = ReconciliationConfig()
        d = config.to_dict()
        assert 'field_mapping' in d
        assert 'attribution_rules' in d
        assert 'comparison' in d
        assert 'output' in d


class TestConfigLoader:
    """测试配置加载器"""

    def test_load_default_config(self):
        """测试加载默认配置"""
        loader = ConfigLoader()
        config = loader.load()

        assert config is not None
        assert isinstance(config, ReconciliationConfig)

    def test_load_from_yaml(self):
        """测试从YAML文件加载配置"""
        yaml_content = {
            'field_mapping': {
                'his_aliases': {
                    'patient_id': ['患者ID', 'PID']
                }
            },
            'attribution_rules': {
                'platform_calc_diff_rate_max': 8.0
            },
            'comparison': {
                'suspicious_diff_rate': 0.5
            },
            'output': {
                'report_title': '测试报告'
            }
        }

        with tempfile.NamedTemporaryFile(
            mode='w', suffix='.yaml', delete=False, encoding='utf-8'
        ) as f:
            yaml.dump(yaml_content, f)
            temp_path = f.name

        try:
            loader = ConfigLoader()
            config = loader.load(config_path=temp_path)

            assert config.field_mapping.his_aliases['patient_id'] == ['患者ID', 'PID']
            assert config.attribution_rules.platform_calc_diff_rate_max == 8.0
            assert config.comparison.suspicious_diff_rate == 0.5
            assert config.output.report_title == '测试报告'
        finally:
            os.unlink(temp_path)

    def test_load_nonexistent_file_uses_default(self):
        """测试加载不存在的文件时使用默认配置"""
        loader = ConfigLoader()
        config = loader.load(config_path="/nonexistent/path/config.yaml")

        assert config is not None
        assert isinstance(config, ReconciliationConfig)
        # 默认值应该被使用
        assert config.comparison.suspicious_diff_rate == 0.1

    def test_override_threshold(self):
        """测试命令行覆盖阈值"""
        loader = ConfigLoader()
        config = loader.load(threshold=2.5)

        assert config.comparison.suspicious_diff_rate == 2.5

    def test_override_output_dir(self):
        """测试命令行覆盖输出目录"""
        loader = ConfigLoader()
        config = loader.load(output_dir="custom_output")

        assert config.output.output_dir == "custom_output"

    def test_override_report_title(self):
        """测试命令行覆盖报告标题"""
        loader = ConfigLoader()
        config = loader.load(report_title="自定义标题")

        assert config.output.report_title == "自定义标题"

    def test_override_cli_format(self):
        """测试命令行覆盖CLI格式"""
        loader = ConfigLoader()
        config = loader.load(cli_format="csv")

        assert config.output.cli_format == "csv"

    def test_override_cli_verbose(self):
        """测试命令行覆盖CLI详细模式"""
        loader = ConfigLoader()
        config = loader.load(cli_verbose=True)

        assert config.output.cli_verbose is True

    def test_multiple_overrides(self):
        """测试多个覆盖参数"""
        loader = ConfigLoader()
        config = loader.load(
            threshold=1.5,
            output_dir="my_output",
            report_title="我的报告",
            cli_format="csv",
        )

        assert config.comparison.suspicious_diff_rate == 1.5
        assert config.output.output_dir == "my_output"
        assert config.output.report_title == "我的报告"
        assert config.output.cli_format == "csv"

    def test_save_config(self):
        """测试保存配置到YAML"""
        config = ReconciliationConfig()
        config.output.report_title = "保存的标题"
        config.comparison.suspicious_diff_rate = 0.8

        with tempfile.NamedTemporaryFile(
            mode='w', suffix='.yaml', delete=False, encoding='utf-8'
        ) as f:
            temp_path = f.name

        try:
            loader = ConfigLoader()
            loader.save(config, temp_path)

            with open(temp_path, 'r', encoding='utf-8') as f:
                loaded = yaml.safe_load(f)

            assert loaded['output']['report_title'] == "保存的标题"
            assert loaded['comparison']['suspicious_diff_rate'] == 0.8
        finally:
            os.unlink(temp_path)

    def test_create_default_config(self):
        """测试创建默认配置静态方法"""
        config = ConfigLoader.create_default_config()

        assert config is not None
        assert isinstance(config, ReconciliationConfig)
        assert config.comparison.suspicious_diff_rate == 0.1


class TestLoadConfigFunction:
    """测试便捷加载函数"""

    def test_load_config_with_overrides(self):
        """测试带覆盖参数的加载"""
        config = load_config(
            threshold=3.0,
            output_dir="test_output",
        )

        assert config.comparison.suspicious_diff_rate == 3.0
        assert config.output.output_dir == "test_output"


if __name__ == '__main__':
    pytest.main([__file__, '-v'])

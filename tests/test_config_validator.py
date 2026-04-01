"""配置验证器单元测试"""

import pytest
import os
import tempfile
import yaml

from src.config.config_validator import (
    ConfigValidator,
    ValidationResult,
    ValidationError,
    ValidationErrorType,
    validate_config,
    validate_config_string,
)


class TestValidationError:
    """测试验证错误类"""

    def test_error_str(self):
        """测试错误字符串表示"""
        error = ValidationError(
            error_type=ValidationErrorType.MISSING_REQUIRED_SECTION,
            location="field_mapping",
            message="缺少必填配置节",
            suggestion="请添加 field_mapping"
        )
        error_str = str(error)
        assert "missing_required_section" in error_str
        assert "field_mapping" in error_str
        assert "缺少必填配置节" in error_str
        assert "请添加 field_mapping" in error_str

    def test_error_without_suggestion(self):
        """测试不带建议的错误"""
        error = ValidationError(
            error_type=ValidationErrorType.YAML_SYNTAX_ERROR,
            location="file",
            message="YAML 语法错误"
        )
        error_str = str(error)
        assert "YAML 语法错误" in error_str
        assert "建议" not in error_str


class TestValidationResult:
    """测试验证结果类"""

    def test_valid_result(self):
        """测试有效结果"""
        result = ValidationResult(is_valid=True)
        assert result.is_valid is True
        assert len(result.errors) == 0
        assert len(result.warnings) == 0

    def test_add_error(self):
        """测试添加错误"""
        result = ValidationResult(is_valid=True)
        error = ValidationError(
            error_type=ValidationErrorType.MISSING_REQUIRED_SECTION,
            location="field_mapping",
            message="缺少必填配置节"
        )
        result.add_error(error)
        assert result.is_valid is False
        assert len(result.errors) == 1
        assert result.errors[0] == error

    def test_add_warning(self):
        """测试添加警告"""
        result = ValidationResult(is_valid=True)
        result.add_warning("这是一个警告")
        assert result.is_valid is True
        assert len(result.warnings) == 1
        assert "这是一个警告" in result.warnings[0]

    def test_merge(self):
        """测试合并验证结果"""
        result1 = ValidationResult(is_valid=True)
        result1.add_warning("警告1")

        result2 = ValidationResult(is_valid=True)
        error = ValidationError(
            error_type=ValidationErrorType.MISSING_REQUIRED_SECTION,
            location="field_mapping",
            message="缺少必填配置节"
        )
        result2.add_error(error)

        result1.merge(result2)
        assert result1.is_valid is False
        assert len(result1.errors) == 1
        assert len(result1.warnings) == 1


class TestConfigValidator:
    """测试配置验证器"""

    def test_validate_yaml_syntax_valid(self):
        """测试有效 YAML 文件"""
        validator = ConfigValidator()
        result = validator._validate_yaml_syntax("config/default_config.yaml")
        assert result.is_valid is True

    def test_validate_yaml_syntax_nonexistent(self):
        """测试不存在的文件"""
        validator = ConfigValidator()
        result = validator._validate_yaml_syntax("/nonexistent/path/config.yaml")
        assert result.is_valid is False
        assert any(e.error_type == ValidationErrorType.YAML_SYNTAX_ERROR
                   for e in result.errors)

    def test_validate_yaml_syntax_invalid(self):
        """测试无效 YAML 语法"""
        with tempfile.NamedTemporaryFile(
            mode='w', suffix='.yaml', delete=False, encoding='utf-8'
        ) as f:
            f.write("field_mapping:\n  - invalid: yaml: syntax")
            temp_path = f.name

        try:
            validator = ConfigValidator()
            result = validator._validate_yaml_syntax(temp_path)
            assert result.is_valid is False
        finally:
            os.unlink(temp_path)

    def test_validate_required_sections_all_present(self):
        """测试所有必填节都存在"""
        data = {
            "field_mapping": {},
            "attribution_rules": {},
            "comparison": {},
            "output": {}
        }
        validator = ConfigValidator()
        result = validator._validate_required_sections(data)
        assert result.is_valid is True

    def test_validate_required_sections_missing(self):
        """测试缺少必填节"""
        data = {"field_mapping": {}}
        validator = ConfigValidator()
        result = validator._validate_required_sections(data)
        assert result.is_valid is False
        assert len(result.errors) == 3  # 缺少其他三个节

    def test_validate_field_mapping_valid(self):
        """测试有效字段映射"""
        field_mapping = {
            "his_aliases": {
                "patient_id": ["患者ID", "PID"],
                "visit_id": ["就诊ID"],
                "item_code": ["项目编码"],
                "item_name": ["项目名称"],
                "total_amount": ["总金额"],
                "quantity": ["数量"],
                "unit_price": ["单价"],
                "amount": ["金额"]
            },
            "insurance_aliases": {
                "patient_id": ["患者ID"],
                "visit_id": ["就诊ID"]
            },
            "selfpay_aliases": {
                "patient_id": ["患者ID"],
                "visit_id": ["就诊ID"]
            }
        }
        validator = ConfigValidator()
        result = validator._validate_field_mapping(field_mapping, strict=False)
        assert result.is_valid is True

    def test_validate_field_mapping_invalid_type(self):
        """测试无效的字段映射类型"""
        field_mapping = {
            "his_aliases": {
                "patient_id": "不是列表"  # 应该是列表
            }
        }
        validator = ConfigValidator()
        result = validator._validate_field_mapping(field_mapping, strict=False)
        assert result.is_valid is False
        assert any(e.error_type == ValidationErrorType.INVALID_FIELD_TYPE
                   for e in result.errors)

    def test_validate_field_mapping_missing_required(self):
        """测试严格模式下缺少必填字段"""
        field_mapping = {
            "his_aliases": {
                "patient_id": ["患者ID"]
                # 缺少其他必填字段
            }
        }
        validator = ConfigValidator()
        result = validator._validate_field_mapping(field_mapping, strict=True)
        assert result.is_valid is False
        assert any(e.error_type == ValidationErrorType.MISSING_REQUIRED_FIELD
                   for e in result.errors)

    def test_validate_attribution_rules_valid(self):
        """测试有效归因规则"""
        attr_rules = {
            "interface_error_name_match_threshold": 0.8,
            "platform_calc_diff_rate_min": 0.1,
            "platform_calc_diff_rate_max": 5.0,
            "data_entry_error_rate_min": 5.0
        }
        validator = ConfigValidator()
        result = validator._validate_attribution_rules(attr_rules)
        assert result.is_valid is True

    def test_validate_attribution_rules_invalid_type(self):
        """测试无效类型的归因规则"""
        attr_rules = {
            "interface_error_name_match_threshold": "0.8"  # 应该是数值
        }
        validator = ConfigValidator()
        result = validator._validate_attribution_rules(attr_rules)
        assert result.is_valid is False
        assert any(e.error_type == ValidationErrorType.INVALID_VALUE_TYPE
                   for e in result.errors)

    def test_validate_attribution_rules_out_of_range(self):
        """测试超出范围的归因规则值"""
        attr_rules = {
            "interface_error_name_match_threshold": 1.5  # 应该在 0-1 之间
        }
        validator = ConfigValidator()
        result = validator._validate_attribution_rules(attr_rules)
        assert result.is_valid is False
        assert any(e.error_type == ValidationErrorType.VALUE_OUT_OF_RANGE
                   for e in result.errors)

    def test_validate_attribution_rules_threshold_logic(self):
        """测试阈值逻辑错误"""
        attr_rules = {
            "platform_calc_diff_rate_min": 5.0,
            "platform_calc_diff_rate_max": 0.1  # min > max
        }
        validator = ConfigValidator()
        result = validator._validate_attribution_rules(attr_rules)
        assert result.is_valid is False

    def test_validate_comparison_valid(self):
        """测试有效的比对配置"""
        comparison = {
            "key_fields": ["patient_id", "visit_id", "item_code"],
            "suspicious_diff_rate": 0.1,
            "major_diff_rate": 1.0,
            "amount_precision": 2
        }
        validator = ConfigValidator()
        result = validator._validate_comparison(comparison)
        assert result.is_valid is True

    def test_validate_comparison_empty_key_fields(self):
        """测试空的比对键字段"""
        comparison = {
            "key_fields": []
        }
        validator = ConfigValidator()
        result = validator._validate_comparison(comparison)
        assert result.is_valid is False
        assert any(e.error_type == ValidationErrorType.MISSING_REQUIRED_FIELD
                   for e in result.errors)

    def test_validate_comparison_threshold_logic(self):
        """测试比对阈值逻辑错误"""
        comparison = {
            "suspicious_diff_rate": 2.0,
            "major_diff_rate": 0.5  # suspicious > major
        }
        validator = ConfigValidator()
        result = validator._validate_comparison(comparison)
        assert result.is_valid is False

    def test_validate_output_valid(self):
        """测试有效的输出配置"""
        output = {
            "report_title": "测试报告",
            "output_dir": "output",
            "include_details": True,
            "cli_format": "table"
        }
        validator = ConfigValidator()
        result = validator._validate_output(output)
        assert result.is_valid is True

    def test_validate_output_invalid_cli_format(self):
        """测试无效的 CLI 格式"""
        output = {
            "cli_format": "json"  # 应该是 table 或 csv
        }
        validator = ConfigValidator()
        result = validator._validate_output(output)
        assert result.is_valid is False
        assert any(e.error_type == ValidationErrorType.INVALID_VALUE_TYPE
                   for e in result.errors)


class TestValidateConfigFunction:
    """测试便捷验证函数"""

    def test_validate_config_valid_file(self):
        """测试验证有效配置文件"""
        result = validate_config("config/default_config.yaml")
        assert result.is_valid is True

    def test_validate_config_nonexistent_file(self):
        """测试验证不存在的文件"""
        result = validate_config("/nonexistent/path/config.yaml")
        assert result.is_valid is False

    def test_validate_config_string_valid(self):
        """测试验证有效 YAML 字符串"""
        yaml_content = """
field_mapping:
  his_aliases:
    patient_id: ["患者ID"]
attribution_rules: {}
comparison: {}
output: {}
"""
        result = validate_config_string(yaml_content)
        # 必填字段不完整，应该是警告/错误
        assert result.is_valid is False

    def test_validate_config_string_invalid_yaml(self):
        """测试验证无效 YAML 字符串"""
        result = validate_config_string("invalid: yaml: content")
        assert result.is_valid is False
        assert any(e.error_type == ValidationErrorType.YAML_SYNTAX_ERROR
                   for e in result.errors)


class TestConfigValidatorIntegration:
    """配置验证器集成测试"""

    def test_full_config_validation(self):
        """测试完整配置验证"""
        valid_config = {
            "field_mapping": {
                "his_aliases": {
                    "patient_id": ["患者ID", "PID"],
                    "visit_id": ["就诊ID"],
                    "item_code": ["项目编码"],
                    "item_name": ["项目名称"],
                    "total_amount": ["总金额"],
                    "quantity": ["数量"],
                    "unit_price": ["单价"],
                    "amount": ["金额"]
                },
                "insurance_aliases": {
                    "patient_id": ["患者ID"],
                    "visit_id": ["就诊ID"],
                    "item_code": ["项目编码"],
                    "item_name": ["项目名称"],
                    "total_amount": ["总金额"],
                    "quantity": ["数量"],
                    "unit_price": ["单价"],
                    "amount": ["金额"]
                },
                "selfpay_aliases": {
                    "patient_id": ["患者ID"],
                    "visit_id": ["就诊ID"],
                    "item_code": ["项目编码"],
                    "item_name": ["项目名称"],
                    "total_amount": ["总金额"],
                    "quantity": ["数量"],
                    "unit_price": ["单价"],
                    "amount": ["金额"]
                }
            },
            "attribution_rules": {
                "interface_error_name_match_threshold": 0.8,
                "platform_calc_diff_rate_min": 0.1,
                "platform_calc_diff_rate_max": 5.0
            },
            "comparison": {
                "key_fields": ["patient_id", "visit_id", "item_code"],
                "suspicious_diff_rate": 0.1,
                "major_diff_rate": 1.0
            },
            "output": {
                "report_title": "测试报告",
                "output_dir": "output",
                "cli_format": "table"
            }
        }

        with tempfile.NamedTemporaryFile(
            mode='w', suffix='.yaml', delete=False, encoding='utf-8'
        ) as f:
            yaml.dump(valid_config, f)
            temp_path = f.name

        try:
            result = validate_config(temp_path)
            assert result.is_valid is True
        finally:
            os.unlink(temp_path)

    def test_config_with_warnings(self):
        """测试带警告的配置（缺少可选账本）"""
        config = {
            "field_mapping": {
                "his_aliases": {
                    "patient_id": ["患者ID"],
                    "visit_id": ["就诊ID"],
                    "item_code": ["项目编码"],
                    "item_name": ["项目名称"],
                    "total_amount": ["总金额"],
                    "quantity": ["数量"],
                    "unit_price": ["单价"],
                    "amount": ["金额"]
                }
                # 缺少 insurance_aliases 和 selfpay_aliases
            },
            "attribution_rules": {},
            "comparison": {},
            "output": {}
        }

        with tempfile.NamedTemporaryFile(
            mode='w', suffix='.yaml', delete=False, encoding='utf-8'
        ) as f:
            yaml.dump(config, f)
            temp_path = f.name

        try:
            result = validate_config(temp_path)
            assert result.is_valid is True  # 仍然有效
            assert len(result.warnings) > 0  # 但有警告
        finally:
            os.unlink(temp_path)


if __name__ == "__main__":
    pytest.main([__file__, "-v"])

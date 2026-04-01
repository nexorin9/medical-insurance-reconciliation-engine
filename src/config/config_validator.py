"""配置验证器

验证配置文件格式正确、字段映射完整、无循环依赖。
"""

from dataclasses import dataclass
from typing import Dict, List, Optional, Set, Tuple, Any
from enum import Enum
import yaml
import os


class ValidationErrorType(Enum):
    """验证错误类型"""
    YAML_SYNTAX_ERROR = "yaml_syntax_error"
    MISSING_REQUIRED_SECTION = "missing_required_section"
    MISSING_REQUIRED_FIELD = "missing_required_field"
    INVALID_FIELD_TYPE = "invalid_field_type"
    CIRCULAR_DEPENDENCY = "circular_dependency"
    INVALID_VALUE_TYPE = "invalid_value_type"
    VALUE_OUT_OF_RANGE = "value_out_of_range"


@dataclass
class ValidationError:
    """验证错误"""
    error_type: ValidationErrorType
    location: str  # 如 "field_mapping.his_aliases.patient_id"
    message: str
    suggestion: Optional[str] = None

    def __str__(self) -> str:
        parts = [f"[{self.error_type.value}] {self.location}: {self.message}"]
        if self.suggestion:
            parts.append(f"  建议: {self.suggestion}")
        return "\n".join(parts)


@dataclass
class ValidationResult:
    """验证结果"""
    is_valid: bool
    errors: List[ValidationError] = None
    warnings: List[str] = None

    def __post_init__(self):
        if self.errors is None:
            self.errors = []
        if self.warnings is None:
            self.warnings = []

    def add_error(self, error: ValidationError):
        self.errors.append(error)
        self.is_valid = False

    def add_warning(self, warning: str):
        self.warnings.append(warning)

    def merge(self, other: 'ValidationResult'):
        """合并另一个验证结果"""
        if not other.is_valid:
            self.is_valid = False
        self.errors.extend(other.errors)
        self.warnings.extend(other.warnings)


class ConfigValidator:
    """配置验证器

    验证 YAML 配置文件的：
    - YAML 语法正确性
    - 必填配置项存在
    - 字段映射完整性
    - 循环依赖检测
    """

    # 必填配置节
    REQUIRED_SECTIONS = ["field_mapping", "attribution_rules", "comparison", "output"]

    # 必填字段映射标准字段（核心字段，必须有映射）
    REQUIRED_FIELD_MAPPINGS = [
        "patient_id", "visit_id", "item_code", "item_name",
        "total_amount", "quantity", "unit_price", "amount"
    ]

    # 可选但推荐的字段映射
    OPTIONAL_FIELD_MAPPINGS = [
        "patient_name", "diagnosis", "drg_code", "drg_name",
        "department", "visit_date", "settlement_date", "operator",
        "self_pay_amount", "insurance_pay_amount"
    ]

    # 字段映射的三账本
    LEDGER_TYPES = ["his_aliases", "insurance_aliases", "selfpay_aliases"]

    def __init__(self):
        self._errors: List[ValidationError] = []
        self._warnings: List[str] = []

    def validate(
        self,
        config_path: str,
        strict: bool = True
    ) -> ValidationResult:
        """验证配置文件

        Args:
            config_path: 配置文件路径
            strict: 是否严格模式（严格模式下必填字段必须完整）

        Returns:
            ValidationResult 验证结果
        """
        result = ValidationResult(is_valid=True)

        # 1. YAML 语法验证
        yaml_result = self._validate_yaml_syntax(config_path)
        result.merge(yaml_result)
        if not yaml_result.is_valid:
            return result

        # 2. 加载配置数据
        with open(config_path, 'r', encoding='utf-8') as f:
            data = yaml.safe_load(f) or {}

        # 3. 必填节检查
        section_result = self._validate_required_sections(data)
        result.merge(section_result)

        # 4. 各配置节验证
        if "field_mapping" in data:
            fm_result = self._validate_field_mapping(data["field_mapping"], strict)
            result.merge(fm_result)

        if "attribution_rules" in data:
            attr_result = self._validate_attribution_rules(data["attribution_rules"])
            result.merge(attr_result)

        if "comparison" in data:
            comp_result = self._validate_comparison(data["comparison"])
            result.merge(comp_result)

        if "output" in data:
            output_result = self._validate_output(data["output"])
            result.merge(output_result)

        return result

    def _validate_yaml_syntax(self, config_path: str) -> ValidationResult:
        """验证 YAML 语法"""
        result = ValidationResult(is_valid=True)

        if not os.path.exists(config_path):
            result.add_error(ValidationError(
                error_type=ValidationErrorType.YAML_SYNTAX_ERROR,
                location="file",
                message=f"配置文件不存在: {config_path}",
                suggestion="请检查文件路径是否正确"
            ))
            return result

        try:
            with open(config_path, 'r', encoding='utf-8') as f:
                yaml.safe_load(f)
        except yaml.YAMLError as e:
            result.add_error(ValidationError(
                error_type=ValidationErrorType.YAML_SYNTAX_ERROR,
                location="file",
                message=f"YAML 语法错误: {str(e)}",
                suggestion="请检查 YAML 格式是否正确，注意缩进和特殊字符"
            ))
        except Exception as e:
            result.add_error(ValidationError(
                error_type=ValidationErrorType.YAML_SYNTAX_ERROR,
                location="file",
                message=f"读取配置文件失败: {str(e)}",
                suggestion="请检查文件权限和内容"
            ))

        return result

    def _validate_required_sections(self, data: Dict[str, Any]) -> ValidationResult:
        """验证必填配置节"""
        result = ValidationResult(is_valid=True)

        for section in self.REQUIRED_SECTIONS:
            if section not in data:
                result.add_error(ValidationError(
                    error_type=ValidationErrorType.MISSING_REQUIRED_SECTION,
                    location=section,
                    message=f"缺少必填配置节: {section}",
                    suggestion=f"请在配置文件中添加 {section} 节"
                ))

        return result

    def _validate_field_mapping(
        self,
        field_mapping: Dict[str, Any],
        strict: bool
    ) -> ValidationResult:
        """验证字段映射配置"""
        result = ValidationResult(is_valid=True)

        # 检查三个账本的别名配置是否存在
        for ledger_type in self.LEDGER_TYPES:
            if ledger_type not in field_mapping:
                result.add_warning(f"字段映射缺少 {ledger_type}，将使用空映射")
                continue

            ledger_aliases = field_mapping[ledger_type]
            if not isinstance(ledger_aliases, dict):
                result.add_error(ValidationError(
                    error_type=ValidationErrorType.INVALID_FIELD_TYPE,
                    location=f"field_mapping.{ledger_type}",
                    message=f"{ledger_type} 应该是字典类型，实际为 {type(ledger_aliases).__name__}",
                    suggestion="请将字段别名配置为标准字段名: [别名列表] 的格式"
                ))
                continue

            # 验证每个标准字段的别名是列表
            for std_field, aliases in ledger_aliases.items():
                if not isinstance(aliases, list):
                    result.add_error(ValidationError(
                        error_type=ValidationErrorType.INVALID_FIELD_TYPE,
                        location=f"field_mapping.{ledger_type}.{std_field}",
                        message=f"字段 {std_field} 的别名应该是列表类型，实际为 {type(aliases).__name__}",
                        suggestion=f"请将 {std_field} 的别名配置为列表格式: ['别名1', '别名2']"
                    ))
                    continue

                # 检查别名列表中的元素是否为字符串
                for i, alias in enumerate(aliases):
                    if not isinstance(alias, str):
                        result.add_error(ValidationError(
                            error_type=ValidationErrorType.INVALID_VALUE_TYPE,
                            location=f"field_mapping.{ledger_type}.{std_field}[{i}]",
                            message=f"别名必须是字符串类型，实际为 {type(alias).__name__}",
                            suggestion="请确保所有别名都是字符串"
                        ))

            # 严格模式下检查必填字段
            if strict:
                missing_fields = self._check_missing_required_fields(ledger_aliases, ledger_type)
                for missing in missing_fields:
                    result.add_error(ValidationError(
                        error_type=ValidationErrorType.MISSING_REQUIRED_FIELD,
                        location=f"field_mapping.{ledger_type}",
                        message=f"缺少必填字段 {missing} 的映射",
                        suggestion=f"请为 {missing} 添加至少一个别名，例如: {missing}: ['{missing}', '别名']"
                    ))

        # 检测循环依赖（别名指向别名的情况）
        cycle_result = self._detect_circular_aliases(field_mapping)
        result.merge(cycle_result)

        return result

    def _check_missing_required_fields(
        self,
        aliases: Dict[str, List[str]],
        ledger_type: str
    ) -> List[str]:
        """检查缺少的必填字段映射"""
        missing = []
        for required_field in self.REQUIRED_FIELD_MAPPINGS:
            if required_field not in aliases or not aliases[required_field]:
                missing.append(required_field)
        return missing

    def _detect_circular_aliases(
        self,
        field_mapping: Dict[str, Any]
    ) -> ValidationResult:
        """检测别名中的循环依赖

        循环依赖指：字段A的别名列表中包含字段B，而字段B的别名列表中又包含字段A
        这会导致字段映射的歧义。
        """
        result = ValidationResult(is_valid=True)

        # 构建别名 -> 标准字段的反向映射
        alias_to_standard: Dict[str, str] = {}
        for ledger_type in self.LEDGER_TYPES:
            if ledger_type not in field_mapping:
                continue
            ledger_aliases = field_mapping[ledger_type]
            for std_field, aliases in ledger_aliases.items():
                # 标准字段本身也是自己的别名
                alias_to_standard[std_field.lower()] = std_field
                for alias in aliases:
                    alias_to_standard[alias.lower()] = std_field

        # 检测标准字段之间的循环依赖
        # 如果字段A的别名包含字段B，而字段B的别名包含字段A，则存在循环
        for ledger_type in self.LEDGER_TYPES:
            if ledger_type not in field_mapping:
                continue
            ledger_aliases = field_mapping[ledger_type]

            for field_a, aliases_a in ledger_aliases.items():
                for alias in aliases_a:
                    alias_lower = alias.lower()
                    # 检查这个别名是否指向另一个标准字段
                    if alias_lower in alias_to_standard:
                        field_b = alias_to_standard[alias_lower]
                        if field_b != field_a and field_b in ledger_aliases:
                            # 检查字段B是否也指向字段A
                            aliases_b = ledger_aliases[field_b]
                            if field_a.lower() in [a.lower() for a in aliases_b]:
                                result.add_error(ValidationError(
                                    error_type=ValidationErrorType.CIRCULAR_DEPENDENCY,
                                    location=f"field_mapping.{ledger_type}",
                                    message=f"字段 {field_a} 和 {field_b} 之间存在循环映射",
                                    suggestion=f"请移除 {field_a} 或 {field_b} 中指向对方的别名"
                                ))

        return result

    def _validate_attribution_rules(
        self,
        attr_rules: Dict[str, Any]
    ) -> ValidationResult:
        """验证归因规则配置"""
        result = ValidationResult(is_valid=True)

        # 数值范围检查
        numeric_checks = {
            "interface_error_name_match_threshold": (0.0, 1.0),
            "interface_error_code_length_diff_max": (1, 20),
            "platform_calc_diff_rate_min": (0.0, 100.0),
            "platform_calc_diff_rate_max": (0.0, 100.0),
            "data_entry_error_rate_min": (0.0, 100.0),
            "entry_error_10x_threshold": (1.0, 20.0),
            "entry_error_100x_threshold": (10.0, 200.0),
            "unknown_confidence_threshold": (0.0, float('inf')),
        }

        for key, (min_val, max_val) in numeric_checks.items():
            if key in attr_rules:
                value = attr_rules[key]
                if not isinstance(value, (int, float)):
                    result.add_error(ValidationError(
                        error_type=ValidationErrorType.INVALID_VALUE_TYPE,
                        location=f"attribution_rules.{key}",
                        message=f"{key} 应该是数值类型，实际为 {type(value).__name__}",
                        suggestion=f"请将 {key} 设置为数值"
                    ))
                elif value < min_val or value > max_val:
                    result.add_error(ValidationError(
                        error_type=ValidationErrorType.VALUE_OUT_OF_RANGE,
                        location=f"attribution_rules.{key}",
                        message=f"{key} 的值 {value} 不在有效范围内 [{min_val}, {max_val}]",
                        suggestion=f"请将 {key} 设置为 {min_val} 到 {max_val} 之间的值"
                    ))

        # rounding_issue_values 应该是列表
        if "rounding_issue_values" in attr_rules:
            values = attr_rules["rounding_issue_values"]
            if not isinstance(values, list):
                result.add_error(ValidationError(
                    error_type=ValidationErrorType.INVALID_VALUE_TYPE,
                    location="attribution_rules.rounding_issue_values",
                    message=f"rounding_issue_values 应该是列表类型，实际为 {type(values).__name__}",
                    suggestion="请将 rounding_issue_values 设置为列表格式: [0.01, 0.02, 0.05]"
                ))

        # 检查阈值逻辑
        if "platform_calc_diff_rate_min" in attr_rules and "platform_calc_diff_rate_max" in attr_rules:
            min_val = attr_rules["platform_calc_diff_rate_min"]
            max_val = attr_rules["platform_calc_diff_rate_max"]
            if min_val > max_val:
                result.add_error(ValidationError(
                    error_type=ValidationErrorType.VALUE_OUT_OF_RANGE,
                    location="attribution_rules",
                    message=f"platform_calc_diff_rate_min ({min_val}) 不应大于 platform_calc_diff_rate_max ({max_val})",
                    suggestion="请调整 platform_calc_diff_rate_min 和 platform_calc_diff_rate_max 的值"
                ))

        return result

    def _validate_comparison(self, comparison: Dict[str, Any]) -> ValidationResult:
        """验证比对配置"""
        result = ValidationResult(is_valid=True)

        # key_fields 应该是列表
        if "key_fields" in comparison:
            key_fields = comparison["key_fields"]
            if not isinstance(key_fields, list):
                result.add_error(ValidationError(
                    error_type=ValidationErrorType.INVALID_FIELD_TYPE,
                    location="comparison.key_fields",
                    message=f"key_fields 应该是列表类型，实际为 {type(key_fields).__name__}",
                    suggestion="请将 key_fields 设置为列表格式: ['patient_id', 'visit_id', 'item_code']"
                ))
            elif not key_fields:
                result.add_error(ValidationError(
                    error_type=ValidationErrorType.MISSING_REQUIRED_FIELD,
                    location="comparison.key_fields",
                    message="key_fields 不能为空",
                    suggestion="请至少指定一个比对键字段"
                ))

        # 数值范围检查
        numeric_checks = {
            "suspicious_diff_rate": (0.0, 100.0),
            "major_diff_rate": (0.0, 100.0),
            "amount_precision": (0, 10),
        }

        for key, (min_val, max_val) in numeric_checks.items():
            if key in comparison:
                value = comparison[key]
                if not isinstance(value, (int, float)):
                    result.add_error(ValidationError(
                        error_type=ValidationErrorType.INVALID_VALUE_TYPE,
                        location=f"comparison.{key}",
                        message=f"{key} 应该是数值类型，实际为 {type(value).__name__}",
                        suggestion=f"请将 {key} 设置为数值"
                    ))
                elif value < min_val or value > max_val:
                    result.add_error(ValidationError(
                        error_type=ValidationErrorType.VALUE_OUT_OF_RANGE,
                        location=f"comparison.{key}",
                        message=f"{key} 的值 {value} 不在有效范围内 [{min_val}, {max_val}]",
                        suggestion=f"请将 {key} 设置为 {min_val} 到 {max_val} 之间的值"
                    ))

        # 检查阈值逻辑
        if "suspicious_diff_rate" in comparison and "major_diff_rate" in comparison:
            sus = comparison["suspicious_diff_rate"]
            major = comparison["major_diff_rate"]
            if sus > major:
                result.add_error(ValidationError(
                    error_type=ValidationErrorType.VALUE_OUT_OF_RANGE,
                    location="comparison",
                    message=f"suspicious_diff_rate ({sus}) 不应大于 major_diff_rate ({major})",
                    suggestion="请调整 suspicious_diff_rate 和 major_diff_rate 的值，确保可疑阈值小于等于重大阈值"
                ))

        return result

    def _validate_output(self, output: Dict[str, Any]) -> ValidationResult:
        """验证输出配置"""
        result = ValidationResult(is_valid=True)

        # cli_format 应该是 table 或 csv
        if "cli_format" in output:
            cli_format = output["cli_format"]
            if cli_format not in ["table", "csv"]:
                result.add_error(ValidationError(
                    error_type=ValidationErrorType.INVALID_VALUE_TYPE,
                    location="output.cli_format",
                    message=f"cli_format 只能是 'table' 或 'csv'，实际为 '{cli_format}'",
                    suggestion="请将 cli_format 设置为 'table' 或 'csv'"
                ))

        # report_title 应该是字符串
        if "report_title" in output:
            report_title = output["report_title"]
            if not isinstance(report_title, str):
                result.add_error(ValidationError(
                    error_type=ValidationErrorType.INVALID_VALUE_TYPE,
                    location="output.report_title",
                    message=f"report_title 应该是字符串类型，实际为 {type(report_title).__name__}",
                    suggestion="请将 report_title 设置为字符串"
                ))

        # output_dir 应该是字符串
        if "output_dir" in output:
            output_dir = output["output_dir"]
            if not isinstance(output_dir, str):
                result.add_error(ValidationError(
                    error_type=ValidationErrorType.INVALID_VALUE_TYPE,
                    location="output.output_dir",
                    message=f"output_dir 应该是字符串类型，实际为 {type(output_dir).__name__}",
                    suggestion="请将 output_dir 设置为字符串"
                ))

        # include_details 应该是布尔值
        if "include_details" in output:
            include_details = output["include_details"]
            if not isinstance(include_details, bool):
                result.add_error(ValidationError(
                    error_type=ValidationErrorType.INVALID_VALUE_TYPE,
                    location="output.include_details",
                    message=f"include_details 应该是布尔值，实际为 {type(include_details).__name__}",
                    suggestion="请将 include_details 设置为 true 或 false"
                ))

        return result


def validate_config(
    config_path: str,
    strict: bool = True
) -> ValidationResult:
    """便捷配置验证函数

    Args:
        config_path: 配置文件路径
        strict: 是否严格模式

    Returns:
        ValidationResult 验证结果
    """
    validator = ConfigValidator()
    return validator.validate(config_path, strict)


def validate_config_string(yaml_content: str) -> ValidationResult:
    """验证 YAML 字符串内容

    Args:
        yaml_content: YAML 格式的字符串内容

    Returns:
        ValidationResult 验证结果
    """
    result = ValidationResult(is_valid=True)

    try:
        data = yaml.safe_load(yaml_content)
    except yaml.YAMLError as e:
        result.add_error(ValidationError(
            error_type=ValidationErrorType.YAML_SYNTAX_ERROR,
            location="content",
            message=f"YAML 语法错误: {str(e)}",
            suggestion="请检查 YAML 格式是否正确"
        ))
        return result

    # 验证必填节
    validator = ConfigValidator()
    section_result = validator._validate_required_sections(data)
    result.merge(section_result)

    # 验证字段映射
    if "field_mapping" in data:
        fm_result = validator._validate_field_mapping(data["field_mapping"], strict=True)
        result.merge(fm_result)

    return result


if __name__ == "__main__":
    import sys

    if len(sys.argv) < 2:
        print("用法: python config_validator.py <配置文件路径>")
        sys.exit(1)

    config_path = sys.argv[1]
    result = validate_config(config_path)

    if result.is_valid:
        print(f"✓ 配置文件验证通过: {config_path}")
        if result.warnings:
            print("\n警告:")
            for warning in result.warnings:
                print(f"  - {warning}")
    else:
        print(f"✗ 配置文件验证失败: {config_path}")
        print("\n错误:")
        for error in result.errors:
            print(f"  {error}")
        sys.exit(1)

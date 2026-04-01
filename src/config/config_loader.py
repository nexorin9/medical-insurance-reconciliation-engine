"""配置加载器

支持 YAML 配置文件加载，允许命令行覆盖部分配置。
"""

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Any
import yaml
import os


@dataclass
class FieldMappingConfig:
    """字段映射配置"""
    # 各账本的自定义字段别名到标准字段的映射
    his_aliases: Dict[str, List[str]] = field(default_factory=dict)
    insurance_aliases: Dict[str, List[str]] = field(default_factory=dict)
    selfpay_aliases: Dict[str, List[str]] = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            'his_aliases': self.his_aliases,
            'insurance_aliases': self.insurance_aliases,
            'selfpay_aliases': self.selfpay_aliases,
        }


@dataclass
class AttributionRuleConfig:
    """归因规则配置"""
    # 接口翻译错误相关
    interface_error_name_match_threshold: float = 0.8  # 项目名称相似度阈值
    interface_error_code_length_diff_max: int = 5     # 编码长度差异最大值

    # 平台计算差异相关
    platform_calc_diff_rate_min: float = 0.1   # 最小差异率(%)
    platform_calc_diff_rate_max: float = 5.0   # 最大差异率(%)
    rounding_issue_values: List[float] = field(
        default_factory=lambda: [0.01, 0.02, 0.05, 0.10, 0.50, 1.00]
    )

    # 录入失误相关
    data_entry_error_rate_min: float = 5.0     # 最小差异率(%)认定为录入失误
    entry_error_10x_threshold: float = 9.5     # 10倍关系判定阈值
    entry_error_100x_threshold: float = 95.0   # 100倍关系判定阈值

    # 未知原因
    unknown_confidence_threshold: float = 100.0 # 金额大于此值时给中等置信度

    def to_dict(self) -> dict:
        return {
            'interface_error_name_match_threshold': self.interface_error_name_match_threshold,
            'interface_error_code_length_diff_max': self.interface_error_code_length_diff_max,
            'platform_calc_diff_rate_min': self.platform_calc_diff_rate_min,
            'platform_calc_diff_rate_max': self.platform_calc_diff_rate_max,
            'rounding_issue_values': self.rounding_issue_values,
            'data_entry_error_rate_min': self.data_entry_error_rate_min,
            'entry_error_10x_threshold': self.entry_error_10x_threshold,
            'entry_error_100x_threshold': self.entry_error_100x_threshold,
            'unknown_confidence_threshold': self.unknown_confidence_threshold,
        }


@dataclass
class ComparisonConfig:
    """比对配置"""
    # 比对键字段
    key_fields: List[str] = field(
        default_factory=lambda: ['patient_id', 'visit_id', 'item_code']
    )

    # 差异率阈值
    suspicious_diff_rate: float = 0.1    # 可疑差异率(%)
    major_diff_rate: float = 1.0         # 重大差异率(%)

    # 金额精度
    amount_precision: int = 2            # 金额保留小数位数

    def to_dict(self) -> dict:
        return {
            'key_fields': self.key_fields,
            'suspicious_diff_rate': self.suspicious_diff_rate,
            'major_diff_rate': self.major_diff_rate,
            'amount_precision': self.amount_precision,
        }


@dataclass
class OutputConfig:
    """输出格式配置"""
    # 报告标题
    report_title: str = "医保三账比对报告"

    # 输出路径
    output_dir: str = "output"

    # 是否包含详细数据
    include_details: bool = True

    # CLI输出配置
    cli_format: str = "table"      # table 或 csv
    cli_verbose: bool = False
    cli_color: bool = True

    def to_dict(self) -> dict:
        return {
            'report_title': self.report_title,
            'output_dir': self.output_dir,
            'include_details': self.include_details,
            'cli_format': self.cli_format,
            'cli_verbose': self.cli_verbose,
            'cli_color': self.cli_color,
        }


@dataclass
class ReconciliationConfig:
    """完整配置类"""
    field_mapping: FieldMappingConfig = field(default_factory=FieldMappingConfig)
    attribution_rules: AttributionRuleConfig = field(default_factory=AttributionRuleConfig)
    comparison: ComparisonConfig = field(default_factory=ComparisonConfig)
    output: OutputConfig = field(default_factory=OutputConfig)

    def to_dict(self) -> dict:
        return {
            'field_mapping': self.field_mapping.to_dict(),
            'attribution_rules': self.attribution_rules.to_dict(),
            'comparison': self.comparison.to_dict(),
            'output': self.output.to_dict(),
        }


class ConfigLoader:
    """配置加载器

    从 YAML 文件加载配置，支持命令行参数覆盖部分配置。
    """

    DEFAULT_CONFIG_PATH = "config/default_config.yaml"

    def __init__(self):
        self._config: Optional[ReconciliationConfig] = None
        self._config_path: Optional[str] = None

    def load(
        self,
        config_path: Optional[str] = None,
        **overrides
    ) -> ReconciliationConfig:
        """加载配置

        Args:
            config_path: 配置文件路径，如果为 None 则使用默认配置
            **overrides: 命令行覆盖参数

        Returns:
            ReconciliationConfig 实例
        """
        self._config_path = config_path or self.DEFAULT_CONFIG_PATH

        # 如果配置文件存在，则加载
        if os.path.exists(self._config_path):
            self._config = self._load_from_yaml(self._config_path)
        else:
            # 使用默认配置
            self._config = ReconciliationConfig()

        # 应用命令行覆盖
        self._apply_overrides(self._config, overrides)

        return self._config

    def _load_from_yaml(self, path: str) -> ReconciliationConfig:
        """从 YAML 文件加载配置"""
        with open(path, 'r', encoding='utf-8') as f:
            data = yaml.safe_load(f) or {}

        # 解析字段映射配置
        field_mapping_data = data.get('field_mapping', {})
        field_mapping = FieldMappingConfig(
            his_aliases=field_mapping_data.get('his_aliases', {}),
            insurance_aliases=field_mapping_data.get('insurance_aliases', {}),
            selfpay_aliases=field_mapping_data.get('selfpay_aliases', {}),
        )

        # 解析归因规则配置
        attr_data = data.get('attribution_rules', {})
        attribution_rules = AttributionRuleConfig(
            interface_error_name_match_threshold=attr_data.get(
                'interface_error_name_match_threshold', 0.8
            ),
            interface_error_code_length_diff_max=attr_data.get(
                'interface_error_code_length_diff_max', 5
            ),
            platform_calc_diff_rate_min=attr_data.get(
                'platform_calc_diff_rate_min', 0.1
            ),
            platform_calc_diff_rate_max=attr_data.get(
                'platform_calc_diff_rate_max', 5.0
            ),
            rounding_issue_values=attr_data.get(
                'rounding_issue_values', [0.01, 0.02, 0.05, 0.10, 0.50, 1.00]
            ),
            data_entry_error_rate_min=attr_data.get(
                'data_entry_error_rate_min', 5.0
            ),
            entry_error_10x_threshold=attr_data.get(
                'entry_error_10x_threshold', 9.5
            ),
            entry_error_100x_threshold=attr_data.get(
                'entry_error_100x_threshold', 95.0
            ),
            unknown_confidence_threshold=attr_data.get(
                'unknown_confidence_threshold', 100.0
            ),
        )

        # 解析比对配置
        comp_data = data.get('comparison', {})
        comparison = ComparisonConfig(
            key_fields=comp_data.get('key_fields', ['patient_id', 'visit_id', 'item_code']),
            suspicious_diff_rate=comp_data.get('suspicious_diff_rate', 0.1),
            major_diff_rate=comp_data.get('major_diff_rate', 1.0),
            amount_precision=comp_data.get('amount_precision', 2),
        )

        # 解析输出配置
        out_data = data.get('output', {})
        output = OutputConfig(
            report_title=out_data.get('report_title', '医保三账比对报告'),
            output_dir=out_data.get('output_dir', 'output'),
            include_details=out_data.get('include_details', True),
            cli_format=out_data.get('cli_format', 'table'),
            cli_verbose=out_data.get('cli_verbose', False),
            cli_color=out_data.get('cli_color', True),
        )

        return ReconciliationConfig(
            field_mapping=field_mapping,
            attribution_rules=attribution_rules,
            comparison=comparison,
            output=output,
        )

    def _apply_overrides(self, config: ReconciliationConfig, overrides: Dict[str, Any]):
        """应用命令行覆盖参数"""
        # 输出配置覆盖
        if 'output_dir' in overrides:
            config.output.output_dir = overrides['output_dir']
        if 'report_title' in overrides:
            config.output.report_title = overrides['report_title']
        if 'include_details' in overrides:
            config.output.include_details = overrides['include_details']
        if 'cli_format' in overrides:
            config.output.cli_format = overrides['cli_format']
        if 'cli_verbose' in overrides:
            config.output.cli_verbose = overrides['cli_verbose']
        if 'cli_color' in overrides:
            config.output.cli_color = overrides['cli_color']

        # 比对配置覆盖
        if 'threshold' in overrides:
            config.comparison.suspicious_diff_rate = overrides['threshold']
        if 'key_fields' in overrides:
            config.comparison.key_fields = overrides['key_fields']

        # 归因规则覆盖
        if 'attr_interface_threshold' in overrides:
            config.attribution_rules.interface_error_name_match_threshold = overrides['attr_interface_threshold']
        if 'attr_platform_rate_min' in overrides:
            config.attribution_rules.platform_calc_diff_rate_min = overrides['attr_platform_rate_min']
        if 'attr_platform_rate_max' in overrides:
            config.attribution_rules.platform_calc_diff_rate_max = overrides['attr_platform_rate_max']
        if 'attr_entry_rate_min' in overrides:
            config.attribution_rules.data_entry_error_rate_min = overrides['attr_entry_rate_min']

    def save(self, config: ReconciliationConfig, path: str):
        """保存配置到 YAML 文件

        Args:
            config: 配置对象
            path: 保存路径
        """
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, 'w', encoding='utf-8') as f:
            yaml.dump(config.to_dict(), f, allow_unicode=True, default_flow_style=False)

    def get_config(self) -> Optional[ReconciliationConfig]:
        """获取已加载的配置"""
        return self._config

    @staticmethod
    def create_default_config() -> ReconciliationConfig:
        """创建默认配置"""
        return ReconciliationConfig()


def load_config(
    config_path: Optional[str] = None,
    **overrides
) -> ReconciliationConfig:
    """便捷配置加载函数

    Args:
        config_path: 配置文件路径
        **overrides: 命令行覆盖参数

    Returns:
        ReconciliationConfig 实例
    """
    loader = ConfigLoader()
    return loader.load(config_path, **overrides)

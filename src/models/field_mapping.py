"""字段映射配置模块

定义医保三账比对系统中的标准字段名、字段别名注册表和字段映射器。
支持 YAML 配置文件加载，实现将各种原始字段名映射为标准字段名。
"""

from dataclasses import dataclass, field
from typing import Dict, List, Set, Optional, Any
import yaml
import os


@dataclass
class StandardFields:
    """标准字段名定义"""

    # 患者信息
    PATIENT_ID = "patient_id"
    VISIT_ID = "visit_id"
    PATIENT_NAME = "patient_name"

    # 诊断信息
    DIAGNOSIS = "diagnosis"
    DRG_CODE = "drg_code"
    DRG_NAME = "drg_name"

    # 费用信息
    TOTAL_AMOUNT = "total_amount"
    SELF_PAY_AMOUNT = "self_pay_amount"
    INSURANCE_PAY_AMOUNT = "insurance_pay_amount"

    # 明细项目
    ITEM_CODE = "item_code"
    ITEM_NAME = "item_name"
    QUANTITY = "quantity"
    UNIT_PRICE = "unit_price"
    AMOUNT = "amount"

    # 其他
    DEPARTMENT = "department"
    VISIT_DATE = "visit_date"
    SETTLEMENT_DATE = "settlement_date"
    OPERATOR = "operator"

    @classmethod
    def all_fields(cls) -> Set[str]:
        """返回所有标准字段名"""
        return {
            cls.PATIENT_ID, cls.VISIT_ID, cls.PATIENT_NAME,
            cls.DIAGNOSIS, cls.DRG_CODE, cls.DRG_NAME,
            cls.TOTAL_AMOUNT, cls.SELF_PAY_AMOUNT, cls.INSURANCE_PAY_AMOUNT,
            cls.ITEM_CODE, cls.ITEM_NAME, cls.QUANTITY, cls.UNIT_PRICE, cls.AMOUNT,
            cls.DEPARTMENT, cls.VISIT_DATE, cls.SETTLEMENT_DATE, cls.OPERATOR
        }


@dataclass
class FieldMappingConfig:
    """字段映射配置类

    支持从 YAML 文件加载字段映射关系，或通过代码动态配置。
    """

    # 标准字段名到别名的映射（如 "patient_id" -> ["患者ID", "PID", "patient_id"]）
    aliases: Dict[str, List[str]] = field(default_factory=dict)

    # 反向索引：别名到标准字段名的映射
    _alias_to_standard: Dict[str, str] = field(default_factory=dict, init=False)

    def __post_init__(self):
        """构建反向索引"""
        self._build_reverse_index()

    def _build_reverse_index(self):
        """从别名构建反向索引"""
        self._alias_to_standard.clear()
        for std_field, aliases in self.aliases.items():
            # 标准字段名本身也是自己的别名
            self._alias_to_standard[std_field.lower()] = std_field
            for alias in aliases:
                self._alias_to_standard[alias.lower()] = std_field

    def add_alias(self, standard_field: str, alias: str):
        """添加一个字段别名

        Args:
            standard_field: 标准字段名
            alias: 字段别名
        """
        if standard_field not in self.aliases:
            self.aliases[standard_field] = []
        if alias not in self.aliases[standard_field]:
            self.aliases[standard_field].append(alias)
        self._build_reverse_index()

    def get_standard_field(self, field_name: str) -> Optional[str]:
        """根据字段名获取标准字段名

        Args:
            field_name: 原始字段名（可能是标准字段名或别名）

        Returns:
            标准字段名，如果未找到则返回 None
        """
        if not field_name:
            return None

        # 首先检查是否本身就是标准字段
        field_lower = field_name.lower()
        if field_lower in StandardFields.all_fields():
            return field_name.lower()

        return self._alias_to_standard.get(field_lower)

    def is_standard_field(self, field_name: str) -> bool:
        """判断是否为标准字段名

        Args:
            field_name: 字段名

        Returns:
            是否为标准字段名
        """
        return field_name in StandardFields.all_fields()

    @classmethod
    def from_yaml(cls, yaml_path: str) -> 'FieldMappingConfig':
        """从 YAML 文件加载配置

        Args:
            yaml_path: YAML 文件路径

        Returns:
            FieldMappingConfig 实例
        """
        if not os.path.exists(yaml_path):
            raise FileNotFoundError(f"配置文件不存在: {yaml_path}")

        with open(yaml_path, 'r', encoding='utf-8') as f:
            data = yaml.safe_load(f)

        aliases = data.get('field_aliases', {})
        return cls(aliases=aliases)

    def to_yaml(self, yaml_path: str):
        """保存配置到 YAML 文件

        Args:
            yaml_path: YAML 文件路径
        """
        with open(yaml_path, 'w', encoding='utf-8') as f:
            yaml.dump({'field_aliases': self.aliases}, f, allow_unicode=True, default_flow_style=False)


class FieldMapper:
    """字段映射器

    根据 FieldMappingConfig 配置，将原始数据框的字段名映射为标准字段名。
    """

    def __init__(self, config: Optional[FieldMappingConfig] = None):
        """初始化字段映射器

        Args:
            config: 字段映射配置，如果为 None 则使用默认配置
        """
        self.config = config or FieldMappingConfig()
        self._unmapped_fields: List[str] = []
        self._mapping_history: Dict[str, str] = {}

    def map_dataframe(self, df, source_name: str = "unknown") -> Dict[str, str]:
        """将 DataFrame 的列名映射为标准字段名

        Args:
            df: pandas DataFrame
            source_name: 数据来源名称（用于日志）

        Returns:
            映射关系字典 {原始字段名: 标准字段名}
        """
        mapping: Dict[str, str] = {}
        unmapped: List[str] = []

        for col in df.columns:
            std_field = self.config.get_standard_field(col)
            if std_field:
                mapping[col] = std_field
                self._mapping_history[f"{source_name}.{col}"] = std_field
            else:
                unmapped.append(col)

        self._unmapped_fields = unmapped
        return mapping

    def apply_mapping(self, df, source_name: str = "unknown") -> 'pandas.DataFrame':
        """对 DataFrame 应用字段映射，返回新的 DataFrame

        Args:
            df: 原始 DataFrame
            source_name: 数据来源名称

        Returns:
            映射后的 DataFrame（列名已更改为标准字段名）
        """
        import pandas as pd

        mapping = self.map_dataframe(df, source_name)

        # 只重命名已映射的列
        df_mapped = df.rename(columns=mapping)

        return df_mapped

    def get_unmapped_fields(self) -> List[str]:
        """获取未能映射的字段名列表

        Returns:
            未映射的字段名列表
        """
        return self._unmapped_fields.copy()

    def get_mapping_report(self) -> str:
        """获取映射报告

        Returns:
            格式化的映射报告字符串
        """
        lines = ["字段映射报告:"]
        lines.append("-" * 40)

        if self._mapping_history:
            lines.append(f"已映射字段数: {len(self._mapping_history)}")
            for source_col, std_field in sorted(self._mapping_history.items()):
                lines.append(f"  {source_col} -> {std_field}")
        else:
            lines.append("暂无映射记录")

        if self._unmapped_fields:
            lines.append(f"\n未映射字段数: {len(self._unmapped_fields)}")
            for field in self._unmapped_fields:
                lines.append(f"  {field} (无法识别)")

        return "\n".join(lines)


def create_default_config() -> FieldMappingConfig:
    """创建默认字段映射配置

    包含医院医保业务中常见的字段别名。
    """
    config = FieldMappingConfig()

    # 患者ID相关
    config.add_alias(StandardFields.PATIENT_ID, "患者ID")
    config.add_alias(StandardFields.PATIENT_ID, "PID")
    config.add_alias(StandardFields.PATIENT_ID, "patient_id")
    config.add_alias(StandardFields.PATIENT_ID, "patientid")
    config.add_alias(StandardFields.PATIENT_ID, "id_card_no")

    # 就诊ID相关
    config.add_alias(StandardFields.VISIT_ID, "就诊ID")
    config.add_alias(StandardFields.VISIT_ID, "visit_id")
    config.add_alias(StandardFields.VISIT_ID, "visitid")
    config.add_alias(StandardFields.VISIT_ID, "visit_no")
    config.add_alias(StandardFields.VISIT_ID, "serial_no")

    # 患者姓名
    config.add_alias(StandardFields.PATIENT_NAME, "患者姓名")
    config.add_alias(StandardFields.PATIENT_NAME, "patient_name")
    config.add_alias(StandardFields.PATIENT_NAME, "name")

    # 诊断
    config.add_alias(StandardFields.DIAGNOSIS, "诊断")
    config.add_alias(StandardFields.DIAGNOSIS, "diagnosis")
    config.add_alias(StandardFields.DIAGNOSIS, "diagnosis_name")
    config.add_alias(StandardFields.DIAGNOSIS, "icd_name")

    # DRG编码
    config.add_alias(StandardFields.DRG_CODE, "DRG编码")
    config.add_alias(StandardFields.DRG_CODE, "drg_code")
    config.add_alias(StandardFields.DRG_CODE, "drg")
    config.add_alias(StandardFields.DRG_CODE, "drg_id")

    # DRG名称
    config.add_alias(StandardFields.DRG_NAME, "DRG名称")
    config.add_alias(StandardFields.DRG_NAME, "drg_name")

    # 总金额
    config.add_alias(StandardFields.TOTAL_AMOUNT, "总金额")
    config.add_alias(StandardFields.TOTAL_AMOUNT, "total_amount")
    config.add_alias(StandardFields.TOTAL_AMOUNT, "total_fee")
    config.add_alias(StandardFields.TOTAL_AMOUNT, "fee_sum")
    config.add_alias(StandardFields.TOTAL_AMOUNT, "sum_amount")

    # 自付金额
    config.add_alias(StandardFields.SELF_PAY_AMOUNT, "自付金额")
    config.add_alias(StandardFields.SELF_PAY_AMOUNT, "self_pay_amount")
    config.add_alias(StandardFields.SELF_PAY_AMOUNT, "self_fee")
    config.add_alias(StandardFields.SELF_PAY_AMOUNT, "personal_payment")

    # 医保支付金额
    config.add_alias(StandardFields.INSURANCE_PAY_AMOUNT, "医保支付金额")
    config.add_alias(StandardFields.INSURANCE_PAY_AMOUNT, "insurance_pay_amount")
    config.add_alias(StandardFields.INSURANCE_PAY_AMOUNT, "insurance_payment")
    config.add_alias(StandardFields.INSURANCE_PAY_AMOUNT, "fund_payment")

    # 项目编码
    config.add_alias(StandardFields.ITEM_CODE, "项目编码")
    config.add_alias(StandardFields.ITEM_CODE, "item_code")
    config.add_alias(StandardFields.ITEM_CODE, "itemid")
    config.add_alias(StandardFields.ITEM_CODE, "code")
    config.add_alias(StandardFields.ITEM_CODE, "charge_item_code")

    # 项目名称
    config.add_alias(StandardFields.ITEM_NAME, "项目名称")
    config.add_alias(StandardFields.ITEM_NAME, "item_name")
    config.add_alias(StandardFields.ITEM_NAME, "itemname")
    config.add_alias(StandardFields.ITEM_NAME, "charge_item_name")

    # 数量
    config.add_alias(StandardFields.QUANTITY, "数量")
    config.add_alias(StandardFields.QUANTITY, "quantity")
    config.add_alias(StandardFields.QUANTITY, "qty")
    config.add_alias(StandardFields.QUANTITY, "num")

    # 单价
    config.add_alias(StandardFields.UNIT_PRICE, "单价")
    config.add_alias(StandardFields.UNIT_PRICE, "unit_price")
    config.add_alias(StandardFields.UNIT_PRICE, "price")
    config.add_alias(StandardFields.UNIT_PRICE, "unitfee")

    # 金额
    config.add_alias(StandardFields.AMOUNT, "金额")
    config.add_alias(StandardFields.AMOUNT, "amount")
    config.add_alias(StandardFields.AMOUNT, "fee")
    config.add_alias(StandardFields.AMOUNT, "item_amount")

    # 科室
    config.add_alias(StandardFields.DEPARTMENT, "科室")
    config.add_alias(StandardFields.DEPARTMENT, "department")
    config.add_alias(StandardFields.DEPARTMENT, "dept")
    config.add_alias(StandardFields.DEPARTMENT, "dept_name")

    # 就诊日期
    config.add_alias(StandardFields.VISIT_DATE, "就诊日期")
    config.add_alias(StandardFields.VISIT_DATE, "visit_date")
    config.add_alias(StandardFields.VISIT_DATE, "admission_date")
    config.add_alias(StandardFields.VISIT_DATE, "in_date")

    # 结算日期
    config.add_alias(StandardFields.SETTLEMENT_DATE, "结算日期")
    config.add_alias(StandardFields.SETTLEMENT_DATE, "settlement_date")
    config.add_alias(StandardFields.SETTLEMENT_DATE, "pay_date")
    config.add_alias(StandardFields.SETTLEMENT_DATE, "checkout_date")

    # 操作员
    config.add_alias(StandardFields.OPERATOR, "操作员")
    config.add_alias(StandardFields.OPERATOR, "operator")
    config.add_alias(StandardFields.OPERATOR, "oper")
    config.add_alias(StandardFields.OPERATOR, "handled_by")

    return config

"""比对键生成模块

定义三账比对的复合键生成逻辑，支持 patient_id + visit_id + item_code 组合。
"""

from dataclasses import dataclass
from typing import Optional, Tuple


@dataclass
class ComparisonKey:
    """比对键

    用于唯一标识一笔费用明细记录。
    """
    patient_id: str
    visit_id: str
    item_code: str

    def __str__(self) -> str:
        return f"{self.patient_id}_{self.visit_id}_{self.item_code}"

    def __hash__(self) -> int:
        return hash((self.patient_id, self.visit_id, self.item_code))

    def __eq__(self, other) -> bool:
        if not isinstance(other, ComparisonKey):
            return False
        return (
            self.patient_id == other.patient_id
            and self.visit_id == other.visit_id
            and self.item_code == other.item_code
        )

    def to_dict(self) -> dict:
        """转换为字典"""
        return {
            'patient_id': self.patient_id,
            'visit_id': self.visit_id,
            'item_code': self.item_code,
        }


def generate_comparison_key(
    patient_id: Optional[str],
    visit_id: Optional[str],
    item_code: Optional[str]
) -> Optional[ComparisonKey]:
    """生成比对键

    Args:
        patient_id: 患者ID
        visit_id: 就诊ID
        item_code: 项目编码

    Returns:
        ComparisonKey 对象，如果任何必填字段为空则返回 None
    """
    if not patient_id or not visit_id or not item_code:
        return None

    # 去除空白字符
    patient_id = str(patient_id).strip()
    visit_id = str(visit_id).strip()
    item_code = str(item_code).strip()

    if not patient_id or not visit_id or not item_code:
        return None

    return ComparisonKey(
        patient_id=patient_id,
        visit_id=visit_id,
        item_code=item_code
    )


def generate_comparison_key_from_dict(record: dict) -> Optional[ComparisonKey]:
    """从字典记录生成比对键

    Args:
        record: 包含 patient_id, visit_id, item_code 的字典

    Returns:
        ComparisonKey 对象
    """
    return generate_comparison_key(
        patient_id=record.get('patient_id'),
        visit_id=record.get('visit_id'),
        item_code=record.get('item_code')
    )


def extract_key_parts(key: ComparisonKey) -> Tuple[str, str, str]:
    """提取比对键的各部分

    Args:
        key: 比对键

    Returns:
        (patient_id, visit_id, item_code) 元组
    """
    return (key.patient_id, key.visit_id, key.item_code)
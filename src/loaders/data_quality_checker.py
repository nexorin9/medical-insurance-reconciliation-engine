"""数据质量检查模块

在加载数据后、比对前，执行数据质量检查：
- 缺失字段检查
- 重复记录检测
- 格式校验
- 异常值检测
"""

from dataclasses import dataclass, field
from enum import Enum
from typing import List, Dict, Optional, Set, Tuple
import pandas as pd
import re
from datetime import datetime


class QualityIssueType(Enum):
    """质量问题类型"""
    MISSING_FIELD = "missing_field"
    DUPLICATE_RECORD = "duplicate_record"
    INVALID_DATE_FORMAT = "invalid_date_format"
    INVALID_AMOUNT_FORMAT = "invalid_amount_format"
    INVALID_CODE_FORMAT = "invalid_code_format"
    NEGATIVE_AMOUNT = "negative_amount"
    ZERO_QUANTITY = "zero_quantity"
    OVERSIZED_AMOUNT = "oversized_amount"
    EMPTY_VALUE = "empty_value"


class Severity(Enum):
    """问题严重程度"""
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    ERROR = "error"  # 严重错误，会中止执行（strict模式）


@dataclass
class QualityIssue:
    """单个质量问题"""
    issue_type: QualityIssueType
    severity: Severity
    message: str
    field_name: Optional[str] = None
    row_index: Optional[int] = None
    row_data: Optional[Dict] = None

    def to_dict(self) -> Dict:
        return {
            "issue_type": self.issue_type.value,
            "severity": self.severity.value,
            "message": self.message,
            "field_name": self.field_name,
            "row_index": self.row_index
        }


@dataclass
class QualityReport:
    """数据质量报告"""
    source_name: str
    total_records: int
    issues: List[QualityIssue] = field(default_factory=list)

    # 统计信息
    missing_field_count: int = 0
    duplicate_record_count: int = 0
    invalid_format_count: int = 0
    anomalous_value_count: int = 0

    def add_issue(self, issue: QualityIssue):
        self.issues.append(issue)
        if issue.severity == Severity.ERROR:
            return
        if issue.issue_type == QualityIssueType.MISSING_FIELD:
            self.missing_field_count += 1
        elif issue.issue_type == QualityIssueType.DUPLICATE_RECORD:
            self.duplicate_record_count += 1
        elif issue.issue_type in (QualityIssueType.INVALID_DATE_FORMAT,
                                   QualityIssueType.INVALID_AMOUNT_FORMAT,
                                   QualityIssueType.INVALID_CODE_FORMAT):
            self.invalid_format_count += 1
        elif issue.issue_type in (QualityIssueType.NEGATIVE_AMOUNT,
                                   QualityIssueType.ZERO_QUANTITY,
                                   QualityIssueType.OVERSIZED_AMOUNT,
                                   QualityIssueType.EMPTY_VALUE):
            self.anomalous_value_count += 1

    def has_critical_errors(self) -> bool:
        """是否有严重错误（会导致执行中止的错误）"""
        return any(issue.severity == Severity.ERROR for issue in self.issues)

    def get_high_severity_issues(self) -> List[QualityIssue]:
        """获取高严重程度的问题"""
        return [i for i in self.issues if i.severity in (Severity.HIGH, Severity.ERROR)]

    def get_summary(self) -> Dict:
        return {
            "source_name": self.source_name,
            "total_records": self.total_records,
            "total_issues": len(self.issues),
            "missing_field_count": self.missing_field_count,
            "duplicate_record_count": self.duplicate_record_count,
            "invalid_format_count": self.invalid_format_count,
            "anomalous_value_count": self.anomalous_value_count,
            "has_critical_errors": self.has_critical_errors()
        }

    def format_report(self) -> str:
        """格式化质量报告为字符串"""
        lines = [
            f"数据质量报告: {self.source_name}",
            "=" * 50,
            f"总记录数: {self.total_records}",
            f"发现问题数: {len(self.issues)}",
            f"  - 缺失字段: {self.missing_field_count}",
            f"  - 重复记录: {self.duplicate_record_count}",
            f"  - 格式错误: {self.invalid_format_count}",
            f"  - 异常值: {self.anomalous_value_count}",
        ]

        if self.issues:
            lines.append("\n问题详情:")
            for i, issue in enumerate(self.issues[:50], 1):  # 最多显示50条
                severity_marker = {
                    Severity.LOW: "[低]",
                    Severity.MEDIUM: "[中]",
                    Severity.HIGH: "[高]",
                    Severity.ERROR: "[错误]"
                }.get(issue.severity, "")
                lines.append(f"  {i}. {severity_marker} {issue.message}")
                if issue.field_name:
                    lines.append(f"     字段: {issue.field_name}")
                if issue.row_index is not None:
                    lines.append(f"     行号: {issue.row_index}")

            if len(self.issues) > 50:
                lines.append(f"  ... 还有 {len(self.issues) - 50} 条问题未显示")

        return "\n".join(lines)


class DataQualityChecker:
    """数据质量检查器"""

    # 必填字段列表
    REQUIRED_FIELDS = {"patient_id", "visit_id", "item_code"}

    # 金额相关字段关键词
    AMOUNT_FIELD_KEYWORDS = ["amount", "fee", "金额", "费用", "price", "单价", "total", "pay", "支付", "自付"]

    # 日期相关字段关键词
    DATE_FIELD_KEYWORDS = ["date", "日期", "time", "时间"]

    # 数量相关字段关键词
    QUANTITY_FIELD_KEYWORDS = ["quantity", "数量", "qty", "num"]

    # 编码相关字段关键词
    CODE_FIELD_KEYWORDS = ["code", "编码", "item_code", "drg_code"]

    def __init__(self, strict: bool = False, max_amount: float = 1000000.0):
        """初始化检查器

        Args:
            strict: 严格模式，严重问题时中止执行
            max_amount: 最大允许金额（用于检测异常大金额）
        """
        self.strict = strict
        self.max_amount = max_amount
        self._reports: Dict[str, QualityReport] = {}

    def check(self, df: pd.DataFrame, source_name: str) -> QualityReport:
        """对 DataFrame 执行全面质量检查

        Args:
            df: 待检查的 DataFrame
            source_name: 数据来源名称（如 "HIS结算"）

        Returns:
            QualityReport 质量报告
        """
        report = QualityReport(source_name=source_name, total_records=len(df))
        self._reports[source_name] = report

        if df is None or df.empty:
            report.add_issue(QualityIssue(
                issue_type=QualityIssueType.EMPTY_VALUE,
                severity=Severity.ERROR,
                message="数据为空",
                field_name="<all>"
            ))
            return report

        # 1. 字段完整性检查
        self._check_field_completeness(df, report)

        # 2. 重复记录检测
        self._check_duplicate_records(df, report)

        # 3. 格式校验
        self._check_date_formats(df, report)
        self._check_amount_formats(df, report)
        self._check_code_formats(df, report)

        # 4. 异常值检测
        self._check_anomalous_values(df, report)

        return report

    def _check_field_completeness(self, df: pd.DataFrame, report: QualityReport):
        """检查必填字段是否缺失"""
        available_fields = set(df.columns)
        missing_fields = self.REQUIRED_FIELDS - available_fields

        if missing_fields:
            for field in missing_fields:
                report.add_issue(QualityIssue(
                    issue_type=QualityIssueType.MISSING_FIELD,
                    severity=Severity.ERROR,
                    message=f"必填字段缺失: {field}",
                    field_name=field
                ))

        # 检查空值
        for field in available_fields:
            if field in self.REQUIRED_FIELDS:
                null_count = df[field].isna().sum()
                null_ratio = null_count / len(df) if len(df) > 0 else 0
                if null_count > 0:
                    if null_ratio > 0.5:
                        severity = Severity.HIGH
                    elif null_ratio > 0.1:
                        severity = Severity.MEDIUM
                    else:
                        severity = Severity.LOW

                    report.add_issue(QualityIssue(
                        issue_type=QualityIssueType.EMPTY_VALUE,
                        severity=severity,
                        message=f"字段 '{field}' 存在 {null_count} 个空值（占比 {null_ratio:.1%}）",
                        field_name=field
                    ))

    def _check_duplicate_records(self, df: pd.DataFrame, report: QualityReport):
        """检测重复记录"""
        # 使用 patient_id + visit_id + item_code 组合检测重复
        key_fields = ["patient_id", "visit_id", "item_code"]
        available_key_fields = [f for f in key_fields if f in df.columns]

        if len(available_key_fields) >= 2:  # 至少需要两个字段才能做重复检测
            duplicates = df[df.duplicated(subset=available_key_fields, keep=False)]
            if not duplicates.empty:
                dup_count = len(duplicates)
                # 去重后得到真正的重复组数
                unique_dup_count = len(duplicates.drop_duplicates(subset=available_key_fields))
                report.add_issue(QualityIssue(
                    issue_type=QualityIssueType.DUPLICATE_RECORD,
                    severity=Severity.MEDIUM,
                    message=f"检测到 {dup_count} 条重复记录（基于 {', '.join(available_key_fields)}），涉及 {unique_dup_count} 组",
                    field_name=", ".join(available_key_fields)
                ))

    def _check_date_formats(self, df: pd.DataFrame, report: QualityReport):
        """检查日期格式"""
        date_patterns = [
            r'^\d{4}-\d{2}-\d{2}$',           # YYYY-MM-DD
            r'^\d{4}/\d{2}/\d{2}$',           # YYYY/MM/DD
            r'^\d{8}$',                        # YYYYMMDD
        ]

        for col in df.columns:
            col_lower = col.lower()
            if any(kw in col_lower for kw in self.DATE_FIELD_KEYWORDS):
                # 只检查非空值
                non_null_values = df[col].dropna()
                if non_null_values.empty:
                    continue

                invalid_count = 0
                for idx, val in non_null_values.items():
                    val_str = str(val).strip()
                    if not any(re.match(pattern, val_str) for pattern in date_patterns):
                        invalid_count += 1
                        if invalid_count <= 10:  # 记录前10条
                            report.add_issue(QualityIssue(
                                issue_type=QualityIssueType.INVALID_DATE_FORMAT,
                                severity=Severity.LOW,
                                message=f"日期格式无效: '{val}'",
                                field_name=col,
                                row_index=idx
                            ))

                if invalid_count > 10:
                    report.add_issue(QualityIssue(
                        issue_type=QualityIssueType.INVALID_DATE_FORMAT,
                        severity=Severity.MEDIUM,
                        message=f"字段 '{col}' 有 {invalid_count} 个日期格式无效的值",
                        field_name=col
                    ))

    def _check_amount_formats(self, df: pd.DataFrame, report: QualityReport):
        """检查金额格式"""
        for col in df.columns:
            col_lower = col.lower()
            if any(kw in col_lower for kw in self.AMOUNT_FIELD_KEYWORDS):
                non_null_values = df[col].dropna()
                if non_null_values.empty:
                    continue

                # 检查是否能转换为数值
                invalid_count = 0
                for idx, val in non_null_values.items():
                    try:
                        float(str(val).replace(',', ''))
                    except (ValueError, AttributeError):
                        invalid_count += 1
                        if invalid_count <= 10:
                            report.add_issue(QualityIssue(
                                issue_type=QualityIssueType.INVALID_AMOUNT_FORMAT,
                                severity=Severity.MEDIUM,
                                message=f"金额格式无效: '{val}'",
                                field_name=col,
                                row_index=idx
                            ))

                if invalid_count > 10:
                    report.add_issue(QualityIssue(
                        issue_type=QualityIssueType.INVALID_AMOUNT_FORMAT,
                        severity=Severity.MEDIUM,
                        message=f"字段 '{col}' 有 {invalid_count} 个金额格式无效的值",
                        field_name=col
                    ))

    def _check_code_formats(self, df: pd.DataFrame, report: QualityReport):
        """检查编码格式"""
        # 更宽松的编码模式：医院编码通常包含字母和数字的混合
        code_patterns = [
            r'^[A-Za-z]{2,}\d+.*$',  # 字母开头，数字结尾（2+字母），如 HIS001, DRG10, AB29
            r'^\d+[A-Za-z]*.*$',      # 数字开头，如 12345
            r'^[A-Za-z0-9]{3,}$',    # 至少3个字母或数字的混合
        ]

        for col in df.columns:
            col_lower = col.lower()
            if any(kw in col_lower for kw in self.CODE_FIELD_KEYWORDS):
                # 跳过 item_name 等非编码字段
                if 'name' in col_lower:
                    continue

                non_null_values = df[col].dropna()
                if non_null_values.empty:
                    continue

                invalid_count = 0
                for idx, val in non_null_values.items():
                    val_str = str(val).strip()
                    if not any(re.match(pattern, val_str) for pattern in code_patterns):
                        # 如果包含中文字符，可能是院内码，放宽检查
                        if not re.search(r'[\u4e00-\u9fff]', val_str):
                            invalid_count += 1
                            if invalid_count <= 10:
                                report.add_issue(QualityIssue(
                                    issue_type=QualityIssueType.INVALID_CODE_FORMAT,
                                    severity=Severity.LOW,
                                    message=f"编码格式异常: '{val}'",
                                    field_name=col,
                                    row_index=idx
                                ))

                if invalid_count > 10:
                    report.add_issue(QualityIssue(
                        issue_type=QualityIssueType.INVALID_CODE_FORMAT,
                        severity=Severity.LOW,
                        message=f"字段 '{col}' 有 {invalid_count} 个编码格式异常的值",
                        field_name=col
                    ))

    def _check_anomalous_values(self, df: pd.DataFrame, report: QualityReport):
        """检测异常值"""
        # 检查负金额
        for col in df.columns:
            col_lower = col.lower()
            if any(kw in col_lower for kw in self.AMOUNT_FIELD_KEYWORDS):
                try:
                    numeric_values = pd.to_numeric(df[col], errors='coerce').dropna()
                    negative_count = (numeric_values < 0).sum()
                    if negative_count > 0:
                        severity = Severity.HIGH if negative_count > 5 else Severity.MEDIUM
                        report.add_issue(QualityIssue(
                            issue_type=QualityIssueType.NEGATIVE_AMOUNT,
                            severity=severity,
                            message=f"字段 '{col}' 有 {negative_count} 个负金额值",
                            field_name=col
                        ))

                    # 检查超大金额
                    oversized_count = (numeric_values > self.max_amount).sum()
                    if oversized_count > 0:
                        severity = Severity.HIGH if oversized_count > 5 else Severity.MEDIUM
                        report.add_issue(QualityIssue(
                            issue_type=QualityIssueType.OVERSIZED_AMOUNT,
                            severity=severity,
                            message=f"字段 '{col}' 有 {oversized_count} 个超过 {self.max_amount} 元的金额",
                            field_name=col
                        ))
                except Exception:
                    pass

        # 检查零数量
        for col in df.columns:
            col_lower = col.lower()
            if any(kw in col_lower for kw in self.QUANTITY_FIELD_KEYWORDS):
                try:
                    numeric_values = pd.to_numeric(df[col], errors='coerce').dropna()
                    zero_count = (numeric_values == 0).sum()
                    if zero_count > 0 and zero_count < len(numeric_values) * 0.5:
                        # 零数量过多可能是数据问题，但不标记ERROR
                        severity = Severity.LOW if zero_count < 10 else Severity.MEDIUM
                        report.add_issue(QualityIssue(
                            issue_type=QualityIssueType.ZERO_QUANTITY,
                            severity=severity,
                            message=f"字段 '{col}' 有 {zero_count} 个零数量值",
                            field_name=col
                        ))
                except Exception:
                    pass

    def get_report(self, source_name: str) -> Optional[QualityReport]:
        """获取指定数据来源的质量报告"""
        return self._reports.get(source_name)

    def get_all_reports(self) -> Dict[str, QualityReport]:
        """获取所有质量报告"""
        return self._reports.copy()

    def has_critical_errors(self) -> bool:
        """检查是否有严重错误"""
        return any(report.has_critical_errors() for report in self._reports.values())


def check_data_quality(
    df: pd.DataFrame,
    source_name: str,
    strict: bool = False,
    max_amount: float = 1000000.0
) -> QualityReport:
    """便捷函数：对 DataFrame 执行数据质量检查

    Args:
        df: 待检查的 DataFrame
        source_name: 数据来源名称
        strict: 严格模式
        max_amount: 最大允许金额

    Returns:
        QualityReport 质量报告
    """
    checker = DataQualityChecker(strict=strict, max_amount=max_amount)
    return checker.check(df, source_name)
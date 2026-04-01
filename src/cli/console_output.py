"""CLI控制台输出模块

使用 rich 库实现彩色CLI输出：
- 差异概览、归因汇总
- 支持 --verbose 详细模式和 --format table/csv 输出
- 支持按归因类型过滤
- 支持 --diff-detail 差异明细导出为 CSV/Excel
"""

import csv
from typing import List, Optional, TYPE_CHECKING

from rich.console import Console
from rich.table import Table
from rich.box import SIMPLE_HEAD
from rich.panel import Panel
from rich.progress import Progress, SpinnerColumn, TextColumn
from rich.text import Text
from rich.style import Style

from ..reconciliation.triple_comparison_engine import (
    ComparisonResult, ComparisonSummary, DiscrepancyType
)
from ..reconciliation.attribution_engine import (
    AttributionResult, AttributionSummary, AttributionType, AttributionConfidence
)
from ..reconciliation.statistics import MultiDimensionalStats

if TYPE_CHECKING:
    from pathlib import Path

try:
    import openpyxl
    from openpyxl.styles import Font, Alignment, PatternFill, Border, Side
    OPENPYXL_AVAILABLE = True
except ImportError:
    OPENPYXL_AVAILABLE = False


class ConsoleOutput:
    """CLI控制台输出类

    提供差异概览、归因汇总、差异明细等彩色输出功能。
    """

    # 颜色样式
    STYLE_TITLE = "bold cyan"
    STYLE_SUCCESS = "bold green"
    STYLE_WARNING = "bold yellow"
    STYLE_DANGER = "bold red"
    STYLE_INFO = "blue"

    def __init__(self, verbose: bool = False):
        """初始化控制台输出

        Args:
            verbose: 是否使用详细模式
        """
        self.console = Console()
        self.verbose = verbose

    def print_summary(
        self,
        comparison_summary: ComparisonSummary,
        attribution_summary: Optional[AttributionSummary] = None
    ):
        """打印比对摘要

        Args:
            comparison_summary: 比对汇总
            attribution_summary: 归因汇总（可选）
        """
        self.console.print()
        self.console.print(Panel.fit(
            "[bold cyan]医保三账比对摘要[/bold cyan]",
            border_style="cyan"
        ))

        # 创建汇总表格
        summary_table = Table(show_header=False, box=None, padding=(0, 2))
        summary_table.add_column("指标", style="bold")
        summary_table.add_column("数值", justify="right")

        summary_table.add_row("总记录数", f"[bold]{comparison_summary.total_records}[/bold]")
        summary_table.add_row("完全一致", f"[green]{comparison_summary.exact_match_count}[/green]")
        summary_table.add_row("小额差异", f"[yellow]{comparison_summary.minor_diff_count}[/yellow]")
        summary_table.add_row("大额差异", f"[red]{comparison_summary.major_diff_count}[/red]")
        summary_table.add_row("记录缺失", f"[magenta]{comparison_summary.record_missing_count}[/magenta]")

        self.console.print(summary_table)

        # 计算异常率
        if comparison_summary.total_records > 0:
            anomaly_count = (
                comparison_summary.major_diff_count
                + comparison_summary.record_missing_count
                + comparison_summary.record_extra_count
            )
            anomaly_rate = anomaly_count / comparison_summary.total_records * 100
            self.console.print(f"\n[dim]异常率: {anomaly_rate:.2f}%[/dim]")

        # 差异金额汇总
        if comparison_summary.total_diff_amount > 0:
            self.console.print()
            amount_table = Table(show_header=False, box=None, padding=(0, 2))
            amount_table.add_column("差异类型", style="bold")
            amount_table.add_column("金额", justify="right")

            amount_table.add_row(
                "HIS vs 医保平台",
                f"[red]{comparison_summary.his_insurance_diff_total:,.2f}[/red]"
            )
            amount_table.add_row(
                "HIS vs 科室自付",
                f"[red]{comparison_summary.his_selfpay_diff_total:,.2f}[/red]"
            )
            amount_table.add_row(
                "医保平台 vs 科室自付",
                f"[red]{comparison_summary.insurance_selfpay_diff_total:,.2f}[/red]"
            )
            amount_table.add_row(
                "[bold]总差异金额[/bold]",
                f"[bold red]{comparison_summary.total_diff_amount:,.2f}[/bold red]"
            )

            self.console.print(amount_table)

        # 归因汇总（如果提供）
        if attribution_summary:
            self.console.print()
            self._print_attribution_summary(attribution_summary)

    def _print_attribution_summary(self, summary: AttributionSummary):
        """打印归因汇总

        Args:
            summary: 归因汇总
        """
        self.console.print(Panel.fit(
            "[bold yellow]归因分析摘要[/bold yellow]",
            border_style="yellow"
        ))

        attr_table = Table(show_header=False, box=None, padding=(0, 2))
        attr_table.add_column("归因类型", style="bold")
        attr_table.add_column("数量", justify="right")
        attr_table.add_column("金额", justify="right")
        attr_table.add_column("置信度分布", justify="left")

        # 接口翻译错误
        conf_dist = self._format_confidence_dist(
            summary.interface_error_count,
            summary.high_confidence_count,
            summary.medium_confidence_count,
            summary.low_confidence_count
        )
        attr_table.add_row(
            "[cyan]接口翻译错误[/cyan]",
            f"[cyan]{summary.interface_error_count}[/cyan]",
            f"[red]{summary.interface_error_amount:,.2f}[/red]",
            conf_dist
        )

        # 平台计算差异
        attr_table.add_row(
            "[blue]平台计算差异[/blue]",
            f"[blue]{summary.platform_calc_count}[/blue]",
            f"[red]{summary.platform_calc_amount:,.2f}[/red]",
            ""
        )

        # 录入失误
        attr_table.add_row(
            "[magenta]录入失误[/magenta]",
            f"[magenta]{summary.data_entry_count}[/magenta]",
            f"[red]{summary.data_entry_amount:,.2f}[/red]",
            ""
        )

        # 未知原因
        attr_table.add_row(
            "[dim]未知原因[/dim]",
            f"[dim]{summary.unknown_count}[/dim]",
            f"[dim]{summary.unknown_amount:,.2f}[/dim]",
            ""
        )

        self.console.print(attr_table)

    def _format_confidence_dist(
        self,
        total: int,
        high: int,
        medium: int,
        low: int
    ) -> str:
        """格式化置信度分布"""
        if total == 0:
            return "[dim]-[/dim]"

        parts = []
        if high > 0:
            parts.append(f"[green]高{high}[/green]")
        if medium > 0:
            parts.append(f"[yellow]中{medium}[/yellow]")
        if low > 0:
            parts.append(f"[dim]低{low}[/dim]")

        return " ".join(parts) if parts else "[dim]-[/dim]"

    def print_detail_table(
        self,
        comparison_results: List[ComparisonResult],
        attribution_results: List[AttributionResult],
        threshold: float = 1.0,
        filter_type: Optional[str] = None,
        output_format: str = "table"
    ):
        """打印差异明细表

        Args:
            comparison_results: 比对结果列表
            attribution_results: 归因结果列表
            threshold: 差异率阈值
            filter_type: 归因类型过滤（如 DATA_ENTRY_ERROR）
            output_format: 输出格式（table 或 csv）
        """
        # 构建归因映射
        attribution_map = {
            (r.key.patient_id, r.key.visit_id, r.key.item_code): r
            for r in attribution_results
        }

        # 过滤差异记录
        filtered_results = []
        for result in comparison_results:
            if result.discrepancy_type == DiscrepancyType.EXACT_MATCH:
                continue

            # 检查差异率阈值
            max_rate = self._get_max_diff_rate(result)
            if max_rate is not None and max_rate < threshold:
                continue

            # 检查归因类型过滤
            if filter_type:
                attr = attribution_map.get(
                    (result.key.patient_id, result.key.visit_id, result.key.item_code)
                )
                if attr is None or attr.attribution_type.value != filter_type:
                    continue

            filtered_results.append(result)

        if not filtered_results:
            self.console.print("\n[dim]没有符合条件的数据[/dim]")
            return

        self.console.print(f"\n[bold]差异明细（共 {len(filtered_results)} 条）[/bold]")

        if output_format == "csv":
            self._print_as_csv(filtered_results, attribution_map)
        else:
            self._print_as_table(filtered_results, attribution_map)

    def _get_max_diff_rate(self, result: ComparisonResult) -> float:
        """获取最大差异率"""
        rates = []
        if result.diff_rate_his_insurance is not None:
            rates.append(abs(result.diff_rate_his_insurance))
        if result.diff_rate_his_selfpay is not None:
            rates.append(abs(result.diff_rate_his_selfpay))
        if result.diff_rate_insurance_selfpay is not None:
            rates.append(abs(result.diff_rate_insurance_selfpay))
        return max(rates) if rates else 0.0

    def _print_as_table(
        self,
        results: List[ComparisonResult],
        attribution_map: dict
    ):
        """打印为表格形式

        Args:
            results: 比对结果列表
            attribution_map: 归因映射
        """
        table = Table(
            title="差异明细",
            show_header=True,
            header_style="bold cyan",
            box=SIMPLE_HEAD,
            padding=1,
            expand=True,
            border_style="cyan"
        )

        table.add_column("患者ID", style="dim", no_wrap=True)
        table.add_column("就诊ID", style="dim", no_wrap=True)
        table.add_column("项目编码", no_wrap=True)

        if self.verbose:
            table.add_column("HIS金额", justify="right")
            table.add_column("医保金额", justify="right")
            table.add_column("自付金额", justify="right")

        table.add_column("差异金额", justify="right", style="red")
        table.add_column("差异率", justify="right")
        table.add_column("归因类型")
        table.add_column("置信度")

        for result in results:
            attr = attribution_map.get(
                (result.key.patient_id, result.key.visit_id, result.key.item_code)
            )

            diff_amount = self._get_max_diff_amount(result)
            diff_rate = self._get_max_diff_rate(result)

            # 格式化差异率
            rate_str = f"{diff_rate:.2f}%" if diff_rate is not None else "-"

            # 格式化归因类型
            if attr:
                attr_style = self._get_attribution_style(attr.attribution_type)
                attr_str = f"[{attr_style}]{attr.attribution_type.value}[/{attr_style}]"
                conf_str = self._get_confidence_style(attr.confidence)
            else:
                attr_str = "[dim]-[/dim]"
                conf_str = "[dim]-[/dim]"

            row = [
                result.key.patient_id or "[dim]-[/dim]",
                result.key.visit_id or "[dim]-[/dim]",
                result.key.item_code or "[dim]-[/dim]",
            ]

            if self.verbose:
                his_amt = f"{result.his_amount:.2f}" if result.his_amount else "[dim]-[/dim]"
                ins_amt = f"{result.insurance_amount:.2f}" if result.insurance_amount else "[dim]-[/dim]"
                sp_amt = f"{result.self_pay_amount:.2f}" if result.self_pay_amount else "[dim]-[/dim]"
                row.extend([his_amt, ins_amt, sp_amt])

            row.extend([
                f"[red]{diff_amount:,.2f}[/red]" if diff_amount else "[dim]-[/dim]",
                rate_str,
                attr_str,
                conf_str
            ])

            table.add_row(*row)

        self.console.print(table)

    def _print_as_csv(
        self,
        results: List[ComparisonResult],
        attribution_map: dict
    ):
        """打印为CSV格式

        Args:
            results: 比对结果列表
            attribution_map: 归因映射
        """
        # 输出CSV到控制台
        self.console.print("\n[dim]CSV格式输出：[/dim]")

        headers = [
            "patient_id", "visit_id", "item_code",
            "his_amount", "insurance_amount", "self_pay_amount",
            "diff_amount", "diff_rate",
            "attribution_type", "attribution_confidence", "attribution_reason"
        ]

        # 打印表头
        self.console.print(",".join(headers))

        for result in results:
            attr = attribution_map.get(
                (result.key.patient_id, result.key.visit_id, result.key.item_code)
            )

            diff_amount = self._get_max_diff_amount(result)
            diff_rate = self._get_max_diff_rate(result)

            row = [
                result.key.patient_id or "",
                result.key.visit_id or "",
                result.key.item_code or "",
                str(result.his_amount) if result.his_amount else "",
                str(result.insurance_amount) if result.insurance_amount else "",
                str(result.self_pay_amount) if result.self_pay_amount else "",
                f"{diff_amount:.2f}" if diff_amount else "0.00",
                f"{diff_rate:.2f}" if diff_rate else "0.00",
                attr.attribution_type.value if attr else "",
                attr.confidence.value if attr else "",
                attr.reason if attr else ""
            ]

            self.console.print(",".join(row))

    def _get_max_diff_amount(self, result: ComparisonResult) -> float:
        """获取最大差异金额"""
        amounts = []
        if result.diff_his_insurance is not None:
            amounts.append(abs(result.diff_his_insurance))
        if result.diff_his_selfpay is not None:
            amounts.append(abs(result.diff_his_selfpay))
        if result.diff_insurance_selfpay is not None:
            amounts.append(abs(result.diff_insurance_selfpay))
        return max(amounts) if amounts else 0.0

    def _get_attribution_style(self, attr_type: AttributionType) -> str:
        """获取归因类型的颜色样式"""
        style_map = {
            AttributionType.INTERFACE_TRANSLATION_ERROR: "cyan",
            AttributionType.PLATFORM_CALC_DIFF: "blue",
            AttributionType.DATA_ENTRY_ERROR: "magenta",
            AttributionType.UNKNOWN: "dim",
        }
        return style_map.get(attr_type, "white")

    def _get_confidence_style(self, confidence: AttributionConfidence) -> str:
        """获取置信度的颜色样式"""
        style_map = {
            AttributionConfidence.HIGH: "[green]高[/green]",
            AttributionConfidence.MEDIUM: "[yellow]中[/yellow]",
            AttributionConfidence.LOW: "[dim]低[/dim]",
        }
        return style_map.get(confidence, "[dim]-[/dim]")

    def export_diff_detail_csv(
        self,
        comparison_results: List[ComparisonResult],
        attribution_results: List[AttributionResult],
        output_path: "Path",
        include_normal: bool = False
    ):
        """导出差异明细到CSV文件

        Args:
            comparison_results: 比对结果列表
            attribution_results: 归因结果列表
            output_path: 输出文件路径
            include_normal: 是否包含正常记录
        """
        # 构建归因映射
        attribution_map = {
            (r.key.patient_id, r.key.visit_id, r.key.item_code): r
            for r in attribution_results
        }

        with open(output_path, 'w', newline='', encoding='utf-8') as f:
            writer = csv.writer(f)

            # 写入表头
            headers = [
                "patient_id", "visit_id", "item_code",
                "his_amount", "insurance_amount", "self_pay_amount",
                "diff_his_insurance", "diff_his_selfpay", "diff_insurance_selfpay",
                "diff_rate", "discrepancy_type",
                "attribution_type", "attribution_confidence", "attribution_reason",
                "involved_pairs"
            ]
            writer.writerow(headers)

            # 写入数据
            for result in comparison_results:
                if not include_normal and result.discrepancy_type == DiscrepancyType.EXACT_MATCH:
                    continue

                attr = attribution_map.get(
                    (result.key.patient_id, result.key.visit_id, result.key.item_code)
                )

                diff_rate = self._get_max_diff_rate(result)

                row = [
                    result.key.patient_id or "",
                    result.key.visit_id or "",
                    result.key.item_code or "",
                    result.his_amount if result.his_amount else "",
                    result.insurance_amount if result.insurance_amount else "",
                    result.self_pay_amount if result.self_pay_amount else "",
                    result.diff_his_insurance if result.diff_his_insurance else "",
                    result.diff_his_selfpay if result.diff_his_selfpay else "",
                    result.diff_insurance_selfpay if result.diff_insurance_selfpay else "",
                    f"{diff_rate:.2f}" if diff_rate else "",
                    result.discrepancy_type.value,
                    attr.attribution_type.value if attr else "",
                    attr.confidence.value if attr else "",
                    attr.reason if attr else "",
                    ",".join(attr.involved_pairs) if attr else ""
                ]
                writer.writerow(row)

        self.console.print(f"\n[green]差异明细已导出至: {output_path}[/green]")

    def export_diff_detail_excel(
        self,
        comparison_results: List[ComparisonResult],
        attribution_results: List[AttributionResult],
        output_path: "Path",
        include_normal: bool = False
    ):
        """导出差异明细到Excel文件

        Args:
            comparison_results: 比对结果列表
            attribution_results: 归因结果列表
            output_path: 输出文件路径
            include_normal: 是否包含正常记录
        """
        if not OPENPYXL_AVAILABLE:
            self.console.print("[yellow]openpyxl未安装，无法导出Excel格式，请使用CSV格式或安装openpyxl: pip install openpyxl[/yellow]")
            return

        # 构建归因映射
        attribution_map = {
            (r.key.patient_id, r.key.visit_id, r.key.item_code): r
            for r in attribution_results
        }

        from openpyxl import Workbook
        from openpyxl.styles import Font, Alignment, PatternFill, Border, Side

        wb = Workbook()
        ws = wb.active
        ws.title = "差异明细"

        # 定义样式
        header_font = Font(name='Microsoft YaHei', bold=True, color='FFFFFF')
        header_fill = PatternFill(start_color='366092', end_color='366092', fill_type='solid')
        header_alignment = Alignment(horizontal='center', vertical='center')
        border_side = Side(style='thin', color='CCCCCC')
        border = Border(left=border_side, right=border_side, top=border_side, bottom=border_side)

        # 写入表头
        headers = [
            "patient_id", "visit_id", "item_code",
            "his_amount", "insurance_amount", "self_pay_amount",
            "diff_amount", "diff_rate",
            "discrepancy_type",
            "attribution_type", "attribution_confidence", "detail_reason"
        ]

        for col, header in enumerate(headers, 1):
            cell = ws.cell(row=1, column=col, value=header)
            cell.font = header_font
            cell.fill = header_fill
            cell.alignment = header_alignment
            cell.border = border

        # 写入数据
        row_num = 2
        for result in comparison_results:
            if not include_normal and result.discrepancy_type == DiscrepancyType.EXACT_MATCH:
                continue

            attr = attribution_map.get(
                (result.key.patient_id, result.key.visit_id, result.key.item_code)
            )

            diff_amount = self._get_max_diff_amount(result)
            diff_rate = self._get_max_diff_rate(result)

            # 格式化归因信息
            if attr:
                attr_type_str = attr.attribution_type.value
                conf_str = attr.confidence.value
                reason_str = attr.reason
            else:
                attr_type_str = ""
                conf_str = ""
                reason_str = ""

            # 如果包含正常记录，标记为NORMAL
            discrepancy_type_str = result.discrepancy_type.value
            if include_normal and result.discrepancy_type == DiscrepancyType.EXACT_MATCH:
                discrepancy_type_str = "NORMAL"

            row_data = [
                result.key.patient_id or "",
                result.key.visit_id or "",
                result.key.item_code or "",
                result.his_amount if result.his_amount else "",
                result.insurance_amount if result.insurance_amount else "",
                result.self_pay_amount if result.self_pay_amount else "",
                f"{diff_amount:.2f}" if diff_amount else "0.00",
                f"{diff_rate:.2f}" if diff_rate else "0.00",
                discrepancy_type_str,
                attr_type_str,
                conf_str,
                reason_str
            ]

            for col, value in enumerate(row_data, 1):
                cell = ws.cell(row=row_num, column=col, value=value)
                cell.border = border
                cell.alignment = Alignment(horizontal='left', vertical='center')

            row_num += 1

        # 调整列宽
        column_widths = [15, 15, 15, 15, 18, 15, 15, 12, 18, 25, 15, 40]
        for i, width in enumerate(column_widths, 1):
            ws.column_dimensions[chr(64 + i) if i <= 26 else 'A' + chr(64 + i - 26)].width = width

        wb.save(output_path)
        self.console.print(f"\n[green]差异明细已导出至: {output_path}[/green]")

    def export_diff_detail(
        self,
        comparison_results: List[ComparisonResult],
        attribution_results: List[AttributionResult],
        output_path: "Path",
        include_normal: bool = False,
        export_format: str = "csv"
    ):
        """导出差异明细（统一入口）

        Args:
            comparison_results: 比对结果列表
            attribution_results: 归因结果列表
            output_path: 输出文件路径
            include_normal: 是否包含正常记录
            export_format: 导出格式（csv 或 excel）
        """
        # 检查是否有数据
        filtered_results = [
            r for r in comparison_results
            if include_normal or r.discrepancy_type != DiscrepancyType.EXACT_MATCH
        ]

        if not filtered_results:
            self.console.print(f"[yellow]没有需要导出的数据（空结果）[/yellow]")
            # 创建空文件
            if export_format.lower() == "excel":
                if OPENPYXL_AVAILABLE:
                    from openpyxl import Workbook
                    wb = Workbook()
                    ws = wb.active
                    ws.title = "差异明细"
                    ws.cell(row=1, column=1, value="无数据")
                    wb.save(output_path)
            else:
                with open(output_path, 'w', newline='', encoding='utf-8') as f:
                    writer = csv.writer(f)
                    writer.writerow([
                        "patient_id", "visit_id", "item_code",
                        "his_amount", "insurance_amount", "self_pay_amount",
                        "diff_amount", "diff_rate",
                        "discrepancy_type",
                        "attribution_type", "attribution_confidence", "detail_reason"
                    ])
            self.console.print(f"[dim]已创建空结果文件: {output_path}[/dim]")
            return

        if export_format.lower() == "excel":
            self.export_diff_detail_excel(
                comparison_results,
                attribution_results,
                output_path,
                include_normal
            )
        else:
            self.export_diff_detail_csv(
                comparison_results,
                attribution_results,
                output_path,
                include_normal
            )

    def print_progress(self, message: str):
        """打印进度信息

        Args:
            message: 进度消息
        """
        with Progress(
            SpinnerColumn(),
            TextColumn("[progress.description]{task.description}"),
            console=self.console
        ) as progress:
            progress.add_task(description=message, total=None)

    def print_error(self, message: str):
        """打印错误信息

        Args:
            message: 错误消息
        """
        self.console.print(f"[bold red]错误:[/bold red] {message}")

    def print_warning(self, message: str):
        """打印警告信息

        Args:
            message: 警告消息
        """
        self.console.print(f"[bold yellow]警告:[/bold yellow] {message}")

    def print_info(self, message: str):
        """打印普通信息

        Args:
            message: 信息消息
        """
        self.console.print(f"[blue]{message}[/blue]")

    def print_statistics(self, stats: MultiDimensionalStats):
        """打印多维度统计视图

        Args:
            stats: 多维度统计结果
        """
        self.console.print()
        self.console.print(Panel.fit(
            "[bold cyan]多维度统计视图[/bold cyan]",
            border_style="cyan"
        ))

        # 科室统计
        self.console.print()
        self._print_department_stats(stats)

        # DRG统计
        self.console.print()
        self._print_drg_stats(stats)

        # 归因类型详细统计
        self.console.print()
        self._print_attribution_stats_detail(stats)

    def _print_department_stats(self, stats: MultiDimensionalStats):
        """打印科室统计"""
        self.console.print(Panel.fit(
            "[bold yellow]按科室统计[/bold yellow]",
            border_style="yellow"
        ))

        dept_summary = stats.get_department_summary()

        if not dept_summary:
            self.console.print("[dim]暂无科室统计数据[/dim]")
            return

        # 限制显示前10个科室
        display_depts = dept_summary[:10]

        table = Table(
            show_header=True,
            header_style="bold cyan",
            box=SIMPLE_HEAD,
            padding=1,
            expand=True
        )
        table.add_column("科室", style="bold")
        table.add_column("总记录数", justify="right")
        table.add_column("异常数", justify="right")
        table.add_column("异常率", justify="right")
        table.add_column("差异金额", justify="right", style="red")

        for dept in display_depts:
            anomaly_rate_str = f"{dept['anomaly_rate']:.2f}%"
            rate_style = "green" if dept['anomaly_rate'] < 5 else ("yellow" if dept['anomaly_rate'] < 10 else "red")
            rate_str = f"[{rate_style}]{anomaly_rate_str}[/{rate_style}]"

            table.add_row(
                dept['department'],
                str(dept['total_count']),
                str(dept['anomaly_count']),
                rate_str,
                f"[red]{dept['total_diff_amount']:,.2f}[/red]"
            )

        self.console.print(table)

        if len(dept_summary) > 10:
            self.console.print(f"[dim]... 还有 {len(dept_summary) - 10} 个科室未显示[/dim]")

    def _print_drg_stats(self, stats: MultiDimensionalStats):
        """打印DRG统计"""
        self.console.print(Panel.fit(
            "[bold magenta]按DRG大类统计[/bold magenta]",
            border_style="magenta"
        ))

        drg_summary = stats.get_drg_summary()

        if not drg_summary:
            self.console.print("[dim]暂无DRG统计数据[/dim]")
            return

        # 限制显示前10个DRG
        display_drgs = drg_summary[:10]

        table = Table(
            show_header=True,
            header_style="bold cyan",
            box=SIMPLE_HEAD,
            padding=1,
            expand=True
        )
        table.add_column("DRG编码", style="bold")
        table.add_column("总记录数", justify="right")
        table.add_column("异常数", justify="right")
        table.add_column("异常率", justify="right")
        table.add_column("差异金额", justify="right", style="red")

        for drg in display_drgs:
            anomaly_rate = drg['anomaly_rate']
            rate_style = "green" if anomaly_rate < 5 else ("yellow" if anomaly_rate < 10 else "red")
            rate_str = f"[{rate_style}]{anomaly_rate:.2f}%[/{rate_style}]"

            table.add_row(
                drg['drg_code'],
                str(drg['total_count']),
                str(drg['anomaly_count']),
                rate_str,
                f"[red]{drg['total_diff_amount']:,.2f}[/red]"
            )

        self.console.print(table)

        if len(drg_summary) > 10:
            self.console.print(f"[dim]... 还有 {len(drg_summary) - 10} 个DRG未显示[/dim]")

    def _print_attribution_stats_detail(self, stats: MultiDimensionalStats):
        """打印归因类型详细统计"""
        self.console.print(Panel.fit(
            "[bold green]按归因类型详细统计[/bold green]",
            border_style="green"
        ))

        attr_summary = stats.get_attribution_summary()

        if not attr_summary:
            self.console.print("[dim]暂无归因统计数据[/dim]")
            return

        table = Table(
            show_header=True,
            header_style="bold cyan",
            box=SIMPLE_HEAD,
            padding=1,
            expand=True
        )
        table.add_column("归因类型", style="bold")
        table.add_column("数量", justify="right")
        table.add_column("总金额", justify="right", style="red")
        table.add_column("平均金额", justify="right")
        table.add_column("高置信", justify="right", style="green")
        table.add_column("中置信", justify="right", style="yellow")
        table.add_column("低置信", justify="right", style="dim")

        for attr in attr_summary:
            attr_type_name = self._get_attribution_type_name(attr['attribution_type'])
            attr_style = self._get_attribution_style_by_name(attr['attribution_type'])

            table.add_row(
                f"[{attr_style}]{attr_type_name}[/{attr_style}]",
                str(attr['count']),
                f"[red]{attr['total_amount']:,.2f}[/red]",
                f"{attr['avg_diff_amount']:,.2f}",
                str(attr['high_confidence_count']),
                str(attr['medium_confidence_count']),
                str(attr['low_confidence_count'])
            )

        self.console.print(table)

    def _get_attribution_type_name(self, attr_type: str) -> str:
        """获取归因类型中文名称"""
        name_map = {
            AttributionType.INTERFACE_TRANSLATION_ERROR.value: "接口翻译错误",
            AttributionType.PLATFORM_CALC_DIFF.value: "平台计算差异",
            AttributionType.DATA_ENTRY_ERROR.value: "录入失误",
            AttributionType.UNKNOWN.value: "未知原因",
        }
        return name_map.get(attr_type, attr_type)

    def _get_attribution_style_by_name(self, attr_type: str) -> str:
        """获取归因类型样式"""
        style_map = {
            AttributionType.INTERFACE_TRANSLATION_ERROR.value: "cyan",
            AttributionType.PLATFORM_CALC_DIFF.value: "blue",
            AttributionType.DATA_ENTRY_ERROR.value: "magenta",
            AttributionType.UNKNOWN.value: "dim",
        }
        return style_map.get(attr_type, "white")
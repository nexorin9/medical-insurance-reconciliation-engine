"""命令行接口

实现主入口命令：reconcile --his <file> --insurance <file> --selfpay <file>
[--output-dir <dir>] [--threshold <pct>] [--format html|cli|both]
"""

import argparse
import os
import sys
from datetime import datetime
from pathlib import Path
from typing import Optional

from rich.console import Console
from rich.progress import Progress, SpinnerColumn, TextColumn, BarColumn, TaskProgressColumn

from .loaders.unified_loader import UnifiedLoader
from .reconciliation.triple_comparison_engine import TripleComparisonEngine
from .reconciliation.attribution_engine import AttributionEngine
from .reconciliation.statistics import StatisticsCalculator
from .cli.console_output import ConsoleOutput
from .reporting.html_generator import HTMLGenerator
from .llm.llm_generator import create_llm_generator
from .logger import init_logger, get_default_logger, LOG_LEVELS


def create_parser() -> argparse.ArgumentParser:
    """创建命令行参数解析器"""
    parser = argparse.ArgumentParser(
        description="医保三账比对引擎 - 自动比对HIS结算数据、医保平台回传数据、科室自付记录，生成差异台账报表和归因分析草稿",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例用法:
  %(prog)s --his data/his_settlement.csv --insurance data/insurance_return.csv --selfpay data/department_self_pay.csv
  %(prog)s --his data/his.csv --insurance data/ins.csv --selfpay data/self.csv --format both --output-dir output/
  %(prog)s --his data/his.csv --insurance data/ins.csv --selfpay data/self.csv --threshold 0.5 --verbose
        """
    )

    # 必需参数：三个数据文件
    parser.add_argument(
        '--his',
        required=True,
        help='HIS结算数据文件路径（CSV或Excel格式）'
    )
    parser.add_argument(
        '--insurance',
        required=True,
        help='医保平台回传数据文件路径'
    )
    parser.add_argument(
        '--selfpay',
        required=True,
        help='科室自付数据文件路径'
    )

    # 输出配置
    parser.add_argument(
        '--output-dir',
        default='output',
        help='输出目录路径（默认: output）'
    )
    parser.add_argument(
        '--format',
        choices=['html', 'cli', 'both'],
        default='cli',
        help='输出格式：html（仅HTML报告）、cli（仅控制台输出）、both（两者都，默认: cli）'
    )
    parser.add_argument(
        '--report-title',
        default='医保三账比对报告',
        help='HTML报告标题（默认: 医保三账比对报告）'
    )

    # 比对配置
    parser.add_argument(
        '--threshold',
        type=float,
        default=1.0,
        help='差异率阈值（百分比），差异率低于此值不显示（默认: 1.0）'
    )
    parser.add_argument(
        '--minor-threshold',
        type=float,
        default=0.1,
        help='小额差异阈值（百分比），低于此值视为可忽略差异（默认: 0.1）'
    )
    parser.add_argument(
        '--major-threshold',
        type=float,
        default=1.0,
        help='大额差异阈值（百分比），高于此值标记为重大差异（默认: 1.0）'
    )

    # 输出控制
    parser.add_argument(
        '--verbose', '-v',
        action='store_true',
        help='详细输出模式，显示更多列信息'
    )
    parser.add_argument(
        '--filter',
        help='按归因类型过滤（如 DATA_ENTRY_ERROR, INTERFACE_TRANSLATION_ERROR）'
    )

    # 导出选项
    parser.add_argument(
        '--export-csv',
        metavar='FILE',
        help='导出差异明详情到CSV文件'
    )
    parser.add_argument(
        '--diff-detail',
        metavar='FILE',
        help='导出差异明细到指定文件（支持CSV/Excel格式，根据扩展名自动判断）'
    )
    parser.add_argument(
        '--diff-detail-format',
        choices=['csv', 'excel'],
        default='csv',
        help='diff-detail导出格式（默认: csv）'
    )
    parser.add_argument(
        '--include-normal',
        action='store_true',
        help='导出CSV时包含正常记录（默认不包含）'
    )

    # LLM 选项
    parser.add_argument(
        '--no-llm',
        action='store_true',
        help='禁用 LLM 归因草稿生成（使用 mock 模式）'
    )

    # 统计选项
    parser.add_argument(
        '--stats',
        action='store_true',
        help='显示多维度统计视图（按科室、DRG大类、归因类型）'
    )

    # 日志选项
    parser.add_argument(
        '--log-level',
        choices=['DEBUG', 'INFO', 'WARNING', 'ERROR'],
        default='INFO',
        help='日志级别（默认: INFO）'
    )

    return parser


def validate_files(his_file: str, insurance_file: str, selfpay_file: str) -> tuple:
    """验证输入文件是否存在且格式正确

    Returns:
        (his_path, insurance_path, selfpay_path) - 验证后的路径
    """
    files = [
        ('HIS结算数据', his_file),
        ('医保平台回传数据', insurance_file),
        ('科室自付数据', selfpay_file)
    ]

    validated_paths = []
    for name, path in files:
        if not os.path.exists(path):
            raise FileNotFoundError(f"{name}文件不存在: {path}")
        if not UnifiedLoader.is_supported(path):
            supported = ', '.join(UnifiedLoader.get_supported_extensions())
            raise ValueError(f"{name}文件格式不支持: {path}，支持的格式: {supported}")
        validated_paths.append(path)

    return tuple(validated_paths)


def ensure_output_dir(output_dir: str) -> Path:
    """确保输出目录存在"""
    path = Path(output_dir)
    path.mkdir(parents=True, exist_ok=True)
    return path


def run_reconciliation(
    his_file: str,
    insurance_file: str,
    selfpay_file: str,
    output_dir: str,
    output_format: str,
    threshold: float,
    minor_threshold: float,
    major_threshold: float,
    verbose: bool,
    filter_type: Optional[str],
    report_title: str,
    export_csv: Optional[str],
    diff_detail: Optional[str],
    diff_detail_format: str,
    include_normal: bool,
    disable_llm: bool,
    show_stats: bool,
    log_level: str,
    console: Console
) -> int:
    """执行三账比对主流程

    Returns:
        0 表示成功，非0表示有错误
    """
    logger = get_default_logger()

    try:
        # 验证文件
        logger.info(f"开始验证输入文件: HIS={his_file}, Insurance={insurance_file}, SelfPay={selfpay_file}")
        his_path, insurance_path, selfpay_path = validate_files(
            his_file, insurance_file, selfpay_file
        )
        logger.info("文件验证通过")

        # 确保输出目录存在
        output_path = ensure_output_dir(output_dir)
        logger.info(f"输出目录已准备: {output_path}")

        # 初始化组件
        loader = UnifiedLoader()
        console_output = ConsoleOutput(verbose=verbose)
        logger.debug("组件初始化完成")

        # ========== 步骤1: 加载数据 ==========
        logger.info("步骤1: 开始加载数据")
        console.print("[cyan]正在加载数据...[/cyan]")
        with Progress(
            SpinnerColumn(),
            TextColumn("[progress.description]{task.description}"),
            console=console
        ) as progress:
            task = progress.add_task("加载HIS结算数据", total=None)
            his_df = loader.load(his_path)
            progress.update(task, description=f"HIS数据加载完成: {len(his_df)} 条记录")
            logger.debug(f"HIS数据加载完成: {len(his_df)} 条记录")

            task = progress.add_task("加载医保平台回传数据", total=None)
            insurance_df = loader.load(insurance_path)
            progress.update(task, description=f"医保平台数据加载完成: {len(insurance_df)} 条记录")
            logger.debug(f"医保平台数据加载完成: {len(insurance_df)} 条记录")

            task = progress.add_task("加载科室自付数据", total=None)
            selfpay_df = loader.load(selfpay_path)
            progress.update(task, description=f"科室自付数据加载完成: {len(selfpay_df)} 条记录")
            logger.debug(f"科室自付数据加载完成: {len(selfpay_df)} 条记录")

        logger.info(f"数据加载完成: HIS={len(his_df)}, Insurance={len(insurance_df)}, SelfPay={len(selfpay_df)}")
        console.print(f"[green]数据加载完成，共 {len(his_df)} / {len(insurance_df)} / {len(selfpay_df)} 条记录[/green]\n")

        # ========== 步骤2: 执行比对 ==========
        logger.info("步骤2: 开始执行三账比对")
        console.print("[cyan]正在执行三账比对...[/cyan]")
        engine = TripleComparisonEngine(
            minor_threshold=minor_threshold,
            major_threshold=major_threshold
        )

        with Progress(
            SpinnerColumn(),
            TextColumn("[progress.description]{task.description}"),
            console=console
        ) as progress:
            task = progress.add_task("三账比对", total=None)
            engine.load_data(his_df, insurance_df, selfpay_df)
            comparison_results = engine.compare()
            comparison_summary = engine.get_summary()
            progress.update(task, description="比对完成")

        logger.info(f"比对完成: 总记录数={comparison_summary.total_records}")
        console.print(f"[green]比对完成，发现 {comparison_summary.total_records} 条记录[/green]\n")

        # ========== 步骤3: 执行归因分析 ==========
        logger.info("步骤3: 开始执行归因分析")
        console.print("[cyan]正在执行归因分析...[/cyan]")
        attr_engine = AttributionEngine()

        with Progress(
            SpinnerColumn(),
            TextColumn("[progress.description]{task.description}"),
            console=console
        ) as progress:
            task = progress.add_task("归因分析", total=None)
            attribution_results = attr_engine.analyze(comparison_results)
            attribution_summary = attr_engine.get_summary()
            progress.update(task, description="归因分析完成")

        logger.info(f"归因分析完成: 异常记录数={attribution_summary.total_anomalies}")
        console.print(f"[green]归因分析完成，发现 {attribution_summary.total_anomalies} 条异常[/green]\n")

        # ========== 步骤3.5: LLM 归因草稿生成（如启用） ==========
        llm_generator = create_llm_generator(disable_llm=disable_llm)
        if llm_generator.is_available():
            logger.info("LLM功能已启用，开始生成归因草稿")
            console.print("[cyan]正在生成 LLM 归因草稿...[/cyan]")
            from .reconciliation.attribution_engine import AttributionType

            # 为每条归因结果生成 LLM 草稿
            for attr_result in attribution_results:
                attr_data = {
                    'attribution_type': attr_result.attribution_type.value,
                    'confidence': attr_result.confidence.value,
                    'patient_id': attr_result.key.patient_id,
                    'visit_id': attr_result.key.visit_id,
                    'item_code': attr_result.key.item_code,
                    'diff_amount': attr_result.details.get('diff_amount', 0),
                    'diff_rate': attr_result.details.get('diff_rate', 0),
                    'involved_pairs': attr_result.involved_pairs,
                    'reason': attr_result.reason,
                }
                llm_result = llm_generator.generate(attr_data)
                # 将 LLM 生成的草稿追加到归因结果的 details 中
                attr_result.details['llm_draft'] = llm_result.text
                attr_result.details['llm_provider'] = llm_result.provider.value

            logger.info("LLM归因草稿生成完成")
            console.print(f"[green]LLM 归因草稿生成完成[/green]\n")
        else:
            if not disable_llm:
                logger.warning("未检测到LLM API Key，使用mock模式")
                console.print("[yellow]未检测到 LLM API Key，使用 mock 模式生成归因草稿（仅供测试）[/yellow]\n")

        # ========== 步骤3.6: 多维度统计计算 ==========
        stats_calculator = StatisticsCalculator()
        stats = None
        if show_stats:
            logger.info("开始计算多维度统计")
            console.print("[cyan]正在计算多维度统计...[/cyan]")
            stats = stats_calculator.calculate(comparison_results, attribution_results)
            logger.info("多维度统计计算完成")
            console.print(f"[green]多维度统计计算完成[/green]\n")

        # ========== 步骤4: 输出结果 ==========
        if output_format in ('cli', 'both'):
            # CLI 输出
            logger.info(f"输出CLI报告 (格式={output_format})")
            console.print("\n")
            console_output.print_summary(comparison_summary, attribution_summary)

            # 多维度统计（CLI）
            if show_stats and stats:
                console_output.print_statistics(stats)

            console_output.print_detail_table(
                comparison_results,
                attribution_results,
                threshold=threshold,
                filter_type=filter_type,
                output_format='csv' if not sys.stdout.isatty() else 'table'
            )

        if output_format in ('html', 'both'):
            # HTML 报告生成
            timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
            html_file = output_path / f'reconciliation_report_{timestamp}.html'

            logger.info(f"生成HTML报告: {html_file}")
            console.print(f"[cyan]正在生成HTML报告...[/cyan]")
            html_gen = HTMLGenerator()
            html_gen.generate(
                comparison_results=comparison_results,
                comparison_summary=comparison_summary,
                attribution_results=attribution_results,
                attribution_summary=attribution_summary,
                output_path=str(html_file),
                title=report_title,
                stats=stats
            )
            logger.info(f"HTML报告已生成: {html_file}")
            console.print(f"[green]HTML报告已生成: {html_file}[/green]\n")

        # ========== 步骤5: 导出CSV（如指定） ==========
        if export_csv:
            logger.info(f"导出差异明细到CSV: {export_csv}")
            console.print(f"[cyan]正在导出差异明细到CSV...[/cyan]")
            export_path = Path(export_csv)
            console_output.export_diff_detail_csv(
                comparison_results,
                attribution_results,
                export_path,
                include_normal=include_normal
            )
            logger.info(f"CSV导出完成: {export_path}")

        # ========== 步骤6: diff-detail导出（如指定） ==========
        if diff_detail:
            logger.info(f"导出差异明细: {diff_detail} (格式={diff_detail_format})")
            console.print(f"[cyan]正在导出差异明细...[/cyan]")
            export_path = Path(diff_detail)
            console_output.export_diff_detail(
                comparison_results,
                attribution_results,
                export_path,
                include_normal=include_normal,
                export_format=diff_detail_format
            )
            logger.info(f"差异明细导出完成: {export_path}")

        # ========== 完成 ==========
        logger.info("处理完成")
        console.print("\n[bold green]处理完成！[/bold green]")
        return 0

    except FileNotFoundError as e:
        logger.error(f"文件错误: {e}")
        console.print(f"[bold red]文件错误:[/bold red] {e}")
        return 1
    except ValueError as e:
        logger.error(f"数据错误: {e}")
        console.print(f"[bold red]数据错误:[/bold red] {e}")
        return 2
    except Exception as e:
        logger.exception(f"未知错误: {e}")
        console.print(f"[bold red]未知错误:[/bold red] {e}")
        if verbose:
            import traceback
            console.print(f"[dim]{traceback.format_exc()}[/dim]")
        return 3


def main():
    """主入口函数"""
    parser = create_parser()
    args = parser.parse_args()

    # 初始化日志系统
    init_logger(
        log_level=args.log_level,
        log_dir='logs',
        enable_file=True,
        enable_console=True
    )
    logger = get_default_logger()
    logger.info(f"日志系统初始化完成，日志级别: {args.log_level}")

    console = Console()

    # 打印 banner
    console.print("\n[bold cyan]╔═══════════════════════════════════════════════════════════╗[/bold cyan]")
    console.print("[bold cyan]║         医保三账不合归因引擎 v1.0                          ║[/bold cyan]")
    console.print("[bold cyan]║   HIS结算 · 医保平台回传 · 科室自付 → 差异台账报表      ║[/bold cyan]")
    console.print("[bold cyan]╚═══════════════════════════════════════════════════════════╝[/bold cyan]\n")

    exit_code = run_reconciliation(
        his_file=args.his,
        insurance_file=args.insurance,
        selfpay_file=args.selfpay,
        output_dir=args.output_dir,
        output_format=args.format,
        threshold=args.threshold,
        minor_threshold=args.minor_threshold,
        major_threshold=args.major_threshold,
        verbose=args.verbose,
        filter_type=args.filter,
        report_title=args.report_title,
        export_csv=args.export_csv,
        diff_detail=args.diff_detail,
        diff_detail_format=args.diff_detail_format,
        include_normal=args.include_normal,
        disable_llm=args.no_llm,
        show_stats=args.stats,
        log_level=args.log_level,
        console=console
    )

    logger.info(f"程序退出，退出码: {exit_code}")
    sys.exit(exit_code)


if __name__ == "__main__":
    main()
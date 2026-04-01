"""结构化日志系统

支持多级别日志输出：DEBUG、INFO、WARNING、ERROR
控制台输出带颜色，文件输出按日期切分
"""

import logging
import os
import sys
from datetime import datetime
from logging.handlers import TimedRotatingFileHandler
from pathlib import Path
from typing import Optional


# 日志级别映射
LOG_LEVELS = {
    'DEBUG': logging.DEBUG,
    'INFO': logging.INFO,
    'WARNING': logging.WARNING,
    'ERROR': logging.ERROR,
}

# 颜色代码（用于控制台输出）
class LogColors:
    RESET = '\033[0m'
    DEBUG = '\033[36m'      # 青色
    INFO = '\033[32m'       # 绿色
    WARNING = '\033[33m'    # 黄色
    ERROR = '\033[31m'      # 红色
    MODULE = '\033[34m'     # 蓝色（模块名）


class ColoredFormatter(logging.Formatter):
    """带颜色的日志格式化器"""

    def __init__(self, fmt: str, datefmt: str):
        super().__init__(fmt, datefmt)

    def format(self, record: logging.LogRecord) -> str:
        # 根据日志级别添加颜色
        if record.levelno == logging.DEBUG:
            color = LogColors.DEBUG
        elif record.levelno == logging.INFO:
            color = LogColors.INFO
        elif record.levelno == logging.WARNING:
            color = LogColors.WARNING
        elif record.levelno == logging.ERROR:
            color = LogColors.ERROR
        else:
            color = LogColors.RESET

        # 添加颜色到级别名称
        record.levelname = f"{color}{record.levelname}{LogColors.RESET}"

        # 模块名加蓝色
        record.module = f"{LogColors.MODULE}{record.module}{LogColors.RESET}"

        return super().format(record)


class Logger:
    """日志管理器"""

    _instances: dict = {}

    def __init__(
        self,
        name: str = 'reconcile',
        log_level: str = 'INFO',
        log_dir: str = 'logs',
        enable_file: bool = True,
        enable_console: bool = True
    ):
        self.name = name
        self.log_level = LOG_LEVELS.get(log_level.upper(), logging.INFO)
        self.log_dir = log_dir
        self.enable_file = enable_file
        self.enable_console = enable_console

        # 获取或创建 logger
        if name in Logger._instances:
            self._logger = Logger._instances[name]
            # 更新级别（以最后一次设置为准）
            self._logger.setLevel(self.log_level)
            return

        self._logger = logging.getLogger(name)
        self._logger.setLevel(self.log_level)
        self._logger.handlers.clear()

        # 避免重复添加 handler
        if not self._logger.handlers:
            self._setup_handlers()

        Logger._instances[name] = self._logger

    def _setup_handlers(self):
        """设置 handlers"""
        # 日志格式
        fmt = '[%(asctime)s] [%(levelname)-8s] [%(module)s] %(message)s'
        datefmt = '%Y-%m-%d %H:%M:%S'

        # 控制台 handler
        if self.enable_console:
            console_handler = logging.StreamHandler(sys.stdout)
            console_handler.setLevel(self.log_level)
            console_formatter = ColoredFormatter(fmt, datefmt)
            console_handler.setFormatter(console_formatter)
            self._logger.addHandler(console_handler)

        # 文件 handler（按时间切分）
        if self.enable_file:
            self._ensure_log_dir()
            log_file = os.path.join(self.log_dir, f'{self.name}.log')

            # 使用 TimedRotatingFileHandler，每天午夜切分，保留30天
            file_handler = TimedRotatingFileHandler(
                log_file,
                when='midnight',
                interval=1,
                backupCount=30,
                encoding='utf-8'
            )
            file_handler.setLevel(self.log_level)
            file_formatter = logging.Formatter(fmt, datefmt)
            file_handler.setFormatter(file_formatter)
            self._logger.addHandler(file_handler)

    def _ensure_log_dir(self):
        """确保日志目录存在"""
        Path(self.log_dir).mkdir(parents=True, exist_ok=True)

    @property
    def logger(self) -> logging.Logger:
        return self._logger

    def debug(self, msg: str, **kwargs):
        self._logger.debug(msg, **kwargs)

    def info(self, msg: str, **kwargs):
        self._logger.info(msg, **kwargs)

    def warning(self, msg: str, **kwargs):
        self._logger.warning(msg, **kwargs)

    def error(self, msg: str, **kwargs):
        self._logger.error(msg, **kwargs)

    def exception(self, msg: str, **kwargs):
        self._logger.exception(msg, **kwargs)

    @staticmethod
    def set_global_level(level: str):
        """设置全局日志级别"""
        numeric_level = LOG_LEVELS.get(level.upper(), logging.INFO)
        for logger in Logger._instances.values():
            logger.setLevel(numeric_level)
            for handler in logger.handlers:
                handler.setLevel(numeric_level)


def get_logger(name: str = 'reconcile', **kwargs) -> logging.Logger:
    """获取 logger 实例的便捷函数"""
    logger_manager = Logger(name, **kwargs)
    return logger_manager.logger


# 预配置的 logger 实例
_default_logger: Optional[Logger] = None


def init_logger(
    log_level: str = 'INFO',
    log_dir: str = 'logs',
    enable_file: bool = True,
    enable_console: bool = True
) -> Logger:
    """初始化全局 logger"""
    global _default_logger
    _default_logger = Logger(
        name='reconcile',
        log_level=log_level,
        log_dir=log_dir,
        enable_file=enable_file,
        enable_console=enable_console
    )
    return _default_logger


def get_default_logger() -> Logger:
    """获取默认 logger 实例"""
    global _default_logger
    if _default_logger is None:
        _default_logger = init_logger()
    return _default_logger


# 模块级便捷函数
def debug(msg: str, **kwargs):
    get_default_logger().debug(msg, **kwargs)


def info(msg: str, **kwargs):
    get_default_logger().info(msg, **kwargs)


def warning(msg: str, **kwargs):
    get_default_logger().warning(msg, **kwargs)


def error(msg: str, **kwargs):
    get_default_logger().error(msg, **kwargs)


def exception(msg: str, **kwargs):
    get_default_logger().exception(msg, **kwargs)
"""日志系统单元测试"""

import os
import sys
import tempfile
from pathlib import Path

import pytest

# 确保 src 在 path 中
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from src.logger import (
    Logger,
    get_logger,
    init_logger,
    get_default_logger,
    LOG_LEVELS,
    LogColors,
    ColoredFormatter
)


class TestLogLevels:
    """测试日志级别映射"""

    def test_log_levels_mapping(self):
        assert LOG_LEVELS['DEBUG'] == 10
        assert LOG_LEVELS['INFO'] == 20
        assert LOG_LEVELS['WARNING'] == 30
        assert LOG_LEVELS['ERROR'] == 40

    def test_log_levels_case_insensitive(self):
        assert LOG_LEVELS.get('debug') is None  # 不存在小写版本
        assert LOG_LEVELS.get('DEBUG') == 10


class TestLoggerColors:
    """测试日志颜色"""

    def test_log_colors_defined(self):
        assert LogColors.RESET is not None
        assert LogColors.DEBUG is not None
        assert LogColors.INFO is not None
        assert LogColors.WARNING is not None
        assert LogColors.ERROR is not None
        assert LogColors.MODULE is not None


class TestColoredFormatter:
    """测试彩色格式化器"""

    def test_formatter_creation(self):
        fmt = '[%(asctime)s] [%(levelname)-8s] [%(module)s] %(message)s'
        datefmt = '%Y-%m-%d %H:%M:%S'
        formatter = ColoredFormatter(fmt, datefmt)
        assert formatter is not None


class TestLogger:
    """测试 Logger 类"""

    def test_logger_creation_with_defaults(self):
        logger = Logger(name='test_default')
        assert logger.name == 'test_default'
        assert logger.log_level == 20  # INFO
        assert logger.enable_file is True
        assert logger.enable_console is True

    def test_logger_creation_with_custom_level(self):
        logger = Logger(name='test_debug', log_level='DEBUG')
        assert logger.log_level == 10

    def test_logger_creation_with_error_level(self):
        logger = Logger(name='test_error', log_level='ERROR')
        assert logger.log_level == 40

    def test_logger_singleton_per_name(self):
        logger1 = Logger(name='test_singleton')
        logger2 = Logger(name='test_singleton')
        assert logger1._logger is logger2._logger

    def test_logger_different_names(self):
        logger1 = Logger(name='test_a')
        logger2 = Logger(name='test_b')
        assert logger1._logger is not logger2._logger

    def test_logger_with_file_disabled(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            logger = Logger(
                name='test_no_file',
                log_level='INFO',
                log_dir=tmpdir,
                enable_file=False
            )
            assert logger.enable_file is False

    def test_logger_with_console_disabled(self):
        logger = Logger(
            name='test_no_console',
            log_level='INFO',
            enable_console=False
        )
        assert logger.enable_console is False

    def test_logger_debug_message(self):
        logger = Logger(
            name='test_debug_msg',
            log_level='DEBUG',
            enable_file=False,
            enable_console=False
        )
        # 不应抛出异常
        logger.debug("Debug message")
        logger.info("Info message")
        logger.warning("Warning message")
        logger.error("Error message")

    def test_logger_property(self):
        logger = Logger(name='test_property')
        assert logger.logger is not None


class TestInitAndGetLogger:
    """测试便捷函数"""

    def test_init_logger(self):
        init_logger(log_level='INFO', log_dir='logs')
        logger = get_default_logger()
        assert logger is not None

    def test_get_logger_function(self):
        logger = get_logger('test_get_logger')
        assert logger is not None

    def test_get_logger_with_custom_settings(self):
        logger = get_logger(
            'test_custom',
            log_level='DEBUG',
            log_dir='logs',
            enable_file=False
        )
        assert logger is not None


class TestLogOutput:
    """测试日志输出功能"""

    def test_log_file_created(self):
        log_dir = tempfile.mkdtemp()
        try:
            log_dir = os.path.join(log_dir, 'logs')
            os.makedirs(log_dir, exist_ok=True)
            # 使用 Logger 类直接创建
            logger_manager = Logger(
                name='test_file_output',
                log_level='INFO',
                log_dir=log_dir,
                enable_file=True,
                enable_console=False
            )
            logger = logger_manager.logger
            logger.info("Test message for file output")

            # 关闭 handlers 以释放文件锁
            for handler in logger.handlers[:]:
                handler.close()
                logger.removeHandler(handler)

            log_file = os.path.join(log_dir, 'test_file_output.log')
            assert os.path.exists(log_file)

            # 读取日志内容验证
            with open(log_file, 'r', encoding='utf-8') as f:
                content = f.read()
                assert "Test message for file output" in content
        finally:
            # 清理
            import time
            time.sleep(0.1)
            log_file = os.path.join(log_dir, 'test_file_output.log')
            if os.path.exists(log_file):
                try:
                    os.unlink(log_file)
                except PermissionError:
                    pass
            if os.path.exists(log_dir):
                try:
                    os.rmdir(log_dir)
                except OSError:
                    pass

    def test_multiple_log_levels_output(self):
        log_dir = tempfile.mkdtemp()
        try:
            log_dir = os.path.join(log_dir, 'logs2')
            os.makedirs(log_dir, exist_ok=True)
            # 使用 Logger 类直接创建
            logger_manager = Logger(
                name='test_levels',
                log_level='DEBUG',
                log_dir=log_dir,
                enable_file=True,
                enable_console=False
            )
            logger = logger_manager.logger

            logger.debug("Debug message")
            logger.info("Info message")
            logger.warning("Warning message")
            logger.error("Error message")

            # 关闭 handlers 以释放文件锁
            for handler in logger.handlers[:]:
                handler.close()
                logger.removeHandler(handler)

            log_file = os.path.join(log_dir, 'test_levels.log')
            with open(log_file, 'r', encoding='utf-8') as f:
                content = f.read()
                assert "Debug message" in content
                assert "Info message" in content
                assert "Warning message" in content
                assert "Error message" in content
        finally:
            # 清理
            import time
            time.sleep(0.1)
            log_file = os.path.join(log_dir, 'test_levels.log')
            if os.path.exists(log_file):
                try:
                    os.unlink(log_file)
                except PermissionError:
                    pass
            if os.path.exists(log_dir):
                try:
                    os.rmdir(log_dir)
                except OSError:
                    pass


if __name__ == '__main__':
    pytest.main([__file__, '-v'])
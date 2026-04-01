"""LLM 生成器单元测试"""

import os
import tempfile
from pathlib import Path

import pytest

from src.llm.llm_generator import (
    LLMGenerator,
    LLMProvider,
    GenerationResult,
    RateLimiter,
    CacheManager,
    create_llm_generator
)


class TestRateLimiter:
    """速率限制器测试"""

    def test_acquire_within_limit(self):
        """测试在限制内获取令牌"""
        limiter = RateLimiter(max_calls=3, period_seconds=1.0)

        # 连续获取3次都应该成功
        assert limiter.acquire() is True
        assert limiter.acquire() is True
        assert limiter.acquire() is True

    def test_acquire_exceed_limit(self):
        """测试超过限制"""
        limiter = RateLimiter(max_calls=2, period_seconds=1.0)

        # 获取2次成功
        assert limiter.acquire() is True
        assert limiter.acquire() is True

        # 第3次应该失败
        assert limiter.acquire() is False


class TestCacheManager:
    """缓存管理器测试"""

    def test_cache_set_and_get(self):
        """测试缓存存取"""
        with tempfile.TemporaryDirectory() as tmpdir:
            cache = CacheManager(cache_dir=tmpdir)

            # 写入缓存
            cache.set("test prompt", "openai", "test response")

            # 读取缓存
            result = cache.get("test prompt", "openai")
            assert result == "test response"

    def test_cache_miss(self):
        """测试缓存未命中"""
        with tempfile.TemporaryDirectory() as tmpdir:
            cache = CacheManager(cache_dir=tmpdir)

            result = cache.get("nonexistent prompt", "openai")
            assert result is None

    def test_cache_different_providers(self):
        """测试不同 provider 缓存隔离"""
        with tempfile.TemporaryDirectory() as tmpdir:
            cache = CacheManager(cache_dir=tmpdir)

            cache.set("same prompt", "openai", "openai response")
            cache.set("same prompt", "zhipu", "zhipu response")

            assert cache.get("same prompt", "openai") == "openai response"
            assert cache.get("same prompt", "zhipu") == "zhipu response"


class TestLLMGeneratorMock:
    """Mock 模式 LLM 生成器测试"""

    def test_mock_provider_detected(self):
        """测试无 API key 时自动选择 mock 模式"""
        # 确保没有设置任何 API key
        env_backup = os.environ.get("OPENAI_API_KEY")
        if "OPENAI_API_KEY" in os.environ:
            del os.environ["OPENAI_API_KEY"]
        if "ZHIPU_API_KEY" in os.environ:
            del os.environ["ZHIPU_API_KEY"]

        try:
            generator = LLMGenerator()
            assert generator.provider == LLMProvider.MOCK
        finally:
            # 恢复环境变量
            if env_backup is not None:
                os.environ["OPENAI_API_KEY"] = env_backup

    def test_generate_mock_draft_interface_error(self):
        """测试 mock 模式生成接口翻译错误草稿"""
        generator = LLMGenerator(provider=LLMProvider.MOCK)

        attribution_data = {
            'attribution_type': 'INTERFACE_TRANSLATION_ERROR',
            'confidence': 'HIGH',
            'patient_id': 'P001',
            'visit_id': 'V001',
            'item_code': 'ITEM001',
            'diff_amount': 100.50,
            'diff_rate': 5.0,
            'involved_pairs': ['HIS vs 医保平台'],
            'reason': '疑似接口翻译错误'
        }

        result = generator.generate(attribution_data)

        assert result.success is True
        assert result.provider == LLMProvider.MOCK
        assert "接口翻译" in result.text
        assert "P001" in result.text
        assert "100.50" in result.text

    def test_generate_mock_draft_platform_calc(self):
        """测试 mock 模式生成平台计算差异草稿"""
        generator = LLMGenerator(provider=LLMProvider.MOCK)

        attribution_data = {
            'attribution_type': 'PLATFORM_CALC_DIFF',
            'confidence': 'MEDIUM',
            'patient_id': 'P002',
            'visit_id': 'V002',
            'item_code': 'DRG001',
            'diff_amount': 50.25,
            'diff_rate': 2.5,
            'involved_pairs': ['HIS vs 医保平台', '医保平台 vs 科室自付'],
            'reason': '疑似平台计算差异'
        }

        result = generator.generate(attribution_data)

        assert result.success is True
        assert "平台计算" in result.text or "DRG" in result.text

    def test_generate_mock_draft_data_entry(self):
        """测试 mock 模式生成录入失误草稿"""
        generator = LLMGenerator(provider=LLMProvider.MOCK)

        attribution_data = {
            'attribution_type': 'DATA_ENTRY_ERROR',
            'confidence': 'HIGH',
            'patient_id': 'P003',
            'visit_id': 'V003',
            'item_code': 'ITEM003',
            'diff_amount': 500.00,
            'diff_rate': 10.0,
            'involved_pairs': ['HIS vs 科室自付'],
            'reason': '疑似录入失误'
        }

        result = generator.generate(attribution_data)

        assert result.success is True
        assert "录入" in result.text

    def test_generate_mock_draft_unknown(self):
        """测试 mock 模式生成未知原因草稿"""
        generator = LLMGenerator(provider=LLMProvider.MOCK)

        attribution_data = {
            'attribution_type': 'UNKNOWN',
            'confidence': 'LOW',
            'patient_id': 'P004',
            'visit_id': 'V004',
            'item_code': 'ITEM004',
            'diff_amount': 10.00,
            'diff_rate': 0.5,
            'involved_pairs': ['HIS vs 医保平台'],
            'reason': '无法确定'
        }

        result = generator.generate(attribution_data)

        assert result.success is True
        assert "人工复核" in result.text

    def test_generate_batch_mock(self):
        """测试批量生成 mock"""
        generator = LLMGenerator(provider=LLMProvider.MOCK)

        attribution_list = [
            {
                'attribution_type': 'INTERFACE_TRANSLATION_ERROR',
                'confidence': 'HIGH',
                'patient_id': f'P{i:03d}',
                'visit_id': f'V{i:03d}',
                'item_code': f'ITEM{i}',
                'diff_amount': 100.0 + i,
                'diff_rate': 5.0,
                'involved_pairs': ['HIS vs 医保平台'],
                'reason': '测试'
            }
            for i in range(5)
        ]

        results = generator.generate_batch(attribution_list)

        assert len(results) == 5
        assert all(r.success for r in results)
        assert all(r.provider == LLMProvider.MOCK for r in results)


class TestLLMGeneratorFactory:
    """LLM 生成器工厂函数测试"""

    def test_create_llm_generator_default(self):
        """测试默认创建"""
        # 确保无 API key
        if "OPENAI_API_KEY" in os.environ:
            del os.environ["OPENAI_API_KEY"]
        if "ZHIPU_API_KEY" in os.environ:
            del os.environ["ZHIPU_API_KEY"]

        generator = create_llm_generator()
        assert generator.provider == LLMProvider.MOCK

    def test_create_llm_generator_disabled(self):
        """测试禁用 LLM"""
        generator = create_llm_generator(disable_llm=True)
        assert generator.provider == LLMProvider.MOCK

    def test_is_available_mock(self):
        """测试 mock 模式不可用"""
        generator = LLMGenerator(provider=LLMProvider.MOCK)
        assert generator.is_available() is False

    def test_get_provider_name(self):
        """测试获取 provider 名称"""
        generator = LLMGenerator(provider=LLMProvider.MOCK)
        assert generator.get_provider_name() == "mock"


class TestGenerationResult:
    """GenerationResult 数据类测试"""

    def test_success_result(self):
        """测试成功结果"""
        result = GenerationResult(
            success=True,
            text="test text",
            provider=LLMProvider.MOCK,
            cached=False
        )

        assert result.success is True
        assert result.text == "test text"
        assert result.provider == LLMProvider.MOCK
        assert result.cached is False
        assert result.error is None

    def test_failure_result(self):
        """测试失败结果"""
        result = GenerationResult(
            success=False,
            text="",
            provider=LLMProvider.OPENAI,
            error="API error"
        )

        assert result.success is False
        assert result.text == ""
        assert result.error == "API error"

"""LLM 归因草稿生成器

支持 OpenAI 兼容 API 和智谱 API，通过环境变量选择_provider。
当 API key 不存在时，自动降级到 mock 模式。
"""

import os
import json
import hashlib
import time
from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from pathlib import Path
from typing import Optional, List, Dict, Any

import httpx


class LLMProvider(Enum):
    """LLM 提供商枚举"""
    OPENAI = "openai"
    ZHIPU = "zhipu"
    MOCK = "mock"


@dataclass
class GenerationResult:
    """生成结果"""
    success: bool
    text: str
    provider: LLMProvider
    cached: bool = False
    error: Optional[str] = None
    usage: Optional[Dict[str, int]] = None


class RateLimiter:
    """简单的速率限制器"""

    def __init__(self, max_calls: int, period_seconds: float):
        self.max_calls = max_calls
        self.period_seconds = period_seconds
        self.calls: List[float] = []

    def acquire(self) -> bool:
        """尝试获取令牌

        Returns:
            True 表示可以调用，False 表示需要等待
        """
        now = time.time()
        # 清理过期的调用记录
        self.calls = [t for t in self.calls if now - t < self.period_seconds]

        if len(self.calls) < self.max_calls:
            self.calls.append(now)
            return True
        return False

    def wait_if_needed(self):
        """如果达到限制则等待"""
        while not self.acquire():
            time.sleep(0.5)


class CacheManager:
    """LLM 响应缓存管理器"""

    def __init__(self, cache_dir: str = ".cache/llm"):
        self.cache_dir = Path(cache_dir)
        self.cache_dir.mkdir(parents=True, exist_ok=True)

    def _get_cache_key(self, prompt: str, provider: str) -> str:
        """生成缓存键"""
        content = f"{provider}:{prompt}"
        return hashlib.sha256(content.encode()).hexdigest()

    def get(self, prompt: str, provider: str) -> Optional[str]:
        """获取缓存的响应"""
        cache_key = self._get_cache_key(prompt, provider)
        cache_file = self.cache_dir / f"{cache_key}.json"

        if cache_file.exists():
            try:
                with open(cache_file, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                return data.get('response')
            except (json.JSONDecodeError, IOError):
                return None
        return None

    def set(self, prompt: str, provider: str, response: str):
        """缓存响应"""
        cache_key = self._get_cache_key(prompt, provider)
        cache_file = self.cache_dir / f"{cache_key}.json"

        data = {
            'prompt': prompt,
            'provider': provider,
            'response': response,
            'cached_at': datetime.now().isoformat()
        }

        try:
            with open(cache_file, 'w', encoding='utf-8') as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
        except IOError:
            pass  # 缓存失败不影响主流程


class LLMGenerator:
    """LLM 归因草稿生成器

    支持 OpenAI 兼容 API 和智谱 API。
    当 API key 不存在时，自动降级到 mock 模式。
    """

    # 默认的 mock 归因草稿（按归因类型）
    MOCK_DRAFT_TEMPLATES = {
        "INTERFACE_TRANSLATION_ERROR": "【接口翻译问题】建议核查HIS系统与医保平台之间的项目编码映射表，可能存在编码体系不一致（如院内码与国家医保编码的转换问题）。建议联系信息科核查接口映射配置。",
        "PLATFORM_CALC_DIFF": "【平台计算差异】可能由于DRG权重更新、费率调整或医保平台四舍五入规则与HIS系统不一致导致。建议联系医保办确认当前执行的DRG费率和计算规则版本。",
        "DATA_ENTRY_ERROR": "【录入失误】疑似数据录入错误，可能涉及金额小数点错位、数字颠倒等情况。建议核查原始凭证（如收费小票、医保结算单等），确认正确金额后进行修正。",
        "UNKNOWN": "【原因未知】无法通过规则自动确定差异原因，建议提交人工复核。复核时请保留原始数据凭证，包括HIS结算记录、医保平台回传文件和科室自付明细。",
    }

    def __init__(
        self,
        provider: Optional[LLMProvider] = None,
        cache_dir: str = ".cache/llm",
        rate_limit: int = 10,  # 每分钟最多调用次数
        rate_period: float = 60.0
    ):
        """初始化 LLM 生成器

        Args:
            provider: LLM 提供商，默认自动检测
            cache_dir: 缓存目录
            rate_limit: 速率限制（每 period 秒最多调用次数）
            rate_period: 速率限制时间窗口（秒）
        """
        self.cache = CacheManager(cache_dir)
        self.rate_limiter = RateLimiter(rate_limit, rate_period)

        # 自动检测 provider
        if provider is None:
            provider = self._detect_provider()

        self.provider = provider
        self._client: Optional[httpx.Client] = None

    def _detect_provider(self) -> LLMProvider:
        """自动检测 LLM 提供商"""
        if os.environ.get("ZHIPU_API_KEY"):
            return LLMProvider.ZHIPU
        if os.environ.get("OPENAI_API_KEY"):
            return LLMProvider.OPENAI
        return LLMProvider.MOCK

    def _get_client(self) -> httpx.Client:
        """获取 HTTP 客户端"""
        if self._client is None:
            self._client = httpx.Client(timeout=60.0)
        return self._client

    def close(self):
        """关闭 HTTP 客户端"""
        if self._client:
            self._client.close()
            self._client = None

    def _build_prompt(self, attribution_data: Dict[str, Any]) -> str:
        """构建 LLM prompt

        Args:
            attribution_data: 归因数据字典

        Returns:
            格式化后的 prompt
        """
        template = """你是一位医院医保管理专家，擅长分析医保结算差异的原因。

请根据以下归因分析数据，为医保办工作人员生成一份通俗易懂的归因说明草稿。

【归因类型】{attribution_type}
【置信度】{confidence}
【患者ID】{patient_id}
【就诊ID】{visit_id}
【项目编码】{item_code}
【差异金额】{diff_amount:.2f} 元
【差异率】{diff_rate:.2f}%
【涉及系统】{involved_pairs}

【归因说明】
{reason}

请生成一段150字以内的归因说明草稿，要求：
1. 语言通俗易懂，适合医保办非专业人员阅读
2. 明确指出可能的原因
3. 给出具体的核查建议
4. 使用中文，避免过于专业的术语
"""
        return template.format(**attribution_data)

    def _call_openai(self, prompt: str, api_key: str, base_url: str) -> GenerationResult:
        """调用 OpenAI 兼容 API

        Args:
            prompt: 提示词
            api_key: API 密钥
            base_url: API 基础 URL

        Returns:
            生成结果
        """
        # 检查缓存
        cached = self.cache.get(prompt, "openai")
        if cached:
            return GenerationResult(
                success=True,
                text=cached,
                provider=LLMProvider.OPENAI,
                cached=True
            )

        # 速率限制
        self.rate_limiter.wait_if_needed()

        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json"
        }

        data = {
            "model": "gpt-3.5-turbo",
            "messages": [
                {"role": "system", "content": "你是一位医院医保管理专家。"},
                {"role": "user", "content": prompt}
            ],
            "max_tokens": 500,
            "temperature": 0.3
        }

        try:
            client = self._get_client()
            response = client.post(
                f"{base_url.rstrip('/')}/v1/chat/completions",
                headers=headers,
                json=data
            )
            response.raise_for_status()

            result = response.json()
            text = result['choices'][0]['message']['content']

            # 缓存结果
            self.cache.set(prompt, "openai", text)

            return GenerationResult(
                success=True,
                text=text,
                provider=LLMProvider.OPENAI,
                cached=False,
                usage=result.get('usage')
            )
        except httpx.HTTPError as e:
            return GenerationResult(
                success=False,
                text="",
                provider=LLMProvider.OPENAI,
                error=str(e)
            )

    def _call_zhipu(self, prompt: str, api_key: str) -> GenerationResult:
        """调用智谱 API

        Args:
            prompt: 提示词
            api_key: API 密钥

        Returns:
            生成结果
        """
        # 检查缓存
        cached = self.cache.get(prompt, "zhipu")
        if cached:
            return GenerationResult(
                success=True,
                text=cached,
                provider=LLMProvider.ZHIPU,
                cached=True
            )

        # 速率限制
        self.rate_limiter.wait_if_needed()

        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json"
        }

        data = {
            "model": "glm-4",
            "prompt": prompt,
            "max_tokens": 500,
            "temperature": 0.3
        }

        try:
            client = self._get_client()
            response = client.post(
                "https://open.bigmodel.cn/api/paas/v4/text/chatcompletion",
                headers=headers,
                json=data
            )
            response.raise_for_status()

            result = response.json()
            text = result['choices'][0]['text']

            # 缓存结果
            self.cache.set(prompt, "zhipu", text)

            return GenerationResult(
                success=True,
                text=text,
                provider=LLMProvider.ZHIPU,
                cached=False,
                usage=result.get('usage')
            )
        except httpx.HTTPError as e:
            return GenerationResult(
                success=False,
                text="",
                provider=LLMProvider.ZHIPU,
                error=str(e)
            )

    def _generate_mock(self, attribution_data: Dict[str, Any]) -> GenerationResult:
        """生成 mock 归因草稿

        Args:
            attribution_data: 归因数据字典

        Returns:
            预设的归因说明草稿
        """
        attribution_type = attribution_data.get('attribution_type', 'UNKNOWN')
        base_draft = self.MOCK_DRAFT_TEMPLATES.get(
            attribution_type,
            self.MOCK_DRAFT_TEMPLATES["UNKNOWN"]
        )

        # 补充具体信息
        patient_id = attribution_data.get('patient_id', 'N/A')
        visit_id = attribution_data.get('visit_id', 'N/A')
        diff_amount = attribution_data.get('diff_amount', 0)

        detailed_draft = (
            f"{base_draft}\n\n"
            f"【参考信息】患者ID: {patient_id}，就诊ID: {visit_id}，"
            f"差异金额: {diff_amount:.2f}元。"
        )

        return GenerationResult(
            success=True,
            text=detailed_draft,
            provider=LLMProvider.MOCK,
            cached=False
        )

    def generate(self, attribution_data: Dict[str, Any]) -> GenerationResult:
        """生成归因说明草稿

        Args:
            attribution_data: 归因数据字典，包含:
                - attribution_type: 归因类型
                - confidence: 置信度
                - patient_id: 患者ID
                - visit_id: 就诊ID
                - item_code: 项目编码
                - diff_amount: 差异金额
                - diff_rate: 差异率
                - involved_pairs: 涉及的系统对
                - reason: 已有归因说明

        Returns:
            GenerationResult，包含生成的文本
        """
        # Mock 模式直接返回预设草稿
        if self.provider == LLMProvider.MOCK:
            return self._generate_mock(attribution_data)

        # 构建 prompt
        prompt = self._build_prompt(attribution_data)

        # 根据 provider 调用对应的 API
        if self.provider == LLMProvider.OPENAI:
            api_key = os.environ.get("OPENAI_API_KEY", "")
            base_url = os.environ.get("OPENAI_API_BASE", "https://api.openai.com")
            return self._call_openai(prompt, api_key, base_url)

        elif self.provider == LLMProvider.ZHIPU:
            api_key = os.environ.get("ZHIPU_API_KEY", "")
            return self._call_zhipu(prompt, api_key)

        # 兜底到 mock
        return self._generate_mock(attribution_data)

    def generate_batch(
        self,
        attribution_list: List[Dict[str, Any]],
        progress_callback=None
    ) -> List[GenerationResult]:
        """批量生成归因草稿

        Args:
            attribution_list: 归因数据列表
            progress_callback: 进度回调函数，接受 (current, total) 参数

        Returns:
            生成结果列表
        """
        results = []
        total = len(attribution_list)

        for i, attr_data in enumerate(attribution_list):
            result = self.generate(attr_data)
            results.append(result)

            if progress_callback:
                progress_callback(i + 1, total)

        return results

    def is_available(self) -> bool:
        """检查 LLM 是否可用（API key 存在且非 mock）"""
        return self.provider != LLMProvider.MOCK

    def get_provider_name(self) -> str:
        """获取当前 provider 名称"""
        return self.provider.value


def create_llm_generator(disable_llm: bool = False) -> LLMGenerator:
    """工厂函数：创建 LLM 生成器

    Args:
        disable_llm: 是否禁用 LLM（强制使用 mock 模式）

    Returns:
        LLMGenerator 实例
    """
    if disable_llm:
        return LLMGenerator(provider=LLMProvider.MOCK)

    return LLMGenerator()

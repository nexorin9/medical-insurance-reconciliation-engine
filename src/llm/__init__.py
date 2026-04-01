"""LLM 模块 - 可选LLM归因草稿生成

当 OPENAI_API_KEY 或 ZHIPU_API_KEY 环境变量存在时，
调用 LLM 对复杂差异案例生成自然语言归因说明草稿。
"""

from .llm_generator import LLMGenerator, LLMProvider, GenerationResult

__all__ = ['LLMGenerator', 'LLMProvider', 'GenerationResult']
# -*- coding: utf-8 -*-
"""LLM 客户端获取工具：统一走 AIClients 单例。"""
from knowledge.utils.client.ai_clients import AIClients


def get_llm_client(json_mode: bool = False):
    """获取 ChatOpenAI 客户端。

    json_mode=True 时强制 JSON 输出（用于结构化抽取），
    默认 False 用于普通文本生成（如 HyDE 假设答案）。
    """
    return AIClients.get_llm_openai(json_mode)

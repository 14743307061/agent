# -*- coding: utf-8 -*-
"""BGE-M3 嵌入工具：模型单例获取 + 混合向量生成。"""
from knowledge.utils.client.ai_clients import AIClients
from knowledge.utils.embedding_util import generate_bge_m3_hybrid_vectors


def get_beg_m3_embedding_model():
    """返回 BGE-M3 嵌入模型单例（历史拼写，保留兼容）。"""
    return AIClients.get_bge_m3_client()


def get_bge_m3_embedding_model():
    """返回 BGE-M3 嵌入模型单例。"""
    return AIClients.get_bge_m3_client()


def generate_hybrid_embeddings(model, embedding_documents, is_query=True):
    """生成稠密+稀疏混合向量。

    model: BGEM3EmbeddingFunction 实例
    embedding_documents: List[str]
    is_query: True=查询侧，False=文档入库侧
    """
    return generate_bge_m3_hybrid_vectors(model, embedding_documents, is_query=is_query)

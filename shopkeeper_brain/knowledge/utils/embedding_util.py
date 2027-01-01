import threading
from typing import  List
from pymilvus.model.hybrid import BGEM3EmbeddingFunction

# 模型调用全局锁：并行检索分支会并发 encode，必须串行化
_EMBED_LOCK = threading.Lock()


def generate_bge_m3_hybrid_vectors(model: BGEM3EmbeddingFunction, embedding_documents: List[str], is_query: bool = True):
    """线程安全入口。

    查询图的向量检索与 HyDE 检索是并行分支，会在不同线程中同时调用
    BGE-M3；torch / FlagEmbedding 非线程安全，Windows 下并发 encode 会
    直接段错误（0xC0000005），因此用全局锁串行化模型调用。
    """
    with _EMBED_LOCK:
        return _encode(model, embedding_documents, is_query)


def _encode(model: BGEM3EmbeddingFunction, embedding_documents: List[str], is_query: bool = True):
    """
    为文本生成混合向量嵌入（稠密 + 稀疏）
    Args:
        embedding_model: BGE-M3嵌入模型
        embedding_documents: 要生成嵌入的文本列表
    Returns:
        {"dense": [...], "sparse": [...]}
    Raises:
        ValueError: 输入参数无效
        RuntimeError: 嵌入生成失败
    """
    # 1. 参数校验
    if not embedding_documents:
        raise ValueError("embedding_documents 不能为空")

    if not all(isinstance(doc, str) and doc.strip() for doc in embedding_documents):
        raise ValueError("embedding_documents 中存在无效元素（空字符串或非字符串类型）")


    # 2. 生成嵌入
    """
    encode_queries vs encode_documents 区别
    BGE-M3 采用非对称检索策略，两个方法会在文本前添加不同的指令前缀（instruction prefix），让模型知道当前编码的是"问题"还是"文档"，从而生成更适合匹配的向量。
    方法               用途          适用场景         输入参数名
    ----------------------------------------------------------
    encode_queries   编码查询文本    用户搜索问题      queries
    encode_documents 编码文档内容    入库存储的文档    documents
    """
    try:
        if is_query:
            embedding_result = model.encode_queries(embedding_documents)
        else:
            embedding_result = model.encode_documents(embedding_documents)
    except Exception as e:
        raise RuntimeError(f"BGE-M3 嵌入生成失败: {e}") from e

    # 3. 校验嵌入结果
    if 'dense' not in embedding_result or 'sparse' not in embedding_result:
        raise RuntimeError(f"嵌入结果缺少必要字段，实际返回: {list(embedding_result.keys())}")

    # 5. 解析稀疏向量（CSR 矩阵 → dict）
    try:
        processed_sparse = []
        csr_array = embedding_result['sparse']

        for index in range(len(embedding_documents)):
            start = csr_array.indptr[index]
            end = csr_array.indptr[index + 1]
            token_ids = csr_array.indices[start:end].tolist()
            weights = csr_array.data[start:end].tolist()
            processed_sparse.append(dict(zip(token_ids, weights)))
    except (IndexError, AttributeError) as e:
        raise RuntimeError(f"稀疏向量解析失败（CSR 矩阵结构异常）: {e}") from e

    # 6. 返回
    return {
        "dense": [den.tolist() for den in embedding_result["dense"]],
        "sparse": processed_sparse
    }
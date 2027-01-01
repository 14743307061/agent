# -*- coding: utf-8 -*-
"""knowledge 包入口。

Windows 下 torch(CPU) 与 pymilvus.model / FlagEmbedding 的加载顺序敏感：
若先加载 pymilvus.model 再加载 torch，会出现 c10.dll 初始化失败。
因此在包入口处统一预载 torch，保证后续所有子模块导入顺序安全。
"""
import torch  # noqa: F401  预载，防止 DLL 初始化顺序冲突

# 限制 CPU 线程数：避免 uvicorn 工作线程与 torch 的 OpenMP 线程池竞争导致崩溃
torch.set_num_threads(1)

# -*- coding: utf-8 -*-
"""导入链路冒烟测试：MD → 切分 → 商品名 → 向量化 → Milvus"""
import os, sys, json

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from knowledge.processor.import_process.base import setup_logging
from knowledge.processor.import_process.main_graph import run_import_graph, kb_import_graph_app

BASE = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                    'knowledge', 'processor', 'import_process', 'temp_dir')
MD = os.path.join(BASE, '万用表RS-12的使用.md')

if __name__ == '__main__':
    setup_logging()
    print('MD exists:', os.path.exists(MD))
    final = run_import_graph(MD, BASE)
    print('=== final state keys ===')
    print(list(final.keys()) if final else None)
    if final:
        print('item_name:', final.get('item_name'))
        print('chunks:', len(final.get('chunks') or []))
        print('milvus_result:', final.get('milvus_result'))
    print('=== graph ===')
    kb_import_graph_app.get_graph().print_ascii()

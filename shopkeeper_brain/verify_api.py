# -*- coding: utf-8 -*-
"""Web 层接口冒烟测试（绕过系统代理）。"""
import json
import requests

BASE = 'http://127.0.0.1:8001'
s = requests.Session()
s.trust_env = False   # 不走系统代理

try:
    r = s.get(BASE + '/health', timeout=10)
    print('health:', r.status_code, r.text[:120])
except Exception as e:
    print('health FAIL:', e)
    raise SystemExit(1)

payload = {'query': 'RS-12 数字万用表如何测量直流电压？', 'is_stream': False}
r = s.post(BASE + '/query', json=payload, timeout=300)
print('query status:', r.status_code)
data = r.json()
print('item_names:', data.get('item_names'))
print('rewritten_query:', data.get('rewritten_query'))
ans = data.get('answer') or ''
print('answer length:', len(ans))
print('answer preview:', ans[:400])

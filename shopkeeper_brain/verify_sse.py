# -*- coding: utf-8 -*-
"""验证导入服务健康检查与 SSE 流式问答。"""
import json
import requests

s = requests.Session()
s.trust_env = False

# 1. 导入服务健康检查
try:
    r = s.get('http://127.0.0.1:8000/health', timeout=10)
    print('import /health:', r.status_code, r.text[:100])
except Exception as e:
    print('import /health FAIL:', e)

# 2. 流式问答：先提交，再连 SSE
r = s.post('http://127.0.0.1:8001/query/stream',
           json={'query': 'RS-12 数字万用表如何测量电阻？'}, timeout=30)
sid = r.json().get('session_id')
print('session_id:', sid)

r = s.get(f'http://127.0.0.1:8001/stream/{sid}', stream=True, timeout=240)
print('SSE status:', r.status_code)
count = 0
for line in r.iter_lines(decode_unicode=True):
    if not line:
        continue
    print('SSE>', line[:150])
    count += 1
    if count >= 12:
        break
r.close()
print('SSE OK, received', count, 'lines')

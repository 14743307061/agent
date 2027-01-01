"""查询链路提示词（转发自 knowledge.prompt.query_prompt）。"""
from knowledge.prompt.query_prompt import (  # noqa: F401
    ITEM_NAME_EXTRACT_SYSTEM_PROMPT,
    ITEM_NAME_EXTRACT_TEMPLATE,
    HYDE_USER_PROMPT_TEMPLATE,
    ANSWER_PROMPT,
)

# 部分节点使用的旧命名，保留别名避免改动业务代码
USER_HYDE_PROMPT_TEMPLATE = HYDE_USER_PROMPT_TEMPLATE

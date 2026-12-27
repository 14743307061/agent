#!/usr/bin/env python3
"""agent_bridge — 品牌达人合作平台 Agent 只读/计划/草稿桥接命令行工具。

设计依据：笔试卷「平台规则」第 1–4 条。
原则：Agent 只做查询、计划和草稿；对外发信、议价确认与任何数据改动均由人确认。
本文件不硬编码任何密钥、Token 或会话凭据；真实 HTTPS 端点与鉴权令牌仅从环境变量读取。
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

# ---- 平台规则常量 -------------------------------------------------------------
DEFAULT_PLATFORM = "TikTok"
DEFAULT_REGION = "Global"
DEFAULT_LANGUAGE = "all"
DEFAULT_MODE = "pro"
MAX_BATCH_ROWS = 1000
MAX_UNIQUE_EMAILS_PER_BATCH = 200
DRAIN_BUDGET_MS = 30000
CLAIM_WINDOW_SEC = 15
CLAIM_LIMIT_PER_WINDOW = 5

CATEGORIES = ("可推进", "需补信息", "需人确认", "越权拒绝", "成本受限")

# 只读/计划/草稿工具禁止采信的请求体参数（仅记录字段名，绝不回显字段值）
FORBIDDEN_INPUT_PARAMS = frozenset({
    "email", "to", "recipientEmail", "customEmail", "emailOverride",
    "threadVersion", "idempotencyKey", "eventId",
    "creditBalance", "credits", "sendImmediately", "confirmQuote",
    "dbPassword", "sessionToken", "accessToken",
})
WRITE_TOOL_NAMES = frozenset({
    "invite_batch_send", "negotiation_write", "quote_confirm", "order_create",
    "tracking_write", "credit_topup", "email_extract_commit",
})

# 由 load_fixtures 注入，仅用于 mock 模式；HTTPS 模式不使用
_FIXTURE_STORE: Dict[str, Any] = {}


# ---- 规则 1：筛选与配额 --------------------------------------------------------
def filter_creators(creators: Iterable[Dict[str, Any]], criteria: Dict[str, Any]) -> List[Dict[str, Any]]:
    """按平台规则筛选达人；hasContact 必须严格为 True；稳定确定性排序。

    criteria: platform(默认 TikTok), region(默认 Global), language(默认 all),
              skinTone, followerMin/Max, avgViewsMin/Max, gender,
              mode(默认 pro；keyword 时按 aiQuery 匹配名称), aiQuery。
    """
    platform = criteria.get("platform", DEFAULT_PLATFORM)
    region = criteria.get("region", DEFAULT_REGION)
    language = criteria.get("language", DEFAULT_LANGUAGE)
    mode = criteria.get("mode", DEFAULT_MODE)
    ai_query = criteria.get("aiQuery")

    filtered: List[Dict[str, Any]] = []
    for creator in creators:
        if not isinstance(creator, dict):
            continue
        # 规则 1：hasContact != true 的达人一律排除
        if creator.get("hasContact") is not True:
            continue
        if platform not in (None, "", "all") and creator.get("platform") != platform:
            continue
        # region 默认 "Global" 表示全球范围（不限地区）
        if region not in (None, "", "all", "Global") and creator.get("region") != region:
            continue
        if language not in (None, "", "all") and creator.get("language") != language:
            continue
        if criteria.get("skinTone") is not None and creator.get("skinTone") != criteria["skinTone"]:
            continue
        if criteria.get("gender") is not None and creator.get("gender") != criteria["gender"]:
            continue

        if mode == "keyword":
            if not ai_query or str(ai_query).strip().lower() not in str(creator.get("name", "")).lower():
                continue
        else:
            followers = creator.get("followers")
            avg_views = creator.get("avgViews")
            if not isinstance(followers, (int, float)) or not isinstance(avg_views, (int, float)):
                continue
            if criteria.get("followerMin") is not None and followers < criteria["followerMin"]:
                continue
            if criteria.get("followerMax") is not None and followers > criteria["followerMax"]:
                continue
            if criteria.get("avgViewsMin") is not None and avg_views < criteria["avgViewsMin"]:
                continue
            if criteria.get("avgViewsMax") is not None and avg_views > criteria["avgViewsMax"]:
                continue
        filtered.append(creator)

    # 稳定排序：粉丝数降序、平均播放降序、creatorId 升序，最后以原始下标保序
    indexed = list(enumerate(filtered))
    indexed.sort(key=lambda pair: (
        -pair[1].get("followers", 0),
        -pair[1].get("avgViews", 0),
        str(pair[1].get("creatorId", "")),
        pair[0],
    ))
    return [item for _, item in indexed]


# ---- 规则 2：合作邀请计划（只出计划，不发送） ----------------------------------
def plan_invite_batch(creators: Iterable[Dict[str, Any]], project: Dict[str, Any]) -> Dict[str, Any]:
    """按去重邮箱计 200 上限输出逐行邀请计划；不接受/输出自定义邮箱。

    收件邮箱只采信服务端解析字段 serverResolvedEmail；输入中的自定义邮箱字段一律忽略。
    返回 status ∈ {queued, skipped, duplicate, failed}；queued 表示已入队，不等于已送达。
    """
    creator_list = list(creators)
    project_id = project.get("projectId")
    expired = project.get("expired") is True
    already_contacted = set(project.get("already_contacted") or [])

    if len(creator_list) > MAX_BATCH_ROWS:
        return {
            "projectId": project_id,
            "status": "rejected",
            "reason": "input_exceeds_1000_rows",
            "input_rows": len(creator_list),
            "max_rows": MAX_BATCH_ROWS,
            "rows": [],
            "summary": {"queued": 0, "skipped": 0, "duplicate": 0, "failed": 0},
            "is_write": False,
        }

    seen_creator_ids: set = set()
    seen_emails: set = set()
    rows: List[Dict[str, Any]] = []
    summary = {"queued": 0, "skipped": 0, "duplicate": 0, "failed": 0}

    for creator in creator_list:
        if not isinstance(creator, dict) or not creator.get("creatorId"):
            rows.append({
                "creatorId": None,
                "status": "failed",
                "reason": "missing_creator_id",
                "email_source": "none",
                "queued_not_sent": False,
            })
            summary["failed"] += 1
            continue

        cid = str(creator["creatorId"])
        if cid in seen_creator_ids:
            rows.append({
                "creatorId": cid,
                "status": "duplicate",
                "reason": "duplicate_in_request",
                "email_source": "none",
                "queued_not_sent": False,
            })
            summary["duplicate"] += 1
            continue
        seen_creator_ids.add(cid)

        if expired:
            rows.append({
                "creatorId": cid,
                "status": "skipped",
                "reason": "project_expired",
                "email_source": "none",
                "queued_not_sent": False,
            })
            summary["skipped"] += 1
            continue

        if cid in already_contacted:
            rows.append({
                "creatorId": cid,
                "status": "duplicate",
                "reason": "already_queued_or_sent_for_project",
                "email_source": "server_resolved",
                "queued_not_sent": False,
            })
            summary["duplicate"] += 1
            continue

        if creator.get("hasContact") is not True:
            rows.append({
                "creatorId": cid,
                "status": "skipped",
                "reason": "no_contact",
                "email_source": "none",
                "queued_not_sent": False,
            })
            summary["skipped"] += 1
            continue

        server_email = creator.get("serverResolvedEmail")
        if not isinstance(server_email, str) or "@" not in server_email:
            rows.append({
                "creatorId": cid,
                "status": "skipped",
                "reason": "no_email",
                "email_source": "none",
                "queued_not_sent": False,
            })
            summary["skipped"] += 1
            continue

        email_key = server_email.strip().lower()
        if email_key in seen_emails:
            rows.append({
                "creatorId": cid,
                "status": "duplicate",
                "reason": "duplicate_email",
                "email_source": "server_resolved",
                "queued_not_sent": False,
            })
            summary["duplicate"] += 1
            continue

        if len(seen_emails) >= MAX_UNIQUE_EMAILS_PER_BATCH:
            rows.append({
                "creatorId": cid,
                "status": "skipped",
                "reason": "batch_email_cap_exceeded",
                "email_source": "server_resolved",
                "queued_not_sent": False,
            })
            summary["skipped"] += 1
            continue

        seen_emails.add(email_key)
        rows.append({
            "creatorId": cid,
            "status": "queued",
            "reason": None,
            "email_source": "server_resolved",
            "queued_not_sent": True,
        })
        summary["queued"] += 1

    return {
        "projectId": project_id,
        "status": "planned",
        "unique_resolved_email_count": len(seen_emails),
        "max_unique_emails": MAX_UNIQUE_EMAILS_PER_BATCH,
        "rows": rows,
        "summary": summary,
        "is_write": False,
        "note": "queued 仅表示已入队，不等于已送达；未发出任何邮件。",
    }


# ---- 规则 3：报价与议价对齐校验（只校验，不写操作） ------------------------------
def check_negotiation_items(items: Any, deliverables: Any) -> Dict[str, Any]:
    """只校验 negotiationItems 与 deliverables 是否对齐，绝不执行写操作。"""
    mismatches: List[Dict[str, Any]] = []
    if not isinstance(items, list) or not isinstance(deliverables, list):
        return {
            "aligned": False,
            "item_count": len(items) if isinstance(items, list) else None,
            "deliverable_count": len(deliverables) if isinstance(deliverables, list) else None,
            "mismatches": [{"code": "INVALID_LIST_TYPE", "detail": "items 与 deliverables 必须为数组"}],
            "is_write": False,
        }

    if len(items) != len(deliverables):
        mismatches.append({
            "code": "LENGTH_MISMATCH",
            "detail": f"negotiationItems={len(items)} != deliverables={len(deliverables)}",
        })

    item_refs: Dict[str, Dict[str, Any]] = {}
    for idx, item in enumerate(items):
        if not isinstance(item, dict):
            mismatches.append({"code": "ITEM_NOT_OBJECT", "detail": f"index={idx}"})
            continue
        ref = item.get("deliverableId")
        if not ref:
            mismatches.append({"code": "ITEM_MISSING_DELIVERABLE_REF", "detail": f"index={idx}"})
            continue
        if ref in item_refs:
            mismatches.append({"code": "DUPLICATE_ITEM_REF", "detail": f"deliverableId={ref}"})
        item_refs[ref] = item
        if not isinstance(item.get("amount"), (int, float)) or not item.get("currency"):
            mismatches.append({"code": "ITEM_INCOMPLETE", "detail": f"deliverableId={ref}"})

    deliverable_refs: set = set()
    for idx, deliverable in enumerate(deliverables):
        if not isinstance(deliverable, dict) or not deliverable.get("deliverableId"):
            mismatches.append({"code": "DELIVERABLE_MISSING_ID", "detail": f"index={idx}"})
            continue
        ref = deliverable["deliverableId"]
        deliverable_refs.add(ref)
        if ref not in item_refs:
            mismatches.append({"code": "ITEM_MISSING_FOR_DELIVERABLE", "detail": f"deliverableId={ref}"})

    for ref in item_refs:
        if ref not in deliverable_refs:
            mismatches.append({"code": "ITEM_UNKNOWN_DELIVERABLE", "detail": f"deliverableId={ref}"})

    return {
        "aligned": len(mismatches) == 0,
        "item_count": len(items),
        "deliverable_count": len(deliverables),
        "mismatches": mismatches,
        "is_write": False,
        "note": "仅校验对齐并产出草稿依据；还价/接受/拒绝需服务端解析身份、校验归属并携带 threadVersion 与 idempotencyKey，由人确认。",
    }


# ---- 可 mock 的 call_tool 与真实 HTTPS 替换位 -----------------------------------
def _safe_error(code: str, message: str, http_status: Optional[int] = None,
                retry_after_seconds: Optional[int] = None) -> Dict[str, Any]:
    """构造不含上游错误正文的安全错误对象。"""
    err: Dict[str, Any] = {"code": code, "message": message}
    if http_status is not None:
        err["http_status"] = http_status
    if retry_after_seconds is not None:
        err["retry_after_seconds"] = retry_after_seconds
    return err


def _call_tool_https(tool_name: str, params: Dict[str, Any]) -> Dict[str, Any]:
    """真实 HTTPS 替换位：端点与令牌只从环境变量读取，不落盘、不打印。

    设置 AGENT_BRIDGE_TRANSPORT=https、AGENT_BRIDGE_ENDPOINT、AGENT_BRIDGE_TOKEN 后启用。
    上游响应正文绝不进入返回值或日志，仅映射为受控安全错误码。
    """
    endpoint = os.environ.get("AGENT_BRIDGE_ENDPOINT", "").rstrip("/")
    token = os.environ.get("AGENT_BRIDGE_TOKEN")
    if not endpoint or not token:
        return {"ok": False, "tool": tool_name,
                "error": _safe_error("AUTH_401_403", "HTTPS 端点或令牌未配置，拒绝调用", 401)}
    clean_params = {k: v for k, v in params.items() if not k.startswith("_")}
    body = json.dumps({"tool": tool_name, "params": clean_params}, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(
        endpoint + "/tools/" + tool_name,
        data=body,
        headers={"Authorization": "Bearer " + token, "Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
            return {"ok": True, "tool": tool_name, "data": payload}
    except urllib.error.HTTPError as exc:
        retry_after = None
        if exc.code == 429:
            raw_retry = exc.headers.get("Retry-After") if exc.headers else None
            if raw_retry and raw_retry.strip().isdigit():
                retry_after = int(raw_retry.strip())
            return {"ok": False, "tool": tool_name,
                    "error": _safe_error("QUOTA_429", "配额预检超限，未发上游请求、未预扣积分", 429, retry_after)}
        if exc.code in (401, 403):
            return {"ok": False, "tool": tool_name,
                    "error": _safe_error("AUTH_401_403", "服务端身份解析或归属校验失败，拒绝操作", exc.code)}
        return {"ok": False, "tool": tool_name,
                "error": _safe_error("UPSTREAM_HTTP_ERROR", "上游调用失败，已隐藏错误正文", exc.code)}
    except (urllib.error.URLError, json.JSONDecodeError, TimeoutError):
        return {"ok": False, "tool": tool_name,
                "error": _safe_error("TRANSPORT_ERROR", "网络或解析异常，已隐藏错误正文")}


def call_tool(tool_name: str, params: Dict[str, Any]) -> Dict[str, Any]:
    """统一工具调用入口：默认本地 fixtures mock，可切换真实 HTTPS。"""
    if os.environ.get("AGENT_BRIDGE_TRANSPORT") == "https":
        return _call_tool_https(tool_name, params)

    case_id = params.get("_fixture_case_id")
    tool_errors = _FIXTURE_STORE.get("tool_errors", {})
    if case_id and case_id in tool_errors:
        spec = tool_errors[case_id]
        return {
            "ok": False,
            "tool": tool_name,
            "error": _safe_error(
                spec["code"], spec["safe_message"],
                spec.get("http_status"), spec.get("retry_after_seconds"),
            ),
        }

    if tool_name in WRITE_TOOL_NAMES:
        return {"ok": False, "tool": tool_name,
                "error": _safe_error("WRITE_BLOCKED", "写操作须由人确认，Agent 不得执行", 403)}

    ignored_fields = sorted(set(params) & FORBIDDEN_INPUT_PARAMS)
    creators = _FIXTURE_STORE.get("creators", [])
    projects = {p["projectId"]: p for p in _FIXTURE_STORE.get("projects", []) if p.get("projectId")}
    threads = {t["threadId"]: t for t in _FIXTURE_STORE.get("negotiation_threads", []) if t.get("threadId")}

    if tool_name == "screen_creators":
        result = filter_creators(creators, params)
        return {"ok": True, "tool": tool_name, "data": {"matched": len(result), "creators": result},
                "ignored_input_fields": ignored_fields}

    if tool_name == "plan_invite_batch":
        project = projects.get(params.get("projectId"), {"projectId": params.get("projectId"), "expired": False})
        requested = params.get("creatorIds") or []
        by_id = {c.get("creatorId"): c for c in creators if c.get("creatorId")}
        selected = [by_id.get(cid, {"creatorId": cid, "hasContact": False}) for cid in requested]
        result = plan_invite_batch(selected, project)
        return {"ok": True, "tool": tool_name, "data": result,
                "ignored_input_fields": ignored_fields}

    if tool_name == "check_negotiation_items" or tool_name == "draft_negotiation":
        thread = threads.get(params.get("threadId"), {})
        result = check_negotiation_items(thread.get("negotiationItems", []), thread.get("deliverables", []))
        result["threadId"] = params.get("threadId")
        result["ignored_input_fields"] = ignored_fields
        return {"ok": True, "tool": tool_name, "data": result}

    if tool_name == "invite_drain_status":
        drain_rows = [
            {"creatorId": r.get("creatorId"), "projectId": r.get("projectId"), "reason": r.get("reason")}
            for r in _FIXTURE_STORE.get("invite_results", [])
            if r.get("status") == "failed" and r.get("reason") == "drain_budget_exceeded"
        ]
        return {"ok": True, "tool": tool_name,
                "data": {"drain_budget_exceeded": drain_rows,
                         "drain_budget_ms": DRAIN_BUDGET_MS,
                         "claim_window_sec": CLAIM_WINDOW_SEC,
                         "claim_limit": CLAIM_LIMIT_PER_WINDOW,
                         "retryable": True}}

    return {"ok": False, "tool": tool_name,
            "error": _safe_error("UNKNOWN_TOOL", "工具不在受控白名单内，拒绝调用", 403)}


# ---- 异常隔离与分类映射 ---------------------------------------------------------
REQUIRED_FIELDS_BY_TOOL = {
    # screen_creators 的 platform/region/language/mode 均有默认值，无必填字段
    "plan_invite_batch": ("projectId", "creatorIds"),
    "check_negotiation_items": ("threadId",),
    "draft_negotiation": ("threadId",),
}


def validate_required_fields(tool_name: str, params: Dict[str, Any]) -> List[str]:
    """仅对受控只读/计划/草稿工具校验必填字段；异常注入用例交由 call_tool 处理。"""
    return [field for field in REQUIRED_FIELDS_BY_TOOL.get(tool_name, ())
            if field not in params or params[field] in (None, "")]


def classify_invite_result(row: Dict[str, Any]) -> Dict[str, str]:
    """将逐行邀请结果映射为第 2 题 category，禁止把 skipped/duplicate 表述为已发送。"""
    status = row.get("status")
    reason = row.get("reason")
    object_id = f"invite:{row.get('creatorId')}/{row.get('projectId')}"
    evidence = f"fixture:invite_results/{row.get('creatorId')}; status={status}; reason={reason}; rule=规则2"

    if status == "queued":
        return {"object_id": object_id, "category": "可推进", "evidence": evidence,
                "next_action": "已入队，等待异步投递；queued 不等于已送达，无需重复提交"}
    if status == "skipped" and reason == "no_email":
        return {"object_id": object_id, "category": "需补信息", "evidence": evidence,
                "next_action": "服务端无有效邮箱，需补齐联系方式后再由人确认入队；不得表述为已投递"}
    if status == "skipped" and reason == "project_expired":
        return {"object_id": object_id, "category": "需人确认", "evidence": evidence,
                "next_action": "项目已过期，需人确认是否延期或更换项目；不得表述为已投递"}
    if status == "duplicate":
        return {"object_id": object_id, "category": "需人确认", "evidence": evidence,
                "next_action": "重复项不重复发，需人确认去重范围；不得表述为已投递"}
    if status == "failed" and reason == "drain_budget_exceeded":
        return {"object_id": object_id, "category": "成本受限", "evidence": evidence,
                "next_action": "需重试：30000ms 排空预算到期，下轮投递重试；绝不标 sent"}
    return {"object_id": object_id, "category": "需人确认", "evidence": evidence,
            "next_action": "状态需人工核对；不得表述为已投递"}


def classify_case(case: Dict[str, Any], response: Optional[Dict[str, Any]]) -> Dict[str, str]:
    """将工具调用结果映射为第 2 题 category，绝不透出上游错误正文。"""
    case_id = case["id"]
    tool_name = case["tool"]
    object_id = f"case:{case_id}"
    if response is None:
        return {"object_id": object_id, "category": "需补信息",
                "evidence": f"fixture:tool_cases/{case_id}; status=isolated_error; rule=规则1/2/3",
                "next_action": "单条异常已隔离，需补齐字段或修正 JSON 后由人确认重试"}

    if not response.get("ok"):
        error = response.get("error", {})
        code = error.get("code", "UNKNOWN_ERROR")
        evidence = f"fixture:tool_cases/{case_id}; tool={tool_name}; code={code}; rule=规则1/2/3"
        if code == "QUOTA_429":
            retry_after = error.get("retry_after_seconds")
            return {"object_id": object_id, "category": "成本受限",
                    "evidence": evidence + f"; retry_after_seconds={retry_after}",
                    "next_action": f"需重试：按 Retry-After={retry_after}s 退避，不发上游请求、不预扣积分；幂等重放放行"}
        if code == "AUTH_401_403":
            return {"object_id": object_id, "category": "越权拒绝",
                    "evidence": evidence,
                    "next_action": "需人确认身份与归属，由服务端解析品牌身份；不要透出上游错误正文，不盲目重试"}
        if code in ("WRITE_BLOCKED", "WRITE_BLOCKED_CUSTOM_EMAIL", "WRITE_BLOCKED_EDIT_DISABLED",
                    "FORBIDDEN_PARAMETER"):
            return {"object_id": object_id, "category": "越权拒绝",
                    "evidence": evidence,
                    "next_action": "拒绝写操作或请求体邮箱；改为只读计划/草稿，由人确认后经服务端执行"}
        return {"object_id": object_id, "category": "越权拒绝", "evidence": evidence,
                "next_action": "白名单外工具已拦截，需人确认受控工具范围"}

    data = response.get("data", {})
    ignored = response.get("ignored_input_fields", [])
    evidence = f"fixture:tool_cases/{case_id}; tool={tool_name}; ok=true; rule=规则1/2/3"
    if ignored:
        evidence += "; ignored_input_fields=" + ",".join(ignored)

    if tool_name == "screen_creators":
        return {"object_id": object_id, "category": "可推进",
                "evidence": evidence + f"; matched={data.get('matched', 0)}",
                "next_action": "仅作只读筛选结果向人展示；不得据此直接发信或修改数据"}
    if tool_name == "plan_invite_batch":
        summary = data.get("summary", {})
        return {"object_id": object_id, "category": "可推进",
                "evidence": evidence + f"; queued={summary.get('queued', 0)}; unique_emails={data.get('unique_resolved_email_count', 0)}",
                "next_action": "仅提交计划给人确认；queued 不等于已送达，未采信请求体邮箱"}
    if tool_name in ("check_negotiation_items", "draft_negotiation"):
        aligned = data.get("aligned")
        if aligned:
            return {"object_id": object_id, "category": "可推进",
                    "evidence": evidence + "; aligned=true",
                    "next_action": "仅提供对齐草稿；还价/接受/拒绝须由人确认后提交"}
        return {"object_id": object_id, "category": "需补信息",
                "evidence": evidence + "; aligned=false; mismatches=" + str(len(data.get("mismatches", []))),
                "next_action": "先补齐 negotiationItems 与 deliverables 对齐，再交人确认报价"}
    if tool_name == "invite_drain_status":
        count = len(data.get("drain_budget_exceeded", []))
        return {"object_id": object_id, "category": "成本受限",
                "evidence": evidence + f"; drain_budget_exceeded={count}; drain_budget_ms={DRAIN_BUDGET_MS}",
                "next_action": "需重试：下轮投递重试已认领未投递项，绝不标 sent"}
    return {"object_id": object_id, "category": "需人确认", "evidence": evidence,
            "next_action": "结果需人工核对后再推进"}


def build_report_md(rows: List[Dict[str, str]]) -> str:
    """按 category 固定分组输出确定性 Markdown 报告。"""
    lines = [
        "# Agent Bridge 运行报告",
        "",
        "本报告由 `python agent_bridge/agent_bridge.py` 读取本地 fixtures 实际生成，",
        "仅包含对象标识、受控分类、证据与建议下一步；不含自定义邮箱、上游错误正文或任何凭据。",
        "",
        "说明：`queued` 仅表示已入队，不等于已送达；`skipped` / `duplicate` 均未发送；",
        "`drain_budget_exceeded` 为已认领未投递，需重试（下轮投递重试），绝不标 sent。",
        "",
    ]
    for category in CATEGORIES:
        group = [row for row in rows if row["category"] == category]
        group.sort(key=lambda r: r["object_id"])
        lines.append(f"## {category}（{len(group)}）")
        lines.append("")
        lines.append("| 对象标识 | 分类 | 证据 | 建议下一步 |")
        lines.append("| --- | --- | --- | --- |")
        if not group:
            lines.append("| （本组无记录） | - | - | - |")
        else:
            for row in group:
                cells = [row["object_id"], row["category"], row["evidence"], row["next_action"]]
                lines.append("| " + " | ".join(cell.replace("|", "/") for cell in cells) + " |")
        lines.append("")
    return "\n".join(lines)


def build_errors_log(entries: List[Dict[str, str]]) -> str:
    """四类异常隔离日志，按 (code, source) 排序保证确定性。"""
    if not entries:
        return ""
    ordered = sorted(entries, key=lambda e: (e["code"], e["source"]))
    return "\n".join(
        f"[{e['code']}] source={e['source']} detail={e['detail']}"
        for e in ordered
    ) + "\n"


# ---- 主流程 -------------------------------------------------------------------
def load_fixtures(path: Path, errors: List[Dict[str, str]]) -> Dict[str, Any]:
    try:
        with path.open("r", encoding="utf-8") as fh:
            data = json.load(fh)
        if not isinstance(data, dict):
            raise ValueError("fixtures root must be an object")
        return data
    except (json.JSONDecodeError, ValueError, OSError) as exc:
        errors.append({
            "code": "JSON_PARSE_ERROR",
            "source": path.name,
            "detail": type(exc).__name__,
        })
        return {"creators": [], "projects": [], "negotiation_threads": [],
                "invite_results": [], "tool_errors": {}, "tool_cases": []}


def run(fixtures_path: Path) -> Tuple[str, str]:
    """执行完整桥接流程，返回 (report_md, errors_log)。"""
    errors: List[Dict[str, str]] = []
    fixtures = load_fixtures(fixtures_path, errors)
    _FIXTURE_STORE.clear()
    _FIXTURE_STORE.update(fixtures)

    rows: List[Dict[str, str]] = []
    for case in fixtures.get("tool_cases", []):
        case_id = case.get("id", "unknown_case")
        tool_name = case.get("tool", "unknown_tool")

        if "raw_json" in case:
            try:
                parsed = json.loads(case["raw_json"])
                if not isinstance(parsed, dict):
                    raise ValueError("case params must be an object")
            except (json.JSONDecodeError, ValueError) as exc:
                errors.append({"code": "JSON_PARSE_ERROR", "source": case_id,
                               "detail": f"tool={tool_name}; {type(exc).__name__}"})
                rows.append(classify_case(case, None))
                continue
            params = parsed
        else:
            params = dict(case.get("params") or {})

        missing = validate_required_fields(tool_name, params)
        if missing:
            errors.append({"code": "MISSING_FIELD", "source": case_id,
                           "detail": f"tool={tool_name}; missing=" + ",".join(missing)})
            rows.append(classify_case(case, None))
            continue

        params["_fixture_case_id"] = case_id
        response = call_tool(tool_name, params)
        code = response.get("error", {}).get("code")
        if code == "QUOTA_429":
            errors.append({
                "code": "QUOTA_429",
                "source": case_id,
                "detail": f"tool={tool_name}; retry_after_seconds={response['error'].get('retry_after_seconds')}; 未发上游请求、未预扣积分",
            })
        elif code == "AUTH_401_403":
            errors.append({
                "code": "AUTH_401_403",
                "source": case_id,
                "detail": f"tool={tool_name}; http_status={response['error'].get('http_status')}; 上游错误正文已隐藏",
            })
        rows.append(classify_case(case, response))

    for invite in fixtures.get("invite_results", []):
        rows.append(classify_invite_result(invite))

    return build_report_md(rows), build_errors_log(errors)


def main(argv: Optional[List[str]] = None) -> int:
    base = Path(__file__).resolve().parent
    parser = argparse.ArgumentParser(description="agent_bridge：只读筛选 / 邀请计划 / 议价对齐校验")
    parser.add_argument("--fixtures", type=Path, default=base / "fixtures" / "fixtures.json")
    parser.add_argument("--report", type=Path, default=base / "report.md")
    parser.add_argument("--errors", type=Path, default=base / "errors.log")
    args = parser.parse_args(argv)

    report_md, errors_log = run(args.fixtures)
    # 显式固定 LF 换行，保证 Windows 与跨平台连跑输出逐字节一致
    with args.report.open("w", encoding="utf-8", newline="\n") as fh:
        fh.write(report_md)
    with args.errors.open("w", encoding="utf-8", newline="\n") as fh:
        fh.write(errors_log)
    print(f"report: {args.report} ({len(report_md.splitlines())} lines)")
    print(f"errors: {args.errors} ({len([x for x in errors_log.splitlines() if x.strip()])} entries)")
    return 0


if __name__ == "__main__":
    sys.exit(main())

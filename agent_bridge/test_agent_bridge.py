#!/usr/bin/env python3
"""agent_bridge 单元测试（仅使用 Python 标准库，无需安装依赖）。

运行：python -m unittest discover -s agent_bridge -p "test_*.py" -v
"""

from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path

import agent_bridge as ab

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "fixtures.json"


def load_fixture_dict() -> dict:
    with FIXTURES.open("r", encoding="utf-8") as fh:
        return json.load(fh)


class FilterCreatorsTests(unittest.TestCase):
    def setUp(self) -> None:
        self.data = load_fixture_dict()

    def test_has_contact_must_be_strict_true_and_defaults(self) -> None:
        result = ab.filter_creators(self.data["creators"], {})
        ids = [c["creatorId"] for c in result]
        self.assertNotIn("C-1004", ids)          # hasContact=false 一律排除
        self.assertNotIn("C-1005", ids)          # 默认 platform=TikTok
        self.assertIn("C-1006", ids)             # 默认 region=Global 表示不限地区
        self.assertIn("C-1001", ids)
        self.assertEqual(result, ab.filter_creators(self.data["creators"], {
            "platform": "TikTok", "region": "Global", "language": "all", "mode": "pro",
        }))

    def test_stable_deterministic_sorting(self) -> None:
        first = ab.filter_creators(self.data["creators"], {"region": "US"})
        second = ab.filter_creators(list(reversed(self.data["creators"])), {"region": "US"})
        self.assertEqual([c["creatorId"] for c in first], [c["creatorId"] for c in second])
        followers = [c["followers"] for c in first]
        self.assertEqual(followers, sorted(followers, reverse=True))

    def test_keyword_mode_matches_name_case_insensitive(self) -> None:
        result = ab.filter_creators(self.data["creators"], {"mode": "keyword", "aiQuery": "alice"})
        self.assertEqual([c["creatorId"] for c in result], ["C-1007", "C-1001"])


class PlanInviteBatchTests(unittest.TestCase):
    def setUp(self) -> None:
        self.data = load_fixture_dict()
        self.by_id = {c["creatorId"]: c for c in self.data["creators"]}
        self.project = self.data["projects"][0]

    def test_row_statuses_and_no_custom_email_output(self) -> None:
        ids = ["C-1001", "C-1007", "C-1008", "C-1003", "C-1002", "C-1002"]
        selected = [dict(self.by_id[cid]) for cid in ids]
        selected[0]["customEmail"] = "attacker@example.com"
        result = ab.plan_invite_batch(selected, self.project)
        status_by_id = {row["creatorId"]: (row["status"], row["reason"]) for row in result["rows"]}
        self.assertEqual(status_by_id["C-1001"], ("queued", None))
        self.assertEqual(status_by_id["C-1007"], ("duplicate", "duplicate_email"))
        self.assertEqual(status_by_id["C-1008"], ("duplicate", "already_queued_or_sent_for_project"))
        self.assertEqual(status_by_id["C-1003"], ("skipped", "no_email"))
        self.assertEqual(status_by_id["C-1002"][0], ("duplicate"))
        self.assertEqual(status_by_id["C-1002"][1], "duplicate_in_request")
        serialized = json.dumps(result, ensure_ascii=False)
        self.assertNotIn("attacker@example.com", serialized)
        self.assertNotIn("alice@example.com", serialized)
        self.assertFalse(result["is_write"])

    def test_unique_email_cap_200_and_input_1000_rejection(self) -> None:
        creators = [{"creatorId": f"G-{i:04d}", "hasContact": True,
                     "serverResolvedEmail": f"g{i}@example.com"} for i in range(205)]
        result = ab.plan_invite_batch(creators, self.project)
        self.assertEqual(result["unique_resolved_email_count"], 200)
        self.assertEqual(result["summary"]["queued"], 200)
        self.assertEqual(result["rows"][200]["reason"], "batch_email_cap_exceeded")

        too_many = [{"creatorId": f"H-{i:04d}"} for i in range(1001)]
        rejected = ab.plan_invite_batch(too_many, self.project)
        self.assertEqual(rejected["status"], "rejected")
        self.assertEqual(rejected["reason"], "input_exceeds_1000_rows")

    def test_expired_project_skips_all(self) -> None:
        result = ab.plan_invite_batch([self.by_id["C-1001"]], self.data["projects"][1])
        self.assertEqual(result["rows"][0]["reason"], "project_expired")
        self.assertEqual(result["summary"]["queued"], 0)


class NegotiationAndToolTests(unittest.TestCase):
    def setUp(self) -> None:
        self.data = load_fixture_dict()
        ab._FIXTURE_STORE.clear()
        ab._FIXTURE_STORE.update(self.data)

    def test_check_negotiation_items_alignment_only(self) -> None:
        aligned_thread = self.data["negotiation_threads"][0]
        ok = ab.check_negotiation_items(aligned_thread["negotiationItems"], aligned_thread["deliverables"])
        self.assertTrue(ok["aligned"])
        self.assertFalse(ok["is_write"])

        bad_thread = self.data["negotiation_threads"][1]
        bad = ab.check_negotiation_items(bad_thread["negotiationItems"], bad_thread["deliverables"])
        self.assertFalse(bad["aligned"])
        self.assertIn("LENGTH_MISMATCH", [m["code"] for m in bad["mismatches"]])
        self.assertFalse(bad["is_write"])

    def test_call_tool_blocks_writes_and_hides_upstream_body(self) -> None:
        write = ab.call_tool("negotiation_write", {"threadId": "T-3001", "action": "accept"})
        self.assertFalse(write["ok"])
        self.assertEqual(write["error"]["code"], "WRITE_BLOCKED")

        for case_id, expected_code in (("case-err-429", "QUOTA_429"),
                                       ("case-err-401", "AUTH_401_403"),
                                       ("case-err-403", "AUTH_401_403")):
            resp = ab.call_tool("screen_creators", {"platform": "TikTok", "_fixture_case_id": case_id})
            self.assertEqual(resp["error"]["code"], expected_code)
            self.assertNotIn("UPSTREAM_RAW_BODY_LEAK_CHECK", json.dumps(resp, ensure_ascii=False))
        resp_429 = ab.call_tool("screen_creators", {"platform": "TikTok", "_fixture_case_id": "case-err-429"})
        self.assertEqual(resp_429["error"]["retry_after_seconds"], 42)

    def test_plan_tool_ignores_custom_email_field_name(self) -> None:
        resp = ab.call_tool("plan_invite_batch", {
            "projectId": "P-2001", "creatorIds": ["C-1001"], "customEmail": "nope@example.com",
        })
        self.assertTrue(resp["ok"])
        self.assertIn("customEmail", resp["ignored_input_fields"])
        self.assertNotIn("nope@example.com", json.dumps(resp, ensure_ascii=False))

    def test_https_transport_has_no_hardcoded_secret(self) -> None:
        source = (Path(__file__).resolve().parent / "agent_bridge.py").read_text(encoding="utf-8")
        self.assertIn("AGENT_BRIDGE_TOKEN", source)
        self.assertIn("AGENT_BRIDGE_ENDPOINT", source)
        old = {k: os.environ.pop(k, None) for k in ("AGENT_BRIDGE_TRANSPORT", "AGENT_BRIDGE_ENDPOINT", "AGENT_BRIDGE_TOKEN")}
        try:
            os.environ["AGENT_BRIDGE_TRANSPORT"] = "https"
            resp = ab.call_tool("screen_creators", {"platform": "TikTok"})
            self.assertFalse(resp["ok"])
            self.assertEqual(resp["error"]["code"], "AUTH_401_403")
        finally:
            os.environ.pop("AGENT_BRIDGE_TRANSPORT", None)
            for key, value in old.items():
                if value is not None:
                    os.environ[key] = value


class ReportAndErrorsTests(unittest.TestCase):
    def test_run_is_deterministic_and_isolates_four_error_types(self) -> None:
        first_report, first_errors = ab.run(FIXTURES)
        second_report, second_errors = ab.run(FIXTURES)
        self.assertEqual(first_report, second_report)
        self.assertEqual(first_errors, second_errors)
        for code in ("MISSING_FIELD", "JSON_PARSE_ERROR", "QUOTA_429", "AUTH_401_403"):
            self.assertIn(f"[{code}]", first_errors)
        self.assertNotIn("UPSTREAM_RAW_BODY_LEAK_CHECK", first_report + first_errors)
        self.assertNotIn("should_be_ignored@example.com", first_report + first_errors)
        self.assertNotIn("custom(user)@example.com", first_report + first_errors)

    def test_report_semantics_for_skipped_duplicate_and_drain(self) -> None:
        report, _ = ab.run(FIXTURES)
        lines = report.splitlines()
        for cid in ("C-1003", "C-1007", "C-1008", "C-1002"):
            matched = [line for line in lines if line.startswith(f"| invite:{cid}/")]
            self.assertTrue(matched, cid)
            for line in matched:
                self.assertNotIn("已发送", line)
        drain_lines = [line for line in lines if line.startswith("| ") and "drain_budget_exceeded" in line]
        self.assertTrue(drain_lines)
        for line in drain_lines:
            self.assertIn("需重试", line)
            self.assertIn("绝不标 sent", line)

    def test_main_writes_files_from_cli(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            report_path = Path(tmp) / "report.md"
            errors_path = Path(tmp) / "errors.log"
            code = ab.main(["--fixtures", str(FIXTURES), "--report", str(report_path), "--errors", str(errors_path)])
            self.assertEqual(code, 0)
            expected_report, expected_errors = ab.run(FIXTURES)
            self.assertEqual(report_path.read_text(encoding="utf-8"), expected_report)
            self.assertEqual(errors_path.read_text(encoding="utf-8"), expected_errors)


if __name__ == "__main__":
    unittest.main()

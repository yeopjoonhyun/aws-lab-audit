import json
import unittest
from unittest.mock import Mock, patch

from experiments.bedrock import EXAMPLES, compare_case, explain


class BedrockExperimentTests(unittest.TestCase):
    def test_default_is_offline_and_distinguishes_empty_from_failed(self):
        with patch("experiments.bedrock.boto3.client") as client:
            self.assertIn("Elastic IP 0건", compare_case("after")["rules"])
            self.assertIn("Elastic IP 조회 실패, 수량 미확인", compare_case("partial")["rules"])
            client.assert_not_called()

    def test_non_demo_scope_rejected(self):
        report = json.loads((EXAMPLES / "before.json").read_text())
        report["scope"]["project"] = "other"
        with self.assertRaises(ValueError):
            explain(report)

    def test_prompt_contains_only_summary_and_preserves_rules(self):
        client = Mock()
        client.converse.return_value = {
            "output": {"message": {"content": [{"text": "잘못된 권고"}]}},
            "usage": {"inputTokens": 10, "outputTokens": 5},
            "stopReason": "end_turn", "metrics": {"latencyMs": 100},
        }
        result = compare_case("partial", client)
        prompt = client.converse.call_args.kwargs["messages"][0]["content"][0]["text"]
        for value in ("vol-demo", "000000000000", "AccessDenied", "Keep=true", "ami-demo"):
            self.assertNotIn(value, prompt)
        self.assertIn("점검 대상 1건", prompt)
        self.assertEqual(result["rules"], compare_case("partial")["rules"])
        self.assertEqual(result["usage"]["outputTokens"], 5)

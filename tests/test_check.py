import json
import unittest
from pathlib import Path

from runproof.check import check_tape

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / "spec" / "examples"


def load(name: str) -> dict:
    return json.loads((EXAMPLES / name).read_text(encoding="utf-8"))


class CheckTapeTests(unittest.TestCase):
    def test_l1_record_is_valid(self) -> None:
        self.assertEqual(check_tape(load("l1-record.runproof.json")), [])

    def test_minimal_chat_is_valid(self) -> None:
        self.assertEqual(check_tape(load("minimal-chat.runproof.json")), [])

    def test_tool_timeout_is_valid(self) -> None:
        self.assertEqual(check_tape(load("tool-timeout.runproof.json")), [])

    def test_timeout_recorded_as_error_is_rejected(self) -> None:
        errors = check_tape(load("invalid-timeout-retry.runproof.json"))
        self.assertTrue(any("timeout" in error for error in errors))

    def test_replay_example_is_valid(self) -> None:
        self.assertEqual(check_tape(load("replay.runproof.json")), [])

    def test_string_token_counts_are_rejected(self) -> None:
        tape = load("minimal-chat.runproof.json")
        tape["events"][1]["usage"]["input_tokens"] = "18"
        errors = check_tape(tape)
        self.assertTrue(any("input_tokens" in error for error in errors))

    def test_boolean_attempt_and_hit_count_are_rejected(self) -> None:
        tape = load("tool-timeout.runproof.json")
        tape["events"][2]["attempt"] = True
        errors = check_tape(tape)
        self.assertTrue(any("attempt" in error for error in errors))

        tape = load("minimal-chat.runproof.json")
        tape["events"].insert(
            2,
            {
                "event_id": "0193f0a0-7c2a-7b11-8d44-2f6c1a9b0e99",
                "seq": 3,
                "type": "retrieval",
                "started_at": "2026-12-26T12:40:00Z",
                "status": "ok",
                "hit_count": True,
                "empty": False,
                "query": "x",
            },
        )
        tape["events"][3]["seq"] = 4
        errors = check_tape(tape)
        self.assertTrue(any("hit_count" in error for error in errors))

    def test_content_is_rejected_when_capture_is_off(self) -> None:
        tape = load("minimal-chat.runproof.json")
        tape["privacy"]["content_captured"] = False
        errors = check_tape(tape)
        self.assertTrue(any("content_captured is false" in error for error in errors))

    def test_nan_arguments_are_reported_instead_of_crashing(self) -> None:
        tape = load("tool-timeout.runproof.json")
        tape["events"][2]["arguments"] = {"n": float("nan")}
        errors = check_tape(tape)
        self.assertTrue(any("action_id" in error for error in errors))

    def test_judge_without_metric_or_score_is_rejected(self) -> None:
        tape = load("minimal-chat.runproof.json")
        tape["events"].insert(
            2,
            {
                "event_id": "0193f0a0-7c2a-7b11-8d44-2f6c1a9b0e91",
                "seq": 3,
                "type": "eval.judge",
                "started_at": "2026-12-26T12:40:00Z",
                "status": "ok",
                "parse_status": "ok",
                "raw_output": "1",
            },
        )
        tape["events"][3]["seq"] = 4
        errors = check_tape(tape)
        self.assertTrue(any("metric" in error for error in errors))
        self.assertTrue(any("score" in error for error in errors))

    def test_present_totals_must_match_events(self) -> None:
        tape = load("minimal-chat.runproof.json")
        tape["conformance"] = ["L1"]
        tape["totals"]["model_calls"] = 99
        errors = check_tape(tape)
        self.assertTrue(any("totals.model_calls" in error for error in errors))

    def test_l2_omitted_usage_requires_unknown_token_accounting(self) -> None:
        tape = load("minimal-chat.runproof.json")
        del tape["events"][1]["usage"]
        tape["totals"]["input_tokens"] = 0
        tape["totals"]["output_tokens"] = 0
        tape["totals"]["cache_read_input_tokens"] = 0
        errors = check_tape(tape)
        self.assertTrue(any("token_accounting" in error for error in errors))
        tape["totals"]["token_accounting"] = "unknown"
        self.assertEqual(check_tape(tape), [])

    def test_timeout_wording_and_retry_after_unknown_are_rejected(self) -> None:
        tape = load("tool-timeout.runproof.json")
        tape["events"][2]["status"] = "error"
        tape["events"][2]["error"] = {
            "type": "deadline",
            "message": "deadline exceeded after the request was sent",
        }
        tape["events"][3]["status"] = "error"
        errors = check_tape(tape)
        self.assertTrue(any("timeout" in error for error in errors))

        tape = load("tool-timeout.runproof.json")
        retry = json.loads(json.dumps(tape["events"][2]))
        retry["event_id"] = "0193f0a0-7c2a-7b11-8d44-2f6c1a9b0e25"
        retry["seq"] = 4
        retry["attempt"] = 2
        retry["status"] = "ok"
        retry.pop("error")
        retry["result"] = {"sent": True}
        tape["events"].insert(3, retry)
        tape["events"][4]["seq"] = 5
        tape["totals"]["tool_calls"] = 2
        errors = check_tape(tape)
        self.assertTrue(any("unknown" in error for error in errors))

    def test_run_end_and_impossible_timestamps_are_rejected(self) -> None:
        tape = load("tool-timeout.runproof.json")
        tape["events"][-1]["status"] = "ok"
        errors = check_tape(tape)
        self.assertTrue(any("run.end" in error for error in errors))

        tape = load("minimal-chat.runproof.json")
        tape["created_at"] = "2026-99-99T99:99:99Z"
        errors = check_tape(tape)
        self.assertTrue(any("created_at" in error for error in errors))

    def test_missing_output_messages_are_rejected_when_content_is_captured(self) -> None:
        tape = load("minimal-chat.runproof.json")
        del tape["events"][1]["output_messages"]
        errors = check_tape(tape)
        self.assertTrue(any("output_messages" in error for error in errors))


if __name__ == "__main__":
    unittest.main()

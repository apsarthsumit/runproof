import json
import tempfile
import unittest
from pathlib import Path

from runproof.check import check_tape
from runproof.demo import demo_transport, write_demo
from runproof.diff import diff_tapes
from runproof.recorder import ApprovalError, Run
from runproof.redact import redact_tape
from runproof.replay import ReplayError, replay_recorded_tools


class FinishTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.claims = self.root / "claims.sqlite"

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_approval_refuses_a_changed_call(self) -> None:
        calls = {"n": 0}

        def send_email(to: str) -> str:
            calls["n"] += 1
            return f"sent to {to}"

        with Run(kind="agent", capture_content=True, claims_path=self.claims) as run:
            run.decide("send_email", {"to": "a@example.com"}, "approve", reviewer="ops")
            with self.assertRaises(ApprovalError):
                run.tool(
                    "send_email",
                    {"to": "b@example.com"},
                    send_email,
                    side_effect=True,
                    require_approval=True,
                )
            tape = run.tape()
        self.assertEqual(calls["n"], 0)
        tool = next(event for event in tape["events"] if event["type"] == "tool.call")
        self.assertEqual(tool["status"], "cancelled")
        self.assertEqual(check_tape(tape), [])

    def test_failed_judge_parse_has_no_score(self) -> None:
        with Run(kind="eval", capture_content=True, claims_path=self.claims) as run:
            run.judge(metric="groundedness", raw_output="not a score", judge_model="demo-small")
            tape = run.tape()
        event = next(item for item in tape["events"] if item["type"] == "eval.judge")
        self.assertEqual(event["parse_status"], "error")
        self.assertNotIn("score", event)
        self.assertEqual(check_tape(tape), [])

    def test_redaction_removes_secrets_and_keeps_checker_happy(self) -> None:
        def charge(api_key: str) -> str:
            return "charged"

        with Run(kind="agent", capture_content=True, claims_path=self.claims) as run:
            run.tool("charge", {"api_key": "sk-secretvalue"}, charge, side_effect=True)
            tape = run.tape(redact=False)
        cleaned = redact_tape(tape)
        tool = next(event for event in cleaned["events"] if event["type"] == "tool.call")
        self.assertEqual(tool["arguments"]["api_key"], "[redacted]")
        self.assertTrue(cleaned["privacy"]["redactions"])
        self.assertEqual(check_tape(cleaned), [])

    def test_replay_uses_recorded_tools_and_detects_drift(self) -> None:
        paths = write_demo(self.root)
        source = json.loads((self.root / "agent.runproof.json").read_text(encoding="utf-8"))
        calls = {"n": 0}

        def lookup_order(order_id: str) -> dict:
            calls["n"] += 1
            return {"order_id": order_id}

        replayed = replay_recorded_tools(source, transport=demo_transport, claims_path=self.root / "replay.sqlite")
        self.assertEqual(check_tape(replayed), [])
        self.assertEqual(replayed["replay"]["mode"], "recorded_tools")
        self.assertTrue(all(item["equal"] for item in replayed["replay"]["comparisons"]))
        tool = next(event for event in replayed["events"] if event["type"] == "tool.call")
        self.assertEqual(tool["result"]["total"], "42.00")

        def drifted(*, model, messages, sampling):
            response = demo_transport(model=model, messages=messages, sampling=sampling)
            response["choices"][0]["message"]["content"] = "The order total changed."
            return response

        drifted_tape = replay_recorded_tools(source, transport=drifted, claims_path=self.root / "drift.sqlite")
        self.assertFalse(drifted_tape["replay"]["comparisons"][0]["equal"])
        self.assertTrue(diff_tapes(replayed, drifted_tape))
        self.assertEqual(calls["n"], 0)
        self.assertEqual(len(paths), 4)

    def test_replay_refuses_a_tape_without_content(self) -> None:
        with Run(kind="chat", claims_path=self.claims) as run:
            run.chat(
                provider="demo",
                model="demo-small",
                messages=[{"role": "user", "content": "hi"}],
                transport=demo_transport,
            )
            tape = run.tape()
        with self.assertRaises(ReplayError):
            replay_recorded_tools(tape, transport=demo_transport)


if __name__ == "__main__":
    unittest.main()

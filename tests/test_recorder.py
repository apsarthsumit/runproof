import json
import tempfile
import unittest
from pathlib import Path

from runproof.check import check_tape
from runproof.demo import write_demo
from runproof.recorder import Run, ToolTimeout


def transport(*, model, messages, sampling):
    return {
        "id": "resp_1",
        "model": model,
        "choices": [{"finish_reason": "stop", "message": {"role": "assistant", "content": "ok"}}],
        "usage": {"prompt_tokens": 4, "completion_tokens": 1, "prompt_tokens_details": {"cached_tokens": 2}},
    }


class RecorderTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.claims = Path(self.tmp.name) / "claims.sqlite"

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_chat_tape_passes_checker(self) -> None:
        with Run(kind="chat", name="t", capture_content=True, claims_path=self.claims) as run:
            run.chat(
                provider="demo",
                model="demo-small",
                messages=[{"role": "user", "content": "hi"}],
                transport=transport,
                cost={"currency": "USD", "amount": 0.01, "source": "price_table"},
            )
            tape = run.tape()
        self.assertEqual(check_tape(tape), [])
        self.assertEqual(tape["totals"]["cache_read_input_tokens"], 2)
        self.assertTrue(tape["totals"]["cost"]["complete"])

    def test_content_capture_defaults_off(self) -> None:
        with Run(kind="chat", claims_path=self.claims) as run:
            run.chat(
                provider="demo",
                model="demo-small",
                messages=[{"role": "user", "content": "secret"}],
                transport=transport,
            )
            tape = run.tape()
        model = next(event for event in tape["events"] if event["type"] == "model.call")
        self.assertNotIn("input_messages", model)
        self.assertFalse(tape["privacy"]["content_captured"])
        self.assertFalse(tape["totals"]["cost"]["complete"])

    def test_side_effect_runs_once(self) -> None:
        calls = {"n": 0}

        def charge(amount: int) -> str:
            calls["n"] += 1
            return f"charged {amount}"

        with Run(kind="agent", capture_content=True, claims_path=self.claims) as run:
            first = run.tool("charge", {"amount": 10}, charge, side_effect=True)
            second = run.tool("charge", {"amount": 10}, charge, side_effect=True)
            tape = run.tape()
        self.assertEqual(first, "charged 10")
        self.assertEqual(second, "charged 10")
        self.assertEqual(calls["n"], 1)
        self.assertEqual(check_tape(tape), [])

    def test_timeout_is_unknown_and_not_retried(self) -> None:
        calls = {"n": 0}

        def send_email(to: str) -> str:
            calls["n"] += 1
            raise ToolTimeout("tool call timed out after send")

        with Run(kind="agent", capture_content=True, claims_path=self.claims) as run:
            with self.assertRaises(ToolTimeout):
                run.tool("send_email", {"to": "a@example.com"}, send_email, side_effect=True)
            with self.assertRaises(ToolTimeout):
                run.tool("send_email", {"to": "a@example.com"}, send_email, side_effect=True)
            tape = run.tape()
        self.assertEqual(calls["n"], 1)
        tools = [event for event in tape["events"] if event["type"] == "tool.call"]
        self.assertEqual([event["status"] for event in tools], ["unknown", "unknown"])
        self.assertEqual(tools[1]["attempt"], 2)
        self.assertEqual(tape["events"][-1]["status"], "unknown")
        self.assertEqual(check_tape(tape), [])

    def test_content_off_side_effect_still_checks(self) -> None:
        with Run(kind="agent", capture_content=False, claims_path=self.claims) as run:
            run.tool("charge", {"amount": 4}, lambda amount: "ok", side_effect=True)
            tape = run.tape()
        tool = next(event for event in tape["events"] if event["type"] == "tool.call")
        self.assertNotIn("arguments", tool)
        self.assertEqual(check_tape(tape), [])

    def test_unserializable_tool_result_is_recorded_as_unknown(self) -> None:
        class Obj:
            pass

        calls = {"n": 0}

        def charge(amount: int) -> Obj:
            calls["n"] += 1
            return Obj()

        with Run(kind="agent", capture_content=True, claims_path=self.claims) as run:
            with self.assertRaises(ToolTimeout):
                run.tool("charge", {"amount": 1}, charge, side_effect=True)
            with self.assertRaises(ToolTimeout):
                run.tool("charge", {"amount": 1}, charge, side_effect=True)
            tape = run.tape()
        self.assertEqual(calls["n"], 1)
        tools = [event for event in tape["events"] if event["type"] == "tool.call"]
        self.assertEqual(tools[0]["status"], "unknown")
        self.assertEqual(tools[0]["error"]["type"], "unserializable_result")
        self.assertEqual(check_tape(tape), [])

    def test_null_usage_does_not_crash_the_recorder(self) -> None:
        def transport(*, model, messages, sampling):
            return {
                "choices": [{"finish_reason": "stop", "message": {"role": "assistant", "content": "ok"}}],
                "usage": {"prompt_tokens": None, "completion_tokens": 1},
            }

        with Run(kind="chat", capture_content=True, claims_path=self.claims) as run:
            run.chat(
                provider="demo",
                model="demo-small",
                messages=[{"role": "user", "content": "hi"}],
                transport=transport,
                cost={"currency": "USD", "amount": 0.01, "source": "price_table"},
            )
            tape = run.tape()
        usage = next(event for event in tape["events"] if event["type"] == "model.call")["usage"]
        self.assertNotIn("input_tokens", usage)
        self.assertEqual(usage["output_tokens"], 1)
        self.assertEqual(check_tape(tape), [])

    def test_empty_retrieval_is_recorded(self) -> None:
        with Run(kind="rag", capture_content=True, claims_path=self.claims) as run:
            run.retrieval("refund", [])
            tape = run.tape()
        event = next(item for item in tape["events"] if item["type"] == "retrieval")
        self.assertTrue(event["empty"])
        self.assertEqual(event["hit_count"], 0)

    def test_second_claim_connection_sees_the_in_flight_claim(self) -> None:
        from runproof.claims import ClaimStore

        first = ClaimStore(self.claims)
        second = ClaimStore(self.claims)
        self.assertIsNone(first.begin_invoke("sha256:" + ("ab" * 32)))
        held = second.begin_invoke("sha256:" + ("ab" * 32))
        first.close()
        second.close()
        self.assertEqual(held["status"], "in_flight")

    def test_demo_writes_valid_tapes(self) -> None:
        paths = write_demo(self.tmp.name)
        self.assertEqual(len(paths), 4)
        for path in paths:
            tape = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(check_tape(tape), [])


if __name__ == "__main__":
    unittest.main()

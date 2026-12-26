import json
import tempfile
import unittest
from pathlib import Path

from runproof.check import action_id, canonical_json, check_tape
from runproof.demo import demo_tools, demo_transport
from runproof.recorder import ApprovalError, Run
from runproof.replay import ReplayError, replay_live_tools, replay_recorded_tools
from runproof.schema import load_schema

ROOT = Path(__file__).resolve().parents[1]


class SpecGapTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.claims = self.root / "claims.sqlite"

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_packaged_schema_matches_spec_schema(self) -> None:
        spec = json.loads((ROOT / "spec" / "schema" / "tape.schema.json").read_text(encoding="utf-8"))
        self.assertEqual(load_schema(), spec)

    def test_schema_rejects_a_tool_call_without_a_name(self) -> None:
        tape = json.loads((ROOT / "spec" / "examples" / "tool-timeout.runproof.json").read_text(encoding="utf-8"))
        del tape["events"][2]["tool_name"]
        errors = check_tape(tape)
        self.assertTrue(any("tool_name" in error for error in errors))

    def test_recorder_writes_uuid_version_7(self) -> None:
        with Run(kind="chat", claims_path=self.claims) as run:
            tape = run.tape()
        self.assertEqual(tape["run_id"][14], "7")
        self.assertEqual(tape["events"][0]["event_id"][14], "7")

    def test_schema_rejects_a_boolean_sequence(self) -> None:
        tape = json.loads((ROOT / "spec" / "examples" / "minimal-chat.runproof.json").read_text(encoding="utf-8"))
        tape["events"][0]["seq"] = True
        errors = check_tape(tape)
        self.assertTrue(any(error.startswith("schema:") for error in errors))

    def test_jcs_serializes_numbers_and_keeps_example_action_id(self) -> None:
        self.assertEqual(canonical_json({"b": 1.0, "a": -0.0}), b'{"a":0,"b":1}')
        self.assertEqual(
            action_id("0193f0a0-7c2a-7b11-8d44-2f6c1a9b0e20", "send_email", {"to": "a@example.com"}),
            "sha256:f7fb7cbcc180c7e7895b4bc5bd2117a61b503e4f8e97f58223cfa171d87bfcd9",
        )

    def test_usage_keeps_returned_fields_and_omits_missing_ones(self) -> None:
        def transport(*, model, messages, sampling):
            return {
                "id": "resp",
                "model": model,
                "choices": [{"finish_reason": "stop", "message": {"role": "assistant", "content": "ok"}}],
                "usage": {
                    "prompt_tokens": 4,
                    "completion_tokens": 2,
                    "cache_write_input_tokens": 3,
                    "completion_tokens_details": {"reasoning_tokens": 1},
                },
            }

        with Run(kind="chat", capture_content=True, claims_path=self.claims) as run:
            run.chat(provider="demo", model="demo-small", messages=[{"role": "user", "content": "hi"}], transport=transport)
            tape = run.tape()
        usage = next(event["usage"] for event in tape["events"] if event["type"] == "model.call")
        self.assertEqual(usage["cache_write_input_tokens"], 3)
        self.assertEqual(usage["reasoning_output_tokens"], 1)
        self.assertNotIn("cache_read_input_tokens", usage)
        self.assertEqual(check_tape(tape), [])

    def test_cache_hit_omits_invented_usage(self) -> None:
        def transport(*, model, messages, sampling):
            return {
                "id": "cached",
                "model": model,
                "cached": True,
                "choices": [{"finish_reason": "stop", "message": {"role": "assistant", "content": "ok"}}],
            }

        with Run(kind="chat", capture_content=True, claims_path=self.claims) as run:
            run.chat(
                provider="demo",
                model="demo-small",
                messages=[{"role": "user", "content": "hi"}],
                transport=transport,
                cached=True,
            )
            tape = run.tape()
        event = next(item for item in tape["events"] if item["type"] == "model.call")
        self.assertTrue(event["cached"])
        self.assertNotIn("usage", event)
        self.assertEqual(tape["totals"]["token_accounting"], "unknown")
        self.assertEqual(check_tape(tape), [])

    def test_edited_approval_runs_only_the_shown_call(self) -> None:
        calls = {"n": 0}

        def send_email(to: str) -> str:
            calls["n"] += 1
            return f"sent to {to}"

        with Run(kind="agent", capture_content=True, claims_path=self.claims) as run:
            run.decide("send_email", {"to": "b@example.com"}, "edit", reviewer="ops")
            with self.assertRaises(ApprovalError):
                run.tool("send_email", {"to": "b@example.com"}, send_email, side_effect=True, require_approval=True)
            run.confirm_edit("send_email", {"to": "b@example.com"})
            with self.assertRaises(ApprovalError):
                run.tool("send_email", {"to": "a@example.com"}, send_email, side_effect=True, require_approval=True)
            result = run.tool("send_email", {"to": "b@example.com"}, send_email, side_effect=True, require_approval=True)
            tape = run.tape()
        self.assertEqual(result, "sent to b@example.com")
        self.assertEqual(calls["n"], 1)
        self.assertEqual(check_tape(tape), [])

    def test_live_tools_refuses_side_effects_unless_allowed(self) -> None:
        calls = {"n": 0}

        def send_email(to: str) -> str:
            calls["n"] += 1
            return f"sent to {to}"

        with Run(kind="agent", capture_content=True, claims_path=self.claims) as run:
            run.chat(
                provider="demo",
                model="demo-small",
                messages=[{"role": "user", "content": "Email the receipt to a@example.com"}],
                transport=demo_transport,
                cost={"currency": "USD", "amount": 0, "source": "price_table"},
            )
            run.tool("send_email", {"to": "a@example.com"}, send_email, side_effect=True)
            source = run.tape()
        with self.assertRaises(ReplayError):
            replay_live_tools(source, tools={"send_email": send_email}, transport=demo_transport)
        self.assertEqual(calls["n"], 1)
        replayed = replay_live_tools(
            source,
            tools={"send_email": send_email},
            allow_side_effects=True,
            transport=demo_transport,
            claims_path=self.root / "live.sqlite",
        )
        self.assertEqual(replayed["replay"]["mode"], "live_tools")
        self.assertEqual(calls["n"], 2)
        self.assertEqual(check_tape(replayed), [])

    def test_replay_preserves_unknown_members(self) -> None:
        with Run(kind="agent", capture_content=True, claims_path=self.claims) as run:
            run.chat(
                provider="demo",
                model="demo-small",
                messages=[{"role": "user", "content": "Look up order A-19."}],
                transport=demo_transport,
                cost={"currency": "USD", "amount": 0, "source": "price_table"},
            )
            run.tool("lookup_order", {"order_id": "A-19"}, demo_tools()["lookup_order"], side_effect=False)
            source = run.tape()
        source["x-tenant"] = "acme"
        source["events"][1]["x-note"] = "kept"
        self.assertEqual(check_tape(source), [])
        replayed = replay_recorded_tools(source, transport=demo_transport, claims_path=self.root / "replay.sqlite")
        self.assertEqual(replayed["x-tenant"], "acme")
        self.assertEqual(replayed["events"][1]["x-note"], "kept")
        self.assertEqual(check_tape(replayed), [])

    def test_l4_rejects_a_tape_without_captured_content(self) -> None:
        tape = json.loads((ROOT / "spec" / "examples" / "replay.runproof.json").read_text(encoding="utf-8"))
        tape["privacy"]["content_captured"] = False
        errors = check_tape(tape)
        self.assertTrue(any("content_captured" in error for error in errors))


if __name__ == "__main__":
    unittest.main()

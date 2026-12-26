import json
import unittest
from pathlib import Path

from runproof.check import check_tape

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / "spec" / "examples"


def load(name: str) -> dict:
    return json.loads((EXAMPLES / name).read_text(encoding="utf-8"))


class CheckTapeTests(unittest.TestCase):
    def test_minimal_chat_is_valid(self) -> None:
        self.assertEqual(check_tape(load("minimal-chat.runproof.json")), [])

    def test_tool_timeout_is_valid(self) -> None:
        self.assertEqual(check_tape(load("tool-timeout.runproof.json")), [])

    def test_timeout_recorded_as_error_is_rejected(self) -> None:
        errors = check_tape(load("invalid-timeout-retry.runproof.json"))
        self.assertTrue(any("timeout" in error for error in errors))

    def test_replay_example_is_valid(self) -> None:
        self.assertEqual(check_tape(load("replay.runproof.json")), [])


if __name__ == "__main__":
    unittest.main()

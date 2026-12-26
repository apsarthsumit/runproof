"""CLI: python -m runproof check <tape>"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from runproof.check import check_tape


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if len(args) != 2 or args[0] != "check":
        print("usage: python -m runproof check <tape.runproof.json>", file=sys.stderr)
        return 2
    path = Path(args[1])
    try:
        tape = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"cannot read tape: {exc}", file=sys.stderr)
        return 2
    errors = check_tape(tape)
    if errors:
        for error in errors:
            print(error)
        return 1
    print(f"ok {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

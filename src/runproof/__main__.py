"""Runproof command line."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from runproof.check import check_tape
from runproof.demo import write_demo
from runproof.view import serve


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="runproof", description="Record and check AI run tapes.")
    sub = parser.add_subparsers(dest="command", required=True)

    check = sub.add_parser("check", help="Check a tape against spec 0.1.0")
    check.add_argument("tape")

    show = sub.add_parser("show", help="Print a short summary of a tape")
    show.add_argument("tape")

    demo = sub.add_parser("demo", help="Write demo tapes that need no API key")
    demo.add_argument("--out", default="runs")

    view = sub.add_parser("view", help="Open a local viewer for a folder of tapes")
    view.add_argument("--dir", default="runs")
    view.add_argument("--port", type=int, default=43127)

    args = parser.parse_args(sys.argv[1:] if argv is None else argv)

    if args.command == "check":
        return _check(Path(args.tape))
    if args.command == "show":
        return _show(Path(args.tape))
    if args.command == "demo":
        paths = write_demo(args.out)
        for path in paths:
            print(path)
        return 0
    if args.command == "view":
        serve(args.dir, port=args.port)
        return 0
    return 2


def _load(path: Path) -> dict | None:
    try:
        tape = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"cannot read tape: {exc}", file=sys.stderr)
        return None
    if not isinstance(tape, dict):
        print("tape must be a JSON object", file=sys.stderr)
        return None
    return tape


def _check(path: Path) -> int:
    tape = _load(path)
    if tape is None:
        return 2
    errors = check_tape(tape)
    if errors:
        for error in errors:
            print(error)
        return 1
    print(f"ok {path}")
    return 0


def _show(path: Path) -> int:
    tape = _load(path)
    if tape is None:
        return 2
    totals = tape.get("totals") or {}
    cost = totals.get("cost") or {}
    subject = tape.get("subject") or {}
    print(f"run {tape.get('run_id')}")
    print(f"kind {subject.get('kind')} {subject.get('name') or ''}".rstrip())
    print(f"events {len(tape.get('events') or [])}")
    print(f"model calls {totals.get('model_calls')} tool calls {totals.get('tool_calls')}")
    if cost.get("complete"):
        print(f"cost {cost.get('currency')} {cost.get('amount')}")
    else:
        print("cost incomplete")
    for event in tape.get("events") or []:
        label = event.get("type")
        status = event.get("status")
        extra = event.get("tool_name") or event.get("request_model") or ""
        print(f"{event.get('seq')}. {label} {status} {extra}".rstrip())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

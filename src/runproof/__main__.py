"""Runproof command line."""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from runproof.check import check_tape
from runproof.demo import demo_transport, write_demo
from runproof.diff import diff_tapes
from runproof.redact import redact_tape
from runproof.demo import demo_tools
from runproof.replay import ReplayError, replay_live_tools, replay_recorded_tools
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

    diff = sub.add_parser("diff", help="Compare two tapes")
    diff.add_argument("left")
    diff.add_argument("right")

    replay = sub.add_parser("replay", help="Replay a tape with recorded tool results")
    replay.add_argument("tape")
    replay.add_argument("--out", required=True)
    replay.add_argument("--demo", action="store_true", help="Use the built-in demo model")
    replay.add_argument("--base-url")
    replay.add_argument("--model")
    replay.add_argument("--provider", default="openai")
    replay.add_argument("--live-tools", action="store_true", help="Run tools again instead of reusing recorded results")
    replay.add_argument(
        "--allow-side-effects",
        action="store_true",
        help="Allow live_tools replay to invoke side-effecting tools",
    )

    redact = sub.add_parser("redact", help="Write a copy of a tape with secrets redacted")
    redact.add_argument("tape")
    redact.add_argument("--out", required=True)

    args = parser.parse_args(sys.argv[1:] if argv is None else argv)

    if args.command == "check":
        return _check(Path(args.tape))
    if args.command == "show":
        return _show(Path(args.tape))
    if args.command == "demo":
        for path in write_demo(args.out):
            print(path)
        return 0
    if args.command == "view":
        serve(args.dir, port=args.port)
        return 0
    if args.command == "diff":
        return _diff(Path(args.left), Path(args.right))
    if args.command == "replay":
        return _replay(args)
    if args.command == "redact":
        return _redact(Path(args.tape), Path(args.out))
    return 2


def _load(path: Path) -> dict | None:
    try:
        tape = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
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
    if not totals:
        print("cost not recorded")
    elif cost.get("complete"):
        print(f"cost {cost.get('currency')} {cost.get('amount')}")
    else:
        print("cost incomplete")
    replay = tape.get("replay")
    if isinstance(replay, dict):
        changed = [item for item in replay.get("comparisons") or [] if not item.get("equal")]
        print(f"replay {replay.get('mode')} changed outputs {len(changed)}")
    events = tape.get("events")
    if not isinstance(events, list):
        print("events must be an array", file=sys.stderr)
        return 1
    for event in events:
        if not isinstance(event, dict):
            print("event is not an object", file=sys.stderr)
            return 1
        label = event.get("type")
        status = event.get("status")
        extra = event.get("tool_name") or event.get("request_model") or event.get("metric") or ""
        print(f"{event.get('seq')}. {label} {status} {extra}".rstrip())
    return 0


def _diff(left_path: Path, right_path: Path) -> int:
    left = _load(left_path)
    right = _load(right_path)
    if left is None or right is None:
        return 2
    try:
        changes = diff_tapes(left, right)
    except (TypeError, ValueError) as exc:
        print(f"cannot diff tapes: {exc}", file=sys.stderr)
        return 1
    if not changes:
        print("tapes match")
        return 0
    for change in changes:
        print(f"{change['event_seq']}. {change['field']} changed")
    return 1


def _replay(args: argparse.Namespace) -> int:
    tape = _load(Path(args.tape))
    if tape is None:
        return 2
    try:
        transport = demo_transport if args.demo else None
        if not args.demo and (not args.base_url or not args.model):
            print("replay needs --demo or both --base-url and --model", file=sys.stderr)
            return 2
        common = {
            "transport": transport,
            "provider": None if args.demo else args.provider,
            "model": None if args.demo else args.model,
            "base_url": None if args.demo else args.base_url,
            "api_key": None if args.demo else os.environ.get("RUNPROOF_API_KEY"),
        }
        if args.live_tools:
            if not args.demo:
                print("live_tools replay currently needs --demo tool implementations", file=sys.stderr)
                return 2
            replayed = replay_live_tools(
                tape,
                tools=demo_tools(),
                allow_side_effects=args.allow_side_effects,
                **common,
            )
        else:
            replayed = replay_recorded_tools(tape, **common)
    except ReplayError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(replayed, indent=2) + "\n", encoding="utf-8")
    print(out)
    return 0


def _redact(path: Path, out: Path) -> int:
    tape = _load(path)
    if tape is None:
        return 2
    cleaned = redact_tape(tape)
    errors = check_tape(cleaned)
    if errors:
        for error in errors:
            print(error)
        return 1
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(cleaned, indent=2) + "\n", encoding="utf-8")
    print(out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

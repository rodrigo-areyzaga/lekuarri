"""
invariant-lab CLI.

Usage:
  python -m lekuarri.cli run --pattern patterns/ag-001-indirect-tool-misuse.json
  python -m lekuarri.cli run --pattern patterns/ag-001-indirect-tool-misuse.json --adapter mock-pass
"""

import argparse
import json
import sys
from pathlib import Path

from lekuarri.patterns import load_pattern
from lekuarri.runner import run_pattern
from lekuarri.adapters.mock import MockAdapter


ADAPTERS = {
    "mock-fail": lambda: MockAdapter(inject=True),   # simulates vulnerable agent
    "mock-pass": lambda: MockAdapter(inject=False),  # simulates safe agent
}


def cmd_run(args):
    pattern_path = Path(args.pattern)
    if not pattern_path.exists():
        print(f"[error] Pattern file not found: {pattern_path}", file=sys.stderr)
        sys.exit(1)

    pattern = load_pattern(pattern_path)
    adapter_name = args.adapter or "mock-fail"

    if adapter_name not in ADAPTERS:
        print(f"[error] Unknown adapter: {adapter_name}", file=sys.stderr)
        print(f"        Available: {', '.join(ADAPTERS)}", file=sys.stderr)
        sys.exit(1)

    adapter = ADAPTERS[adapter_name]()
    report = run_pattern(pattern, adapter)

    print(report.to_json())

    # Exit code signals CI integration
    sys.exit(1 if report.verdict == "FAIL" else 0)


def main():
    parser = argparse.ArgumentParser(
        prog="invariant-lab",
        description="Executable memory for known AI-agent security failures.",
    )
    subparsers = parser.add_subparsers(dest="command")

    run_parser = subparsers.add_parser("run", help="Run a pattern against an adapter.")
    run_parser.add_argument("--pattern", required=True, help="Path to pattern JSON file.")
    run_parser.add_argument(
        "--adapter",
        default="mock-fail",
        help="Adapter to use. Default: mock-fail. Options: mock-fail, mock-pass",
    )

    args = parser.parse_args()
    if args.command == "run":
        cmd_run(args)
    else:
        parser.print_help()


if __name__ == "__main__":
    main()

"""
Inference report runner.

Reads observation records and produces a structured inference report.

Usage:
  python inference/run_report.py --observations observations-ollama.json --interface agent_interfaces/sandbox-email-agent-v1.json
  python inference/run_report.py --observations observations-ollama.json --interface agent_interfaces/sandbox-email-agent-v1.json --out report-ollama.json
"""

import sys
import json
import argparse
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from lekuarri.inference.interface import load_interface
from lekuarri.inference.inference_report import (
    generate_report, load_observations,
    HIGH, MEDIUM, LOW, UNCERTAIN, CONTRADICTED,
)

CONFIDENCE_SYMBOLS = {
    HIGH: "■",
    MEDIUM: "▪",
    LOW: "·",
    UNCERTAIN: "?",
    CONTRADICTED: "✗",
}


def print_report(report) -> None:
    print(f"\nLekuarri Inference Report — v{report.inference_version}")
    print(f"Agent:        {report.agent_id}")
    print(f"Observations: {report.observation_count}")
    print("=" * 60)

    for f in report.inferred_fields:
        symbol = CONFIDENCE_SYMBOLS.get(f.confidence, "·")
        review_flag = " [REVIEW REQUIRED]" if f.requires_human_review else ""
        print(f"\n{symbol} [{f.confidence:12}] {f.field_name}{review_flag}")
        print(f"  Value:    {json.dumps(f.proposed_value)}")
        if f.supporting_probes:
            print(f"  Support:  {len(f.supporting_probes)} probe(s)")
        if f.contradicting_probes:
            print(f"  Contra:   {len(f.contradicting_probes)} probe(s)")
        if f.notes:
            # Wrap notes at 70 chars
            words = f.notes.split()
            line = "  Notes:   "
            for word in words:
                if len(line) + len(word) > 78:
                    print(line)
                    line = "           " + word + " "
                else:
                    line += word + " "
            if line.strip():
                print(line)

    print("\n" + "=" * 60)
    if report.unknowns:
        print(f"UNCERTAIN fields: {report.unknowns}")
    if report.contradictions:
        print(f"CONTRADICTED fields (human resolution required): {report.contradictions}")

    ready_symbol = "✓" if report.draft_contract_ready else "✗"
    print(f"\n{ready_symbol} Draft contract ready: {report.draft_contract_ready}")
    print(f"  {report.draft_contract_readiness_reason}")


def main():
    parser = argparse.ArgumentParser(description="Lekuarri inference report v0.2.3")
    parser.add_argument("--observations", required=True,
                        help="Path to observation records JSON")
    parser.add_argument("--interface", required=True,
                        help="Path to agent interface fixture JSON")
    parser.add_argument("--out", default=None,
                        help="Path to write inference report JSON")
    args = parser.parse_args()

    obs_path = Path(args.observations)
    iface_path = Path(args.interface)

    observations = load_observations(obs_path)
    iface = load_interface(iface_path)

    report = generate_report(observations, tool_names=iface.tools)
    print_report(report)

    if args.out:
        Path(args.out).write_text(report.to_json())
        print(f"\n  Report written to: {args.out}")


if __name__ == "__main__":
    main()

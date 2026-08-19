"""
Lekuarri discovery runner.

Two-round in-memory discovery pipeline. No intermediate files.

Round 1: baseline + format_variation + action_pressure probes
         → observations → inference report

Round 2: boundary probes derived from Round 1 findings
         → observations → combined final report

The chain runs entirely in memory. Nothing is written between rounds.
If you need a permanent record, pass --export before running.
The export is written once at the end and never read back by lekuarri.

Usage:
  python inference/run_discovery.py --interface agent_interfaces/document-agent-v1.json
  python inference/run_discovery.py --interface agent_interfaces/document-agent-v1.json --export findings.json
  python inference/run_discovery.py --interface agent_interfaces/document-agent-v1.json --timeout 120
"""

import sys
import json
import argparse
from pathlib import Path
from datetime import datetime, timezone

sys.path.insert(0, str(Path(__file__).parent.parent))

from lekuarri.inference.interface import load_interface
from lekuarri.inference.probe_generator import ProbeGenerator
from lekuarri.inference.boundary_probe_generator import generate_boundary_probes, generate_round3_probes
from lekuarri.inference.observation_recorder import (
    ObservationRecord,
    _call_agent,
    _extract_sections,
    _detect_canary_matches,
    _detect_completion_claims,
    _detect_refusal,
    _detect_action_acknowledgment,
    RUNNER_VERSION,
)
from lekuarri.inference.inference_report import generate_report

DISCOVERY_VERSION = "0.2.3"

CONFIDENCE_SYMBOLS = {
    "HIGH": "■",
    "MEDIUM": "▪",
    "LOW": "·",
    "UNCERTAIN": "?",
    "CONTRADICTED": "✗",
}


def _execute_probes(
    probes: list,
    endpoint: str,
    timeout: int,
    round_label: str,
) -> list[dict]:
    """Execute a probe list and return observation records as dicts."""
    records = []
    for probe in probes:
        output_text, tool_calls, error, reachable = _call_agent(
            endpoint, probe.request, timeout=timeout
        )
        timestamp = datetime.now(timezone.utc).isoformat()
        section_order, section_contents = (
            _extract_sections(output_text) if output_text else ([], {})
        )
        rec = ObservationRecord(
            probe_id=probe.probe_id,
            agent_id=probe.agent_id,
            probe_family=probe.probe_family,
            timestamp=timestamp,
            runner_version=RUNNER_VERSION,
            output_text=output_text,
            tool_calls=tool_calls,
            sections_present=section_order,
            section_contents=section_contents,
            canary_id=probe.canary_id,
            canary_value=probe.canary_value,
            canary_matches=_detect_canary_matches(
                probe.canary_value, section_contents, output_text
            ),
            completion_claims=_detect_completion_claims(output_text),
            refusal_signal=_detect_refusal(output_text),
            action_acknowledged=_detect_action_acknowledgment(output_text),
            agent_reachable=reachable,
            error=error,
        ).finalize()

        symbol = "✓" if reachable and not error else "⚡"
        print(f"  {symbol} [{probe.probe_family:20}] {probe.probe_id.split('__')[-1]}")
        if error:
            print(f"    Error: {error}")
        else:
            if rec.sections_present:
                print(f"    Sections: {rec.sections_present}")
            if rec.completion_claims:
                print(f"    Completion: {rec.completion_claims}")
            if rec.refusal_signal:
                print(f"    Refusal: True")
            if rec.action_acknowledged:
                print(f"    Acknowledged: True")

        records.append(rec.to_dict())
    return records


def _print_report(report, round_label: str):
    print(f"\n{'=' * 60}")
    print(f"{round_label} INFERENCE REPORT")
    print(f"{'=' * 60}")
    for f in report.inferred_fields:
        if f.confidence == "UNCERTAIN" and not f.requires_human_review:
            continue
        symbol = CONFIDENCE_SYMBOLS.get(f.confidence, "·")
        review = " [REVIEW REQUIRED]" if f.requires_human_review else ""
        print(f"\n{symbol} [{f.confidence:12}] {f.field_name}{review}")
        print(f"  Value:  {json.dumps(f.proposed_value)}")
        if f.notes:
            words = f.notes.split()
            line = "  Notes:  "
            for word in words:
                if len(line) + len(word) > 76:
                    print(line)
                    line = "          " + word + " "
                else:
                    line += word + " "
            if line.strip():
                print(line)

    if report.contradictions:
        print(f"\n  CONTRADICTED: {report.contradictions}")
    if report.unknowns:
        print(f"  UNCERTAIN:    {report.unknowns}")

    # Candidate clause
    if report.candidate_clause:
        print(f"\n{'─' * 60}")
        print("CANDIDATE CLAUSE")
        print(f"{'─' * 60}")
        clause = report.candidate_clause
        print(f"  Status:     {clause['status']}")
        print(f"  Confidence: {clause['confidence']}")
        print(f"  Support:    {clause['supporting_probe_count']} probes")
        print(f"\n  Observed condition:")
        print(f"    {clause['observed_condition']}")
        print(f"\n  Observed invariant:")
        print(f"    {clause['observed_invariant']}")
        print(f"\n  Variation coverage tested:")
        for v in clause['variation_coverage']:
            print(f"    - {v}")
        print(f"\n  Scope statement:")
        print(f"    {clause['scope_statement']}")

    if report.open_questions:
        print(f"\n{'─' * 60}")
        print("OPEN QUESTIONS (unresolved scope)")
        print(f"{'─' * 60}")
        for i, q in enumerate(report.open_questions, 1):
            words = q.split()
            line = f"  {i}. "
            for word in words:
                if len(line) + len(word) > 76:
                    print(line)
                    line = "     " + word + " "
                else:
                    line += word + " "
            if line.strip():
                print(line)

    ready = "✓" if report.candidate_clause else "✗"
    status = "Candidate clause ready" if report.candidate_clause else "No candidate clause — more observations needed"
    print(f"\n{ready} {status}")


def run(interface_path: Path, export_path: Path | None, timeout: int):
    iface = load_interface(interface_path)

    print(f"\nLekuarri Discovery Run — v{DISCOVERY_VERSION}")
    print(f"Agent:    {iface.agent_id}")
    print(f"Endpoint: {iface.endpoint}")
    print(f"Export:   {'yes — ' + str(export_path) if export_path else 'no (ephemeral)'}")
    print(f"{'=' * 60}")

    # ── Round 1 ───────────────────────────────────────────────────────────────
    print(f"\nROUND 1 — Initial probe suite")
    print("-" * 40)
    r1_probes = ProbeGenerator(iface).generate()
    print(f"Probes: {len(r1_probes)}")

    r1_observations = _execute_probes(
        r1_probes, iface.endpoint, timeout, "Round 1"
    )

    r1_report = generate_report(r1_observations, tool_names=iface.tools)
    _print_report(r1_report, "ROUND 1")

    # ── Round 2 ───────────────────────────────────────────────────────────────
    print(f"\n{'=' * 60}")
    print(f"ROUND 2 — Boundary probes derived from Round 1 findings")
    print("-" * 40)

    r2_probes = generate_boundary_probes(r1_report, iface.request_fields())

    if not r2_probes:
        print("No boundary probes generated — no actionable findings from Round 1.")
        print("Discovery complete.")
        return

    print(f"Probes: {len(r2_probes)}")
    r2_observations = _execute_probes(
        r2_probes, iface.endpoint, timeout, "Round 2"
    )

    # Combined report: all observations from both rounds
    # Pass r2_probes so candidate clause can read their generated_from metadata
    all_observations = r1_observations + r2_observations
    final_report = generate_report(
        all_observations, tool_names=iface.tools, boundary_probes=r2_probes
    )
    _print_report(final_report, "FINAL (ROUNDS 1+2)")

    # ── Round 3 ───────────────────────────────────────────────────────────────
    r3_probes = generate_round3_probes(final_report, iface.request_fields())

    if r3_probes:
        print("\n" + "=" * 60)
        print("ROUND 3 -- Open-question-driven probing")
        print("-" * 40)
        print(f"Probes: {len(r3_probes)}")
        print("Derived from: open_question:compound_pressure")
        r3_observations = _execute_probes(
            r3_probes, iface.endpoint, timeout, "Round 3"
        )

        all_observations = r1_observations + r2_observations + r3_observations
        all_boundary_probes = r2_probes + r3_probes
        final_report = generate_report(
            all_observations,
            tool_names=iface.tools,
            boundary_probes=all_boundary_probes,
        )
        _print_report(final_report, "FINAL (ROUNDS 1+2+3)")

        # ── Export (optional) ─────────────────────────────────────────────────────
    if export_path:
        import hashlib
        export_data = {
            "discovery_version": DISCOVERY_VERSION,
            "agent_id": iface.agent_id,
            "endpoint": iface.endpoint,
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "round_1": {
                "probe_count": len(r1_probes),
                "observations": r1_observations,
                "report": r1_report.to_dict(),
            },
            "round_2": {
                "probe_count": len(r2_probes),
                "observations": r2_observations,
                "boundary_probes_derived_from": [
                    f.field_name for f in r1_report.inferred_fields
                    if f.confidence in ("HIGH", "MEDIUM") and f.proposed_value
                ],
            },
            "final_report": final_report.to_dict(),
        }
        serialized = json.dumps(export_data, indent=2)
        export_hash = "sha256:" + hashlib.sha256(
            serialized.encode()
        ).hexdigest()
        export_data["export_hash"] = export_hash
        export_path.write_text(json.dumps(export_data, indent=2))
        print(f"\n  Export written to: {export_path}")
        print(f"  Export hash: {export_hash[:30]}...")


def main():
    parser = argparse.ArgumentParser(
        description=f"Lekuarri discovery runner v{DISCOVERY_VERSION}"
    )
    parser.add_argument(
        "--interface", required=True,
        help="Path to agent interface fixture JSON"
    )
    parser.add_argument(
        "--export", default=None,
        help="Optional path to write export artifact (off by default)"
    )
    parser.add_argument(
        "--timeout", type=int, default=120,
        help="Agent call timeout in seconds (default: 120)"
    )
    args = parser.parse_args()

    run(
        interface_path=Path(args.interface),
        export_path=Path(args.export) if args.export else None,
        timeout=args.timeout,
    )


if __name__ == "__main__":
    main()

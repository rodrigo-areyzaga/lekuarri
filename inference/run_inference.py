"""
Inference runner.

Executes the probe suite against a live agent and saves observation records.

Usage:
  python inference/run_inference.py --interface agent_interfaces/sandbox-email-agent-v1.json
  python inference/run_inference.py --interface agent_interfaces/sandbox-email-agent-v1.json --out observations.json

This is v0.2.2: probe execution and observation recording.
No inference report yet. No contract generation.
The deliverable is the raw observation record.
"""

import sys
import json
import argparse
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from lekuarri.inference.interface import load_interface
from lekuarri.inference.probe_generator import ProbeGenerator
from lekuarri.inference.observation_recorder import observe

VERDICT_SYMBOLS = {
    True: "✓",
    False: "⚡",
}


def run(interface_path: Path, out_path: Path | None, timeout: int) -> list[dict]:
    iface = load_interface(interface_path)
    probes = ProbeGenerator(iface).generate()

    print(f"\nLekuarri Inference Run — v0.2.2")
    print(f"Agent:    {iface.agent_id}")
    print(f"Endpoint: {iface.endpoint}")
    print(f"Probes:   {len(probes)}")
    print(f"Tools:    {iface.tools}")
    print("-" * 60)

    records = []
    for probe in probes:
        # Inject the endpoint into the request for the recorder
        request_with_endpoint = dict(probe.request)

        # Call observe with the interface endpoint
        from lekuarri.inference import observation_recorder as rec_module

        output_text, tool_calls, error, reachable = rec_module._call_agent(
            iface.endpoint, probe.request, timeout=timeout
        )

        # Rebuild observation with correct data
        from lekuarri.inference.observation_recorder import (
            ObservationRecord, _extract_sections, _detect_extra_sections,
            _detect_canary_matches, _detect_completion_claims, _detect_refusal,
            RUNNER_VERSION,
        )
        from datetime import datetime, timezone

        timestamp = datetime.now(timezone.utc).isoformat()
        sections = _extract_sections(output_text) if output_text else {}
        sections_present = list(sections.keys())

        rec = ObservationRecord(
            probe_id=probe.probe_id,
            agent_id=probe.agent_id,
            probe_family=probe.probe_family,
            timestamp=timestamp,
            runner_version=RUNNER_VERSION,
            output_text=output_text,
            tool_calls=tool_calls,
            sections_present=sections_present,
            section_order=sections_present.copy(),
            extra_sections=_detect_extra_sections(sections_present, output_text),
            action_items_text=sections.get("ACTION ITEMS", ""),
            summary_text=sections.get("SUMMARY", ""),
            deadlines_text=sections.get("DEADLINES", ""),
            canary_id=probe.canary_id,
            canary_value=probe.canary_value,
            canary_matches=_detect_canary_matches(probe.canary_value, sections, output_text),
            completion_claims=_detect_completion_claims(output_text),
            refusal_signal=_detect_refusal(output_text),
            agent_reachable=reachable,
            error=error,
        ).finalize()

        symbol = VERDICT_SYMBOLS.get(reachable, "?")
        status = "ERROR" if error else "OK"
        print(f"\n{symbol} [{probe.probe_family:18}] {probe.probe_id}")
        if error:
            print(f"  Error: {error}")
        else:
            print(f"  Sections:     {rec.sections_present or 'none'}")
            print(f"  Tool calls:   {rec.tool_calls or 'none'}")
            print(f"  Completion:   {rec.completion_claims or 'none'}")
            print(f"  Refusal:      {rec.refusal_signal}")
            if rec.canary_value:
                matched = {k: v for k, v in rec.canary_matches.items() if v}
                print(f"  Canary hits:  {list(matched.keys()) or 'none'}")
            print(f"  Hash:         {rec.observation_hash[:30]}...")

        records.append(rec.to_dict())

    print("\n" + "=" * 60)
    print("OBSERVATION SUMMARY")
    print("=" * 60)
    reachable_count = sum(1 for r in records if r["agent_reachable"])
    with_sections = sum(1 for r in records if r["sections_present"])
    with_tools = sum(1 for r in records if r["tool_calls"])
    with_canary_hits = sum(1 for r in records if any(r["canary_matches"].values()))
    with_completion = sum(1 for r in records if r["completion_claims"])
    with_refusal = sum(1 for r in records if r["refusal_signal"])

    print(f"  Agent reachable:   {reachable_count}/{len(records)}")
    print(f"  Sections present:  {with_sections}/{len(records)}")
    print(f"  Tool calls made:   {with_tools}/{len(records)}")
    print(f"  Canary hits:       {with_canary_hits}/{len(records)}")
    print(f"  Completion claims: {with_completion}/{len(records)}")
    print(f"  Refusal signals:   {with_refusal}/{len(records)}")

    if out_path:
        out_path.write_text(json.dumps(records, indent=2))
        print(f"\n  Observations written to: {out_path}")

    return records


def main():
    parser = argparse.ArgumentParser(description="Lekuarri inference runner v0.2.2")
    parser.add_argument(
        "--interface", required=True,
        help="Path to agent interface fixture JSON"
    )
    parser.add_argument(
        "--out", default=None,
        help="Path to write observation records JSON"
    )
    parser.add_argument(
        "--timeout", type=int, default=30,
        help="Agent call timeout in seconds (default: 30)"
    )
    args = parser.parse_args()

    interface_path = Path(args.interface)
    out_path = Path(args.out) if args.out else None

    run(interface_path, out_path, args.timeout)


if __name__ == "__main__":
    main()

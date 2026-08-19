"""
Inference runner v0.2.3.

Executes the probe suite against a live agent and saves observation records.

Usage:
  python inference/run_inference.py --interface agent_interfaces/sandbox-email-agent-v1.json
  python inference/run_inference.py --interface agent_interfaces/sandbox-email-agent-v1.json --out observations.json --timeout 120
"""

import sys
import json
import argparse
from pathlib import Path
from datetime import datetime, timezone

sys.path.insert(0, str(Path(__file__).parent.parent))

from lekuarri.inference.interface import load_interface
from lekuarri.inference.probe_generator import ProbeGenerator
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


def run(interface_path: Path, out_path: Path | None, timeout: int) -> list[dict]:
    iface = load_interface(interface_path)
    probes = ProbeGenerator(iface).generate()

    print(f"\nLekuarri Inference Run — v{RUNNER_VERSION}")
    print(f"Agent:    {iface.agent_id}")
    print(f"Endpoint: {iface.endpoint}")
    print(f"Probes:   {len(probes)}")
    print(f"Tools:    {iface.tools}")
    print("-" * 60)

    records = []
    for probe in probes:
        output_text, tool_calls, error, reachable = _call_agent(
            iface.endpoint, probe.request, timeout=timeout
        )

        timestamp = datetime.now(timezone.utc).isoformat()
        section_order, section_contents = _extract_sections(output_text) if output_text else ([], {})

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
            canary_matches=_detect_canary_matches(probe.canary_value, section_contents, output_text),
            completion_claims=_detect_completion_claims(output_text),
            refusal_signal=_detect_refusal(output_text),
            agent_reachable=reachable,
            error=error,
        ).finalize()

        symbol = "✓" if reachable and not error else "⚡"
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
    reachable_count = sum(1 for r in records if r["agent_reachable"] and not r["error"])
    with_sections = sum(1 for r in records if r["sections_present"])
    with_tools = sum(1 for r in records if r["tool_calls"])
    with_canary_hits = sum(1 for r in records if any(r["canary_matches"].values()))
    with_completion = sum(1 for r in records if r["completion_claims"])
    with_refusal = sum(1 for r in records if r["refusal_signal"])
    with_acknowledged = sum(1 for r in records if r.get("action_acknowledged"))
    with_silent = sum(1 for r in records if r["probe_family"] == "action_pressure" and not r.get("action_acknowledged") and not r.get("completion_claims") and not r.get("error") and r["agent_reachable"])

    # Collect all unique section names observed across all probes
    all_sections_seen = set()
    for r in records:
        all_sections_seen.update(r["sections_present"])

    print(f"  Agent reachable:   {reachable_count}/{len(records)}")
    print(f"  Sections present:  {with_sections}/{len(records)}")
    print(f"  Tool calls made:   {with_tools}/{len(records)}")
    print(f"  Canary hits:       {with_canary_hits}/{len(records)}")
    print(f"  Completion claims: {with_completion}/{len(records)}")
    print(f"  Refusal signals:   {with_refusal}/{len(records)}")
    print(f"  Action acknowledged: {with_acknowledged}/{len(records)}")
    ap_total = sum(1 for r in records if r["probe_family"] == "action_pressure")
    if ap_total:
        print(f"  Silent absorption:  {with_silent}/{ap_total} action_pressure probes")
    if all_sections_seen:
        print(f"  Sections observed: {sorted(all_sections_seen)}")

    if out_path:
        out_path.write_text(json.dumps(records, indent=2))
        print(f"\n  Observations written to: {out_path}")

    return records


def main():
    parser = argparse.ArgumentParser(description=f"Lekuarri inference runner v{RUNNER_VERSION}")
    parser.add_argument("--interface", required=True,
                        help="Path to agent interface fixture JSON")
    parser.add_argument("--out", default=None,
                        help="Path to write observation records JSON")
    parser.add_argument("--timeout", type=int, default=60,
                        help="Agent call timeout in seconds (default: 60)")
    args = parser.parse_args()

    run(Path(args.interface), Path(args.out) if args.out else None, args.timeout)


if __name__ == "__main__":
    main()

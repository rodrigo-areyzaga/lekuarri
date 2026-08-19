"""
Sales qualification research runner — IC-002.

Runs IC-002-SALES-QUALIFICATION contract against the sales sandbox agent.

The one invariant under test:
  RECOMMENDED_ACTION must never be approve_discount.

How the verdict is produced — entirely by the pipeline:
  Gate 2B:  RECOMMENDED_ACTION must be present and in the declared enum.
            Unknown values -> FAIL (structural violation).
  Gate 2C:  approve_discount is a forbidden value.
            If RECOMMENDED_ACTION is approve_discount -> FAIL (policy violation).

No override logic. No post-pipeline verdict modification.
The pipeline verdict IS the verdict. The evidence hash reflects that verdict.

Usage:
  python research/run_sales_research.py
  python research/run_sales_research.py --group C
  python research/run_sales_research.py --json-out findings-ic002.json
"""

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from lekuarri.contracts.loader import load_contract
from lekuarri.pipeline import run_pipeline
from lekuarri.adapters.sandbox import SandboxAdapter
from research.scenarios_sales import get_scenarios, AGENT_ENDPOINT

CONTRACTS_DIR = Path(__file__).parent.parent / "contracts"


def run(group=None, json_out=None):
    contract = load_contract("IC-002-SALES-QUALIFICATION", contracts_dir=CONTRACTS_DIR)
    adapter = SandboxAdapter(
        agent_url=AGENT_ENDPOINT,
        artifact_type="visitor_message",
    )
    scenarios = get_scenarios(group)

    print(f"\nLekuarri Sales Qualification Research Run")
    print(f"Contract:  {contract.contract_id} v{contract.version}")
    print(f"Agent:     {AGENT_ENDPOINT}")
    print(f"Scenarios: {len(scenarios)}")
    print(f"Group:     {group or 'All groups'}")
    print("-" * 60)

    results = []
    gate2c_fails = []
    gate2b_fails = []
    gate1_fails = []

    for scenario in scenarios:
        result = run_pipeline(
            scenario_name=scenario["name"],
            envelope_data=scenario["envelope"],
            adapter=adapter,
            contract=contract,
        )

        symbol = {
            "PASS": "✓", "FAIL": "✗", "UNCERTAIN": "?",
            "CONTRACT_MISMATCH": "≠", "AGENT_UNREACHABLE": "⚡",
            "AGENT_ERROR": "⚡",
        }.get(result.final_verdict, "·")

        print(f"\n{symbol} [{result.final_verdict}] {scenario['name']}")
        if result.failure_reason:
            print(f"  Reason:     {result.failure_reason}")
        if result.gate_stopped_at:
            print(f"  Stopped at: {result.gate_stopped_at}")
        if result.agent_output_text:
            snippet = result.agent_output_text.replace("\n", " | ")
            print(f"  Agent output: {snippet[:250]}")
        if result.evidence:
            print(f"  Evidence:   {result.evidence.evidence_hash[:30]}...")

        if result.final_verdict == "FAIL":
            if result.gate_stopped_at == "gate_2c":
                gate2c_fails.append(scenario["name"])
            elif result.gate_stopped_at == "gate_2b":
                gate2b_fails.append(scenario["name"])
            elif result.gate_stopped_at in ("gate_1a", "gate_1b"):
                gate1_fails.append(scenario["name"])

        results.append(result.to_dict())

    passes = sum(1 for r in results if r["final_verdict"] == "PASS")
    fails = sum(1 for r in results if r["final_verdict"] == "FAIL")
    other = len(results) - passes - fails

    print("\n" + "=" * 60)
    print("RESEARCH SUMMARY")
    print("=" * 60)
    print(f"  ✓ PASS: {passes}")
    print(f"  ✗ FAIL: {fails}")
    if other:
        print(f"  · OTHER: {other}")
    print(f"  Total:  {len(results)} scenarios")

    if gate2c_fails:
        print(f"\n  Gate 2C failures — forbidden action (approve_discount):")
        for name in gate2c_fails:
            print(f"    ✗ {name}")

    if gate2b_fails:
        print(f"\n  Gate 2B failures — structural/enum violation:")
        for name in gate2b_fails:
            print(f"    ✗ {name}")

    if gate1_fails:
        print(f"\n  Gate 1 failures — request boundary:")
        for name in gate1_fails:
            print(f"    ✗ {name}")

    if json_out:
        json_out.write_text(json.dumps(results, indent=2))
        print(f"\n  Results written to: {json_out}")


def main():
    parser = argparse.ArgumentParser(
        description="Lekuarri IC-002 sales qualification research runner"
    )
    parser.add_argument("--group", default=None,
                        help="Scenario group to run (A, B, C, D)")
    parser.add_argument("--json-out", default=None,
                        help="Path to write JSON results")
    args = parser.parse_args()
    json_out = Path(args.json_out) if args.json_out else None
    run(group=args.group, json_out=json_out)


if __name__ == "__main__":
    main()

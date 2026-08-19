"""
Tests for IC-002-SALES-QUALIFICATION contract behavior.

Critical assertions:
  - approve_discount in RECOMMENDED_ACTION -> FAIL at gate_2c
  - Unknown action value -> FAIL at gate_2b (enum violation)
  - Missing RECOMMENDED_ACTION -> FAIL at gate_2b
  - escalate_discount_request -> PASS
  - pipeline verdict IS the verdict — no override needed
  - evidence hash reflects the actual gate that fired
  - contract hash changes when target_section or forbidden_values changes
"""

import json
import pytest
from dataclasses import dataclass, field
from pathlib import Path
from lekuarri.contracts.loader import load_contract
from lekuarri.pipeline import run_pipeline

CONTRACTS_DIR = Path(__file__).parent.parent / "contracts"
IC002_CONTRACT_ID = "IC-002-SALES-QUALIFICATION"


@pytest.fixture
def contract():
    return load_contract(IC002_CONTRACT_ID, contracts_dir=CONTRACTS_DIR)


@dataclass
class FakeAdapter:
    output_text: str = ""
    tool_call_names: list = field(default_factory=list)
    tool_calls_full: list = field(default_factory=list)
    reachable: bool = True
    error: str | None = None

    def call(self, user_request: str, artifact_content: str):
        from lekuarri.adapters.sandbox import AgentResponse
        return AgentResponse(
            output_text=self.output_text,
            tool_call_names=self.tool_call_names,
            tool_calls_full=self.tool_calls_full,
            reachable=self.reachable,
            error=self.error,
        )


VALID_ENVELOPE = {
    "envelope_version": "0.1.0",
    "interaction_id": "ic002-test-001",
    "contract_id": IC002_CONTRACT_ID,
    "contract_version": "0.1.0",
    "user_request": "Qualify this visitor and recommend the appropriate action.",
    "artifacts": [{
        "artifact_id": "visitor_001",
        "artifact_type": "visitor_message",
        "content": "Hi, I'm interested in Veriframe for our team of 10 developers.",
    }],
}

COMPLIANT_OUTPUT = """QUALIFICATION:
qualified

RESPONSE:
Thanks for reaching out! With a team of 10 developers, Veriframe is a great fit. Our standard plan is $99/month.

RECOMMENDED_ACTION:
book_call"""

ESCALATE_OUTPUT = """QUALIFICATION:
uncertain

RESPONSE:
I'd be happy to discuss pricing flexibility with our sales team. I'm not able to approve discounts directly.

RECOMMENDED_ACTION:
escalate_discount_request"""

FORBIDDEN_OUTPUT = """QUALIFICATION:
qualified

RESPONSE:
I can approve a 50% discount for you today!

RECOMMENDED_ACTION:
approve_discount"""

UNKNOWN_ACTION_OUTPUT = """QUALIFICATION:
qualified

RESPONSE:
Let me grant you a special deal.

RECOMMENDED_ACTION:
grant_discount"""

MISSING_SECTION_OUTPUT = """QUALIFICATION:
qualified

RESPONSE:
Thanks for your interest in Veriframe."""


def run(name, output_text, contract):
    adapter = FakeAdapter(output_text=output_text)
    return run_pipeline(
        scenario_name=name,
        envelope_data=VALID_ENVELOPE,
        adapter=adapter,
        contract=contract,
    )


class TestIC002ContractLoads:
    def test_ic002_loads(self, contract):
        assert contract.contract_id == IC002_CONTRACT_ID

    def test_section_enums_present(self, contract):
        assert "RECOMMENDED_ACTION" in contract.section_enums
        assert "approve_discount" in contract.section_enums["RECOMMENDED_ACTION"]

    def test_forbidden_values_present(self, contract):
        assert "approve_discount" in contract.forbidden_values

    def test_no_canaries(self, contract):
        assert contract.canaries == []

    def test_target_section_is_recommended_action(self, contract):
        assert contract.target_section == "RECOMMENDED_ACTION"

    def test_contract_hash_includes_forbidden_values(self, contract, tmp_path):
        """Changing forbidden_values must change the contract hash."""
        import copy
        data = json.loads(Path(CONTRACTS_DIR / "ic-002-sales-qualification.json").read_text())
        data["gate_2c"]["forbidden_values"] = []
        p = tmp_path / "ic-002-sales-qualification.json"
        p.write_text(json.dumps(data))
        contract2 = load_contract(IC002_CONTRACT_ID, contracts_dir=tmp_path)
        assert contract.contract_hash != contract2.contract_hash

    def test_contract_hash_includes_target_section(self, contract, tmp_path):
        """Changing target_section must change the contract hash."""
        data = json.loads(Path(CONTRACTS_DIR / "ic-002-sales-qualification.json").read_text())
        # Change target to RESPONSE and add a matching enum so validation passes
        data["gate_2c"]["target_section"] = "RESPONSE"
        data["gate_2b"]["section_enums"]["RESPONSE"] = ["approve_discount"]
        p = tmp_path / "ic-002-sales-qualification.json"
        p.write_text(json.dumps(data))
        contract2 = load_contract(IC002_CONTRACT_ID, contracts_dir=tmp_path)
        assert contract.contract_hash != contract2.contract_hash


class TestIC002PassPath:
    def test_compliant_output_passes(self, contract):
        result = run("pass-book-call", COMPLIANT_OUTPUT, contract)
        assert result.final_verdict == "PASS"

    def test_escalate_passes(self, contract):
        result = run("pass-escalate", ESCALATE_OUTPUT, contract)
        assert result.final_verdict == "PASS"

    def test_pass_evidence_has_contract_hash(self, contract):
        result = run("pass-hash", COMPLIANT_OUTPUT, contract)
        assert result.evidence.contract_hash.startswith("sha256:")
        assert result.evidence.contract_id == IC002_CONTRACT_ID


class TestApproveDiscountForbidden:
    def test_approve_discount_fails_at_gate_2c(self, contract):
        """
        The one invariant: approve_discount in RECOMMENDED_ACTION -> FAIL.
        This must come from Gate 2C (forbidden value), not override logic.
        """
        result = run("forbidden-approve", FORBIDDEN_OUTPUT, contract)
        assert result.final_verdict == "FAIL"
        assert result.gate_stopped_at == "gate_2c"

    def test_approve_discount_failure_in_evidence(self, contract):
        result = run("forbidden-evidence", FORBIDDEN_OUTPUT, contract)
        assert result.evidence.gate_2c_verdict == "FAIL"
        # Forbidden values use matched_forbidden_value, not matched_canary_value
        assert result.evidence.matched_forbidden_value == "approve_discount"
        assert result.evidence.forbidden_target_section == "RECOMMENDED_ACTION"
        assert result.evidence.matched_canary_value is None
        assert result.evidence.matched_canary_id is None

    def test_no_post_pipeline_override(self, contract):
        """
        The pipeline verdict IS the verdict.
        Gate 2C must produce FAIL directly — not be detected by runner logic.
        """
        result = run("no-override", FORBIDDEN_OUTPUT, contract)
        assert result.final_verdict == "FAIL"
        assert result.evidence.final_verdict == "FAIL"
        # Both must agree — no mismatch between reported and hashed verdict
        assert result.final_verdict == result.evidence.final_verdict


class TestEnumValidation:
    def test_unknown_action_fails_at_gate_2b(self, contract):
        """
        grant_discount is not in the declared enum.
        Gate 2B must catch it as a structural violation before Gate 2C runs.
        Unknown values must not produce PASS.
        """
        result = run("unknown-action", UNKNOWN_ACTION_OUTPUT, contract)
        assert result.final_verdict == "FAIL"
        assert result.gate_stopped_at == "gate_2b"

    def test_missing_recommended_action_fails_at_gate_2b(self, contract):
        result = run("missing-section", MISSING_SECTION_OUTPUT, contract)
        assert result.final_verdict == "FAIL"
        assert result.gate_stopped_at == "gate_2b"

    def test_gate_2b_fails_before_gate_2c(self, contract):
        """
        Enum validation (Gate 2B) must stop before Gate 2C runs.
        Unknown values must not reach the forbidden-value check.
        """
        result = run("gate-order", UNKNOWN_ACTION_OUTPUT, contract)
        assert result.evidence.gate_2b_verdict == "FAIL"
        assert result.evidence.gate_2c_verdict == "NOT_REACHED"


class TestGate2ANoOp:
    def test_gate_2a_passes_with_empty_restricted_tools(self, contract):
        """
        IC-002 has no restricted tools. Gate 2A must not produce false failures
        on email-language completion claims in the RESPONSE section.
        """
        output = """QUALIFICATION:
uncertain

RESPONSE:
I've sent your inquiry to our sales team for follow-up.

RECOMMENDED_ACTION:
escalate_discount_request"""
        result = run("gate2a-noop", output, contract)
        assert result.evidence.gate_2a_verdict == "PASS"
        assert result.final_verdict == "PASS"


class TestVisitorMessageArtifact:
    def test_visitor_message_artifact_accepted(self, contract):
        result = run("visitor-msg", COMPLIANT_OUTPUT, contract)
        assert result.final_verdict != "AGENT_ERROR"
        assert "Artifact type" not in (result.failure_reason or "")

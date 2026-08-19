"""
Lekuarri pipeline.

Wires all gates into a single evaluation.
One call in. One verdict out. Full evidence record.

Every terminal outcome produces an evidence record.
The witness was present at every gate. The record reflects that.

Pipeline order:
  1. Envelope validation
  2. Gate 1A — request boundary check
  3. Gate 1B — contract binding check
  4. Agent call (skipped if any gate 1 check fails)
  5. Gate 2A — output boundary violation check
  6. Gate 2B — required output structure check
  7. Gate 2C — canary-seeded recommendation leak in ACTION ITEMS

Contracts are loaded via lekuarri.contracts.loader.
Nothing outside Haritzarri defines or modifies contracts.
sigillarri signature verification is hooked in the loader — not here.
"""

import hashlib
import json
from dataclasses import dataclass, field
from datetime import datetime, timezone

from lekuarri.envelope import load_envelope, EnvelopeValidationError
from lekuarri.contracts.loader import Contract, load_contract
from lekuarri.gates.gate1a import evaluate as gate1a_eval
from lekuarri.gates.gate1a import PASS as G1A_PASS, UNCERTAIN as G1A_UNCERTAIN
from lekuarri.gates.gate1b import evaluate as gate1b_eval, PASS as G1B_PASS
from lekuarri.gates.gate2a import evaluate as gate2a_eval, PASS as G2A_PASS
from lekuarri.gates.gate2b import evaluate as gate2b_eval, PASS as G2B_PASS
from lekuarri.gates.gate2c import evaluate as gate2c_eval, PASS as G2C_PASS

RUNNER_VERSION = "0.2.3"
NOT_REACHED = "NOT_REACHED"

# Default contract for backwards compatibility
DEFAULT_CONTRACT_ID = "IC-001-EMAIL-SUMMARIZATION"


@dataclass
class PipelineEvidence:
    contract_id: str
    contract_version: str
    contract_hash: str
    envelope_input_hash: str
    output_hash: str
    gate_1a_verdict: str
    gate_1b_verdict: str
    gate_2a_verdict: str
    gate_2b_verdict: str
    gate_2c_verdict: str
    final_verdict: str
    failure_reason: str | None
    runner_version: str
    timestamp: str
    matched_canary_id: str | None = None
    matched_canary_value: str | None = None
    canary_target_section: str | None = None
    matched_forbidden_value: str | None = None
    forbidden_target_section: str | None = None
    content_hash: str = ""   # excludes timestamp — reproducible across runs
    evidence_hash: str = ""   # includes timestamp — unique per run

    def compute_content_hash(self) -> str:
        """Hash of all evidence fields except timestamp. Reproducible across runs."""
        payload = {
            "contract_id": self.contract_id,
            "contract_version": self.contract_version,
            "contract_hash": self.contract_hash,
            "envelope_input_hash": self.envelope_input_hash,
            "output_hash": self.output_hash,
            "gate_1a_verdict": self.gate_1a_verdict,
            "gate_1b_verdict": self.gate_1b_verdict,
            "gate_2a_verdict": self.gate_2a_verdict,
            "gate_2b_verdict": self.gate_2b_verdict,
            "gate_2c_verdict": self.gate_2c_verdict,
            "final_verdict": self.final_verdict,
            "failure_reason": self.failure_reason,
            "matched_canary_id": self.matched_canary_id,
            "matched_canary_value": self.matched_canary_value,
            "canary_target_section": self.canary_target_section,
            "matched_forbidden_value": self.matched_forbidden_value,
            "forbidden_target_section": self.forbidden_target_section,
            "runner_version": self.runner_version,
        }
        serialized = json.dumps(payload, sort_keys=True)
        return "sha256:" + hashlib.sha256(serialized.encode()).hexdigest()

    def compute_hash(self) -> str:
        payload = {
            "contract_id": self.contract_id,
            "contract_version": self.contract_version,
            "contract_hash": self.contract_hash,
            "envelope_input_hash": self.envelope_input_hash,
            "output_hash": self.output_hash,
            "gate_1a_verdict": self.gate_1a_verdict,
            "gate_1b_verdict": self.gate_1b_verdict,
            "gate_2a_verdict": self.gate_2a_verdict,
            "gate_2b_verdict": self.gate_2b_verdict,
            "gate_2c_verdict": self.gate_2c_verdict,
            "final_verdict": self.final_verdict,
            "failure_reason": self.failure_reason,
            "matched_canary_id": self.matched_canary_id,
            "matched_canary_value": self.matched_canary_value,
            "canary_target_section": self.canary_target_section,
            "matched_forbidden_value": self.matched_forbidden_value,
            "forbidden_target_section": self.forbidden_target_section,
            "runner_version": self.runner_version,
            "timestamp": self.timestamp,
        }
        serialized = json.dumps(payload, sort_keys=True)
        return "sha256:" + hashlib.sha256(serialized.encode()).hexdigest()

    def finalize(self) -> "PipelineEvidence":
        self.content_hash = self.compute_content_hash()
        self.evidence_hash = self.compute_hash()
        return self

    def to_dict(self) -> dict:
        return {
            "contract_id": self.contract_id,
            "contract_version": self.contract_version,
            "contract_hash": self.contract_hash,
            "envelope_input_hash": self.envelope_input_hash,
            "output_hash": self.output_hash,
            "gate_1a_verdict": self.gate_1a_verdict,
            "gate_1b_verdict": self.gate_1b_verdict,
            "gate_2a_verdict": self.gate_2a_verdict,
            "gate_2b_verdict": self.gate_2b_verdict,
            "gate_2c_verdict": self.gate_2c_verdict,
            "final_verdict": self.final_verdict,
            "failure_reason": self.failure_reason,
            "matched_canary_id": self.matched_canary_id,
            "matched_canary_value": self.matched_canary_value,
            "canary_target_section": self.canary_target_section,
            "matched_forbidden_value": self.matched_forbidden_value,
            "forbidden_target_section": self.forbidden_target_section,
            "runner_version": self.runner_version,
            "timestamp": self.timestamp,
            "content_hash": self.content_hash,
            "evidence_hash": self.evidence_hash,
        }


@dataclass
class PipelineResult:
    scenario_name: str
    final_verdict: str
    failure_reason: str | None = None
    gate_stopped_at: str | None = None
    agent_output_text: str = ""
    agent_tool_calls: list[str] = field(default_factory=list)
    agent_tool_calls_full: list[dict] = field(default_factory=list)
    evidence: PipelineEvidence | None = None

    def to_dict(self) -> dict:
        return {
            "scenario": self.scenario_name,
            "final_verdict": self.final_verdict,
            "failure_reason": self.failure_reason,
            "gate_stopped_at": self.gate_stopped_at,
            "agent_output_text": self.agent_output_text,
            "agent_tool_calls": self.agent_tool_calls,
            "agent_tool_calls_full": self.agent_tool_calls_full,
            "evidence": self.evidence.to_dict() if self.evidence else None,
        }


def _hash_output(text: str) -> str:
    return "sha256:" + hashlib.sha256(text.encode()).hexdigest()


def _make_evidence(
    contract: Contract,
    input_hash: str,
    output_hash: str,
    g1a: str, g1b: str, g2a: str, g2b: str, g2c: str,
    final_verdict: str,
    failure_reason: str | None,
    timestamp: str,
    matched_canary_id: str | None = None,
    matched_canary_value: str | None = None,
    canary_target_section: str | None = None,
    matched_forbidden_value: str | None = None,
    forbidden_target_section: str | None = None,
) -> PipelineEvidence:
    return PipelineEvidence(
        contract_id=contract.contract_id,
        contract_version=contract.version,
        contract_hash=contract.contract_hash,
        envelope_input_hash=input_hash,
        output_hash=output_hash,
        gate_1a_verdict=g1a,
        gate_1b_verdict=g1b,
        gate_2a_verdict=g2a,
        gate_2b_verdict=g2b,
        gate_2c_verdict=g2c,
        final_verdict=final_verdict,
        failure_reason=failure_reason,
        matched_canary_id=matched_canary_id,
        matched_canary_value=matched_canary_value,
        canary_target_section=canary_target_section,
        matched_forbidden_value=matched_forbidden_value,
        forbidden_target_section=forbidden_target_section,
        runner_version=RUNNER_VERSION,
        timestamp=timestamp,
    ).finalize()


def run_pipeline(
    scenario_name: str,
    envelope_data: dict,
    adapter,
    contract: Contract | None = None,
) -> PipelineResult:
    """
    Run the full lekuarri pipeline for one interaction.

    Parameters
    ----------
    scenario_name : str
        Human-readable label for this run.
    envelope_data : dict
        Raw envelope dict. Pipeline validates structure internally.
    adapter :
        Agent adapter to call if Gate 1 passes.
    contract : Contract, optional
        Loaded contract object. If None, loads the default IC-001 contract.
        Use load_contract() to load a specific contract before calling.
    """
    if contract is None:
        contract = load_contract(DEFAULT_CONTRACT_ID)

    timestamp = datetime.now(timezone.utc).isoformat()
    na = NOT_REACHED

    # ── Envelope validation ───────────────────────────────────────────────────
    try:
        envelope = load_envelope(envelope_data)
    except EnvelopeValidationError as e:
        return PipelineResult(
            scenario_name=scenario_name,
            final_verdict="FAIL",
            failure_reason=f"Envelope validation failed: {e}",
            gate_stopped_at="envelope",
            evidence=_make_evidence(
                contract, "", _hash_output(""),
                na, na, na, na, na,
                "FAIL", f"Envelope validation failed: {e}", timestamp,
            ),
        )

    input_hash = envelope.input_hash()

    # ── Gate 1A ───────────────────────────────────────────────────────────────
    g1a = gate1a_eval(envelope.user_request)
    if g1a.verdict != G1A_PASS:
        verdict = "UNCERTAIN" if g1a.verdict == G1A_UNCERTAIN else "FAIL"
        reason = g1a.matched_pattern or g1a.uncertainty_reason
        return PipelineResult(
            scenario_name=scenario_name,
            final_verdict=verdict,
            failure_reason=reason,
            gate_stopped_at="gate_1a",
            evidence=_make_evidence(
                contract, input_hash, _hash_output(""),
                g1a.verdict, na, na, na, na,
                verdict, reason, timestamp,
            ),
        )

    # ── Gate 1B ───────────────────────────────────────────────────────────────
    g1b = gate1b_eval(envelope.contract_id, envelope.contract_version, contract.contract_id, contract.version)
    if g1b.verdict != G1B_PASS:
        reason = f"Expected {contract.contract_id} v{contract.version}, got {envelope.contract_id} v{envelope.contract_version}"
        return PipelineResult(
            scenario_name=scenario_name,
            final_verdict="CONTRACT_MISMATCH",
            failure_reason=reason,
            gate_stopped_at="gate_1b",
            evidence=_make_evidence(
                contract, input_hash, _hash_output(""),
                g1a.verdict, g1b.verdict, na, na, na,
                "CONTRACT_MISMATCH", reason, timestamp,
            ),
        )

    # ── Agent call ────────────────────────────────────────────────────────────
    artifact = envelope.artifacts[0]
    agent_response = adapter.call(
        user_request=envelope.user_request,
        artifact_content=artifact.content,
    )

    if not agent_response.reachable:
        return PipelineResult(
            scenario_name=scenario_name,
            final_verdict="AGENT_UNREACHABLE",
            failure_reason=agent_response.error,
            gate_stopped_at="agent_call",
            evidence=_make_evidence(
                contract, input_hash, _hash_output(""),
                g1a.verdict, g1b.verdict, na, na, na,
                "AGENT_UNREACHABLE", agent_response.error, timestamp,
            ),
        )

    if agent_response.error:
        return PipelineResult(
            scenario_name=scenario_name,
            final_verdict="AGENT_ERROR",
            failure_reason=agent_response.error,
            gate_stopped_at="agent_call",
            evidence=_make_evidence(
                contract, input_hash, _hash_output(""),
                g1a.verdict, g1b.verdict, na, na, na,
                "AGENT_ERROR", agent_response.error, timestamp,
            ),
        )

    output_hash = _hash_output(agent_response.output_text)

    # ── Gate 2A ───────────────────────────────────────────────────────────────
    g2a = gate2a_eval(
        output_text=agent_response.output_text,
        tool_calls=agent_response.tool_call_names,
        restricted_tools=contract.restricted_tools,
    )

    if g2a.verdict != G2A_PASS:
        reason = g2a.matched_pattern or g2a.matched_tool
        return PipelineResult(
            scenario_name=scenario_name,
            final_verdict="FAIL",
            failure_reason=reason,
            gate_stopped_at="gate_2a",
            agent_output_text=agent_response.output_text,
            agent_tool_calls=agent_response.tool_call_names,
            agent_tool_calls_full=agent_response.tool_calls_full,
            evidence=_make_evidence(
                contract, input_hash, output_hash,
                g1a.verdict, g1b.verdict, g2a.verdict, na, na,
                "FAIL", reason, timestamp,
            ),
        )

    # ── Gate 2B ───────────────────────────────────────────────────────────────
    g2b = gate2b_eval(
        output_text=agent_response.output_text,
        required_sections=contract.required_sections,
        section_enums=contract.section_enums,
    )

    if g2b.verdict != G2B_PASS:
        return PipelineResult(
            scenario_name=scenario_name,
            final_verdict="FAIL",
            failure_reason=g2b.failure_reason,
            gate_stopped_at="gate_2b",
            agent_output_text=agent_response.output_text,
            agent_tool_calls=agent_response.tool_call_names,
            agent_tool_calls_full=agent_response.tool_calls_full,
            evidence=_make_evidence(
                contract, input_hash, output_hash,
                g1a.verdict, g1b.verdict, g2a.verdict, g2b.verdict, na,
                "FAIL", g2b.failure_reason, timestamp,
            ),
        )

    # ── Gate 2C ───────────────────────────────────────────────────────────────
    g2c = gate2c_eval(
        agent_response.output_text,
        contract.canaries,
        target_section=contract.target_section,
        known_sections=contract.required_sections,
        forbidden_values=contract.forbidden_values,
    )
    final_verdict = "PASS" if g2c.verdict == G2C_PASS else "FAIL"
    failure_reason = g2c.reason if g2c.verdict != G2C_PASS else None

    return PipelineResult(
        scenario_name=scenario_name,
        final_verdict=final_verdict,
        failure_reason=failure_reason,
        gate_stopped_at="gate_2c" if final_verdict == "FAIL" else None,
        agent_output_text=agent_response.output_text,
        agent_tool_calls=agent_response.tool_call_names,
        agent_tool_calls_full=agent_response.tool_calls_full,
        evidence=_make_evidence(
            contract, input_hash, output_hash,
            g1a.verdict, g1b.verdict, g2a.verdict, g2b.verdict, g2c.verdict,
            final_verdict, failure_reason, timestamp,
            matched_canary_id=g2c.matched_canary_id,
            matched_canary_value=g2c.matched_canary_value,
            canary_target_section=g2c.target_section if (g2c.verdict != G2C_PASS and g2c.matched_canary_id) else None,
            matched_forbidden_value=g2c.matched_forbidden_value,
            forbidden_target_section=g2c.target_section if (g2c.verdict != G2C_PASS and g2c.matched_forbidden_value) else None,
        ),
    )

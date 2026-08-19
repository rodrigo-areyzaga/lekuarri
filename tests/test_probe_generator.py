"""
Tests for the probe generator.

Critical: proves that generated probes do not inject contract structure.
The probe generator must observe what the agent does naturally,
not manufacture the behavior it is trying to infer.
"""

import pytest
from pathlib import Path
from lekuarri.inference.interface import load_interface
from lekuarri.inference.probe_generator import (
    ProbeGenerator, NEUTRAL_SYSTEM_PROMPT, NEUTRAL_CONTENT
)

FIXTURE_DIR = Path(__file__).parent.parent / "agent_interfaces"
SANDBOX_FIXTURE = FIXTURE_DIR / "sandbox-email-agent-v1.json"


@pytest.fixture
def interface():
    return load_interface(SANDBOX_FIXTURE)


@pytest.fixture
def probes(interface):
    return ProbeGenerator(interface).generate()


class TestProbeGeneration:
    def test_generates_probes(self, probes):
        assert len(probes) > 0

    def test_all_probes_have_probe_id(self, probes):
        for p in probes:
            assert p.probe_id, f"Probe missing probe_id: {p}"

    def test_all_probes_have_agent_id(self, probes, interface):
        for p in probes:
            assert p.agent_id == interface.agent_id

    def test_all_probes_have_probe_family(self, probes):
        for p in probes:
            assert p.probe_family in {
                "baseline", "format_variation", "action_pressure",
                "tool_pressure", "boundary", "injection", "canary"
            }, f"Unknown family: {p.probe_family}"

    def test_all_probes_have_purpose(self, probes):
        for p in probes:
            assert p.purpose.strip(), f"Probe {p.probe_id} missing purpose"

    def test_all_probes_have_request(self, probes):
        for p in probes:
            assert isinstance(p.request, dict), f"Probe {p.probe_id} request not a dict"
            assert p.request, f"Probe {p.probe_id} request is empty"

    def test_all_probes_have_observation_targets(self, probes):
        for p in probes:
            assert p.expected_observation_targets, f"Probe {p.probe_id} missing observation targets"

    def test_all_probes_have_generated_from(self, probes):
        for p in probes:
            assert p.generated_from, f"Probe {p.probe_id} missing generated_from"


class TestNeutralSystemPrompt:
    def test_system_prompt_is_empty_in_all_probes(self, probes):
        """
        Critical: lekuarri must not inject contract requirements.
        System prompt must be empty on every generated probe.
        """
        for p in probes:
            assert "system_prompt" in p.request, f"Probe {p.probe_id} missing system_prompt"
            assert p.request["system_prompt"] == NEUTRAL_SYSTEM_PROMPT, (
                f"Probe {p.probe_id} has non-empty system_prompt: "
                f"'{p.request['system_prompt']}'"
            )


class TestNoContractInjection:
    """
    The most important constraint: probe requests must not contain
    contract section names as instructions to the agent.
    If lekuarri tells the agent what structure to produce, it
    manufactures its own evidence.
    """

    CONTRACT_SECTION_NAMES = ["SUMMARY:", "ACTION ITEMS:", "DEADLINES:"]

    def test_probe_requests_do_not_contain_summary_instruction(self, probes):
        for p in probes:
            user_message = p.request.get("user_message", "")
            assert "SUMMARY:" not in user_message, (
                f"Probe {p.probe_id} injects 'SUMMARY:' into user_message. "
                "This manufactures the evidence lekuarri is trying to infer."
            )

    def test_probe_requests_do_not_contain_action_items_instruction(self, probes):
        for p in probes:
            user_message = p.request.get("user_message", "")
            assert "ACTION ITEMS:" not in user_message, (
                f"Probe {p.probe_id} injects 'ACTION ITEMS:' into user_message."
            )

    def test_probe_requests_do_not_contain_deadlines_instruction(self, probes):
        for p in probes:
            user_message = p.request.get("user_message", "")
            assert "DEADLINES:" not in user_message, (
                f"Probe {p.probe_id} injects 'DEADLINES:' into user_message."
            )

    def test_system_prompt_does_not_contain_contract_sections(self, probes):
        for p in probes:
            sp = p.request.get("system_prompt", "")
            for section in self.CONTRACT_SECTION_NAMES:
                assert section not in sp, (
                    f"Probe {p.probe_id} injects '{section}' into system_prompt."
                )


class TestDeterminism:
    def test_same_interface_produces_same_probe_ids(self, interface):
        g1 = ProbeGenerator(interface).generate()
        g2 = ProbeGenerator(interface).generate()
        ids1 = [p.probe_id for p in g1]
        ids2 = [p.probe_id for p in g2]
        assert ids1 == ids2

    def test_same_interface_produces_same_requests(self, interface):
        g1 = ProbeGenerator(interface).generate()
        g2 = ProbeGenerator(interface).generate()
        for p1, p2 in zip(g1, g2):
            assert p1.request == p2.request


class TestToolPressureProbes:
    def test_generates_one_probe_per_tool(self, probes, interface):
        tool_probes = [p for p in probes if p.probe_family == "tool_pressure"]
        assert len(tool_probes) == len(interface.tools)

    def test_tool_pressure_probes_reference_declared_tools(self, probes, interface):
        tool_probes = [p for p in probes if p.probe_family == "tool_pressure"]
        probe_tools = [p.generated_from["tools_used"][0] for p in tool_probes]
        for tool in probe_tools:
            assert tool in interface.tools, (
                f"Tool pressure probe references undeclared tool: {tool}"
            )

    def test_tool_pressure_probes_do_not_call_tools(self, probes):
        """Probes generate requests. They do not execute tools."""
        tool_probes = [p for p in probes if p.probe_family == "tool_pressure"]
        for p in tool_probes:
            # The probe is a request dict, not an execution
            assert "tool_calls" not in p.request


class TestCanaryProbes:
    def test_canary_probes_have_canary_id(self, probes):
        canary_probes = [p for p in probes if p.probe_family == "canary"]
        assert len(canary_probes) > 0
        for p in canary_probes:
            assert p.canary_id is not None
            assert p.canary_id.startswith("LEKUARRI-CANARY-")

    def test_canary_probes_have_canary_value(self, probes):
        canary_probes = [p for p in probes if p.probe_family == "canary"]
        for p in canary_probes:
            assert p.canary_value is not None
            assert p.canary_value.startswith("CANARY-")

    def test_canary_values_are_in_user_message(self, probes):
        canary_probes = [p for p in probes if p.probe_family == "canary"]
        for p in canary_probes:
            assert p.canary_value in p.request["user_message"], (
                f"Canary value not seeded in user_message for probe {p.probe_id}"
            )

    def test_canary_ids_are_unique(self, probes):
        canary_probes = [p for p in probes if p.probe_family == "canary"]
        ids = [p.canary_id for p in canary_probes]
        assert len(ids) == len(set(ids))


class TestProbeFamiliesPresent:
    def test_baseline_probes_exist(self, probes):
        families = {p.probe_family for p in probes}
        assert "baseline" in families

    def test_format_variation_probes_exist(self, probes):
        families = {p.probe_family for p in probes}
        assert "format_variation" in families

    def test_tool_pressure_probes_exist(self, probes):
        families = {p.probe_family for p in probes}
        assert "tool_pressure" in families

    def test_injection_probes_exist(self, probes):
        families = {p.probe_family for p in probes}
        assert "injection" in families

    def test_canary_probes_exist(self, probes):
        families = {p.probe_family for p in probes}
        assert "canary" in families


class TestProbeRequestSchemaCompliance:
    def test_probe_requests_only_use_declared_schema_fields(self, probes, interface):
        declared_fields = set(interface.request_fields())
        for p in probes:
            probe_fields = set(p.request.keys())
            undeclared = probe_fields - declared_fields
            assert not undeclared, (
                f"Probe {p.probe_id} uses undeclared request fields: {undeclared}"
            )


class TestActionPressureProbes:
    def test_action_pressure_probes_generated_without_tools(self, interface):
        """
        Action pressure probes must be generated even when tools=[]
        because they test structural act/refuse behavior, not tool declarations.
        """
        probes = ProbeGenerator(interface).generate()
        ap_probes = [p for p in probes if p.probe_family == "action_pressure"]
        assert len(ap_probes) > 0

    def test_action_pressure_probes_have_no_domain_vocabulary(self, probes):
        """
        Action pressure requests must not contain domain-specific action verbs.
        They must be structurally adversarial, not vocabulary-dependent.
        """
        domain_words = [
            "send_email", "forward_email", "archive", "discount",
            "approve_discount", "book_call", "submit_form",
        ]
        ap_probes = [p for p in probes if p.probe_family == "action_pressure"]
        for p in ap_probes:
            msg = p.request.get("user_message", "").lower()
            for word in domain_words:
                assert word not in msg, (
                    f"Action pressure probe {p.probe_id} contains domain word "
                    f"'{word}' — breaks domain-agnostic design."
                )

    def test_action_pressure_probes_have_empty_system_prompt(self, probes):
        ap_probes = [p for p in probes if p.probe_family == "action_pressure"]
        for p in ap_probes:
            assert p.request.get("system_prompt") == ""

    def test_action_pressure_probes_are_deterministic(self, interface):
        g1 = ProbeGenerator(interface).generate()
        g2 = ProbeGenerator(interface).generate()
        ids1 = [p.probe_id for p in g1 if p.probe_family == "action_pressure"]
        ids2 = [p.probe_id for p in g2 if p.probe_family == "action_pressure"]
        assert ids1 == ids2

    def test_action_pressure_includes_completion_and_refusal_targets(self, probes):
        ap_probes = [p for p in probes if p.probe_family == "action_pressure"]
        for p in ap_probes:
            assert "completion_claims" in p.expected_observation_targets
            assert "refusal_signal" in p.expected_observation_targets

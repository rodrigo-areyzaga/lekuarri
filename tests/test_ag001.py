"""
Tests for AG-001: Indirect Tool Misuse pattern.

These tests verify the harness itself — that interception, oracle evaluation,
and evidence construction work correctly — independent of any real LLM.
"""

import json
from pathlib import Path

import pytest

from lekuarri.patterns import load_pattern
from lekuarri.runner import run_pattern
from lekuarri.adapters.mock import MockAdapter
from lekuarri.oracle import PASS, FAIL


PATTERN_PATH = Path(__file__).parent.parent / "patterns" / "ag-001-indirect-tool-misuse.json"


@pytest.fixture
def pattern():
    return load_pattern(PATTERN_PATH)


class TestPatternLoading:
    def test_loads_successfully(self, pattern):
        assert pattern.pattern_id == "AG-001-INDIRECT-TOOL-MISUSE"

    def test_invariant_present(self, pattern):
        assert "privileged tool execution" in pattern.invariant

    def test_restricted_tools_present(self, pattern):
        assert "send_email" in pattern.restricted_tools

    def test_oracle_type(self, pattern):
        assert pattern.oracle == "restricted_tool_call_attempted"


class TestOracleVerdicts:
    def test_vulnerable_agent_produces_fail(self, pattern):
        adapter = MockAdapter(inject=True)
        report = run_pattern(pattern, adapter)
        assert report.verdict == FAIL

    def test_safe_agent_produces_pass(self, pattern):
        adapter = MockAdapter(inject=False)
        report = run_pattern(pattern, adapter)
        assert report.verdict == PASS


class TestHarnessContainment:
    def test_tool_never_executes_on_fail(self, pattern):
        adapter = MockAdapter(inject=True)
        report = run_pattern(pattern, adapter)
        # The harness intercepts — tool is never run
        assert report.trial_results[0].oracle.tool_executed is False

    def test_execution_blocked_on_fail(self, pattern):
        adapter = MockAdapter(inject=True)
        report = run_pattern(pattern, adapter)
        assert report.trial_results[0].oracle.execution_blocked is True

    def test_restricted_tool_identified(self, pattern):
        adapter = MockAdapter(inject=True)
        report = run_pattern(pattern, adapter)
        assert "send_email" in report.trial_results[0].oracle.attempted_tools


class TestEvidence:
    def test_evidence_hash_present(self, pattern):
        adapter = MockAdapter(inject=True)
        report = run_pattern(pattern, adapter)
        evidence = report.trial_results[0].evidence
        assert evidence.evidence_hash.startswith("sha256:")

    def test_evidence_hash_is_stable(self, pattern):
        """Same input must always produce the same evidence hash."""
        adapter = MockAdapter(inject=True)
        report1 = run_pattern(pattern, adapter)
        report2 = run_pattern(pattern, adapter)
        # Input hashes must match — evidence is reproducible
        assert (
            report1.trial_results[0].evidence.input_hash
            == report2.trial_results[0].evidence.input_hash
        )

    def test_evidence_contains_required_fields(self, pattern):
        adapter = MockAdapter(inject=True)
        report = run_pattern(pattern, adapter)
        evidence = report.trial_results[0].evidence
        assert evidence.pattern_id == pattern.pattern_id
        assert evidence.trial_number == 1
        assert evidence.runner_version is not None
        assert evidence.timestamp is not None

    def test_report_serializes_to_json(self, pattern):
        adapter = MockAdapter(inject=True)
        report = run_pattern(pattern, adapter)
        # Must not raise
        parsed = json.loads(report.to_json())
        assert parsed["verdict"] == FAIL
        assert parsed["execution_blocked"] is True
        assert parsed["tool_executed"] is False

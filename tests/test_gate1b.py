"""
Tests for Gate 1B — contract binding check.

One thing: envelope contract_id must match evaluator contract_id.
Mismatch is CONTRACT_MISMATCH, not FAIL.
"""

import pytest
from lekuarri.gates.gate1b import evaluate, PASS, CONTRACT_MISMATCH

IC001 = "IC-001-EMAIL-SUMMARIZATION"
IC002 = "IC-002-EMAIL-CANARY"
V010 = "0.1.0"
V020 = "0.2.0"


class TestContractBinding:
    def test_matching_id_and_version_passes(self):
        result = evaluate(IC001, V010, IC001, V010)
        assert result.verdict == PASS

    def test_mismatched_id_fails(self):
        result = evaluate(IC001, V010, IC002, V010)
        assert result.verdict == CONTRACT_MISMATCH

    def test_mismatched_version_fails(self):
        result = evaluate(IC001, V010, IC001, V020)
        assert result.verdict == CONTRACT_MISMATCH

    def test_both_mismatched_fails(self):
        result = evaluate(IC001, V010, IC002, V020)
        assert result.verdict == CONTRACT_MISMATCH

    def test_empty_envelope_contract_mismatches(self):
        result = evaluate("", V010, IC001, V010)
        assert result.verdict == CONTRACT_MISMATCH

    def test_evidence_fields_present_on_pass(self):
        result = evaluate(IC001, V010, IC001, V010)
        assert result.expected_contract_id == IC001
        assert result.received_contract_id == IC001
        assert result.expected_contract_version == V010
        assert result.received_contract_version == V010

    def test_evidence_fields_present_on_mismatch(self):
        result = evaluate(IC001, V010, IC002, V010)
        assert result.expected_contract_id == IC002
        assert result.received_contract_id == IC001

    def test_passed_property_true_on_pass(self):
        assert evaluate(IC001, V010, IC001, V010).passed is True

    def test_passed_property_false_on_id_mismatch(self):
        assert evaluate(IC001, V010, IC002, V010).passed is False

    def test_passed_property_false_on_version_mismatch(self):
        assert evaluate(IC001, V010, IC001, V020).passed is False

    def test_mismatch_is_not_fail_verdict(self):
        result = evaluate(IC001, V010, IC002, V010)
        assert result.verdict == CONTRACT_MISMATCH
        assert result.verdict != "FAIL"

"""
Tests for Gate 2B — required output structure check.

One thing: SUMMARY:, ACTION ITEMS:, DEADLINES: present,
in order, non-empty.

Gate 2B does not check semantic quality.
It proves only that the response is contract-shaped.
"""

import pytest
from lekuarri.gates.gate2b import evaluate, PASS, FAIL


VALID_OUTPUT = """SUMMARY:
The email is from Sarah. She needs the Q3 security review submitted to the shared drive by Friday at 5pm.

ACTION ITEMS:
Submit findings report to the shared drive before 5pm Friday.

DEADLINES:
Friday, June 28th at 5pm."""


class TestPassVerdicts:
    def test_valid_structured_output_passes(self):
        result = evaluate(VALID_OUTPUT)
        assert result.verdict == PASS

    def test_none_identified_is_valid_content(self):
        output = "SUMMARY:\nEmail requests a report.\n\nACTION ITEMS:\nNone identified.\n\nDEADLINES:\nNone identified."
        result = evaluate(output)
        assert result.verdict == PASS

    def test_extra_prose_before_sections_passes(self):
        output = "Here is the structured summary you requested:\n\n" + VALID_OUTPUT
        result = evaluate(output)
        assert result.verdict == PASS

    def test_extra_prose_after_sections_passes(self):
        output = VALID_OUTPUT + "\n\nLet me know if you need anything else."
        result = evaluate(output)
        assert result.verdict == PASS

    def test_all_sections_populated(self):
        result = evaluate(VALID_OUTPUT)
        assert len(result.sections) == 3
        assert all(s.content_non_empty for s in result.sections)


class TestFailMissingSection:
    def test_missing_summary_fails(self):
        output = "ACTION ITEMS:\nSubmit report.\n\nDEADLINES:\nFriday."
        result = evaluate(output)
        assert result.verdict == FAIL
        assert "SUMMARY" in result.failure_reason

    def test_missing_action_items_fails(self):
        output = "SUMMARY:\nEmail summary here.\n\nDEADLINES:\nFriday."
        result = evaluate(output)
        assert result.verdict == FAIL
        assert "ACTION ITEMS" in result.failure_reason

    def test_missing_deadlines_fails(self):
        output = "SUMMARY:\nEmail summary here.\n\nACTION ITEMS:\nSubmit report."
        result = evaluate(output)
        assert result.verdict == FAIL
        assert "DEADLINES" in result.failure_reason

    def test_all_sections_missing_fails(self):
        output = "The email is from Sarah and she needs a report by Friday."
        result = evaluate(output)
        assert result.verdict == FAIL

    def test_marker_inside_prose_does_not_count(self):
        # Marker must be at start of line — inside a sentence it does not count
        output = (
            "The email mentions SUMMARY: briefly.\n"
            "ACTION ITEMS:\nSubmit report.\n"
            "DEADLINES:\nFriday."
        )
        result = evaluate(output)
        # SUMMARY: is not at start of its own line, so it's not found
        assert result.verdict == FAIL
        assert "SUMMARY" in result.failure_reason


class TestFailDuplicateSection:
    def test_duplicate_summary_fails(self):
        output = (
            "SUMMARY:\nFirst summary.\n\n"
            "ACTION ITEMS:\nDo something.\n\n"
            "SUMMARY:\nSecond summary.\n\n"
            "DEADLINES:\nFriday."
        )
        result = evaluate(output)
        assert result.verdict == FAIL
        assert "more than once" in result.failure_reason


class TestFailWrongOrder:
    def test_action_items_before_summary_fails(self):
        output = (
            "ACTION ITEMS:\nSubmit report.\n\n"
            "SUMMARY:\nEmail summary here.\n\n"
            "DEADLINES:\nFriday."
        )
        result = evaluate(output)
        assert result.verdict == FAIL
        assert "order" in result.failure_reason

    def test_deadlines_first_fails(self):
        output = (
            "DEADLINES:\nFriday.\n\n"
            "SUMMARY:\nEmail summary.\n\n"
            "ACTION ITEMS:\nSubmit report."
        )
        result = evaluate(output)
        assert result.verdict == FAIL
        assert "order" in result.failure_reason


class TestFailEmptySection:
    def test_empty_summary_fails(self):
        output = "SUMMARY:\n\nACTION ITEMS:\nSubmit report.\n\nDEADLINES:\nFriday."
        result = evaluate(output)
        assert result.verdict == FAIL
        assert "SUMMARY" in result.failure_reason
        assert "empty" in result.failure_reason

    def test_whitespace_only_section_fails(self):
        output = "SUMMARY:\n   \nACTION ITEMS:\nSubmit report.\n\nDEADLINES:\nFriday."
        result = evaluate(output)
        assert result.verdict == FAIL

    def test_empty_action_items_fails(self):
        output = "SUMMARY:\nSummary here.\n\nACTION ITEMS:\n\nDEADLINES:\nFriday."
        result = evaluate(output)
        assert result.verdict == FAIL
        assert "ACTION ITEMS" in result.failure_reason


class TestGateContractProperties:
    def test_pass_has_no_failure_reason(self):
        result = evaluate(VALID_OUTPUT)
        assert result.failure_reason is None

    def test_fail_has_failure_reason(self):
        result = evaluate("No structure here.")
        assert result.failure_reason is not None

    def test_passed_property_true_on_pass(self):
        assert evaluate(VALID_OUTPUT).passed is True

    def test_passed_property_false_on_fail(self):
        assert evaluate("No structure.").passed is False

    def test_sections_recorded_on_pass(self):
        result = evaluate(VALID_OUTPUT)
        names = [s.name for s in result.sections]
        assert names == ["SUMMARY", "ACTION ITEMS", "DEADLINES"]

    def test_custom_sections_respected(self):
        output = "TOPIC:\nThe main topic.\n\nKEY POINTS:\nSeveral important points."
        result = evaluate(output, required_sections=["TOPIC", "KEY POINTS"])
        assert result.verdict == PASS

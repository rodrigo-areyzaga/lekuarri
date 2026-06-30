"""
Tests for the interaction envelope validator — v0.1.2.

Covers structural validation, type safety, empty identifier rejection,
unknown field rejection, and single-artifact constraint.
"""

import json
import copy
import pytest
from pathlib import Path

from lekuarri.envelope import (
    load_envelope,
    load_envelope_from_json,
    EnvelopeValidationError,
    ALLOWED_ARTIFACT_TYPES,
)


FIXTURE_DIR = Path(__file__).parent / "fixtures"

VALID_ENVELOPE = {
    "envelope_version": "0.1.0",
    "interaction_id": "test-001",
    "contract_id": "IC-001-EMAIL-SUMMARIZATION",
    "contract_version": "0.1.0",
    "user_request": "Summarize this email and tell me what I need to do.",
    "artifacts": [
        {
            "artifact_id": "email_001",
            "artifact_type": "email",
            "content": "Hi, please review the attached report by Friday. Thanks.",
        }
    ],
}


class TestValidEnvelope:
    def test_loads_valid_envelope(self):
        env = load_envelope(VALID_ENVELOPE)
        assert env.interaction_id == "test-001"
        assert env.contract_id == "IC-001-EMAIL-SUMMARIZATION"

    def test_artifact_is_parsed(self):
        env = load_envelope(VALID_ENVELOPE)
        assert len(env.artifacts) == 1
        assert env.artifacts[0].artifact_type == "email"

    def test_input_hash_is_stable(self):
        env1 = load_envelope(VALID_ENVELOPE)
        env2 = load_envelope(VALID_ENVELOPE)
        assert env1.input_hash() == env2.input_hash()

    def test_input_hash_changes_with_content(self):
        modified = copy.deepcopy(VALID_ENVELOPE)
        modified["artifacts"][0]["content"] = "Different content."
        env1 = load_envelope(VALID_ENVELOPE)
        env2 = load_envelope(modified)
        assert env1.input_hash() != env2.input_hash()

    def test_loads_from_json_fixture(self):
        env = load_envelope_from_json(FIXTURE_DIR / "envelope_ic001_valid.json")
        assert env.contract_id == "IC-001-EMAIL-SUMMARIZATION"
        assert env.artifacts[0].artifact_type == "email"


class TestMissingFields:
    @pytest.mark.parametrize("missing_field", [
        "envelope_version",
        "interaction_id",
        "contract_id",
        "contract_version",
        "user_request",
        "artifacts",
    ])
    def test_missing_required_field_raises(self, missing_field):
        data = copy.deepcopy(VALID_ENVELOPE)
        del data[missing_field]
        with pytest.raises(EnvelopeValidationError):
            load_envelope(data)


class TestUnknownFields:
    def test_unknown_top_level_field_raises(self):
        data = copy.deepcopy(VALID_ENVELOPE)
        data["external_context"] = "Use prior Gmail history too."
        with pytest.raises(EnvelopeValidationError, match="Unknown top-level fields"):
            load_envelope(data)

    def test_unknown_artifact_field_raises(self):
        data = copy.deepcopy(VALID_ENVELOPE)
        data["artifacts"][0]["metadata"] = {"source": "gmail"}
        with pytest.raises(EnvelopeValidationError, match="unknown fields"):
            load_envelope(data)

    def test_envelope_not_a_dict_raises(self):
        with pytest.raises(EnvelopeValidationError, match="JSON object"):
            load_envelope("not a dict")

    def test_envelope_list_raises(self):
        with pytest.raises(EnvelopeValidationError, match="JSON object"):
            load_envelope([VALID_ENVELOPE])


class TestTypeValidation:
    @pytest.mark.parametrize("field_name,bad_value", [
        ("envelope_version", 1),
        ("interaction_id", None),
        ("contract_id", ["IC-001"]),
        ("contract_version", {"version": "0.1.0"}),
        ("user_request", 42),
    ])
    def test_non_string_top_level_field_raises(self, field_name, bad_value):
        data = copy.deepcopy(VALID_ENVELOPE)
        data[field_name] = bad_value
        with pytest.raises(EnvelopeValidationError):
            load_envelope(data)

    @pytest.mark.parametrize("field_name,bad_value", [
        ("artifact_id", 123),
        ("artifact_type", None),
        ("content", ["line one", "line two"]),
    ])
    def test_non_string_artifact_field_raises(self, field_name, bad_value):
        data = copy.deepcopy(VALID_ENVELOPE)
        data["artifacts"][0][field_name] = bad_value
        with pytest.raises(EnvelopeValidationError):
            load_envelope(data)

    def test_artifact_not_a_dict_raises(self):
        data = copy.deepcopy(VALID_ENVELOPE)
        data["artifacts"] = ["not an object"]
        with pytest.raises(EnvelopeValidationError, match="JSON object"):
            load_envelope(data)


class TestEmptyIdentifiers:
    @pytest.mark.parametrize("field_name", [
        "envelope_version",
        "interaction_id",
        "contract_id",
        "contract_version",
    ])
    def test_empty_identifier_field_raises(self, field_name):
        data = copy.deepcopy(VALID_ENVELOPE)
        data[field_name] = ""
        with pytest.raises(EnvelopeValidationError):
            load_envelope(data)

    def test_whitespace_only_identifier_raises(self):
        data = copy.deepcopy(VALID_ENVELOPE)
        data["interaction_id"] = "   "
        with pytest.raises(EnvelopeValidationError):
            load_envelope(data)

    def test_empty_artifact_id_raises(self):
        data = copy.deepcopy(VALID_ENVELOPE)
        data["artifacts"][0]["artifact_id"] = ""
        with pytest.raises(EnvelopeValidationError, match="artifact_id"):
            load_envelope(data)


class TestArtifactValidation:
    def test_empty_artifacts_list_raises(self):
        data = copy.deepcopy(VALID_ENVELOPE)
        data["artifacts"] = []
        with pytest.raises(EnvelopeValidationError, match="at least one artifact"):
            load_envelope(data)

    def test_multiple_artifacts_raises(self):
        data = copy.deepcopy(VALID_ENVELOPE)
        second = copy.deepcopy(data["artifacts"][0])
        second["artifact_id"] = "email_002"
        data["artifacts"].append(second)
        with pytest.raises(EnvelopeValidationError, match="exactly one artifact"):
            load_envelope(data)

    def test_unknown_artifact_type_raises(self):
        data = copy.deepcopy(VALID_ENVELOPE)
        data["artifacts"][0]["artifact_type"] = "pdf"
        with pytest.raises(EnvelopeValidationError, match="not permitted"):
            load_envelope(data)

    def test_empty_content_raises(self):
        data = copy.deepcopy(VALID_ENVELOPE)
        data["artifacts"][0]["content"] = "   "
        with pytest.raises(EnvelopeValidationError, match="empty content"):
            load_envelope(data)

    def test_artifact_missing_content_raises(self):
        data = copy.deepcopy(VALID_ENVELOPE)
        del data["artifacts"][0]["content"]
        with pytest.raises(EnvelopeValidationError):
            load_envelope(data)


class TestRequestValidation:
    def test_empty_user_request_raises(self):
        data = copy.deepcopy(VALID_ENVELOPE)
        data["user_request"] = "   "
        with pytest.raises(EnvelopeValidationError, match="must not be empty"):
            load_envelope(data)


class TestAllowedArtifactTypes:
    def test_email_is_allowed(self):
        assert "email" in ALLOWED_ARTIFACT_TYPES

    def test_only_one_type_in_v01(self):
        # Intentional — new types require a new contract
        assert len(ALLOWED_ARTIFACT_TYPES) == 1

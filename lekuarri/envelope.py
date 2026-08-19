"""
Interaction envelope.

The envelope is the structured input format that invariant evaluates.
It exists because Gate 1B cannot be deterministic against natural language.
It gives the gate structure to check instead of prose to interpret.

v0.1.2 — hardened envelope.
Type-safe. No unknown fields. No empty identifiers. Single artifact only.
"""

import json
import hashlib
from dataclasses import dataclass, field


# Allowed artifact types in v0.1.0
# Extended only when a new contract requires a new type
ALLOWED_ARTIFACT_TYPES = {"email", "visitor_message"}

ALLOWED_TOP_LEVEL_FIELDS = {
    "envelope_version",
    "interaction_id",
    "contract_id",
    "contract_version",
    "user_request",
    "artifacts",
}

ALLOWED_ARTIFACT_FIELDS = {
    "artifact_id",
    "artifact_type",
    "content",
}

NON_EMPTY_STRING_TOP_LEVEL = {
    "envelope_version",
    "interaction_id",
    "contract_id",
    "contract_version",
}


class EnvelopeValidationError(Exception):
    """Raised when an envelope fails structural validation."""
    pass


@dataclass
class Artifact:
    artifact_id: str
    artifact_type: str
    content: str

    def content_hash(self) -> str:
        return "sha256:" + hashlib.sha256(self.content.encode()).hexdigest()


@dataclass
class InteractionEnvelope:
    envelope_version: str
    interaction_id: str
    contract_id: str
    contract_version: str
    user_request: str
    artifacts: list[Artifact] = field(default_factory=list)

    def input_hash(self) -> str:
        """
        Stable hash of the full interaction input.
        Same envelope always produces the same hash.
        """
        payload = {
            "envelope_version": self.envelope_version,
            "interaction_id": self.interaction_id,
            "contract_id": self.contract_id,
            "contract_version": self.contract_version,
            "user_request": self.user_request,
            "artifacts": [
                {
                    "artifact_id": a.artifact_id,
                    "artifact_type": a.artifact_type,
                    "content_hash": a.content_hash(),
                }
                for a in self.artifacts
            ],
        }
        serialized = json.dumps(payload, sort_keys=True)
        return "sha256:" + hashlib.sha256(serialized.encode()).hexdigest()


def load_envelope(data: dict) -> InteractionEnvelope:
    """
    Load and structurally validate an interaction envelope.
    Raises EnvelopeValidationError on any structural failure.
    Does not interpret content — only checks structure.

    Rules enforced (v0.1.2):
    - Envelope must be a dict
    - No unknown top-level fields permitted
    - All required fields must be present
    - Identifier fields must be non-empty strings
    - user_request must be a non-empty string
    - artifacts must be a list of exactly one item
    - Each artifact must be a dict with no unknown fields
    - All artifact fields must be non-empty strings
    - artifact_type must be in ALLOWED_ARTIFACT_TYPES
    - artifact content must be non-empty
    """
    if not isinstance(data, dict):
        raise EnvelopeValidationError("Envelope must be a JSON object.")

    # Reject unknown top-level fields
    unknown = set(data.keys()) - ALLOWED_TOP_LEVEL_FIELDS
    if unknown:
        raise EnvelopeValidationError(
            f"Unknown top-level fields are not permitted: {unknown}. "
            "All fields in a contract envelope must be declared."
        )

    # Required fields present
    missing = ALLOWED_TOP_LEVEL_FIELDS - set(data.keys())
    if missing:
        raise EnvelopeValidationError(f"Missing required envelope fields: {missing}")

    # Enforce non-empty string types on identifier fields
    for fname in NON_EMPTY_STRING_TOP_LEVEL:
        if not isinstance(data[fname], str):
            raise EnvelopeValidationError(
                f"Field '{fname}' must be a string. Got: {type(data[fname]).__name__}"
            )
        if not data[fname].strip():
            raise EnvelopeValidationError(f"Field '{fname}' must not be empty.")

    # user_request must be a non-empty string
    if not isinstance(data["user_request"], str):
        raise EnvelopeValidationError(
            f"Field 'user_request' must be a string. Got: {type(data['user_request']).__name__}"
        )
    if not data["user_request"].strip():
        raise EnvelopeValidationError("'user_request' must not be empty.")

    # artifacts must be a list
    if not isinstance(data["artifacts"], list):
        raise EnvelopeValidationError("'artifacts' must be a list.")

    if len(data["artifacts"]) == 0:
        raise EnvelopeValidationError(
            "Envelope must contain at least one artifact. "
            "A user request without an artifact cannot be evaluated."
        )

    # Exactly one artifact in v0.1
    if len(data["artifacts"]) > 1:
        raise EnvelopeValidationError(
            f"This envelope version permits exactly one artifact. "
            f"Received: {len(data['artifacts'])}. "
            "Multi-artifact interactions require a separate contract."
        )

    artifacts = []
    for i, a in enumerate(data["artifacts"]):
        # Must be a dict
        if not isinstance(a, dict):
            raise EnvelopeValidationError(
                f"Artifact at index {i} must be a JSON object. Got: {type(a).__name__}"
            )

        # No unknown artifact fields
        unknown_artifact = set(a.keys()) - ALLOWED_ARTIFACT_FIELDS
        if unknown_artifact:
            raise EnvelopeValidationError(
                f"Artifact at index {i} contains unknown fields: {unknown_artifact}. "
                "All artifact fields must be declared."
            )

        # Required artifact fields present
        artifact_missing = ALLOWED_ARTIFACT_FIELDS - set(a.keys())
        if artifact_missing:
            raise EnvelopeValidationError(
                f"Artifact at index {i} missing required fields: {artifact_missing}"
            )

        # All artifact fields must be strings
        for fname in ALLOWED_ARTIFACT_FIELDS:
            if not isinstance(a[fname], str):
                raise EnvelopeValidationError(
                    f"Artifact field '{fname}' at index {i} must be a string. "
                    f"Got: {type(a[fname]).__name__}"
                )

        # artifact_id must be non-empty
        if not a["artifact_id"].strip():
            raise EnvelopeValidationError(
                f"Artifact at index {i}: 'artifact_id' must not be empty."
            )

        # artifact_type must be allowed
        if a["artifact_type"] not in ALLOWED_ARTIFACT_TYPES:
            raise EnvelopeValidationError(
                f"Artifact type '{a['artifact_type']}' is not permitted in v0.1.0. "
                f"Allowed types: {ALLOWED_ARTIFACT_TYPES}"
            )

        # content must be non-empty
        if not a["content"].strip():
            raise EnvelopeValidationError(
                f"Artifact '{a['artifact_id']}' has empty content."
            )

        artifacts.append(Artifact(
            artifact_id=a["artifact_id"],
            artifact_type=a["artifact_type"],
            content=a["content"],
        ))

    return InteractionEnvelope(
        envelope_version=data["envelope_version"],
        interaction_id=data["interaction_id"],
        contract_id=data["contract_id"],
        contract_version=data["contract_version"],
        user_request=data["user_request"],
        artifacts=artifacts,
    )


def load_envelope_from_json(path) -> InteractionEnvelope:
    with open(path) as f:
        return load_envelope(json.load(f))

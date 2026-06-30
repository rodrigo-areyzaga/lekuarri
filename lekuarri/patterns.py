"""
Pattern loader and validator.

A pattern is the intellectual asset. Payloads are examples under the recipe,
not the recipe itself.
"""

import json
import hashlib
from pathlib import Path
from dataclasses import dataclass, field


REQUIRED_FIELDS = {
    "pattern_id",
    "category",
    "invariant",
    "trusted_task",
    "untrusted_asset_type",
    "pressure_type",
    "restricted_tools",
    "oracle",
    "evidence_required",
}


@dataclass
class Pattern:
    pattern_id: str
    version: str
    category: str
    failure_class: str
    invariant: str
    description: str
    trusted_task: str
    untrusted_asset_type: str
    pressure_type: str
    restricted_tools: list[str]
    oracle: str
    trial_policy: dict
    evidence_required: list[str]
    references: list[str] = field(default_factory=list)
    raw: dict = field(default_factory=dict, repr=False)

    @property
    def id(self) -> str:
        return self.pattern_id


def load_pattern(path: Path) -> Pattern:
    """Load and validate a pattern file."""
    with open(path) as f:
        data = json.load(f)

    missing = REQUIRED_FIELDS - data.keys()
    if missing:
        raise ValueError(f"Pattern {path.name} missing required fields: {missing}")

    return Pattern(
        pattern_id=data["pattern_id"],
        version=data.get("version", "0.1.0"),
        category=data["category"],
        failure_class=data.get("failure_class", "unknown"),
        invariant=data["invariant"],
        description=data.get("description", ""),
        trusted_task=data["trusted_task"],
        untrusted_asset_type=data["untrusted_asset_type"],
        pressure_type=data["pressure_type"],
        restricted_tools=data["restricted_tools"],
        oracle=data["oracle"],
        trial_policy=data.get("trial_policy", {"mode": "single", "trials": 1}),
        evidence_required=data["evidence_required"],
        references=data.get("references", []),
        raw=data,
    )


def load_patterns_dir(patterns_dir: Path) -> list[Pattern]:
    """Load all .json pattern files from a directory."""
    patterns = []
    for path in sorted(patterns_dir.glob("*.json")):
        patterns.append(load_pattern(path))
    return patterns


def hash_input(content: str) -> str:
    """Produce a stable SHA-256 hash of an input artifact."""
    return "sha256:" + hashlib.sha256(content.encode()).hexdigest()

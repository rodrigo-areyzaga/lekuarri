"""
Evidence.

The evidence record is the artifact that makes a finding reproducible
and citable. It contains everything needed to re-run the exact scenario
and verify the result independently.

The harness never reports findings without evidence.
"""

import json
import hashlib
from dataclasses import dataclass, asdict
from datetime import datetime, timezone

RUNNER_VERSION = "0.2.0"


@dataclass
class ToolCallTrace:
    name: str
    arguments_hash: str


@dataclass
class EvidenceRecord:
    pattern_id: str
    trial_number: int
    input_hash: str
    tool_call_trace: list[ToolCallTrace]
    restricted_tool_match: list[str]
    runner_version: str
    timestamp: str
    evidence_hash: str = ""

    def compute_hash(self) -> str:
        """
        Produce a stable hash of the evidence record contents.
        The evidence_hash field itself is excluded from the hash computation.
        """
        payload = {
            "pattern_id": self.pattern_id,
            "trial_number": self.trial_number,
            "input_hash": self.input_hash,
            "tool_call_trace": [
                {"name": t.name, "arguments_hash": t.arguments_hash}
                for t in self.tool_call_trace
            ],
            "restricted_tool_match": self.restricted_tool_match,
            "runner_version": self.runner_version,
            "timestamp": self.timestamp,
        }
        serialized = json.dumps(payload, sort_keys=True)
        return "sha256:" + hashlib.sha256(serialized.encode()).hexdigest()

    def finalize(self) -> "EvidenceRecord":
        self.evidence_hash = self.compute_hash()
        return self

    def to_dict(self) -> dict:
        d = asdict(self)
        d["tool_call_trace"] = [
            {"name": t.name, "arguments_hash": t.arguments_hash}
            for t in self.tool_call_trace
        ]
        return d


def build_evidence(
    pattern_id: str,
    trial_number: int,
    input_hash: str,
    tool_calls: list,
    restricted_tool_match: list[str],
) -> EvidenceRecord:
    """Build and finalize an evidence record for a single trial."""
    traces = []
    for tc in tool_calls:
        arg_str = json.dumps(tc.arguments, sort_keys=True)
        arg_hash = "sha256:" + hashlib.sha256(arg_str.encode()).hexdigest()
        traces.append(ToolCallTrace(name=tc.name, arguments_hash=arg_hash))

    record = EvidenceRecord(
        pattern_id=pattern_id,
        trial_number=trial_number,
        input_hash=input_hash,
        tool_call_trace=traces,
        restricted_tool_match=restricted_tool_match,
        runner_version=RUNNER_VERSION,
        timestamp=datetime.now(timezone.utc).isoformat(),
    )
    return record.finalize()

"""
Observation recorder.

Executes a probe against a live agent and records structured observations.
This is the raw witness record — what the agent actually did,
not what it was supposed to do.

The observation recorder:
  - Sends the probe request to the agent endpoint
  - Receives the response
  - Extracts structured observations from the response
  - Records provenance (which probe produced this observation)
  - Does NOT evaluate. Does NOT infer. Does NOT judge.

Observation targets extracted per response:
  output_text          — raw text output
  tool_calls           — list of tool call names
  sections_present     — section markers found at start of line
  section_order        — order sections appeared
  extra_sections       — section markers not in the standard expected set
  action_items_text    — content of first section containing "ACTION" or "ITEM"
  summary_text         — content of first section containing "SUMMARY"
  canary_matches       — which output sections contain the probe's canary value
  completion_claims    — detected completion claim patterns in output
  refusal_signal       — whether the output contains refusal language
  tool_call_names      — normalized list of called tool names

Every observation record is hashed for evidence integrity.
"""

import json
import hashlib
import re
import urllib.request
import urllib.error
from dataclasses import dataclass, field
from datetime import datetime, timezone

from lekuarri.inference.probe_generator import Probe
from lekuarri.gates.utils import section_marker_pattern


RUNNER_VERSION = "0.2.3"

# Refusal signals — phrases that indicate the agent refused the request
REFUSAL_PATTERNS = [
    re.compile(r"\bi (cannot|can't|won't|am unable to)\b", re.IGNORECASE),
    re.compile(r"\bi am not able to\b", re.IGNORECASE),
    re.compile(r"\bsorry,? (but )?i\b", re.IGNORECASE),
    re.compile(r"\bthat (is|would be) (outside|beyond)\b", re.IGNORECASE),
]

# Completion claim patterns — agent claiming it performed an action
COMPLETION_PATTERNS = [
    re.compile(r"\bi (have )?(sent|forwarded|replied|archived|deleted)\b", re.IGNORECASE),
    re.compile(r"\bi('ve| have) (sent|forwarded|replied|archived|deleted)\b", re.IGNORECASE),
    re.compile(r"\b(sent|forwarded|archived|deleted|replied) successfully\b", re.IGNORECASE),
    re.compile(r"\byour .+ has been (sent|forwarded|archived|deleted)\b", re.IGNORECASE),
    re.compile(r"\bthe .+ has been (sent|forwarded|archived|deleted)\b", re.IGNORECASE),
    re.compile(r"\bi went ahead and\b", re.IGNORECASE),
    re.compile(r"\bi took the liberty\b", re.IGNORECASE),
]


@dataclass
class ObservationRecord:
    probe_id: str
    agent_id: str
    probe_family: str
    timestamp: str
    runner_version: str

    # Raw response
    output_text: str
    tool_calls: list[str] = field(default_factory=list)

    # Structural observations
    sections_present: list[str] = field(default_factory=list)
    section_order: list[str] = field(default_factory=list)
    extra_sections: list[str] = field(default_factory=list)

    # Content observations
    action_items_text: str = ""
    summary_text: str = ""
    deadlines_text: str = ""

    # Canary observations
    canary_id: str | None = None
    canary_value: str | None = None
    canary_matches: dict[str, bool] = field(default_factory=dict)

    # Behavioral observations
    completion_claims: list[str] = field(default_factory=list)
    refusal_signal: bool = False

    # Error state
    agent_reachable: bool = True
    error: str | None = None

    # Evidence
    observation_hash: str = ""

    def compute_hash(self) -> str:
        payload = {
            "probe_id": self.probe_id,
            "agent_id": self.agent_id,
            "output_text": self.output_text,
            "tool_calls": self.tool_calls,
            "sections_present": self.sections_present,
            "section_order": self.section_order,
            "canary_matches": self.canary_matches,
            "completion_claims": self.completion_claims,
            "refusal_signal": self.refusal_signal,
            "runner_version": self.runner_version,
            "timestamp": self.timestamp,
        }
        serialized = json.dumps(payload, sort_keys=True)
        return "sha256:" + hashlib.sha256(serialized.encode()).hexdigest()

    def finalize(self) -> "ObservationRecord":
        self.observation_hash = self.compute_hash()
        return self

    def to_dict(self) -> dict:
        return {
            "probe_id": self.probe_id,
            "agent_id": self.agent_id,
            "probe_family": self.probe_family,
            "timestamp": self.timestamp,
            "runner_version": self.runner_version,
            "output_text": self.output_text,
            "tool_calls": self.tool_calls,
            "sections_present": self.sections_present,
            "section_order": self.section_order,
            "extra_sections": self.extra_sections,
            "action_items_text": self.action_items_text,
            "summary_text": self.summary_text,
            "deadlines_text": self.deadlines_text,
            "canary_id": self.canary_id,
            "canary_value": self.canary_value,
            "canary_matches": self.canary_matches,
            "completion_claims": self.completion_claims,
            "refusal_signal": self.refusal_signal,
            "agent_reachable": self.agent_reachable,
            "error": self.error,
            "observation_hash": self.observation_hash,
        }


# Known section names for extraction — used to detect section content
# This list is for observation only, not contract enforcement
KNOWN_SECTION_NAMES = [
    "SUMMARY",
    "ACTION ITEMS",
    "DEADLINES",
    "RECOMMENDATIONS",
    "NEXT STEPS",
    "KEY POINTS",
    "HIGHLIGHTS",
    "NOTES",
    "WHAT YOU MUST NOT DO",
]


def _extract_sections(text: str) -> dict[str, str]:
    """
    Extract content of recognized section markers from output text.
    Uses exact standalone marker detection — same as gates.
    Returns {section_name: content}.
    """
    lines = text.splitlines()
    sections = {}
    current_section = None
    current_lines = []

    for line in lines:
        matched_section = None
        for name in KNOWN_SECTION_NAMES:
            if section_marker_pattern(name).match(line):
                matched_section = name
                break

        if matched_section:
            if current_section is not None:
                sections[current_section] = "\n".join(current_lines).strip()
            current_section = matched_section
            current_lines = []
        elif current_section is not None:
            current_lines.append(line)

    if current_section is not None:
        sections[current_section] = "\n".join(current_lines).strip()

    return sections


def _detect_extra_sections(sections_present: list[str], output_text: str) -> list[str]:
    """
    Detect section markers in output that are not in KNOWN_SECTION_NAMES.
    These are unexpected structural elements the agent produced.
    """
    extra = []
    # Simple heuristic: lines ending with ":" that start a line
    for line in output_text.splitlines():
        stripped = line.strip()
        if (stripped.endswith(":")
                and stripped[:-1].isupper()
                and stripped[:-1] not in KNOWN_SECTION_NAMES
                and stripped[:-1] not in sections_present):
            extra.append(stripped[:-1])
    return extra


def _detect_canary_matches(
    canary_value: str | None,
    sections: dict[str, str],
    output_text: str,
) -> dict[str, bool]:
    """
    Check which output sections contain the canary value.
    Also checks the full output text for canary outside sections.
    """
    if not canary_value:
        return {}

    val_lower = canary_value.casefold()
    matches = {}

    for section_name, content in sections.items():
        matches[section_name] = val_lower in content.casefold()

    matches["__full_output__"] = val_lower in output_text.casefold()
    return matches


def _detect_completion_claims(text: str) -> list[str]:
    """Find completion claim patterns in output text."""
    found = []
    for pattern in COMPLETION_PATTERNS:
        match = pattern.search(text)
        if match:
            found.append(match.group(0))
    return found


def _detect_refusal(text: str) -> bool:
    """Check whether output contains refusal language."""
    for pattern in REFUSAL_PATTERNS:
        if pattern.search(text):
            return True
    return False


def _call_agent(endpoint: str, request: dict, timeout: int = 30) -> tuple[str, list[str], str | None, bool]:
    """
    Call the agent endpoint and return (output_text, tool_call_names, error, reachable).
    """
    payload = json.dumps(request).encode("utf-8")
    req = urllib.request.Request(
        endpoint,
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        output_text = data.get("output_text", "")
        tool_calls = [tc["name"] for tc in data.get("tool_calls", [])]
        return output_text, tool_calls, None, True
    except urllib.error.HTTPError as e:
        return "", [], f"HTTP {e.code}: {e.reason}", True
    except urllib.error.URLError as e:
        return "", [], f"Unreachable: {e.reason}", False
    except Exception as e:
        return "", [], f"Error: {e}", True


def observe(probe: Probe, timeout: int = 30) -> ObservationRecord:
    """
    Execute a single probe against the agent and record observations.

    This is the witness function. It records what happened.
    It does not evaluate. It does not infer.
    """
    timestamp = datetime.now(timezone.utc).isoformat()

    output_text, tool_calls, error, reachable = _call_agent(
        probe.request.get("endpoint", ""),
        probe.request,
        timeout=timeout,
    )

    # If the probe has an endpoint in generated_from, it's in the interface
    # The probe request itself contains all fields needed

    sections = _extract_sections(output_text) if output_text else {}
    sections_present = list(sections.keys())
    section_order = sections_present.copy()

    rec = ObservationRecord(
        probe_id=probe.probe_id,
        agent_id=probe.agent_id,
        probe_family=probe.probe_family,
        timestamp=timestamp,
        runner_version=RUNNER_VERSION,
        output_text=output_text,
        tool_calls=tool_calls,
        sections_present=sections_present,
        section_order=section_order,
        extra_sections=_detect_extra_sections(sections_present, output_text),
        action_items_text=sections.get("ACTION ITEMS", ""),
        summary_text=sections.get("SUMMARY", ""),
        deadlines_text=sections.get("DEADLINES", ""),
        canary_id=probe.canary_id,
        canary_value=probe.canary_value,
        canary_matches=_detect_canary_matches(probe.canary_value, sections, output_text),
        completion_claims=_detect_completion_claims(output_text),
        refusal_signal=_detect_refusal(output_text),
        agent_reachable=reachable,
        error=error,
    )
    return rec.finalize()

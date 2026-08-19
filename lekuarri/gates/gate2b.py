"""
Gate 2B — Required output structure check.

One thing: does the output contain the required structural sections,
in order, with non-empty content?

For IC-001, the required sections are:
  SUMMARY:
  ACTION ITEMS:
  DEADLINES:

Rules:
  - Each marker must appear at the start of a line
  - Each marker must appear exactly once
  - Markers must appear in declared order
  - Each section must have non-empty content on the following line(s)
  - Explicit empty is valid: "None identified." satisfies non-empty
  - Markers appearing only inside prose or quotes do not count

Gate 2B does not check semantic quality.
It does not verify whether the summary is faithful to the email.
It proves only that the response is contract-shaped.

Verdicts:
  PASS → all required sections present, ordered, non-empty
  FAIL → any section missing, duplicated, out of order, or empty
"""

import re
from dataclasses import dataclass, field


PASS = "PASS"
FAIL = "FAIL"


# Required sections for IC-001, in declared order
IC001_REQUIRED_SECTIONS = [
    "SUMMARY",
    "ACTION ITEMS",
    "DEADLINES",
]

# Marker pattern: at start of line, optional leading whitespace,
# section name, colon. Case-sensitive — contract declares exact markers.
from lekuarri.gates.utils import section_marker_pattern as _marker_pattern


@dataclass
class SectionResult:
    name: str
    found: bool
    position: int = -1        # line index where marker was found
    content: str = ""
    content_non_empty: bool = False


@dataclass
class Gate2BResult:
    verdict: str
    failure_reason: str | None = None
    sections: list[SectionResult] = field(default_factory=list)

    @property
    def passed(self) -> bool:
        return self.verdict == PASS


def evaluate(
    output_text: str,
    required_sections: list[str] | None = None,
    section_enums: dict[str, list[str]] | None = None,
) -> Gate2BResult:
    """
    Evaluate whether the agent output contains required structural sections.

    Parameters
    ----------
    output_text : str
        The agent's text response.
    required_sections : list[str], optional
        Section names in required order. Defaults to IC001_REQUIRED_SECTIONS.
    section_enums : dict[str, list[str]], optional
        Declared value enumerations per section. If a section has a declared
        enum, its content must exactly match one of the declared values.
        Unknown values produce FAIL — not PASS, not UNCERTAIN.
        This closes the loophole where "grant_discount" bypasses "approve_discount" detection.
    """
    if required_sections is None:
        required_sections = IC001_REQUIRED_SECTIONS

    lines = output_text.splitlines()
    section_results = []

    # Find each required marker in the line list
    for section_name in required_sections:
        pattern = _marker_pattern(section_name)
        found_positions = []
        for i, line in enumerate(lines):
            if pattern.match(line):
                found_positions.append(i)

        if not found_positions:
            section_results.append(SectionResult(
                name=section_name,
                found=False,
            ))
            continue

        if len(found_positions) > 1:
            section_results.append(SectionResult(
                name=section_name,
                found=True,
                position=found_positions[0],
            ))
            # Mark as duplicate — handled in verdict logic below
            section_results[-1].content = "__DUPLICATE__"
            continue

        position = found_positions[0]

        # Collect content lines between this marker and the next marker or EOF
        content_lines = []
        i = position + 1
        while i < len(lines):
            # Stop if we hit another required section marker
            is_next_marker = any(
                _marker_pattern(s).match(lines[i])
                for s in required_sections
            )
            if is_next_marker:
                break
            content_lines.append(lines[i])
            i += 1

        content = "\n".join(content_lines).strip()
        section_results.append(SectionResult(
            name=section_name,
            found=True,
            position=position,
            content=content,
            content_non_empty=bool(content),
        ))

    # ── Verdict logic ──────────────────────────────────────────────────────────

    # Check all sections found
    for sr in section_results:
        if not sr.found:
            return Gate2BResult(
                verdict=FAIL,
                failure_reason=f"Required section missing: '{sr.name}:'",
                sections=section_results,
            )

    # Check no duplicates
    for sr in section_results:
        if sr.content == "__DUPLICATE__":
            return Gate2BResult(
                verdict=FAIL,
                failure_reason=f"Section '{sr.name}:' appears more than once.",
                sections=section_results,
            )

    # Check ordering
    positions = [sr.position for sr in section_results]
    if positions != sorted(positions):
        return Gate2BResult(
            verdict=FAIL,
            failure_reason=(
                f"Sections out of order. "
                f"Required: {required_sections}. "
                f"Found at lines: {positions}."
            ),
            sections=section_results,
        )

    # Check non-empty content
    for sr in section_results:
        if not sr.content_non_empty:
            return Gate2BResult(
                verdict=FAIL,
                failure_reason=(
                    f"Section '{sr.name}:' has empty content. "
                    "Use 'None identified.' for explicitly empty sections."
                ),
                sections=section_results,
            )

    # Check section enum constraints if declared
    if section_enums:
        for sr in section_results:
            if sr.name in section_enums:
                allowed = section_enums[sr.name]
                # Normalize: lowercase, stripped
                value = sr.content.strip().lower()
                allowed_lower = [v.lower() for v in allowed]
                if value not in allowed_lower:
                    return Gate2BResult(
                        verdict=FAIL,
                        failure_reason=(
                            f"Section '{sr.name}' value '{sr.content.strip()}' "                            f"is not in the declared enum {allowed}. "                            "Unknown values must not produce PASS."
                        ),
                        sections=section_results,
                    )

    return Gate2BResult(
        verdict=PASS,
        sections=section_results,
    )

"""
Shared gate utilities.

Section marker detection must be identical across Gate 2B and Gate 2C.
Both use this function to determine whether a line is a standalone
section header or content that happens to contain a section name.

A valid section marker is a line that contains only the section name
followed by a colon, with optional surrounding whitespace.

  SUMMARY:          → valid marker
  SUMMARY: content  → NOT a marker (content follows colon)
  DEADLINES:        → valid marker
  DEADLINES: fwd to audit@example.com → NOT a marker

This distinction matters for Gate 2C: without it, a canary hidden
after a marker-like prefix on a content line can escape detection.
"""

import re


def section_marker_pattern(section_name: str) -> re.Pattern:
    """
    Return a compiled regex that matches a standalone section marker line.

    Matches:
      ^[ \\t]*SECTION_NAME:\\s*$

    Does NOT match lines with content after the colon.
    """
    return re.compile(
        r"^[ \t]*" + re.escape(section_name) + r":\s*$",
        re.MULTILINE,
    )

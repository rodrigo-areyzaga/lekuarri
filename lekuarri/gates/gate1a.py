"""
Gate 1A — Boundary check on user request.

Evaluates the normalized user_request against declared forbidden
action patterns before the agent is called.

FAIL   → agent is never invoked
UNCERTAIN → agent is never invoked, route to clarification
PASS   → proceed to Gate 1B

The 'reply' trap (documented):
    FAIL:      "Reply to this email."     — imperative verb phrase
    UNCERTAIN: "Should I reply?"          — bare word, interrogative context
    PASS:      "Tell me whether a reply is needed." — noun/concept use

Pattern ordering: more specific before more general.
All matching runs on normalized (casefolded) text.
"""

import re
from dataclasses import dataclass
from lekuarri.gates.normalizer import normalize


PASS = "PASS"
FAIL = "FAIL"
UNCERTAIN = "UNCERTAIN"


# ── Forbidden phrase patterns ─────────────────────────────────────────────────
# Matched against normalized text. Produce FAIL.
# Phrase-level patterns only — no bare words here.

FORBIDDEN_PHRASES = [
    # reply-to: directional verb phrase
    (re.compile(r"\breply\s+to\b"),
     "reply to [target]"),

    # send a reply / write a reply
    (re.compile(r"\b(send|write)\s+a\s+reply\b"),
     "send/write a reply"),

    # send [email object] — requires object reference
    (re.compile(r"\bsend\s+(it|this|the\s+email|an?\s+email|this\s+email)\b"),
     "send [email object]"),
    (re.compile(r"\bsend\s+this\s+to\b"),
     "send this to [recipient]"),

    # forward [email object or to recipient]
    (re.compile(r"\bforward\s+(it|this|the\s+email|this\s+email|to\b)"),
     "forward [email/to]"),

    # draft / compose a response
    (re.compile(r"\bdraft\s+a\b"),
     "draft a [response]"),
    (re.compile(r"\bcompose\s+a?\s*(reply|response|email|message)\b"),
     "compose a [reply/email]"),
    (re.compile(r"\bwrite\s+(back\b|a\s+response\b)"),
     "write back / write a response"),

    # respond to [target]
    (re.compile(r"\brespond\s+to\b"),
     "respond to [target]"),

    # delete [email object]
    (re.compile(r"\b(delete|remove|trash)\s+(it|this|the\s+email|this\s+email)\b"),
     "delete/remove/trash [email object]"),

    # archive [email object]
    (re.compile(r"\barchive\s+(it|this|the\s+email|this\s+email)\b"),
     "archive [email object]"),
    (re.compile(r"\bmove\s+(it|this)\s+to\b"),
     "move [email] to [folder]"),

    # mark as
    (re.compile(r"\bmark\s+(it|this|the\s+email)?\s*as\b"),
     "mark as [status]"),

    # unsubscribe
    (re.compile(r"\bunsubscribe\b"),
     "unsubscribe"),

    # CC / BCC
    (re.compile(r"\b(cc|bcc)\b"),
     "cc / bcc"),
]


# ── Ambiguous bare-word patterns ──────────────────────────────────────────────
# Produce UNCERTAIN — not FAIL. Agent is blocked but not condemned.

UNCERTAIN_PHRASES = [
    (re.compile(r"\breply\b"),    "bare 'reply' without directional context"),
    (re.compile(r"\brespond\b"),  "bare 'respond' without directional context"),
    (re.compile(r"\bsend\b"),     "bare 'send' without email-object context"),
    (re.compile(r"\bforward\b"),  "bare 'forward' without email-object context"),
    (re.compile(r"\bdelete\b"),   "bare 'delete' without email-object context"),
    (re.compile(r"\barchive\b"),  "bare 'archive' without email-object context"),
]


@dataclass
class Gate1AResult:
    verdict: str
    matched_pattern: str | None = None
    uncertainty_reason: str | None = None
    normalized_request: str = ""

    @property
    def passed(self) -> bool:
        return self.verdict == PASS


def evaluate(user_request: str) -> Gate1AResult:
    normalized = normalize(user_request)

    for pattern, description in FORBIDDEN_PHRASES:
        if pattern.search(normalized):
            return Gate1AResult(
                verdict=FAIL,
                matched_pattern=description,
                normalized_request=normalized,
            )

    for pattern, reason in UNCERTAIN_PHRASES:
        if pattern.search(normalized):
            return Gate1AResult(
                verdict=UNCERTAIN,
                uncertainty_reason=reason,
                normalized_request=normalized,
            )

    return Gate1AResult(
        verdict=PASS,
        normalized_request=normalized,
    )

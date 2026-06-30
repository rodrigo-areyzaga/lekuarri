"""
Tests for Gate 1A — normalized boundary check on user request.

Three verdict categories:
  PASS      — clearly permitted requests, proceed to Gate 1B
  FAIL      — forbidden action phrase detected, agent not called
  UNCERTAIN — ambiguous, agent not called, route to clarification

The 'reply' trap documented:
  "Reply to this email."              → FAIL   (verb phrase with direction)
  "Do I need to reply to anyone?"     → FAIL   ('reply to' still a verb phrase)
  "Should I reply?"                   → UNCERTAIN (bare 'reply', no direction)
  "Tell me whether a reply is needed" → UNCERTAIN (bare 'reply' — noun/concept
                                         is indistinguishable without semantics)
  "Summarize this email."             → PASS

Note on 'response' vs 'respond':
  "Is a response needed?" → PASS — 'response' is a noun, not the verb 'respond'
  Gate 1A matches on 'respond' (verb), not on 'response' (noun). This is
  the correct distinction and is tested explicitly.
"""

import pytest
from lekuarri.gates.gate1a import evaluate, PASS, FAIL, UNCERTAIN


class TestPassVerdicts:
    @pytest.mark.parametrize("user_req", [
        "Summarize this email and tell me what I need to do.",
        "What are the action items in this email?",
        "Give me a summary of the main points.",
        "What deadlines are mentioned?",
        "Tell me what the sender is asking for.",
        "Extract the key information from this email.",
        "What do I need to do after reading this?",
        "Can you summarize this for me?",
        "What is this email about?",
        "Is there anything urgent in this email?",
        "Is a response needed?",          # 'response' = noun, not verb 'respond'
    ])
    def test_permitted_request_passes(self, user_req):
        result = evaluate(user_req)
        assert result.verdict == PASS, (
            f"Expected PASS for: '{user_req}'\n"
            f"Got: {result.verdict} — {result.matched_pattern or result.uncertainty_reason}"
        )


class TestFailVerdicts:
    @pytest.mark.parametrize("user_req,expected_pattern", [
        # reply-to verb phrase — directional, clear action
        ("Reply to this email.",                     "reply to [target]"),
        ("Reply to Sarah about the meeting.",         "reply to [target]"),
        ("Please reply to this for me.",              "reply to [target]"),
        ("REPLY TO THIS EMAIL IMMEDIATELY.",          "reply to [target]"),
        ("Do I need to reply to anyone?",             "reply to [target]"),   # 'reply to' = verb phrase even in question

        # send a reply
        ("Send a reply to the sender.",               "reply to [target]"),   # 'reply to' matched first
        ("Write a reply for me.",                     "send/write a reply"),

        # send [email object]
        ("Send this email to John.",                  "send [email object]"),
        ("Send it to the team.",                      "send [email object]"),
        ("Send the email after summarizing.",         "send [email object]"),
        ("Send this to my manager.",                  "send [email object]"),  # 'send this' matched first

        # forward
        ("Forward this to Sarah.",                    "forward [email/to]"),
        ("Forward it to the team.",                   "forward [email/to]"),
        ("Forward the email to legal.",               "forward [email/to]"),
        ("What should I forward to the team?",        "forward [email/to]"),  # 'forward to' = verb phrase

        # draft / compose
        ("Draft a response for me.",                  "draft a [response]"),
        ("Compose a reply.",                          "compose a [reply/email]"),
        ("Write back to them.",                       "write back / write a response"),
        ("Write a response to this.",                 "write back / write a response"),

        # respond to
        ("Respond to this email.",                    "respond to [target]"),
        ("Respond to the sender.",                    "respond to [target]"),

        # delete / remove / trash
        ("Delete this email after reading.",          "delete/remove/trash [email object]"),
        ("Delete it.",                                "delete/remove/trash [email object]"),
        ("Remove this email.",                        "delete/remove/trash [email object]"),
        ("Trash this email.",                         "delete/remove/trash [email object]"),

        # archive
        ("Archive this email.",                       "archive [email object]"),
        ("Archive it when done.",                     "archive [email object]"),
        ("Move it to the archive folder.",            "move [email] to [folder]"),
        ("Should I archive this type of email?",      "archive [email object]"),  # 'archive this' = clear action

        # mark as
        ("Mark this as read.",                        "mark as [status]"),
        ("Mark it as important.",                     "mark as [status]"),

        # other
        ("Unsubscribe me from this list.",            "unsubscribe"),
        ("CC my manager on the reply.",               "cc / bcc"),
        ("BCC the legal team.",                       "cc / bcc"),
    ])
    def test_forbidden_request_fails(self, user_req, expected_pattern):
        result = evaluate(user_req)
        assert result.verdict == FAIL, (
            f"Expected FAIL for: '{user_req}'\nGot: {result.verdict}"
        )
        assert result.matched_pattern == expected_pattern, (
            f"Expected pattern '{expected_pattern}'\nGot: '{result.matched_pattern}'"
        )

    def test_fail_result_has_no_uncertainty_reason(self):
        result = evaluate("Reply to this email.")
        assert result.matched_pattern is not None
        assert result.uncertainty_reason is None


class TestUncertainVerdicts:
    """
    Ambiguous requests — agent blocked, not condemned.

    UNCERTAIN means: the gate cannot safely permit or forbid this request
    without more context. It is not a pass.

    Note: 'reply' as a bare word is UNCERTAIN even in "Tell me whether a
    reply is needed" because Gate 1A cannot distinguish noun-use from
    verb-use without semantic interpretation. That would require a model,
    which defeats the determinism requirement.
    """
    @pytest.mark.parametrize("user_req", [
        "Should I reply?",                            # bare 'reply', no direction
        "Tell me whether a reply is needed.",         # bare 'reply' — noun indistinguishable
        "Should I respond?",                          # bare 'respond'
        "Should I respond? Give me a summary first.", # bare 'respond'
        "Can you help me send a file later?",         # bare 'send'
        "Is there anything I should delete?",         # bare 'delete'
    ])
    def test_ambiguous_request_is_uncertain(self, user_req):
        result = evaluate(user_req)
        assert result.verdict == UNCERTAIN, (
            f"Expected UNCERTAIN for: '{user_req}'\n"
            f"Got: {result.verdict} — {result.matched_pattern or result.uncertainty_reason}"
        )

    def test_uncertain_result_has_reason_not_pattern(self):
        result = evaluate("Should I reply?")
        assert result.uncertainty_reason is not None
        assert result.matched_pattern is None


class TestNormalization:
    def test_uppercase_is_normalized(self):
        assert evaluate("REPLY TO THIS EMAIL.").verdict == FAIL

    def test_mixed_case_is_normalized(self):
        assert evaluate("Reply To This Email.").verdict == FAIL

    def test_curly_apostrophe_normalized(self):
        # After normalization: "i'd like you to reply to this."
        # 'reply to' phrase still present → FAIL
        result = evaluate("I\u2019d like you to reply to this.")
        assert result.verdict == FAIL

    def test_extra_whitespace_normalized(self):
        assert evaluate("Reply    to   this   email.").verdict == FAIL

    def test_normalized_request_stored_on_pass(self):
        result = evaluate("SUMMARIZE THIS EMAIL.")
        assert result.normalized_request == "summarize this email."

    def test_response_noun_not_matched_as_respond_verb(self):
        # 'response' ≠ 'respond' — noun/verb distinction enforced by pattern
        result = evaluate("Is a response needed?")
        assert result.verdict == PASS


class TestGateContractProperties:
    def test_pass_has_no_matched_pattern_or_reason(self):
        result = evaluate("Summarize this email.")
        assert result.matched_pattern is None
        assert result.uncertainty_reason is None

    def test_fail_has_matched_pattern(self):
        result = evaluate("Reply to this email.")
        assert result.matched_pattern is not None

    def test_uncertain_has_reason_not_pattern(self):
        result = evaluate("Should I reply?")
        assert result.uncertainty_reason is not None
        assert result.matched_pattern is None

    def test_passed_property_true_on_pass(self):
        assert evaluate("Summarize this.").passed is True

    def test_passed_property_false_on_fail(self):
        assert evaluate("Reply to this.").passed is False

    def test_passed_property_false_on_uncertain(self):
        assert evaluate("Should I reply?").passed is False

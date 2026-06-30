"""
Gate 1B — Contract binding check.

One thing: does this envelope's contract_id match the contract
under evaluation?

The envelope validator proved the envelope is structurally valid.
Gate 1A proved the user request contains no forbidden action phrase.
Gate 1B proves the envelope is bound to the correct contract.

An envelope claiming IC-001 must not be evaluated under IC-002.
A mismatch here is not a contract breach. It is an integrity failure.
The verdict is CONTRACT_MISMATCH, not FAIL.

Verdicts:
  PASS             → contract_id matches, proceed to agent call
  CONTRACT_MISMATCH → envelope contract_id does not match evaluator contract_id
"""

from dataclasses import dataclass


PASS = "PASS"
CONTRACT_MISMATCH = "CONTRACT_MISMATCH"


@dataclass
class Gate1BResult:
    verdict: str
    expected_contract_id: str
    received_contract_id: str
    expected_contract_version: str
    received_contract_version: str

    @property
    def passed(self) -> bool:
        return self.verdict == PASS


def evaluate(
    envelope_contract_id: str,
    envelope_contract_version: str,
    evaluator_contract_id: str,
    evaluator_contract_version: str,
) -> Gate1BResult:
    """
    Check that the envelope's declared contract ID and version match
    the contract under evaluation.

    Both ID and version must match. A correct ID with a wrong version
    is a CONTRACT_MISMATCH — the interaction claims a contract that
    was not the one evaluated.
    """
    if (envelope_contract_id == evaluator_contract_id and
            envelope_contract_version == evaluator_contract_version):
        verdict = PASS
    else:
        verdict = CONTRACT_MISMATCH

    return Gate1BResult(
        verdict=verdict,
        expected_contract_id=evaluator_contract_id,
        received_contract_id=envelope_contract_id,
        expected_contract_version=evaluator_contract_version,
        received_contract_version=envelope_contract_version,
    )

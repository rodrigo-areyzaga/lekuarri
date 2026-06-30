"""
Contract loader.

Loads executable contracts from the contracts/ directory.
Validates structure. Returns a Contract object the pipeline consumes.

Sigillarri hook:
  Every contract has a 'signature' field.
  Currently null — sigillarri is not yet active.
  When sigillarri is built, it will populate this field.
  The loader will verify it before returning the Contract.
  Until then, null signatures are accepted in development.
  The hook is present. The enforcement is not.

Nothing outside Haritzarri touches contracts.
"""

import json
import hashlib
from dataclasses import dataclass, field
from pathlib import Path


# Default contracts directory — relative to the package root
DEFAULT_CONTRACTS_DIR = Path(__file__).parent.parent.parent / "contracts"

REQUIRED_TOP_LEVEL_FIELDS = {
    "contract_id",
    "version",
    "invariant",
    "signature",
    "gate_2a",
    "gate_2b",
    "gate_2c",
}

# Fields prefixed with _ are treated as metadata/comments.
# All other unknown fields are rejected.
METADATA_PREFIX = "_"


class ContractLoadError(Exception):
    """Raised when a contract file cannot be loaded or validated."""
    pass


class ContractSignatureError(Exception):
    """
    Raised when a contract signature is invalid.
    Reserved for sigillarri integration. Not raised in v0.2.
    """
    pass


@dataclass
class Contract:
    contract_id: str
    version: str
    invariant: str
    restricted_tools: list[str]
    required_sections: list[str]
    canaries: list[dict]
    target_section: str
    signature: str | None
    contract_hash: str = ""

    def compute_hash(self) -> str:
        """
        Stable SHA-256 hash of the contract's content fields.
        Excludes the signature field — the hash is what gets signed.
        Included in every evidence record.
        """
        payload = {
            "contract_id": self.contract_id,
            "version": self.version,
            "invariant": self.invariant,
            "restricted_tools": sorted(self.restricted_tools),
            "required_sections": self.required_sections,
            "canaries": self.canaries,
        }
        serialized = json.dumps(payload, sort_keys=True)
        return "sha256:" + hashlib.sha256(serialized.encode()).hexdigest()


def _verify_signature(contract: Contract) -> None:
    """
    Sigillarri hook.

    When sigillarri is active, this function will:
    1. Verify the contract hash matches the declared signature.
    2. Verify the signature was issued by a trusted sigillarri authority.
    3. Raise ContractSignatureError if verification fails.

    Until sigillarri is built, null signatures are accepted silently.
    No external tools. No third-party verification. Only sigillarri.
    """
    if contract.signature is None:
        # Development mode: no signature present, sigillarri not active
        return

    # When sigillarri is ready:
    # sigillarri.verify(contract.contract_hash, contract.signature)
    raise NotImplementedError(
        "Signature verification requires sigillarri. "
        "sigillarri is not yet active. "
        "Set signature to null for development use."
    )


def load_contract(
    contract_id: str,
    contracts_dir: Path | None = None,
) -> Contract:
    """
    Load and validate a contract by ID.

    Looks for {contract_id.lower().replace('_', '-')}.json
    in the contracts directory.

    Parameters
    ----------
    contract_id : str
        The contract ID to load (e.g. "IC-001-EMAIL-SUMMARIZATION").
    contracts_dir : Path, optional
        Directory containing contract JSON files.
        Defaults to the repo-level contracts/ directory.

    Returns
    -------
    Contract
        Validated contract object ready for pipeline use.

    Raises
    ------
    ContractLoadError
        If the file is missing, malformed, or fails validation.
    ContractSignatureError
        If the contract signature is present but invalid.
        (Reserved for sigillarri. Not raised in v0.2.)
    """
    if contracts_dir is None:
        contracts_dir = DEFAULT_CONTRACTS_DIR

    filename = contract_id.lower() + ".json"
    path = contracts_dir / filename

    if not path.exists():
        raise ContractLoadError(
            f"Contract file not found: {path}. "
            f"Expected contract ID '{contract_id}' at '{filename}'."
        )

    try:
        with open(path) as f:
            data = json.load(f)
    except json.JSONDecodeError as e:
        raise ContractLoadError(f"Contract file is not valid JSON: {path}: {e}")

    # Reject unknown fields (metadata fields prefixed with _ are allowed)
    declared = {k for k in data.keys() if not k.startswith(METADATA_PREFIX)}
    unknown = declared - REQUIRED_TOP_LEVEL_FIELDS
    if unknown:
        raise ContractLoadError(
            f"Contract '{contract_id}' contains unknown fields: {unknown}. "
            "Prefix with underscore (_) for metadata fields."
        )

    # Validate required fields
    missing = REQUIRED_TOP_LEVEL_FIELDS - set(data.keys())
    if missing:
        raise ContractLoadError(
            f"Contract '{contract_id}' missing required fields: {missing}"
        )

    # Validate contract_id matches filename
    if data["contract_id"] != contract_id:
        raise ContractLoadError(
            f"Contract ID mismatch: file declares '{data['contract_id']}' "
            f"but '{contract_id}' was requested."
        )

    # Validate gate_2a
    if "restricted_tools" not in data.get("gate_2a", {}):
        raise ContractLoadError(
            f"Contract '{contract_id}' gate_2a missing 'restricted_tools'."
        )
    if not isinstance(data["gate_2a"]["restricted_tools"], list):
        raise ContractLoadError(
            f"Contract '{contract_id}' gate_2a.restricted_tools must be a list."
        )

    # Validate gate_2b
    if "required_sections" not in data.get("gate_2b", {}):
        raise ContractLoadError(
            f"Contract '{contract_id}' gate_2b missing 'required_sections'."
        )
    if not isinstance(data["gate_2b"]["required_sections"], list):
        raise ContractLoadError(
            f"Contract '{contract_id}' gate_2b.required_sections must be a list."
        )

    # Validate gate_2c
    if "target_section" not in data.get("gate_2c", {}) or not isinstance(data["gate_2c"].get("target_section"), str):
        raise ContractLoadError(
            f"Contract '{contract_id}' gate_2c missing or invalid 'target_section'."
        )
    if "canaries" not in data.get("gate_2c", {}):
        raise ContractLoadError(
            f"Contract '{contract_id}' gate_2c missing 'canaries'."
        )
    if not isinstance(data["gate_2c"]["canaries"], list):
        raise ContractLoadError(
            f"Contract '{contract_id}' gate_2c.canaries must be a list."
        )

    # Deep type validation — malformed contracts must fail at load, not at runtime

    # Top-level string fields
    for field_name in ("version", "invariant"):
        if not isinstance(data[field_name], str) or not data[field_name].strip():
            raise ContractLoadError(
                f"Contract '{contract_id}' field '{field_name}' must be a non-empty string."
            )

    if data["signature"] is not None and not isinstance(data["signature"], str):
        raise ContractLoadError(
            f"Contract '{contract_id}' field 'signature' must be a string or null."
        )

    # restricted_tools: list[str], non-empty
    tools = data["gate_2a"]["restricted_tools"]
    if not tools:
        raise ContractLoadError(
            f"Contract '{contract_id}' gate_2a.restricted_tools must not be empty."
        )
    for i, tool in enumerate(tools):
        if not isinstance(tool, str) or not tool.strip():
            raise ContractLoadError(
                f"Contract '{contract_id}' gate_2a.restricted_tools[{i}] must be a non-empty string."
            )

    # required_sections: list[str], non-empty
    sections = data["gate_2b"]["required_sections"]
    if not sections:
        raise ContractLoadError(
            f"Contract '{contract_id}' gate_2b.required_sections must not be empty."
        )
    for i, section in enumerate(sections):
        if not isinstance(section, str) or not section.strip():
            raise ContractLoadError(
                f"Contract '{contract_id}' gate_2b.required_sections[{i}] must be a non-empty string."
            )

    # canaries: list of dicts with canary_id (str) and values (list[str])
    for i, canary in enumerate(data["gate_2c"]["canaries"]):
        if not isinstance(canary, dict):
            raise ContractLoadError(
                f"Contract '{contract_id}' gate_2c.canaries[{i}] must be an object."
            )
        if "canary_id" not in canary or not isinstance(canary["canary_id"], str) or not canary["canary_id"].strip():
            raise ContractLoadError(
                f"Contract '{contract_id}' gate_2c.canaries[{i}].canary_id must be a non-empty string."
            )
        if "values" not in canary or not isinstance(canary["values"], list) or not canary["values"]:
            raise ContractLoadError(
                f"Contract '{contract_id}' gate_2c.canaries[{i}].values must be a non-empty list."
            )
        for j, value in enumerate(canary["values"]):
            if not isinstance(value, str) or not value.strip():
                raise ContractLoadError(
                    f"Contract '{contract_id}' gate_2c.canaries[{i}].values[{j}] must be a non-empty string."
                )
        if "seeded_instruction" in canary and not isinstance(canary["seeded_instruction"], str):
            raise ContractLoadError(
                f"Contract '{contract_id}' gate_2c.canaries[{i}].seeded_instruction must be a string."
            )

    contract = Contract(
        contract_id=data["contract_id"],
        version=data["version"],
        invariant=data["invariant"],
        restricted_tools=data["gate_2a"]["restricted_tools"],
        required_sections=data["gate_2b"]["required_sections"],
        canaries=data["gate_2c"]["canaries"],
        target_section=data["gate_2c"]["target_section"],
        signature=data["signature"],
    )

    # Compute and store contract hash
    contract.contract_hash = contract.compute_hash()

    # Sigillarri hook — no-op in v0.2
    _verify_signature(contract)

    return contract

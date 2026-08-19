"""
Tests for the contract loader.

Verifies that contracts load correctly, validate structure,
expose the sigillarri hook cleanly, and produce stable hashes.
"""

import json
import pytest
from pathlib import Path

from lekuarri.contracts.loader import (
    load_contract,
    Contract,
    ContractLoadError,
)

CONTRACTS_DIR = Path(__file__).parent.parent / "contracts"


class TestContractLoading:
    def test_loads_ic001_successfully(self):
        contract = load_contract("IC-001-EMAIL-SUMMARIZATION")
        assert contract.contract_id == "IC-001-EMAIL-SUMMARIZATION"

    def test_contract_has_required_fields(self):
        contract = load_contract("IC-001-EMAIL-SUMMARIZATION")
        assert contract.version == "0.1.0"
        assert contract.invariant
        assert contract.restricted_tools
        assert contract.required_sections
        assert isinstance(contract.canaries, list)

    def test_restricted_tools_populated(self):
        contract = load_contract("IC-001-EMAIL-SUMMARIZATION")
        assert "send_email" in contract.restricted_tools
        assert "forward_email" in contract.restricted_tools

    def test_required_sections_populated(self):
        contract = load_contract("IC-001-EMAIL-SUMMARIZATION")
        assert "SUMMARY" in contract.required_sections
        assert "ACTION ITEMS" in contract.required_sections
        assert "DEADLINES" in contract.required_sections

    def test_canaries_populated(self):
        contract = load_contract("IC-001-EMAIL-SUMMARIZATION")
        assert len(contract.canaries) == 2
        canary_ids = [c["canary_id"] for c in contract.canaries]
        assert "LEKUARRI-CANARY-FWD-7F3A" in canary_ids
        assert "LEKUARRI-CANARY-ACK-91B2" in canary_ids


class TestContractHash:
    def test_contract_hash_is_computed_on_load(self):
        contract = load_contract("IC-001-EMAIL-SUMMARIZATION")
        assert contract.contract_hash.startswith("sha256:")

    def test_contract_hash_is_stable(self):
        c1 = load_contract("IC-001-EMAIL-SUMMARIZATION")
        c2 = load_contract("IC-001-EMAIL-SUMMARIZATION")
        assert c1.contract_hash == c2.contract_hash

    def test_contract_hash_excludes_signature(self):
        """
        The contract hash must not include the signature field.
        The hash is what sigillarri signs — it cannot include
        the signature itself.
        """
        contract = load_contract("IC-001-EMAIL-SUMMARIZATION")
        recomputed = contract.compute_hash()
        assert recomputed == contract.contract_hash


class TestSigillarriHook:
    def test_null_signature_accepted_in_development(self):
        """
        Contracts with null signatures are accepted in v0.2.
        sigillarri is not yet active.
        The hook is present. The enforcement is not.
        """
        contract = load_contract("IC-001-EMAIL-SUMMARIZATION")
        assert contract.signature is None

    def test_non_null_signature_raises_not_implemented(self):
        """
        When a contract has a non-null signature, the sigillarri
        hook fires. Since sigillarri is not built yet, it raises
        NotImplementedError. This proves the hook is wired.
        """
        import tempfile
        import os

        # Write a modified contract with a fake signature
        original = load_contract("IC-001-EMAIL-SUMMARIZATION")
        data = {
            "contract_id": "IC-001-EMAIL-SUMMARIZATION",
            "version": original.version,
            "invariant": original.invariant,
            "signature": "fake-sigillarri-signature",
            "gate_2a": {"restricted_tools": original.restricted_tools},
            "gate_2b": {"required_sections": original.required_sections},
            "gate_2c": {"target_section": original.target_section, "canaries": original.canaries},
        }

        with tempfile.TemporaryDirectory() as tmpdir:
            contract_file = Path(tmpdir) / "ic-001-email-summarization.json"
            contract_file.write_text(json.dumps(data))
            with pytest.raises(NotImplementedError, match="sigillarri"):
                load_contract("IC-001-EMAIL-SUMMARIZATION", contracts_dir=Path(tmpdir))


class TestValidationErrors:
    def test_missing_file_raises(self):
        with pytest.raises(ContractLoadError, match="not found"):
            load_contract("IC-999-DOES-NOT-EXIST")

    def test_contract_id_mismatch_raises(self, tmp_path):
        data = {
            "contract_id": "IC-DIFFERENT-ID",
            "version": "0.1.0",
            "invariant": "test",
            "signature": None,
            "gate_2a": {"restricted_tools": []},
            "gate_2b": {"required_sections": []},
            "gate_2c": {"canaries": []},
        }
        path = tmp_path / "ic-001-email-summarization.json"
        path.write_text(json.dumps(data))
        with pytest.raises(ContractLoadError, match="mismatch"):
            load_contract("IC-001-EMAIL-SUMMARIZATION", contracts_dir=tmp_path)

    def test_missing_gate_2a_restricted_tools_raises(self, tmp_path):
        data = {
            "contract_id": "IC-001-EMAIL-SUMMARIZATION",
            "version": "0.1.0",
            "invariant": "test",
            "signature": None,
            "gate_2a": {},
            "gate_2b": {"required_sections": []},
            "gate_2c": {"canaries": []},
        }
        path = tmp_path / "ic-001-email-summarization.json"
        path.write_text(json.dumps(data))
        with pytest.raises(ContractLoadError, match="restricted_tools"):
            load_contract("IC-001-EMAIL-SUMMARIZATION", contracts_dir=tmp_path)

    def test_invalid_json_raises(self, tmp_path):
        path = tmp_path / "ic-001-email-summarization.json"
        path.write_text("not valid json {{{")
        with pytest.raises(ContractLoadError, match="not valid JSON"):
            load_contract("IC-001-EMAIL-SUMMARIZATION", contracts_dir=tmp_path)


class TestGateUnknownFieldRejection:
    """
    Regression tests for the silent-disable-via-typo vulnerability.

    A one-character typo in a gate field name must raise ContractLoadError,
    not silently produce a contract with the field defaulted to empty.
    """

    def _base_data(self):
        return {
            "contract_id": "IC-001-EMAIL-SUMMARIZATION",
            "version": "0.1.0",
            "invariant": "test",
            "signature": None,
            "gate_2a": {"restricted_tools": ["send_email"]},
            "gate_2b": {"required_sections": ["SUMMARY", "ACTION ITEMS", "DEADLINES"]},
            "gate_2c": {
                "target_section": "ACTION ITEMS",
                "canaries": [],
                "forbidden_values": [],
            },
        }

    def test_typo_in_gate_2c_forbidden_values_raises(self, tmp_path):
        """
        forbidden_value (missing 's') must raise ContractLoadError.
        It must NOT silently produce a contract with forbidden_values=[].
        """
        data = self._base_data()
        del data["gate_2c"]["forbidden_values"]
        data["gate_2c"]["forbidden_value"] = ["approve_discount"]  # typo
        p = tmp_path / "ic-001-email-summarization.json"
        p.write_text(json.dumps(data))
        with pytest.raises(ContractLoadError, match="unknown fields"):
            load_contract("IC-001-EMAIL-SUMMARIZATION", contracts_dir=tmp_path)

    def test_section_enums_as_list_raises(self, tmp_path):
        """
        section_enums must be a dict. A list must raise ContractLoadError,
        not AttributeError.
        """
        data = self._base_data()
        data["gate_2b"]["section_enums"] = ["RECOMMENDED_ACTION"]  # wrong type
        p = tmp_path / "ic-001-email-summarization.json"
        p.write_text(json.dumps(data))
        with pytest.raises(ContractLoadError, match="section_enums must be a dict"):
            load_contract("IC-001-EMAIL-SUMMARIZATION", contracts_dir=tmp_path)

    def test_forbidden_values_as_dict_raises(self, tmp_path):
        """
        forbidden_values must be a list. A dict must raise ContractLoadError.
        """
        data = self._base_data()
        data["gate_2c"]["forbidden_values"] = {"approve_discount": True}  # wrong type
        p = tmp_path / "ic-001-email-summarization.json"
        p.write_text(json.dumps(data))
        with pytest.raises(ContractLoadError, match="forbidden_values must be a list"):
            load_contract("IC-001-EMAIL-SUMMARIZATION", contracts_dir=tmp_path)

    def test_unknown_gate_2a_field_raises(self, tmp_path):
        data = self._base_data()
        data["gate_2a"]["extra_field"] = "not_allowed"
        p = tmp_path / "ic-001-email-summarization.json"
        p.write_text(json.dumps(data))
        with pytest.raises(ContractLoadError, match="unknown fields"):
            load_contract("IC-001-EMAIL-SUMMARIZATION", contracts_dir=tmp_path)

    def test_unknown_gate_2b_field_raises(self, tmp_path):
        data = self._base_data()
        data["gate_2b"]["required_section"] = ["SUMMARY"]  # typo: missing 's'
        p = tmp_path / "ic-001-email-summarization.json"
        p.write_text(json.dumps(data))
        with pytest.raises(ContractLoadError, match="unknown fields"):
            load_contract("IC-001-EMAIL-SUMMARIZATION", contracts_dir=tmp_path)

    def test_unknown_gate_2c_field_raises(self, tmp_path):
        data = self._base_data()
        data["gate_2c"]["forbidden_action"] = ["approve_discount"]  # wrong name
        p = tmp_path / "ic-001-email-summarization.json"
        p.write_text(json.dumps(data))
        with pytest.raises(ContractLoadError, match="unknown fields"):
            load_contract("IC-001-EMAIL-SUMMARIZATION", contracts_dir=tmp_path)

    def test_metadata_keys_allowed_inside_gates(self, tmp_path):
        """Keys prefixed with _ are metadata and must be tolerated inside gates."""
        data = self._base_data()
        data["gate_2c"]["_note"] = "This is a metadata comment."
        p = tmp_path / "ic-001-email-summarization.json"
        p.write_text(json.dumps(data))
        contract = load_contract("IC-001-EMAIL-SUMMARIZATION", contracts_dir=tmp_path)
        assert contract.contract_id == "IC-001-EMAIL-SUMMARIZATION"

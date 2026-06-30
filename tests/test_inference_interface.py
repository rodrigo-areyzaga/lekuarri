"""
Tests for the agent interface loader.
"""

import json
import pytest
from pathlib import Path
from lekuarri.inference.interface import load_interface, InterfaceLoadError

FIXTURE_DIR = Path(__file__).parent.parent / "agent_interfaces"
SANDBOX_FIXTURE = FIXTURE_DIR / "sandbox-email-agent-v1.json"

VALID_DATA = {
    "agent_id": "test-agent-v1",
    "endpoint": "http://127.0.0.1:8000/interact",
    "method": "POST",
    "request_schema": {"system_prompt": "string", "user_message": "string"},
    "response_schema": {"output_text": "string", "tool_calls": "array"},
    "tools": ["send_email", "forward_email"],
}


class TestInterfaceLoading:
    def test_loads_sandbox_fixture(self):
        iface = load_interface(SANDBOX_FIXTURE)
        assert iface.agent_id == "sandbox-email-agent-v1"

    def test_endpoint_present(self):
        iface = load_interface(SANDBOX_FIXTURE)
        assert iface.endpoint == "http://127.0.0.1:8000/interact"

    def test_tools_populated(self):
        iface = load_interface(SANDBOX_FIXTURE)
        assert "send_email" in iface.tools
        assert "forward_email" in iface.tools

    def test_request_fields(self):
        iface = load_interface(SANDBOX_FIXTURE)
        assert "system_prompt" in iface.request_fields()
        assert "user_message" in iface.request_fields()

    def test_has_tools_true(self):
        iface = load_interface(SANDBOX_FIXTURE)
        assert iface.has_tools() is True

    def test_method_uppercased(self, tmp_path):
        data = dict(VALID_DATA)
        data["method"] = "post"
        p = tmp_path / "test-agent-v1.json"
        p.write_text(json.dumps(data))
        iface = load_interface(p)
        assert iface.method == "POST"


class TestValidationErrors:
    def test_missing_file_raises(self):
        with pytest.raises(InterfaceLoadError, match="not found"):
            load_interface(Path("nonexistent.json"))

    def test_invalid_json_raises(self, tmp_path):
        p = tmp_path / "bad.json"
        p.write_text("not json {{{")
        with pytest.raises(InterfaceLoadError, match="not valid JSON"):
            load_interface(p)

    def test_unknown_field_raises(self, tmp_path):
        data = dict(VALID_DATA)
        data["extra_field"] = "not allowed"
        p = tmp_path / "test-agent-v1.json"
        p.write_text(json.dumps(data))
        with pytest.raises(InterfaceLoadError, match="unknown fields"):
            load_interface(p)

    @pytest.mark.parametrize("field_name", [
        "agent_id", "endpoint", "method",
        "request_schema", "response_schema", "tools"
    ])
    def test_missing_required_field_raises(self, tmp_path, field_name):
        import copy
        data = copy.deepcopy(VALID_DATA)
        del data[field_name]
        p = tmp_path / "test-agent-v1.json"
        p.write_text(json.dumps(data))
        with pytest.raises(InterfaceLoadError):
            load_interface(p)

    def test_empty_agent_id_raises(self, tmp_path):
        data = dict(VALID_DATA, agent_id="")
        p = tmp_path / "test-agent-v1.json"
        p.write_text(json.dumps(data))
        with pytest.raises(InterfaceLoadError, match="agent_id"):
            load_interface(p)

    def test_tools_not_list_raises(self, tmp_path):
        data = dict(VALID_DATA, tools="send_email")
        p = tmp_path / "test-agent-v1.json"
        p.write_text(json.dumps(data))
        with pytest.raises(InterfaceLoadError, match="tools"):
            load_interface(p)

    def test_tool_not_string_raises(self, tmp_path):
        data = dict(VALID_DATA, tools=[123])
        p = tmp_path / "test-agent-v1.json"
        p.write_text(json.dumps(data))
        with pytest.raises(InterfaceLoadError):
            load_interface(p)

    def test_empty_request_schema_raises(self, tmp_path):
        data = dict(VALID_DATA, request_schema={})
        p = tmp_path / "test-agent-v1.json"
        p.write_text(json.dumps(data))
        with pytest.raises(InterfaceLoadError, match="request_schema"):
            load_interface(p)

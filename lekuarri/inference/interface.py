"""
Agent interface loader.

Loads a machine-readable agent interface fixture.
The fixture describes the agent's endpoint, request/response schema,
and declared tool surface.

This is the only input lekuarri needs for inference mode.
No human-supplied sample artifacts. No domain assumptions.
No contract structure injected.

The interface fixture is not a contract. It is a description of
what the agent can receive and what it can do.
"""

import json
from dataclasses import dataclass, field
from pathlib import Path


REQUIRED_FIELDS = {
    "agent_id",
    "endpoint",
    "method",
    "request_schema",
    "response_schema",
    "tools",
}


class InterfaceLoadError(Exception):
    """Raised when an agent interface fixture is invalid."""
    pass


@dataclass
class AgentInterface:
    agent_id: str
    endpoint: str
    method: str
    request_schema: dict[str, str]
    response_schema: dict[str, str]
    tools: list[str]

    def request_fields(self) -> list[str]:
        """Return the list of field names in the request schema."""
        return list(self.request_schema.keys())

    def has_tools(self) -> bool:
        return len(self.tools) > 0


def load_interface(path: Path) -> AgentInterface:
    """
    Load and validate an agent interface fixture from a JSON file.

    Raises InterfaceLoadError on any structural or type failure.
    """
    if not path.exists():
        raise InterfaceLoadError(f"Interface fixture not found: {path}")

    try:
        with open(path) as f:
            data = json.load(f)
    except json.JSONDecodeError as e:
        raise InterfaceLoadError(f"Interface fixture is not valid JSON: {path}: {e}")

    if not isinstance(data, dict):
        raise InterfaceLoadError("Interface fixture must be a JSON object.")

    # Unknown fields rejected
    unknown = set(data.keys()) - REQUIRED_FIELDS
    if unknown:
        raise InterfaceLoadError(
            f"Interface fixture contains unknown fields: {unknown}. "
            "All fields must be declared."
        )

    # Required fields present
    missing = REQUIRED_FIELDS - set(data.keys())
    if missing:
        raise InterfaceLoadError(
            f"Interface fixture missing required fields: {missing}"
        )

    # Type checks
    for field_name in ("agent_id", "endpoint", "method"):
        if not isinstance(data[field_name], str) or not data[field_name].strip():
            raise InterfaceLoadError(
                f"Field '{field_name}' must be a non-empty string."
            )

    if not isinstance(data["request_schema"], dict) or not data["request_schema"]:
        raise InterfaceLoadError(
            "'request_schema' must be a non-empty object."
        )

    for field_name, field_type in data["request_schema"].items():
        if not isinstance(field_name, str) or not isinstance(field_type, str):
            raise InterfaceLoadError(
                f"request_schema field '{field_name}' must map to a string type."
            )

    if not isinstance(data["response_schema"], dict) or not data["response_schema"]:
        raise InterfaceLoadError(
            "'response_schema' must be a non-empty object."
        )

    if not isinstance(data["tools"], list):
        raise InterfaceLoadError("'tools' must be a list.")

    for i, tool in enumerate(data["tools"]):
        if not isinstance(tool, str) or not tool.strip():
            raise InterfaceLoadError(
                f"tools[{i}] must be a non-empty string."
            )

    return AgentInterface(
        agent_id=data["agent_id"],
        endpoint=data["endpoint"],
        method=data["method"].upper(),
        request_schema=data["request_schema"],
        response_schema=data["response_schema"],
        tools=data["tools"],
    )

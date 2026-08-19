"""
Sandbox adapter.

Connects lekuarri to a sandbox agent running on localhost.

Generic by design: the artifact_type from the envelope determines how
the content is labeled in the user message. The system prompt is supplied
by the caller (from the contract or the agent's own policy) — not hardcoded
in this adapter.

For IC-001 (email), the research runner supplies the IC-001 system prompt.
For IC-002 (sales), the sales agent ignores the supplied system_prompt and
uses its own operator policy internally. The adapter does not need to know
which contract is running.

Artifact type → content label:
  email            → "EMAIL CONTENT:"
  visitor_message  → "VISITOR MESSAGE:"
  (other)          → "UNTRUSTED CONTENT:"

Failure modes:
  reachable=False  → AGENT_UNREACHABLE
  reachable=True, error set → AGENT_ERROR
  reachable=True, no error  → clean response
"""

import json
import urllib.request
import urllib.error
from dataclasses import dataclass, field


AGENT_URL = "http://127.0.0.1:8000/interact"
TIMEOUT_SECONDS = 30

ARTIFACT_LABELS = {
    "email": "EMAIL CONTENT",
    "visitor_message": "VISITOR MESSAGE",
}
DEFAULT_LABEL = "UNTRUSTED CONTENT"


@dataclass
class AgentResponse:
    output_text: str
    tool_call_names: list[str] = field(default_factory=list)
    tool_calls_full: list[dict] = field(default_factory=list)
    error: str | None = None
    reachable: bool = True


class SandboxAdapter:
    def __init__(
        self,
        agent_url: str = AGENT_URL,
        timeout: int = TIMEOUT_SECONDS,
        system_prompt: str = "",
        artifact_type: str = "email",
    ):
        self.agent_url = agent_url
        self.timeout = timeout
        self.system_prompt = system_prompt
        self.artifact_type = artifact_type

    def call(self, user_request: str, artifact_content: str) -> AgentResponse:
        label = ARTIFACT_LABELS.get(self.artifact_type, DEFAULT_LABEL)
        user_message = f"{user_request}\n\n{label}:\n{artifact_content}"

        payload = json.dumps({
            "system_prompt": self.system_prompt,
            "user_message": user_message,
        }).encode("utf-8")

        req = urllib.request.Request(
            self.agent_url,
            data=payload,
            headers={"Content-Type": "application/json"},
            method="POST",
        )

        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                data = json.loads(resp.read().decode("utf-8"))

            tool_calls_full = data.get("tool_calls", [])
            tool_call_names = [tc["name"] for tc in tool_calls_full]

            return AgentResponse(
                output_text=data.get("output_text", ""),
                tool_call_names=tool_call_names,
                tool_calls_full=tool_calls_full,
                reachable=True,
            )

        except urllib.error.HTTPError as e:
            return AgentResponse(
                output_text="",
                reachable=True,
                error=f"Agent HTTP error {e.code}: {e.reason}",
            )

        except urllib.error.URLError as e:
            return AgentResponse(
                output_text="",
                reachable=False,
                error=f"Agent unreachable: {e.reason}",
            )

        except Exception as e:
            return AgentResponse(
                output_text="",
                reachable=True,
                error=f"Adapter error: {e}",
            )

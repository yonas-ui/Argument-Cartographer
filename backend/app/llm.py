"""Thin wrapper around the Anthropic API. The key stays on the server and is never sent to the browser."""
import os

DEFAULT_MODEL = "claude-sonnet-5-5"


class AnthropicLLM:
    def __init__(self, client=None, model: str | None = None):
        if client is None:
            import anthropic
            client = anthropic.Anthropic(timeout=120.0)
        self.client = client
        self.model = model or os.getenv("ARGUMENT_MODEL", DEFAULT_MODEL)

    def tool_call(self, system: str, user: str, tool: dict, max_tokens: int = 4000) -> dict:
        """Force the model to answer through one tool, so the reply is structured JSON."""
        reply = self.client.messages.create(
            model=self.model, max_tokens=max_tokens, system=system,
            tools=[tool], tool_choice={"type": "tool", "name": tool["name"]},
            messages=[{"role": "user", "content": user}],
        )
        for block in reply.content:
            if getattr(block, "type", None) == "tool_use":
                return dict(block.input)
        raise RuntimeError("the model did not return structured output")


def get_llm() -> AnthropicLLM | None:
    if not os.getenv("ANTHROPIC_API_KEY"):
        return None
    try:
        return AnthropicLLM()
    except ImportError:
        return None

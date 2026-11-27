
"""Tool and model execution metrics."""

from typing import Any


class Meter:
    """Minimal in-memory execution ledger."""

    def __init__(self, settings):
        self.settings = settings
        self.ledger: dict[str, dict[str, Any]] = {}

    def record_tool_result(
        self,
        tool_call_id: str,
        result: dict[str, Any],
    ) -> None:
        if not tool_call_id:
            raise ValueError("tool_call_id must not be empty.")

        self.ledger[tool_call_id] = {
            "type": "tool",
            "result": result,
        }

    def record_tool_error(
        self,
        tool_call_id: str,
        error: str,
    ) -> None:
        if not tool_call_id:
            raise ValueError("tool_call_id must not be empty.")

        self.ledger[tool_call_id] = {
            "type": "tool",
            "error": error,
        }

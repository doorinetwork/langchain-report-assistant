
"""
app/core/runtime.py

Application runtime assembly for LangChain Report Assistant.
This initial version provides the runtime structure without
activating Agent, RAG, or run storage components.
"""

from dataclasses import dataclass
from typing import Any

from app.core.preflight import run_preflight


@dataclass
class ApplicationRuntime:
    """Container for application runtime components."""

    preflight_result: dict[str, Any]
    agent: Any | None = None
    rag: Any | None = None
    run_store: Any | None = None

    @property
    def is_ready(self) -> bool:
        """Return True only when preflight and Agent are ready."""

        return (
            self.preflight_result.get("status") == "ok"
            and self.agent is not None
        )

    def health(self) -> dict[str, Any]:
        """Return current runtime health information."""

        agent_ready = self.agent is not None
        rag_ready = self.rag is not None
        run_store_ready = self.run_store is not None
        preflight_ok = self.preflight_result.get("status") == "ok"

        return {
            "status": "ready" if self.is_ready else "not_ready",
            "phase": "active" if self.is_ready else "initial_skeleton",
            "preflight": self.preflight_result,
            "components": {
                "agent": "ready" if agent_ready else "not_implemented",
                "rag": "ready" if rag_ready else "not_implemented",
                "run_store": "ready" if run_store_ready else "not_implemented",
            },
            "checks": {
                "preflight": preflight_ok,
                "agent": agent_ready,
                "rag": rag_ready,
                "run_store": run_store_ready,
            },
        }


def build_runtime() -> ApplicationRuntime:
    """Run preflight checks and assemble the initial application runtime."""

    preflight_result = run_preflight()

    return ApplicationRuntime(
        preflight_result=preflight_result,
    )


"""Application runtime: database, RAG, tools, and agent lifecycle."""

from typing import Any

from app.core.settings import load_settings
from app.db.connection import Database
from app.db.repository import Repository
from app.rag.retriever import Retriever
from app.services.metrics import Meter
from app.tools.db_tool import make_db_tool
from app.agent import AgentService


class Runtime:
    """Application-wide runtime and dependency container."""

    def __init__(self, settings=None):
        self.settings = settings if settings is not None else load_settings()

        self.db = None
        self.repository = None
        self.meter = None
        self.db_tool = None
        self.retriever = None
        self.agent = None
        self._closed = False

        try:
            self._initialize()
        except Exception:
            self.close()
            raise

    def _initialize(self) -> None:
        """Initialize application dependencies."""

        self.db = Database(self.settings)
        self.repository = Repository(self.db)
        self.meter = Meter(self.settings)

        self.db_tool = make_db_tool(
            repository=self.repository,
            description="보고서 ID를 이용해 현재 인덱싱 상태를 조회한다.",
            meter=self.meter,
        )

        self.retriever = Retriever(
            repository=self.repository,
            settings=self.settings,
        )

        self.agent = AgentService(
            settings=self.settings,
            tools=[self.db_tool],
            retriever=self.retriever,
            meter=self.meter,
        )

    def health(self) -> dict[str, Any]:
        """Return database and GPU readiness information."""

        from app.core.preflight import preflight

        if self._closed or self.repository is None:
            raise RuntimeError("Application runtime is not available.")

        return preflight(
            settings=self.settings,
            repository=self.repository,
        )

    def rag_debug(
        self,
        query: str,
        report_id: str | int | None = None,
        top_k: int = 5,
    ) -> dict[str, Any]:
        """Execute RAG retrieval for the debug endpoint."""

        if self._closed or self.retriever is None:
            raise RuntimeError("RAG retriever is not available.")

        if not isinstance(query, str) or not query.strip():
            raise ValueError("query must not be empty.")

        if isinstance(report_id, str):
            report_id = report_id.strip()
            if not report_id:
                report_id = None
            else:
                try:
                    report_id = int(report_id)
                except ValueError:
                    raise ValueError("report_id must be a positive integer.") from None

        if report_id is not None:
            if isinstance(report_id, bool) or not isinstance(report_id, int) or report_id <= 0:
                raise ValueError("report_id must be a positive integer.")

        if isinstance(top_k, bool) or not isinstance(top_k, int) or top_k < 1:
            raise ValueError("top_k must be a positive integer.")

        results = self.retriever.search(
            query=query.strip(),
            top_k=top_k,
            report_id=report_id,
        )

        return {
            "query": query.strip(),
            "report_id": report_id,
            "top_k": top_k,
            "result_count": len(results),
            "results": results,
        }

    def close(self) -> None:
        """Release runtime resources safely."""

        if self._closed:
            return

        self._closed = True

        if self.db is not None:
            self.db.close()


ApplicationRuntime = Runtime


def build_runtime(settings=None) -> Runtime:
    """Build and return an application runtime."""

    return Runtime(settings=settings)


def initialize_runtime(settings=None) -> Runtime:
    """Compatibility entry point for application startup."""

    return build_runtime(settings=settings)

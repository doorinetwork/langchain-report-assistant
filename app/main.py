
"""
app/main.py

FastAPI entry point for LangChain Report Assistant.

Basic:
    GET  /health
    POST /api/v1/agent/ask

Intermediate:
    POST /api/v1/rag/debug

Advanced:
    GET  /api/v1/agent/runs/{request_id}

Run:
    uvicorn app.main:app --reload --host 127.0.0.1 --port 8001
"""

from __future__ import annotations

import inspect
import logging
import time
import uuid
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, HTTPException, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, field_validator


# ============================================================
# 1. Logging
# ============================================================

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)

logger = logging.getLogger(__name__)


# ============================================================
# 2. Application Runtime
# ============================================================

async def resolve(value: Any) -> Any:
    """Resolve synchronous or asynchronous return values."""
    if inspect.isawaitable(value):
        return await value
    return value


async def initialize_runtime(app: FastAPI) -> None:
    """Initialize application runtime."""
    try:
        from app.core.runtime import build_runtime

        runtime = await resolve(build_runtime())
        app.state.runtime = runtime
        logger.info("Application runtime initialized successfully.")

    except ImportError:
        app.state.runtime = None
        logger.warning(
            "Runtime module is not implemented. "
            "Only available infrastructure endpoints can be used."
        )

    except Exception:
        app.state.runtime = None
        logger.exception("Failed to initialize application runtime.")


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application startup and shutdown lifecycle."""
    logger.info("Starting LangChain Report Assistant...")
    await initialize_runtime(app)

    yield

    logger.info("Shutting down LangChain Report Assistant.")
    runtime = getattr(app.state, "runtime", None)

    if runtime is not None:
        close_method = getattr(runtime, "close", None)
        if close_method is not None:
            try:
                await resolve(close_method())
            except Exception:
                logger.exception("Failed to close application runtime.")

    app.state.runtime = None


# ============================================================
# 3. FastAPI Application
# ============================================================

app = FastAPI(
    title="LangChain Report Assistant",
    description=(
        "FastAPI-based report writing assistant "
        "using LangChain Agent, RAG and PostgreSQL."
    ),
    version="1.0.0",
    lifespan=lifespan,
)


# ============================================================
# 4. Common Error Handler
# ============================================================

@app.exception_handler(RequestValidationError)
async def validation_exception_handler(
    request: Request,
    exc: RequestValidationError,
):
    """Return validation errors in a consistent API format."""
    return JSONResponse(
        status_code=422,
        content={
            "error": {
                "code": "VALIDATION_ERROR",
                "message": "Request validation failed.",
                "details": {
                    "errors": jsonable_encoder(exc.errors()),
                },
            }
        },
    )


def runtime_pending_response(
    message: str = "Application runtime is not implemented yet.",
) -> JSONResponse:
    """Return a consistent response while the initial runtime is incomplete."""
    return JSONResponse(
        status_code=500,
        content={
            "error": {
                "code": "NOT_IMPLEMENTED",
                "message": message,
                "details": {
                    "reason": "runtime_pending",
                },
            }
        },
    )


# ============================================================
# 5. Pydantic Request / Response Schemas
# ============================================================

class AgentAskRequest(BaseModel):
    """Request schema for Agent execution."""

    question: str = Field(
        ...,
        min_length=1,
        description="User question or report writing request.",
    )
    report_id: str | None = Field(
        default=None,
        description="Optional explicit report ID.",
    )
    conversation_id: str | None = Field(
        default=None,
        description="Optional conversation ID.",
    )

    @field_validator("question", mode="before")
    @classmethod
    def strip_question(cls, value):
        """Remove surrounding whitespace before validation."""
        return value.strip() if isinstance(value, str) else value


class AgentAskResponse(BaseModel):
    """Response schema for Agent execution."""

    request_id: str
    status: str
    answer: Any = None
    evidence: list[Any] = Field(default_factory=list)
    trace: Any = None
    validation: dict[str, bool] = Field(
        default_factory=lambda: {
            "citations_match_context": False,
            "required_tools_observed": False,
        }
    )
    tool_trace: list[dict[str, str]] = Field(default_factory=list)
    elapsed_ms: float
    error: str | None = None


class RagDebugRequest(BaseModel):
    """Request schema for RAG debugging."""

    query: str = Field(..., min_length=1)
    report_id: str | None = None
    top_k: int = Field(default=5, ge=1, le=50)


# ============================================================
# 6. Common Utility Functions
# ============================================================

def get_runtime(request: Request) -> Any:
    """Get initialized application runtime."""
    runtime = getattr(request.app.state, "runtime", None)

    if runtime is None:
        raise HTTPException(
            status_code=503,
            detail={
                "code": "RUNTIME_NOT_READY",
                "message": (
                    "Application runtime is not initialized. "
                    "Implement app/core/runtime.py first."
                ),
            },
        )

    return runtime


def extract_answer(result: Any) -> Any:
    """Extract final answer from Agent result."""
    if not isinstance(result, dict):
        return result

    answer = result.get("answer")
    if answer is not None:
        if isinstance(answer, list):
            text_parts = [
                item.get("text", "")
                for item in answer
                if isinstance(item, dict) and item.get("type") == "text"
            ]
            if text_parts:
                return "\n".join(text_parts)
        return answer

    structured = result.get("structured_response")
    if structured is not None:
        if hasattr(structured, "model_dump"):
            return structured.model_dump()
        return structured

    messages = result.get("messages", [])
    if messages:
        last_message = messages[-1]
        content = (
            last_message.get("content")
            if isinstance(last_message, dict)
            else getattr(last_message, "content", None)
        )

        if isinstance(content, list):
            text_parts = [
                item.get("text", "")
                for item in content
                if isinstance(item, dict) and item.get("type") == "text"
            ]
            if text_parts:
                return "\n".join(text_parts)

        return content

    return result


def extract_evidence(result: Any) -> list[Any]:
    """Extract evidence from Agent result."""
    if not isinstance(result, dict):
        return []

    evidence = result.get("evidence", [])
    return evidence if isinstance(evidence, list) else []


def extract_trace(result: Any) -> Any:
    """Extract detailed execution trace from Agent result."""
    if not isinstance(result, dict):
        return None
    return result.get("trace")


def extract_validation(result: Any) -> dict[str, bool]:
    """Extract Agent validation results."""
    default = {
        "citations_match_context": False,
        "required_tools_observed": False,
    }

    if not isinstance(result, dict):
        return default

    validation = result.get("validation")
    if not isinstance(validation, dict):
        return default

    return {
        "citations_match_context": (
            validation.get("citations_match_context") is True
        ),
        "required_tools_observed": (
            validation.get("required_tools_observed") is True
        ),
    }


def extract_tool_trace(result: Any) -> list[dict[str, str]]:
    """Extract actual tool execution results."""
    if not isinstance(result, dict):
        return []

    tool_trace = result.get("tool_trace", [])
    if not isinstance(tool_trace, list):
        return []

    return [
        {
            "tool": str(item["tool"]),
            "status": str(item["status"]),
        }
        for item in tool_trace
        if isinstance(item, dict)
        and "tool" in item
        and "status" in item
    ]


# ============================================================
# 7. API-00 : Health Check
# ============================================================

@app.get(
    "/health",
    tags=["Health"],
    summary="Application health check",
)
async def health_check(request: Request):
    """Check server, database, GPU and application runtime readiness."""
    runtime = getattr(request.app.state, "runtime", None)

    if runtime is None:
        return runtime_pending_response(
            "Runtime initialization is pending."
        )

    try:
        health_method = getattr(runtime, "health", None)

        if health_method is not None:
            health = await resolve(health_method())
            result = health if isinstance(health, dict) else {}
        else:
            from app.core.preflight import run_preflight
            result = await resolve(run_preflight())

        components = result.get("components", {})

        if (
            result.get("phase") == "initial_skeleton"
            or components.get("agent") == "not_implemented"
        ):
            return runtime_pending_response()

        return {
            "status": result.get("status", "ok"),
            "application": "langchain-report-assistant",
            "server": "ready",
            "runtime": "ready",
            **result,
        }

    except Exception:
        logger.exception("Health check failed.")

        return JSONResponse(
            status_code=500,
            content={
                "error": {
                    "code": "HEALTH_CHECK_FAILED",
                    "message": "Health check execution failed.",
                    "details": {
                        "reason": "health_check_failed",
                    },
                }
            },
        )


# ============================================================
# 8. API-01 : Agent Ask
# ============================================================

@app.post(
    "/api/v1/agent/ask",
    response_model=AgentAskResponse,
    tags=["Agent"],
    summary="Execute report writing Agent",
)
async def ask_agent(
    payload: AgentAskRequest,
    request: Request,
):
    """Execute the LangChain Agent."""
    request_id = str(uuid.uuid4())
    start_time = time.perf_counter()

    try:
        runtime = getattr(request.app.state, "runtime", None)

        if runtime is None:
            return runtime_pending_response()

        agent = getattr(runtime, "agent", None)
        if agent is None:
            return runtime_pending_response(
                "Agent has not been implemented yet."
            )

        logger.info(
            "Agent request started | request_id=%s",
            request_id,
        )

        agent_input = {
            "messages": [
                {
                    "role": "user",
                    "content": payload.question,
                }
            ]
        }

        if payload.report_id is not None:
            agent_input["report_id"] = payload.report_id

        if payload.conversation_id is not None:
            agent_input["conversation_id"] = payload.conversation_id

        result = await resolve(agent.ainvoke(agent_input))

        elapsed_ms = round(
            (time.perf_counter() - start_time) * 1000,
            2,
        )

        answer = extract_answer(result)
        evidence = extract_evidence(result)
        trace = extract_trace(result)
        validation = extract_validation(result)
        tool_trace = extract_tool_trace(result)

        result_status = (
            result.get("status", "success")
            if isinstance(result, dict)
            else "success"
        )

        logger.info(
            "Agent request completed | request_id=%s | elapsed_ms=%.2f",
            request_id,
            elapsed_ms,
        )

        return AgentAskResponse(
            request_id=request_id,
            status=result_status,
            answer=answer,
            evidence=evidence,
            trace=trace,
            validation=validation,
            tool_trace=tool_trace,
            elapsed_ms=elapsed_ms,
        )

    except HTTPException:
        raise

    except Exception:
        elapsed_ms = round(
            (time.perf_counter() - start_time) * 1000,
            2,
        )

        logger.exception(
            "Agent execution failed | request_id=%s",
            request_id,
        )

        return AgentAskResponse(
            request_id=request_id,
            status="error",
            elapsed_ms=elapsed_ms,
            error="Agent execution failed. Check application logs.",
        )


# ============================================================
# 9. API-02 : RAG Debug (Intermediate)
# ============================================================

@app.post(
    "/api/v1/rag/debug",
    tags=["RAG"],
    summary="Debug RAG retrieval and reranking",
)
async def rag_debug(
    payload: RagDebugRequest,
    request: Request,
):
    """Debug RAG retrieval and reranking."""
    runtime = get_runtime(request)
    debug_method = getattr(runtime, "rag_debug", None)

    if debug_method is None:
        raise HTTPException(
            status_code=501,
            detail={
                "code": "RAG_DEBUG_NOT_IMPLEMENTED",
                "message": (
                    "Implement runtime.rag_debug() "
                    "to enable this endpoint."
                ),
            },
        )

    try:
        start_time = time.perf_counter()

        result = await resolve(
            debug_method(
                query=payload.query,
                report_id=payload.report_id,
                top_k=payload.top_k,
            )
        )

        elapsed_ms = round(
            (time.perf_counter() - start_time) * 1000,
            2,
        )

        return {
            "status": "success",
            "query": payload.query,
            "report_id": payload.report_id,
            "top_k": payload.top_k,
            "elapsed_ms": elapsed_ms,
            "result": result,
        }

    except HTTPException:
        raise

    except Exception:
        logger.exception("RAG debug execution failed.")
        raise HTTPException(
            status_code=500,
            detail="RAG debug execution failed.",
        )


# ============================================================
# 10. API-03 : Agent Run Lookup (Advanced)
# ============================================================

@app.get(
    "/api/v1/agent/runs/{request_id}",
    tags=["Agent"],
    summary="Get Agent execution summary",
)
async def get_agent_run(
    request_id: str,
    request: Request,
):
    """Retrieve Agent execution information."""
    runtime = get_runtime(request)
    run_store = getattr(runtime, "run_store", None)

    if run_store is None:
        raise HTTPException(
            status_code=501,
            detail={
                "code": "RUN_STORE_NOT_IMPLEMENTED",
                "message": (
                    "Implement runtime.run_store "
                    "to enable Agent run lookup."
                ),
            },
        )

    try:
        get_run_method = getattr(run_store, "get_run", None)

        if get_run_method is None:
            raise HTTPException(
                status_code=501,
                detail="run_store.get_run() is not implemented.",
            )

        run = await resolve(get_run_method(request_id))

        if run is None:
            raise HTTPException(
                status_code=404,
                detail={
                    "code": "RUN_NOT_FOUND",
                    "request_id": request_id,
                },
            )

        if hasattr(run, "model_dump"):
            run = run.model_dump()

        return {
            "status": "success",
            "request_id": request_id,
            "run": run,
        }

    except HTTPException:
        raise

    except Exception:
        logger.exception(
            "Failed to retrieve Agent run | request_id=%s",
            request_id,
        )
        raise HTTPException(
            status_code=500,
            detail="Failed to retrieve Agent run.",
        )


# ============================================================
# 11. Root Endpoint
# ============================================================

@app.get(
    "/",
    tags=["Health"],
    summary="Root endpoint",
)
async def root():
    return {
        "application": "LangChain Report Assistant",
        "version": "1.0.0",
        "message": "API server is running.",
        "docs": "/docs",
        "health": "/health",
    }

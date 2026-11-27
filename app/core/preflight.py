
"""
app/core/preflight.py

Preflight checks for CUDA, PostgreSQL, and pgvector.
All database checks use the SQLAlchemy Repository.
"""

from typing import Any

from app.core.settings import Settings, load_settings


EXPECTED_DATABASE = "report_agent_lab"


def _check_gpu(settings: Settings) -> dict[str, Any]:
    """Check CUDA availability and execute a real GPU Tensor operation."""

    if (
        not settings.EMBEDDING_DEVICE.startswith("cuda")
        or not settings.RERANKER_DEVICE.startswith("cuda")
    ):
        return {
            "status": "error",
            "reason": (
                "Embedding and reranker devices must use CUDA. "
                "CPU fallback is not allowed."
            ),
        }

    try:
        import torch

        if not torch.cuda.is_available():
            return {
                "status": "error",
                "reason": "CUDA is not available. CPU fallback is not allowed.",
            }

        device_count = torch.cuda.device_count()

        if device_count < 1:
            return {
                "status": "error",
                "reason": "No CUDA device detected.",
            }

        device = torch.device(settings.EMBEDDING_DEVICE)

        if device.index is not None and device.index >= device_count:
            return {
                "status": "error",
                "reason": f"CUDA device index {device.index} is unavailable.",
            }

        tensor_a = torch.tensor(
            [1.0, 2.0, 3.0],
            device=device,
        )
        tensor_b = torch.tensor(
            [4.0, 5.0, 6.0],
            device=device,
        )

        result = tensor_a + tensor_b
        torch.cuda.synchronize(device)

        expected = torch.tensor(
            [5.0, 7.0, 9.0],
            device=device,
        )

        if not torch.equal(result, expected):
            return {
                "status": "error",
                "reason": "GPU Tensor operation returned an unexpected result.",
            }

        device_id = (
            device.index
            if device.index is not None
            else torch.cuda.current_device()
        )

        properties = torch.cuda.get_device_properties(device_id)

        return {
            "status": "ready",
            "cuda_available": True,
            "device_count": device_count,
            "device": torch.cuda.get_device_name(device_id),
            "device_id": device_id,
            "device_path": f"cuda:{device_id}",
            "total_memory_gb": round(
                properties.total_memory / (1024 ** 3),
                2,
            ),
            "tensor_test": "passed",
        }

    except ImportError:
        return {
            "status": "error",
            "reason": "PyTorch is not installed.",
        }

    except Exception as exc:
        return {
            "status": "error",
            "reason": f"CUDA check failed: {type(exc).__name__}",
        }


def preflight(
    settings: Settings,
    repository,
) -> dict[str, Any]:
    """
    Run application preflight checks.

    The repository performs database, pgvector, category,
    and eligible embedding checks through SQLAlchemy.
    """

    gpu_result = _check_gpu(settings)

    try:
        database_result = repository.preflight()
    except Exception as exc:
        database_result = {
            "db": "error",
            "database": None,
            "pgvector": None,
            "categories": [],
            "eligible_vectors": 0,
            "reason": type(exc).__name__,
        }

    gpu_ready = gpu_result.get("status") == "ready"

    database_ready = (
        database_result.get("db") == "ready"
        and database_result.get("database") == EXPECTED_DATABASE
        and bool(database_result.get("pgvector"))
    )

    eligible_vectors = database_result.get("eligible_vectors", 0)

    # Configuration does not prove that a live LLM call has succeeded.
    llm_configured = bool(
        settings.OPENAI_API_KEY.get_secret_value()
        and settings.LLM_MODEL
    )

    required_checks = (
        gpu_ready
        and database_ready
        and eligible_vectors > 0
    )

    return {
        "status": "ok" if required_checks else "degraded",
        "database": database_result.get("database"),
        "gpu": (
            gpu_result.get("device_path")
            if gpu_ready
            else None
        ),
        "eligible_vectors": eligible_vectors,
        "llm_configured": llm_configured,
        "llm_live_verified": False,
        "checks": {
            "gpu": gpu_result,
            "database": database_result,
        },
    }


def run_preflight() -> dict[str, Any]:
    """
    Convenience entry point for callers that do not provide a Repository.

    The Repository and Database are created and closed within this function.
    """
    from app.db.connection import Database
    from app.db.repository import Repository

    settings = load_settings()
    database = Database(settings)

    try:
        repository = Repository(database)
        return preflight(settings, repository)
    finally:
        database.close()

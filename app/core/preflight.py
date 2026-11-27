
"""Application preflight checks for database, GPU, and LLM configuration."""

from typing import Any

from app.core.settings import Settings, load_settings


GPU_DEVICE = "cuda:0"


def _check_gpu() -> dict[str, Any]:
    """Verify that CUDA device 0 is available and can execute tensor operations."""

    try:
        import torch
    except ImportError as exc:
        raise RuntimeError("PyTorch is not installed.") from exc

    if not torch.cuda.is_available():
        raise RuntimeError("CUDA is not available.")

    device_count = torch.cuda.device_count()
    if device_count < 1:
        raise RuntimeError("No CUDA device is available.")

    device = torch.device(GPU_DEVICE)

    try:
        properties = torch.cuda.get_device_properties(0)

        # Execute a real tensor operation on CUDA:0.
        x = torch.tensor([1.0, 2.0, 3.0], device=device)
        y = x * 2
        torch.cuda.synchronize(device)

        if not torch.equal(y, torch.tensor([2.0, 4.0, 6.0], device=device)):
            raise RuntimeError("CUDA tensor verification failed.")

        return {
            "status": "ready",
            "cuda_available": True,
            "device_count": device_count,
            "device": properties.name,
            "device_id": 0,
            "device_path": GPU_DEVICE,
            "total_memory_gb": round(
                properties.total_memory / (1024 ** 3), 2
            ),
            "tensor_test": "passed",
        }

    except Exception as exc:
        raise RuntimeError(
            f"CUDA device verification failed: {exc}"
        ) from exc


def _check_llm(settings: Settings) -> bool:
    """Check whether an OpenAI API key is configured.

    This does not perform a live API request.
    """

    api_key = settings.OPENAI_API_KEY

    if hasattr(api_key, "get_secret_value"):
        api_key = api_key.get_secret_value()

    return bool(api_key and str(api_key).strip())


def preflight(
    settings: Settings | None = None,
    repository=None,
) -> dict[str, Any]:
    """Run application readiness checks.

    Returns a stable response structure for /health and test clients.
    """

    settings = settings or load_settings()

    if repository is None:
        raise ValueError("repository is required.")

    # Database readiness.
    db_state = repository.preflight()

    if db_state.get("db") != "ready":
        raise RuntimeError("Database preflight check failed.")

    # GPU readiness.
    gpu_state = _check_gpu()

    # LLM configuration readiness.
    llm_configured = _check_llm(settings)

    return {
        "status": "ok",

        # Top-level readiness fields.
        "db": db_state["db"],
        "database": db_state["database"],
        "gpu": gpu_state["device_path"],
        "eligible_vectors": db_state["eligible_vectors"],
        "llm": "configured" if llm_configured else "not_configured",

        # Detailed LLM configuration fields.
        "llm_configured": llm_configured,
        "llm_live_verified": False,

        # Detailed diagnostic results.
        "checks": {
            "gpu": gpu_state,
            "database": db_state,
        },
    }


def run_preflight(settings: Settings | None = None) -> dict[str, Any]:
    """Create temporary DB dependencies and run preflight checks."""

    from app.db.connection import Database
    from app.db.repository import Repository

    settings = settings or load_settings()
    db = Database(settings)

    try:
        repository = Repository(db)
        return preflight(
            settings=settings,
            repository=repository,
        )
    finally:
        db.close()

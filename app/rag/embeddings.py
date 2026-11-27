
"""
app/rag/embeddings.py

B-04: E5 Query Embedding.

- Model: intfloat/multilingual-e5-small
- Prefix: "query: "
- Output dimension: 384
- Device: CUDA:0 (fixed)
- Pooling: Attention-mask-aware mean pooling
- Normalization: L2 normalization
"""

from typing import Any

from app.core.settings import Settings, load_settings


EXPECTED_MODEL = "intfloat/multilingual-e5-small"
EXPECTED_DIMENSION = 384
QUERY_PREFIX = "query: "
DEVICE_NAME = "cuda:0"


class QueryEmbedder:
    """Generate normalized E5 query embeddings on CUDA:0."""

    def __init__(self, settings: Settings | None = None):
        self.settings = settings or load_settings()
        self.model_name = self.settings.EMBEDDING_MODEL
        self.device_name = DEVICE_NAME

        self.tokenizer = None
        self.model = None
        self.torch = None
        self.device = None

        self._validate_settings()
        self._load_model()

    def _validate_settings(self) -> None:
        """Validate E5 model and embedding configuration."""

        if self.model_name != EXPECTED_MODEL:
            raise ValueError(
                f"EMBEDDING_MODEL must be '{EXPECTED_MODEL}', "
                f"got '{self.model_name}'."
            )

        if not self.settings.EMBEDDING_NORMALIZE:
            raise ValueError(
                "EMBEDDING_NORMALIZE must be True for E5 embeddings."
            )

        if self.settings.EMBEDDING_QUERY_PREFIX != QUERY_PREFIX:
            raise ValueError(
                f"EMBEDDING_QUERY_PREFIX must be '{QUERY_PREFIX}'."
            )

    def _load_model(self) -> None:
        """Load the E5 tokenizer and model onto CUDA:0."""

        try:
            import torch
            from transformers import AutoModel, AutoTokenizer
        except ImportError as exc:
            raise RuntimeError(
                "PyTorch and Transformers must be installed "
                "to generate E5 embeddings."
            ) from exc

        if not torch.cuda.is_available():
            raise RuntimeError(
                "CUDA is unavailable. CPU fallback is not allowed."
            )

        if torch.cuda.device_count() < 1:
            raise RuntimeError("No CUDA device detected.")

        device = torch.device(DEVICE_NAME)

        try:
            tokenizer = AutoTokenizer.from_pretrained(self.model_name)
            model = AutoModel.from_pretrained(self.model_name)

            model.to(device)
            model.eval()

            hidden_size = getattr(model.config, "hidden_size", None)

            if hidden_size != EXPECTED_DIMENSION:
                raise RuntimeError(
                    f"Unexpected E5 dimension: {hidden_size}. "
                    f"Expected {EXPECTED_DIMENSION}."
                )

            parameter_device = next(model.parameters()).device

            if (
                parameter_device.type != "cuda"
                or parameter_device.index != 0
            ):
                raise RuntimeError(
                    f"Model is not loaded on cuda:0: {parameter_device}."
                )

            torch.cuda.synchronize(device)

            self.torch = torch
            self.tokenizer = tokenizer
            self.model = model
            self.device = device

        except Exception:
            self.tokenizer = None
            self.model = None
            raise

    def embed_query(self, query: str) -> list[float]:
        """Generate one normalized 384-dimensional query embedding."""

        if not isinstance(query, str) or not query.strip():
            raise ValueError("Query must be a non-empty string.")

        if self.model is None or self.tokenizer is None:
            raise RuntimeError("E5 model has not been initialized.")

        prefixed_query = QUERY_PREFIX + query.strip()

        inputs = self.tokenizer(
            prefixed_query,
            padding=True,
            truncation=True,
            max_length=512,
            return_tensors="pt",
        )

        inputs = {
            key: value.to(self.device)
            for key, value in inputs.items()
        }

        with self.torch.inference_mode():
            outputs = self.model(**inputs)

            token_embeddings = outputs.last_hidden_state
            attention_mask = inputs["attention_mask"]

            mask = attention_mask.unsqueeze(-1).to(
                token_embeddings.dtype
            )

            summed_embeddings = (token_embeddings * mask).sum(dim=1)
            token_counts = mask.sum(dim=1).clamp(min=1)
            embedding = summed_embeddings / token_counts

            embedding = self.torch.nn.functional.normalize(
                embedding,
                p=2,
                dim=1,
            )

            self.torch.cuda.synchronize(self.device)

        if embedding.shape != (1, EXPECTED_DIMENSION):
            raise RuntimeError(
                f"Invalid embedding shape: {tuple(embedding.shape)}. "
                f"Expected (1, {EXPECTED_DIMENSION})."
            )

        if not self.torch.isfinite(embedding).all().item():
            raise RuntimeError(
                "Query embedding contains NaN or infinite values."
            )

        norm = self.torch.linalg.vector_norm(
            embedding,
            dim=1,
        ).item()

        if abs(norm - 1.0) > 1e-5:
            raise RuntimeError(
                f"Query embedding is not normalized. L2 norm: {norm}"
            )

        return embedding[0].detach().cpu().tolist()

    def get_status(self) -> dict[str, Any]:
        """Return model and device information."""

        if self.model is None:
            return {
                "loaded": False,
                "model": self.model_name,
                "device": None,
                "dimension": EXPECTED_DIMENSION,
            }

        return {
            "loaded": True,
            "model": self.model_name,
            "device": str(next(self.model.parameters()).device),
            "dimension": EXPECTED_DIMENSION,
            "query_prefix": QUERY_PREFIX,
            "normalized": self.settings.EMBEDDING_NORMALIZE,
        }

"""Embeddings locais (plano §2.6/§4.7).

``LocalEmbeddingClient`` gera embeddings com sentence-transformers
(multilingual MiniLM, 384 dims) executados **localmente** — nenhuma API de
embeddings externa é usada (REQ-005, RN-009). O modelo é carregado
preguiçosamente e a inferência roda em thread de trabalho para não bloquear
o event loop.
"""

# SDD: REQ-005, RN-009, AC-005
import asyncio
from collections.abc import Sequence
from typing import Protocol, cast, runtime_checkable

from hanna.shared.logging import get_logger

logger = get_logger(__name__)

#: Dimensão fixada pela migration V004 (``vector(384)``) e pelo plano §2.6.
EMBEDDING_DIMENSION = 384

#: Modelo multilingual MiniLM escolhido no plano §2.6 (384 dims).
DEFAULT_EMBEDDING_MODEL = "paraphrase-multilingual-MiniLM-L12-v2"


class _Encoder(Protocol):
    """Contrato estrutural do encoder usado por ``LocalEmbeddingClient``.

    Fronteira com variação real (sentence-transformers/torch não fazem parte
    da superfície testada): o cliente depende só deste contrato.
    """

    def encode(
        self, texts: Sequence[str], *, normalize_embeddings: bool
    ) -> Sequence[Sequence[float]]: ...


@runtime_checkable
class EmbeddingClient(Protocol):
    """Contrato de geração de embeddings locais consumido pelos serviços."""

    async def embed(self, text: str) -> list[float]:
        """Gera o embedding vetorial de ``text``."""
        ...

    async def embed_many(self, texts: Sequence[str]) -> list[list[float]]:
        """Gera embeddings vetoriais de ``texts`` (ordem preservada)."""
        ...


class LocalEmbeddingClient:
    """Embeddings locais via sentence-transformers (caminho real de produção).

    Args:
        model_name: Nome do modelo sentence-transformers (default MiniLM
            multilingual 384 dims — plano §2.6).
        device: ``auto``/``cpu``/``cuda`` do torch.
        expected_dimension: Dimensão esperada (default 384 — V004); falha
            rápido se o modelo carregar com outra dimensão.
        model: Encoder pré-carregado (injeção para testes; ignora o lazy
            load do modelo nomeado).
    """

    def __init__(
        self,
        model_name: str = DEFAULT_EMBEDDING_MODEL,
        *,
        device: str = "auto",
        expected_dimension: int = EMBEDDING_DIMENSION,
        model: _Encoder | None = None,
    ) -> None:
        self._model_name = model_name
        self._device = device
        self._expected_dimension = expected_dimension
        self._model: _Encoder | None = model

    @property
    def model_name(self) -> str:
        """Nome do modelo configurado."""
        return self._model_name

    async def embed(self, text: str) -> list[float]:
        """Gera o embedding de ``text`` (thread de trabalho; RN-009 local)."""
        vectors = await self.embed_many([text])
        return vectors[0]

    async def embed_many(self, texts: Sequence[str]) -> list[list[float]]:
        """Gera embeddings de ``texts`` preservando a ordem de entrada."""
        if not texts:
            return []
        model = self._ensure_model()
        loop = asyncio.get_running_loop()
        vectors = await loop.run_in_executor(None, self._encode, model, list(texts))
        return [self._validate_vector(vector) for vector in vectors]

    def _ensure_model(self) -> _Encoder:
        if self._model is None:
            try:
                from sentence_transformers import SentenceTransformer
            except ImportError as exc:  # pragma: no cover - caminho de produção
                raise RuntimeError(
                    "sentence-transformers não instalado; instale a dependência "
                    "de embeddings local (nenhum serviço externo é aceito — RN-009)"
                ) from exc
            device = self._resolve_device()
            logger.info(
                "embedding_model_loading",
                model=self._model_name,
                device=device,
            )
            loaded: SentenceTransformer = SentenceTransformer(
                self._model_name, device=device
            )
            # Fronteira com biblioteca externa de tensores: o contrato
            # relevante para a HANNA é apenas ``encode`` (_Encoder acima).
            self._model = cast(_Encoder, loaded)
        return self._model

    def _resolve_device(self) -> str:
        """Resolve ``auto`` para o device real (torch lazy: só no primeiro uso).

        O sentence-transformers 6.x repassa o device diretamente ao torch,
        que não aceita ``"auto"``; a resolução explícita mantém o padrão
        "usa GPU quando existir" (produção com CUDA, dev com CPU).
        """
        if self._device != "auto":
            return self._device
        import torch  # noqa: PLC0415 — dependência pesada, import tardio

        return "cuda" if torch.cuda.is_available() else "cpu"

    def _encode(self, model: _Encoder, texts: list[str]) -> list[Sequence[float]]:
        return list(model.encode(texts, normalize_embeddings=True))

    def _validate_vector(self, vector: Sequence[float]) -> list[float]:
        values = [float(value) for value in vector]
        if len(values) != self._expected_dimension:
            raise RuntimeError(
                f"Embedding com dimensão {len(values)} ≠ "
                f"{self._expected_dimension} esperada (V004/plano §2.6)"
            )
        return values

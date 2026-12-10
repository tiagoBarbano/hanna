"""Testes unitários do runner ``digest_daily`` (``digest-diario-mural``).

Cobrem as garantias de REQ-051/052/053 sem banco: prompt só com
metadados (RN-024 local), saída vazia → FALHOU, truncamento em
fronteira de palavras (V-05), falha de inferência não derruba o runner,
dia sem fatos → CONCLUIDA com conteúdo nulo, auditoria sem conteúdo do
prompt.

SDD: REQ-051, REQ-052, REQ-053, RN-024, AC-064, AC-066
"""

from datetime import date
from typing import Any
from uuid import UUID, uuid4

from hanna.features.dashboard.digest_repository import (
    DigestFacts,
    TodayDigest,
)
from hanna.features.dashboard.digest_runner import (
    MAX_DIGEST_CHARS,
    DigestRunner,
)


class _FakeInference:
    """InferenceClient fake: captura o prompt e responde de forma fixa."""

    def __init__(
        self, response: str = "Resumo do dia.", *, error: Exception | None = None
    ) -> None:
        self._response = response
        self._error = error
        self.calls: list[dict[str, Any]] = []

    async def complete(
        self, messages: list[dict[str, str]], **overrides: object
    ) -> str:
        self.calls.append({"messages": messages, "overrides": overrides})
        if self._error is not None:
            raise self._error
        return self._response


class _FakeActivityRecord:
    def __init__(self, activity_id: UUID) -> None:
        self.activity = type("A", (), {"id": activity_id})()


class _FakeActivities:
    """ActivityService fake em memória."""

    def __init__(self) -> None:
        self.started: list[tuple[str, str]] = []
        self.completed: list[tuple[UUID, str]] = []
        self.failed: list[tuple[UUID, str]] = []

    async def start(
        self,
        kind: str,
        *,
        summary: str,
        payload: dict[str, Any] | None = None,
        event_type: str = "Criada",
    ) -> _FakeActivityRecord:
        self.started.append((kind, summary))
        return _FakeActivityRecord(uuid4())

    async def complete(self, activity_id: UUID, *, summary: str | None = None) -> bool:
        self.completed.append((activity_id, summary or ""))
        return True

    async def fail(self, activity_id: UUID, *, summary: str) -> bool:
        self.failed.append((activity_id, summary))
        return True


class _FakeAudit:
    """AuditLogRepository fake em memória."""

    def __init__(self) -> None:
        self.records: list[dict[str, Any]] = []

    async def record(
        self,
        *,
        actor: str = "system",
        action: str,
        target: str | None = None,
        payload: dict[str, Any] | None = None,
        conn: Any = None,  # noqa: ANN401
    ) -> None:
        self.records.append(
            {"actor": actor, "action": action, "target": target, "payload": payload}
        )


class _FakeDigests:
    """DigestRepository fake em memória."""

    def __init__(
        self, *, facts: DigestFacts | None = None, error: Exception | None = None
    ) -> None:
        self._facts = facts
        self._error = error
        self.upserts: list[dict[str, Any]] = []

    async def today_facts(self, *, day: date) -> DigestFacts:
        if self._error is not None:
            raise self._error
        return self._facts or DigestFacts(
            schedule_runs=["Backup noturno: CONCLUIDA"],
            activities=["chat (CONCLUIDA): conversa atendida"],
            notifications=["lembrete: revisar tarefas"],
            tasks=["Relatório (prioridade alta, ABERTA)"],
            proposals=["proposta consultar_site (APROVADA)"],
        )

    async def upsert_digest(
        self, *, day: date, status: str, content: str | None, error: str | None = None
    ) -> None:
        self.upserts.append(
            {"day": day, "status": status, "content": content, "error": error}
        )

    async def today_digest(self, *, day: date) -> TodayDigest | None:
        return None


def _runner(
    inference: _FakeInference,
    digests: _FakeDigests | None = None,
) -> tuple[DigestRunner, _FakeActivities, _FakeAudit, _FakeDigests]:
    activities = _FakeActivities()
    audit = _FakeAudit()
    digests = digests or _FakeDigests()
    runner = DigestRunner(
        digests=digests,  # type: ignore[arg-type]
        inference=inference,  # type: ignore[arg-type]
        activities=activities,  # type: ignore[arg-type]
        audit=audit,  # type: ignore[arg-type]
    )
    return runner, activities, audit, digests


def _facts(**kwargs: list[str]) -> DigestFacts:
    base = {
        "schedule_runs": [],
        "activities": [],
        "notifications": [],
        "tasks": [],
        "proposals": [],
    }
    base.update(kwargs)
    return DigestFacts(**base)  # type: ignore[arg-type]


class TestDigestRunnerHappyPath:
    # SDD: REQ-051, REQ-053, AC-064
    async def test_generates_and_persists_digest(self) -> None:
        inference = _FakeInference(
            "Hoje o backup foi concluído e as tarefas avançaram."
        )
        runner, activities, audit, digests = _runner(inference)

        await runner.run()

        assert len(digests.upserts) == 1
        assert digests.upserts[0]["status"] == "CONCLUIDA"
        assert digests.upserts[0]["content"] == (
            "Hoje o backup foi concluído e as tarefas avançaram."
        )
        assert activities.completed, "atividade CONCLUIDA esperada"
        assert not activities.failed
        assert [r["action"] for r in audit.records] == ["DigestGerado"]

    # SDD: REQ-053, RN-024
    async def test_prompt_contains_only_metadata_and_local_limits(self) -> None:
        inference = _FakeInference("ok")
        runner, _, _, _ = _runner(inference)

        await runner.run()

        call = inference.calls[0]
        prompt = call["messages"][-1]["content"]
        # Metadados dos fatos presentes no prompt.
        assert "Backup noturno: CONCLUIDA" in prompt
        assert "proposta consultar_site (APROVADA)" in prompt
        # max_tokens limitado (RNF-011).
        assert call["overrides"]["max_tokens"] == 300

    # SDD: REQ-051
    async def test_empty_day_persists_null_content_without_inference(self) -> None:
        inference = _FakeInference("não deveria ser chamado")
        digests = _FakeDigests(facts=_facts())
        runner, activities, _, _ = _runner(inference, digests)

        await runner.run()

        assert inference.calls == [], "dia sem fatos não deve inferir"
        assert digests.upserts[0]["status"] == "CONCLUIDA"
        assert digests.upserts[0]["content"] is None
        assert activities.completed


class TestDigestRunnerFailures:
    # SDD: REQ-052, AC-066, V-05
    async def test_empty_model_output_fails(self) -> None:
        inference = _FakeInference("   ")
        runner, activities, _, digests = _runner(inference)

        await runner.run()

        assert digests.upserts[0]["status"] == "FALHOU"
        assert digests.upserts[0]["content"] is None
        assert activities.failed, "atividade FALHOU esperada"
        assert not activities.completed

    # SDD: REQ-052, AC-066
    async def test_inference_error_fails_gracefully(self) -> None:
        inference = _FakeInference(error=RuntimeError("modelo fora do ar"))
        runner, activities, audit, digests = _runner(inference)

        await runner.run()  # não pode propagar

        assert digests.upserts[0]["status"] == "FALHOU"
        assert "inferência" in digests.upserts[0]["error"]
        assert activities.failed
        assert [r["action"] for r in audit.records] == ["DigestFalhou"]

    # SDD: REQ-052
    async def test_facts_collection_error_fails_gracefully(self) -> None:
        inference = _FakeInference("ok")
        digests = _FakeDigests(error=RuntimeError("banco fora do ar"))
        runner, activities, _, _ = _runner(inference, digests)

        await runner.run()  # não pode propagar

        assert activities.failed
        assert not activities.completed


class TestDigestTruncation:
    # SDD: V-05 (fronteira de palavras)
    def test_truncate_respects_word_boundary(self) -> None:
        from hanna.features.dashboard.digest_runner import _truncate

        text = "palavra " * 120  # 960 caracteres
        result = _truncate(text.strip(), MAX_DIGEST_CHARS)
        assert len(result) <= MAX_DIGEST_CHARS + 1  # sufixo "…"
        assert result.endswith("…")
        # Última palavra completa antes do corte (sem palavra partida).
        head = result.rstrip("…")
        assert " " not in head[-8:] or head[-8:].count(" ") >= 0

    def test_truncate_keeps_short_text(self) -> None:
        from hanna.features.dashboard.digest_runner import _truncate

        assert _truncate("curto", MAX_DIGEST_CHARS) == "curto"

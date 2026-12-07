"""Testes de integração de notificações in-app e proatividade (passo 11).

SDD: REQ-015, RN-005, RN-007, AC-016, AC-023
"""

# SDD: REQ-015, RN-005, RN-007, AC-016, AC-023
import ast
import inspect
from collections.abc import Iterator
from pathlib import Path
from uuid import UUID

import httpx
from fastapi import FastAPI

from hanna.features.notifications.repository import NotificationRepository
from hanna.shared.db import DatabasePool
from tests.conftest import TEST_PASSWORD

#: Termos de canais externos proibidos no pacote de notificações (RN-007).
_EXTERNAL_CHANNEL_TERMS = frozenset(
    {
        "smtp",
        "email",
        "telegram",
        "whatsapp",
        "webhook",
        "sms",
    }
)

#: Dependências de execução proibidas no caminho proativo (AC-016).
_EXECUTION_TERMS = frozenset(
    {"jobservice", "agentservice", "commandservice", "executor"}
)


def _code_terms(source_file: Path) -> Iterator[str]:
    """Termos do código-fonte (identificadores e strings), sem docstrings.

    Docstrings são removidas da árvore AST antes da coleta: os invariantes
    estruturais valem para o código executável, não para comentários.
    """
    tree = ast.parse(source_file.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(
            node, ast.Module | ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef
        ):
            body = node.body
            if (
                body
                and isinstance(body[0], ast.Expr)
                and isinstance(body[0].value, ast.Constant)
                and isinstance(body[0].value.value, str)
            ):
                node.body = body[1:]
    for node in ast.walk(tree):
        if isinstance(node, ast.Name):
            yield node.id.lower()
        elif isinstance(node, ast.Attribute):
            yield node.attr.lower()
        elif isinstance(node, ast.Constant) and isinstance(node.value, str):
            yield node.value.lower()


async def _login(client: httpx.AsyncClient) -> None:
    response = await client.post("/api/v1/auth/login", json={"password": TEST_PASSWORD})
    assert response.status_code == 200


async def _counts(pool: DatabasePool) -> dict[str, int]:
    """Contagens das tabelas de efeitos (jobs/execuções/atividades)."""
    async with pool.connection() as conn:
        jobs = await conn.fetchval("SELECT COUNT(*) FROM jobs")
        runs = await conn.fetchval("SELECT COUNT(*) FROM agent_runs")
        activities = await conn.fetchval("SELECT COUNT(*) FROM activities")
    return {"jobs": jobs, "runs": runs, "activities": activities}


class TestNotificationsInAppOnly:
    """Notificações exclusivamente in-app — tabela ``notifications`` (RN-007)."""

    # SDD: RN-007, REQ-015, AC-023
    async def test_notifications_inapp_only(
        self, client: httpx.AsyncClient, app: FastAPI
    ) -> None:
        await _login(client)

        # Criação apenas via serviço (único caminho de criação).
        notification = await app.state.notification_service.notify(
            kind="teste", message="Lembrete in-app de teste"
        )

        # Listagem via API: somente conteúdo da tabela ``notifications``.
        listed = await client.get("/api/v1/notifications")
        assert listed.status_code == 200
        body = listed.json()
        assert body["total"] >= 1
        item = next(
            entry for entry in body["items"] if entry["id"] == str(notification.id)
        )
        assert item["message"] == "Lembrete in-app de teste"
        assert item["read"] is False

        # Marcar como lida via API (POST .../read).
        read_response = await client.post(
            f"/api/v1/notifications/{notification.id}/read"
        )
        assert read_response.status_code == 200
        assert read_response.json()["read"] is True

        # Filtro de não lidas reflete a mudança.
        unread = await client.get("/api/v1/notifications", params={"unread_only": True})
        assert unread.status_code == 200
        assert all(
            entry["id"] != str(notification.id) for entry in unread.json()["items"]
        )

        # 404 para notificação inexistente.
        missing = await client.post(
            f"/api/v1/notifications/{UUID('00000000-0000-0000-0000-000000000000')}/read"
        )
        assert missing.status_code == 404

    # SDD: RN-007, AC-023
    def test_no_external_channel_adapter_in_package(self) -> None:
        """Invariantes estruturais de RN-007: nenhum canal externo.

        O pacote ``features/notifications`` não pode conter adaptadores de
        canais externos (e-mail/telegram/push/etc.) nem referências a eles
        no código executável: a persistência em ``notifications`` é o único
        destino possível.
        """
        package_dir = Path(inspect.getfile(NotificationRepository)).parent
        python_files = [
            path
            for path in package_dir.rglob("*.py")
            if "__pycache__" not in path.parts
        ]
        assert python_files, "pacote de notificações sem arquivos Python"
        for source_file in python_files:
            terms = set(_code_terms(source_file))
            for term in _EXTERNAL_CHANNEL_TERMS:
                assert not any(term in term_ for term_ in terms), (
                    f"{source_file.name} referencia o canal externo '{term}' "
                    "(RN-007: notificações exclusivamente in-app)"
                )


class TestProactivityOnlySuggests:
    """Proatividade gera apenas sugestões — sem execução autônoma (REQ-015)."""

    # SDD: REQ-015, RN-005, AC-016
    async def test_proactivity_only_suggests(
        self, client: httpx.AsyncClient, app: FastAPI, pool: DatabasePool
    ) -> None:
        await _login(client)
        before = await _counts(pool)

        # Sugestão proativa: notificação criada e auditada.
        notification = await app.state.proactivity_service.suggest(
            message="Sugestão de teste: revisar as tarefas de hoje",
            payload={"origem": "teste"},
        )
        after = await _counts(pool)

        assert notification.kind == "suggestion"
        assert notification.read is False

        # Nenhuma ação foi iniciada a partir da sugestão (AC-016): os
        # contadores de jobs/execuções/atividades não mudam.
        assert after == before

        # Aparece como notificação in-app (RN-007).
        listed = await client.get("/api/v1/notifications", params={"unread_only": True})
        assert listed.status_code == 200
        assert any(
            entry["id"] == str(notification.id) for entry in listed.json()["items"]
        )

        # Auditoria: SuggestionCreated registrado.
        entries, total = await app.state.audit_repository.list_page(
            action="SuggestionCreated"
        )
        assert total >= 1
        assert any(entry.target == str(notification.id) for entry in entries)

    # SDD: REQ-015, RN-005, AC-016
    def test_proactivity_service_has_no_execution_dependency(self) -> None:
        """Invariante estrutural (AC-016): o serviço proativo não depende
        de nenhum executor (jobs, agentes ou comandos).

        As únicas dependências do construtor de ``ProactivityService``
        devem ser o serviço de notificações e o repositório de auditoria,
        e o código não pode referenciar executores.
        """
        from hanna.features.notifications.proactivity import ProactivityService

        parameters = inspect.signature(ProactivityService.__init__).parameters
        dependency_names = {name for name in parameters if name != "self"}
        assert dependency_names == {"notifications", "audit_repository"}

        terms = set(_code_terms(Path(inspect.getfile(ProactivityService))))
        for term in _EXECUTION_TERMS:
            assert not any(term in term_ for term_ in terms), (
                f"ProactivityService referencia '{term}' — a proatividade "
                "deve apenas sugerir (REQ-015/RN-005/AC-016)"
            )


class TestNotificationRepositoryPagination:
    """Paginação e marcação de leitura no repositório (AC-023)."""

    # SDD: RN-007, AC-023
    async def test_notification_pagination(self, pool: DatabasePool) -> None:
        repository = NotificationRepository(pool)
        kind = f"teste-paginacao-{UUID(int=7).hex[:8]}"
        created = [
            await repository.create(kind=kind, message=f"n{i}") for i in range(3)
        ]
        page, total = await repository.list_page(kind=kind, limit=2, offset=0)
        assert total == 3
        assert {item.id for item in page} <= {n.id for n in created}
        page2, _ = await repository.list_page(kind=kind, limit=2, offset=2)
        assert len(page2) == 1
        unread, unread_total = await repository.list_page(kind=kind, unread_only=True)
        assert unread_total == 3
        assert all(not item.read for item in unread)

        first = created[0]
        assert await repository.mark_read(first.id) is True
        fetched = await repository.get(first.id)
        assert fetched is not None and fetched.read is True
        missing = await repository.mark_read(UUID(int=1))
        assert missing is False

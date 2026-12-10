"""Testes de integração do ``GET /backups`` (backup-restauracao — REQ-060).

Cobrem AC-074 (estado das cópias + último resultado) e V-06 (cópias
órfãs exibidas com verificação ``desconhecida``). Usa o testcontainer da
suíte (mesmo padrão de test_notifications_api.py); o serviço de backup é
apontado para um diretório temporário do teste.

SDD: REQ-060, AC-074, RNF-013
"""

# SDD: REQ-060, AC-074
from collections.abc import AsyncIterator
from pathlib import Path

import httpx
import pytest_asyncio
from fastapi import FastAPI

from hanna.features.activities.repository import (
    ActivityRepository,
    AuditLogRepository,
)
from hanna.features.backup.runner import BACKUP_AUDIT_GENERATED
from hanna.features.backup.service import BackupService
from hanna.shared.db import DatabasePool
from tests.conftest import TEST_PASSWORD


async def _login(client: httpx.AsyncClient) -> None:
    response = await client.post("/api/v1/auth/login", json={"password": TEST_PASSWORD})
    assert response.status_code == 200


@pytest_asyncio.fixture
async def backup_app(
    app: FastAPI, tmp_path: Path, pool: DatabasePool
) -> AsyncIterator[FastAPI]:
    """App com o serviço de backup apontando para o diretório do teste."""
    backup_dir = tmp_path / "backups"
    backup_dir.mkdir()
    app.state.backup_service = BackupService(
        backup_dir=str(backup_dir),
        activities=ActivityRepository(pool),
        audit=AuditLogRepository(pool),
        jobs=app.state.job_service,
        backup_enabled=True,
    )
    yield app


@pytest_asyncio.fixture
async def backup_client(
    backup_app: FastAPI, client: httpx.AsyncClient
) -> AsyncIterator[httpx.AsyncClient]:
    await _login(client)
    yield client


async def _seed_activity(
    pool: DatabasePool,
    *,
    status: str,
    artifacts: list[dict[str, object]] | None = None,
) -> None:
    """Semeia a atividade ``backup_daily`` (último resultado) e, quando
    houver artefatos, a entrada ``BackupGerado`` em ``audit_logs`` com o
    payload ``artifacts`` — é o cruzamento que marca cópias como
    ``verificada`` (decisão B1 do plano)."""
    async with pool.connection() as conn:
        # dict: o codec jsonb do asyncpg serializa uma única vez
        # (str já seria reencodado como string JSON — R-01 debug).
        await conn.execute(
            "INSERT INTO activities (kind, status, summary, payload) "
            "VALUES ($1, $2, $3, $4)",
            "backup_daily",
            status,
            "seed de teste",
            {"artifacts": artifacts} if artifacts is not None else {},
        )
        if artifacts is not None:
            await conn.execute(
                "INSERT INTO audit_logs (actor, action, target, payload) "
                "VALUES ($1, $2, $3, $4)",
                "system",
                BACKUP_AUDIT_GENERATED,
                "backup_daily",
                {"artifacts": artifacts, "verified": True},
            )


class TestBackupStatusEndpoint:
    """GET /backups — estado das cópias (REQ-060, AC-074)."""

    async def test_empty_state(self, backup_client: httpx.AsyncClient) -> None:
        """Sem cópias nem execuções: lista vazia e last_run None."""
        response = await backup_client.get("/api/v1/backups")
        assert response.status_code == 200
        body = response.json()
        assert body["copies"] == []
        assert body["last_run"] is None

    async def test_lists_copies_with_verification_states(
        self,
        backup_app: FastAPI,
        backup_client: httpx.AsyncClient,
        pool: DatabasePool,
        tmp_path: Path,
    ) -> None:
        """Cópias do app → ``verificada``; órfãs → ``desconhecida`` (V-06)."""
        backup_dir = tmp_path / "backups"
        (backup_dir / "hanna-20261210T000000Z.dump.gpg").write_bytes(b"dump")
        (backup_dir / "hanna-20261210T000000Z.config.gpg").write_bytes(b"cfg")
        (backup_dir / "hanna-orfa.dump.gpg").write_bytes(b"orfa")
        await _seed_activity(
            pool,
            status="CONCLUIDA",
            artifacts=[
                {"name": "hanna-20261210T000000Z.dump.gpg", "size_bytes": 4},
                {"name": "hanna-20261210T000000Z.config.gpg", "size_bytes": 3},
            ],
        )

        response = await backup_client.get("/api/v1/backups")
        assert response.status_code == 200
        body = response.json()
        states = {c["name"]: c["verification"] for c in body["copies"]}
        assert states["hanna-20261210T000000Z.dump.gpg"] == "verificada"
        assert states["hanna-20261210T000000Z.config.gpg"] == "verificada"
        # Cópia órfã (sem execução registrável) nunca é ocultada — V-06.
        assert states["hanna-orfa.dump.gpg"] == "desconhecida"
        assert body["last_run"]["status"] == "CONCLUIDA"

    async def test_last_run_reflects_failed_backup(
        self,
        backup_client: httpx.AsyncClient,
        pool: DatabasePool,
    ) -> None:
        """Último resultado FALHOU aparece com o resumo registrado."""
        await _seed_activity(pool, status="FALHOU")
        response = await backup_client.get("/api/v1/backups")
        assert response.status_code == 200
        body = response.json()
        assert body["last_run"]["status"] == "FALHOU"

    async def test_missing_directory_returns_empty_list(
        self, app: FastAPI, client: httpx.AsyncClient, tmp_path: Path
    ) -> None:
        """Diretório inexistente → lista vazia (sem 500)."""
        app.state.backup_service = BackupService(
            backup_dir=str(tmp_path / "nao-existe"),
            activities=ActivityRepository(app.state.db_pool),
            audit=AuditLogRepository(app.state.db_pool),
            jobs=app.state.job_service,
            backup_enabled=True,
        )
        await _login(client)
        response = await client.get("/api/v1/backups")
        assert response.status_code == 200
        assert response.json()["copies"] == []

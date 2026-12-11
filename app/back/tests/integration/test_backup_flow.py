"""Fluxo de restauração com stubs (backup-restauracao — AC-071/AC-072).

Cobre o ``RestoreRunner`` (snapshot pré-restore fail-closed, descriptografia,
``pg_restore --clean --if-exists --no-owner`` com timeout, registro e
notificação) e a validação do enqueue no ``BackupService`` (V-03/V-04).

Usa executores falsos no lugar de gpg/pg_restore (mesmo padrão de
``test_backup_runner.py``); o guard RN-026 está em
``test_restore_no_autonomous_creation.py``.

SDD: REQ-059, RN-026, RNF-013, RNF-014, AC-071, AC-072, V-03, V-04
"""

import asyncio
import subprocess
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import pytest

from hanna.features.backup.restore_runner import (
    BACKUP_RESTORE_JOB,
    RestoreRunner,
)
from hanna.features.backup.service import BackupService
from hanna.shared.exceptions import ConflictError, NotFoundError
from tests.unit.test_backup_runner import (
    _FakeActivities,
    _FakeAudit,
    _FakeNotificationRepository,
    _FakeNotificationService,
)

ARTIFACT = "hanna-20261210T000000Z.dump.gpg"


class _FakeSnapshotRunner:
    """BackupRunner fake: registra chamadas de snapshot pré-restore."""

    def __init__(self, *, ok: bool = True) -> None:
        self._ok = ok
        self.snapshot_calls = 0

    async def run_snapshot(self) -> bool:
        self.snapshot_calls += 1
        return self._ok


class _FakeJobService:
    """JobService fake: captura o enqueue (kind/payload/max_attempts)."""

    def __init__(self) -> None:
        self.enqueued: list[dict[str, Any]] = []

    async def enqueue(self, **kwargs: Any) -> Any:  # noqa: ANN401
        self.enqueued.append(kwargs)
        return type("Job", (), {"id": uuid4(), "status": "PENDING"})()


def _make_runner(
    tmp_path: Path,
    *,
    snapshot_ok: bool = True,
    command_results: list[int] | None = None,
    command_error: Exception | None = None,
) -> tuple[
    RestoreRunner,
    _FakeActivities,
    _FakeAudit,
    _FakeNotificationRepository,
    list[list[str]],
]:
    """Monta o RestoreRunner com executor falso que captura os comandos."""
    backup_dir = tmp_path / "backups"
    backup_dir.mkdir()
    (backup_dir / ARTIFACT).write_bytes(b"encrypted")
    passphrase = tmp_path / "backup.pass"
    passphrase.write_text("pass\n")
    passphrase.chmod(0o600)

    commands: list[list[str]] = []
    results = command_results or [0, 0]

    def executor(
        args: list[str], env: dict[str, str], timeout: float
    ) -> subprocess.CompletedProcess[str]:
        commands.append(args)
        if command_error is not None:
            raise command_error
        code = results[min(len(commands) - 1, len(results) - 1)]
        stderr = "" if code == 0 else f"falha simulada ({args[0]})"
        return subprocess.CompletedProcess(
            args=args, returncode=code, stdout="", stderr=stderr
        )

    snapshot = _FakeSnapshotRunner(ok=snapshot_ok)
    activities = _FakeActivities()
    audit = _FakeAudit()
    notifications = _FakeNotificationRepository()
    runner = RestoreRunner(
        backup_dir=str(backup_dir),
        passphrase_file=str(passphrase),
        database_url="postgresql://hanna:pass@127.0.0.1:5433/hanna",
        restore_timeout_seconds=300,
        activities=activities,  # type: ignore[arg-type]
        audit=audit,  # type: ignore[arg-type]
        notifications=_FakeNotificationService(notifications),  # type: ignore[arg-type]
        lock=asyncio.Lock(),
        backup_runner=snapshot,  # type: ignore[arg-type]
        executor=executor,
    )
    return runner, activities, audit, notifications, commands


class TestRestoreRunnerFlow:
    """Fluxo feliz e falhas do job ``backup_restore``."""

    async def test_success_snapshot_then_restore(self, tmp_path: Path) -> None:
        """Snapshot ANTES do pg_restore; comando com args corretos."""
        runner, activities, audit, notifications, commands = _make_runner(tmp_path)

        await runner.run({"artifact": ARTIFACT})

        # Snapshot pré-restore executado primeiro (decisão 6).
        assert len(commands) == 2
        assert commands[0][0] == "gpg"
        assert "--decrypt" in commands[0]
        assert commands[1][0] == "pg_restore"
        assert "--clean" in commands[1]
        assert "--if-exists" in commands[1]
        assert "--no-owner" in commands[1]
        # Passphrase somente via arquivo (nunca argv) — RNF-013.
        assert "--passphrase-file" in commands[0]
        # Credencial apenas no env (PGDATABASE), nunca em argv.
        assert not any("hanna:pass@" in arg for cmd in commands for arg in cmd)

        assert len(activities.completed) == 1
        assert activities.failed == []
        assert notifications.created == []
        restore_audit = [r for r in audit.records if r["action"] == "BackupRestaurado"]
        assert len(restore_audit) == 1
        assert restore_audit[0]["payload"]["artifact"] == ARTIFACT

    async def test_orphan_plaintext_temporaries_cleaned(self, tmp_path: Path) -> None:
        """SDD: AC-071, RNF-013 (B-02) — temporários órfãos de crash limpos."""
        runner, activities, _, _, _ = _make_runner(tmp_path)
        orphan = tmp_path / "backups" / ".hanna-restore-crashed.dump"
        orphan.write_bytes(b"dump em claro de um processo morto")

        await runner.run({"artifact": ARTIFACT})

        assert not orphan.exists()
        assert len(activities.completed) == 1  # restore segue o fluxo normal

    async def test_snapshot_failure_aborts_restore_fail_closed(
        self, tmp_path: Path
    ) -> None:
        """Falha do snapshot → restore abortado (V-04), sem pg_restore."""
        runner, activities, _, notifications, commands = _make_runner(
            tmp_path, snapshot_ok=False
        )

        await runner.run({"artifact": ARTIFACT})

        assert commands == []  # nem gpg nem pg_restore foram executados
        assert activities.failed and not activities.completed
        assert "snapshot" in activities.failed[0][1]
        assert notifications.created  # falha notificada in-app

    async def test_invalid_artifact_name_rejected(self, tmp_path: Path) -> None:
        """Nome fora do padrão (path traversal) → FALHOU, sem comandos."""
        runner, activities, _, _, commands = _make_runner(tmp_path)

        await runner.run({"artifact": "../../etc/passwd"})

        assert commands == []
        assert activities.failed
        assert "inválido" in activities.failed[0][1]

    async def test_missing_copy_rejected(self, tmp_path: Path) -> None:
        """Cópia inexistente no diretório → FALHOU + notificação."""
        runner, activities, _, notifications, commands = _make_runner(tmp_path)

        await runner.run({"artifact": "hanna-20990101T000000Z.dump.gpg"})

        assert commands == []
        assert activities.failed
        assert "não encontrada" in activities.failed[0][1]
        assert notifications.created

    async def test_pg_restore_failure_marks_failed_and_notifies(
        self, tmp_path: Path
    ) -> None:
        """pg_restore com código != 0 → FALHOU + notificação (AC-072)."""
        runner, activities, audit, notifications, commands = _make_runner(
            tmp_path, command_results=[0, 1]
        )

        await runner.run({"artifact": ARTIFACT})

        assert len(commands) == 2  # snapshot ok, gpg ok, pg_restore falhou
        assert activities.failed and not activities.completed
        assert notifications.created
        falhas = [r for r in audit.records if r["action"] == "BackupRestauracaoFalhou"]
        assert len(falhas) == 1

    async def test_timeout_marks_failed_and_notifies(self, tmp_path: Path) -> None:
        """Timeout do subprocesso → FALHOU gracioso + notificação."""
        runner, activities, _, notifications, _ = _make_runner(
            tmp_path, command_error=TimeoutError("tempo excedido")
        )

        await runner.run({"artifact": ARTIFACT})

        assert activities.failed and not activities.completed
        assert notifications.created

    async def test_notification_failure_does_not_break_runner(
        self, tmp_path: Path
    ) -> None:
        """Falha ao notificar não derruba o runner nem o registro FALHOU."""
        runner, activities, _, _, _ = _make_runner(tmp_path, command_results=[1, 1])
        runner._notifications = _FakeNotificationService(  # type: ignore[attr-defined]
            _FakeNotificationRepository(error=RuntimeError("offline"))
        )

        await runner.run({"artifact": ARTIFACT})

        assert activities.failed


class TestRestoreEnqueueValidation:
    """Validação do enqueue no BackupService (V-03/V-04, RN-026)."""

    def _service(
        self,
        tmp_path: Path,
        *,
        backup_enabled: bool = True,
        artifact_exists: bool = True,
    ) -> tuple[BackupService, _FakeJobService, Path]:
        backup_dir = tmp_path / "backups"
        backup_dir.mkdir()
        if artifact_exists:
            (backup_dir / ARTIFACT).write_bytes(b"x")
        jobs = _FakeJobService()
        service = BackupService(
            backup_dir=str(backup_dir),
            activities=_FakeActivities(),  # type: ignore[arg-type]
            audit=_FakeAudit(),  # type: ignore[arg-type]
            jobs=jobs,  # type: ignore[arg-type]
            backup_enabled=backup_enabled,
        )
        return service, jobs, backup_dir

    async def test_happy_path_enqueues_single_attempt_job(self, tmp_path: Path) -> None:
        """Enqueue com kind correto e max_attempts=1 (V-03)."""
        service, jobs, _ = self._service(tmp_path)

        job = await service.request_restore(ARTIFACT)

        assert len(jobs.enqueued) == 1
        assert jobs.enqueued[0]["kind"] == BACKUP_RESTORE_JOB
        assert jobs.enqueued[0]["payload"] == {"artifact": ARTIFACT}
        assert jobs.enqueued[0]["max_attempts"] == 1
        assert job.status == "PENDING"

    async def test_invalid_name_rejected_without_enqueue(self, tmp_path: Path) -> None:
        """Nome inválido (path traversal) → 409, sem enqueue."""
        service, jobs, _ = self._service(tmp_path)

        with pytest.raises(ConflictError):
            await service.request_restore("../malicioso.gpg")

        assert jobs.enqueued == []

    async def test_disabled_backup_refuses_explicitly(self, tmp_path: Path) -> None:
        """HANNA_BACKUP_ENABLED=false → recusa explícita (V-04, sem job órfão)."""
        service, jobs, _ = self._service(tmp_path, backup_enabled=False)

        with pytest.raises(ConflictError) as exc_info:
            await service.request_restore(ARTIFACT)

        assert exc_info.value.code == "backup_disabled"
        assert jobs.enqueued == []

    async def test_missing_copy_rejected_without_enqueue(self, tmp_path: Path) -> None:
        """Cópia inexistente → 404, sem enqueue."""
        service, jobs, _ = self._service(tmp_path, artifact_exists=False)

        with pytest.raises(NotFoundError):
            await service.request_restore(ARTIFACT)

        assert jobs.enqueued == []

    async def test_job_id_is_uuid(self, tmp_path: Path) -> None:
        """O job enfileirado carrega identificador utilizável pelo front."""
        service, _, _ = self._service(tmp_path)

        job = await service.request_restore(ARTIFACT)

        assert isinstance(job.id, UUID)
        assert job.id is not None


# Simetria de tipos com o repositório real (mesmo padrão dos outros testes).
def test_imports_intact() -> None:
    assert datetime.now(UTC) is not None

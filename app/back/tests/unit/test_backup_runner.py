"""Testes unitários do runner ``backup_daily`` (``backup-restauracao``).

Cobrem as garantias de REQ-054..058/AC-068..072 sem banco: sucesso grava
atividade CONCLUIDA + auditoria com metadados das cópias; falha do script ou
do subprocesso grava FALHOU e notifica in-app (kind ``backup``); motivo
truncado sem conteúdo sensível; notificação é melhor esforço; artefatos
antigos não entram nos metadados; env do subprocesso leva as configurações
de backup. Também cobre o registro condicional do job no scheduler (opt-in
``HANNA_BACKUP_ENABLED`` — V-04) e o default desligado das settings.

SDD: REQ-054, REQ-055, REQ-056, REQ-058, RNF-013, AC-068, AC-069, AC-070, AC-071, AC-072
"""

import subprocess
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import pytest

from hanna.features.activities.repository import AuditLogRepository
from hanna.features.activities.service import ActivityService
from hanna.features.backup.runner import (
    BACKUP_JOB,
    BACKUP_NOTIFICATION_KIND,
    REASON_LIMIT,
    BackupRunner,
)
from hanna.features.notifications.repository import Notification
from hanna.features.notifications.service import NotificationService
from hanna.worker.scheduler import BACKUP_JOB_ID, build_scheduler
from tests.fixtures.fakes import (
    FakeActivityRepository,
    FakeApprovalRepository,
    FakeAuditLogRepository,
)


class _FakeActivityRecord:
    def __init__(self, activity_id: UUID) -> None:
        self.activity = type("A", (), {"id": activity_id})()


class _FakeActivities:
    """ActivityService fake em memória (mesmo padrão de test_digest_runner)."""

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


class _FakeNotificationRepository:
    """NotificationRepository fake em memória."""

    def __init__(self, *, error: Exception | None = None) -> None:
        self._error = error
        self.created: list[dict[str, str]] = []

    async def create(self, *, kind: str, message: str) -> Notification:
        if self._error is not None:
            raise self._error
        self.created.append({"kind": kind, "message": message})
        return Notification(
            id=uuid4(),
            kind=kind,
            message=message,
            read=False,
            created_at=datetime.now(UTC),
        )


class _FakeNotificationService(NotificationService):
    """NotificationService com repositório fake (mesma interface pública)."""

    def __init__(self, repository: _FakeNotificationRepository) -> None:
        self._repository = repository  # type: ignore[assignment]


def _completed(returncode: int, stderr: str = "") -> subprocess.CompletedProcess[str]:
    return subprocess.CompletedProcess(
        args=["bash", "backup.sh"],
        returncode=returncode,
        stdout="",
        stderr=stderr,
    )


def _runner(
    tmp_path: Path,
    *,
    executor: Any = None,  # noqa: ANN401
    notify_error: Exception | None = None,
) -> tuple[BackupRunner, _FakeActivities, _FakeAudit, _FakeNotificationRepository]:
    activities = _FakeActivities()
    audit = _FakeAudit()
    notifications = _FakeNotificationRepository(error=notify_error)
    runner = BackupRunner(
        script_path=tmp_path / "backup.sh",
        backup_dir=str(tmp_path / "backups"),
        passphrase_file=str(tmp_path / "backup.pass"),
        config_file=str(tmp_path / "config.env"),
        retention_days=30,
        activities=activities,  # type: ignore[arg-type]
        audit=audit,  # type: ignore[arg-type]
        notifications=_FakeNotificationService(notifications),  # type: ignore[arg-type]
        executor=executor,
    )
    return runner, activities, audit, notifications


class TestBackupRunnerHappyPath:
    """Caminho de sucesso (REQ-056/AC-071)."""

    async def test_success_completes_activity_and_audits_artifacts(
        self, tmp_path: Path
    ) -> None:
        """Retorno 0 → CONCLUIDA + auditoria BackupGerado com metadados."""
        backup_dir = tmp_path / "backups"
        backup_dir.mkdir()
        artifact = backup_dir / "hanna-20261210T000000Z.dump.gpg"
        artifact.write_bytes(b"encrypted")
        runner, activities, audit, notifications = _runner(
            tmp_path, executor=lambda: _completed(0)
        )

        await runner.run()

        assert len(activities.completed) == 1
        summary = activities.completed[0][1].lower()
        assert "concluído" in summary or "concluida" in summary
        assert activities.failed == []
        assert notifications.created == []
        gerados = [r for r in audit.records if r["action"] == "BackupGerado"]
        assert len(gerados) == 1
        payload = gerados[0]["payload"] or {}
        assert payload["verified"] is True
        names = [a["name"] for a in payload["artifacts"]]
        assert names == ["hanna-20261210T000000Z.dump.gpg"]
        assert payload["artifacts"][0]["size_bytes"] == len(b"encrypted")

    async def test_artifacts_metadata_only_no_secrets(self, tmp_path: Path) -> None:
        """Metadados da auditoria trazem apenas nome/tamanho (RNF-013)."""
        backup_dir = tmp_path / "backups"
        backup_dir.mkdir()
        (backup_dir / "hanna-x.dump.gpg").write_bytes(b"payload")
        runner, _, audit, _ = _runner(tmp_path, executor=lambda: _completed(0))

        await runner.run()

        gerado = next(r for r in audit.records if r["action"] == "BackupGerado")
        keys = set(gerado["payload"]["artifacts"][0].keys())
        assert keys == {"name", "size_bytes"}

    async def test_old_artifacts_excluded_from_metadata(self, tmp_path: Path) -> None:
        """Cópias anteriores à execução não entram nos metadados."""
        import os
        import time

        backup_dir = tmp_path / "backups"
        backup_dir.mkdir()
        old = backup_dir / "hanna-old.dump.gpg"
        old.write_bytes(b"old")
        past = time.time() - 4000
        os.utime(old, (past, past))
        runner, _, audit, _ = _runner(tmp_path, executor=lambda: _completed(0))

        await runner.run()

        gerado = next(r for r in audit.records if r["action"] == "BackupGerado")
        names = [a["name"] for a in gerado["payload"]["artifacts"]]
        assert "hanna-old.dump.gpg" not in names


class TestBackupRunnerFailure:
    """Falha graciosa com notificação (REQ-058/AC-070/AC-072)."""

    async def test_script_failure_marks_failed_and_notifies(
        self, tmp_path: Path
    ) -> None:
        """Retorno != 0 → FALHOU + auditoria BackupFalhou + notificação."""
        runner, activities, audit, notifications = _runner(
            tmp_path, executor=lambda: _completed(1, stderr="pg_dump: erro fatal\n")
        )

        await runner.run()

        assert activities.failed and not activities.completed
        assert "pg_dump: erro fatal" in activities.failed[0][1]
        falhas = [r for r in audit.records if r["action"] == "BackupFalhou"]
        assert len(falhas) == 1
        assert notifications.created == [
            {
                "kind": BACKUP_NOTIFICATION_KIND,
                "message": "Backup agendado falhou: pg_dump: erro fatal",
            }
        ]

    async def test_executor_exception_fails_gracefully(self, tmp_path: Path) -> None:
        """Exceção do subprocesso (timeout) → FALHOU + notificação."""

        def _boom() -> subprocess.CompletedProcess[str]:
            raise TimeoutError("tempo excedido")

        runner, activities, _, notifications = _runner(tmp_path, executor=_boom)

        await runner.run()

        assert activities.failed and not activities.completed
        assert notifications.created and notifications.created[0]["kind"] == "backup"

    async def test_reason_truncated_in_records_and_notification(
        self, tmp_path: Path
    ) -> None:
        """Motivo longo é truncado em logs/auditoria/notificação."""
        long_reason = "x" * (REASON_LIMIT + 300)
        runner, activities, audit, notifications = _runner(
            tmp_path, executor=lambda: _completed(1, stderr=long_reason)
        )

        await runner.run()

        assert long_reason[:REASON_LIMIT] in activities.failed[0][1]
        assert long_reason not in activities.failed[0][1]
        assert len(notifications.created[0]["message"]) <= 500

    async def test_notification_failure_does_not_break_runner(
        self, tmp_path: Path
    ) -> None:
        """Falha ao notificar não derruba o runner nem o registro FALHOU."""
        runner, activities, _, _ = _runner(
            tmp_path,
            executor=lambda: _completed(1, stderr="boom"),
            notify_error=RuntimeError("notif offline"),
        )

        await runner.run()  # não deve levantar

        assert activities.failed  # FALHOU registrado mesmo sem notificação


class TestBackupRunnerSubprocessEnv:
    """Env do subprocesso leva as configurações de backup (sem segredos em log)."""

    async def test_env_contains_backup_settings(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """HANNA_BACKUP_* são passados ao backup.sh via env."""
        captured: dict[str, Any] = {}

        def fake_run(
            args: list[str],
            **kwargs: Any,  # noqa: ANN401
        ) -> subprocess.CompletedProcess[str]:
            captured["args"] = args
            captured["env"] = kwargs.get("env")
            return _completed(0)

        import hanna.features.backup.runner as runner_module

        monkeypatch.setattr(runner_module.subprocess, "run", fake_run)
        runner = BackupRunner(
            script_path=tmp_path / "backup.sh",
            backup_dir=str(tmp_path / "backups"),
            passphrase_file="/run/hanna/backup.pass",
            config_file="/run/hanna/backup-config.env",
            retention_days=7,
            activities=_FakeActivities(),  # type: ignore[arg-type]
            audit=_FakeAudit(),  # type: ignore[arg-type]
            notifications=_FakeNotificationService(_FakeNotificationRepository()),  # type: ignore[arg-type]
        )

        await runner.run()

        env = captured["env"]
        assert env["HANNA_BACKUP_DIR"] == str(tmp_path / "backups")
        assert env["HANNA_BACKUP_PASSPHRASE_FILE"] == "/run/hanna/backup.pass"
        assert env["HANNA_BACKUP_CONFIG_FILE"] == "/run/hanna/backup-config.env"
        assert env["HANNA_BACKUP_RETENTION_DAYS"] == "7"
        assert captured["args"][-1].endswith("backup.sh")


class TestBackupJobRegistration:
    """Registro condicional do job no scheduler (opt-in — V-04/AC-068)."""

    def _approval_service(self) -> ActivityService:
        from hanna.features.approvals.service import ApprovalService

        return ApprovalService(
            FakeApprovalRepository(),  # type: ignore[arg-type]
            ActivityService(FakeActivityRepository()),
            FakeAuditLogRepository(),
        )

    def test_backup_job_registered_when_runner_provided(self) -> None:
        """Com backup_runner, o job ``backup_daily`` é registrado."""
        scheduler = build_scheduler(
            self._approval_service(),  # type: ignore[arg-type]
            backup_runner=object(),  # type: ignore[arg-type]
            backup_interval_seconds=21600.0,
        )
        job = scheduler.get_job(BACKUP_JOB_ID)
        assert job is not None
        assert job.id == "backup_daily"
        assert job.max_instances == 1

    def test_backup_job_absent_when_disabled(self) -> None:
        """Sem backup_runner (HANNA_BACKUP_ENABLED=false), nenhum job."""
        scheduler = build_scheduler(self._approval_service())  # type: ignore[arg-type]
        assert scheduler.get_job(BACKUP_JOB_ID) is None


class TestBackupSettingsDefaults:
    """Defaults das settings de backup (AC-068 — opt-in desligado)."""

    def test_backup_disabled_by_default(self) -> None:
        from hanna.config.settings import Settings

        settings = Settings()
        assert settings.backup_enabled is False
        assert settings.backup_interval_seconds == 21600.0
        assert settings.backup_retention_days == 30
        assert settings.backup_restore_timeout_seconds == 300

    def test_backup_job_kind_constants(self) -> None:
        """Kind do job estável e distinto dos demais runners."""
        assert BACKUP_JOB == "backup_daily"
        assert BACKUP_JOB_ID == BACKUP_JOB


# Garante que AuditLogRepository (tipo real) continua compatível com o uso.
def test_audit_repository_type_importable() -> None:
    assert AuditLogRepository is not None

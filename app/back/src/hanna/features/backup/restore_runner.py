"""Job ``backup_restore`` — restauração somente por ação humana (REQ-059).

Parte da feature ``backup-restauracao``. Diferente do ``backup_daily``,
este job **não é agendado**: só é enfileirado pelo endpoint autenticado
``POST /backups/restore`` (RN-026 — nunca há restauração automática).

Fluxo (decisões 5 e 6 do plano; fila ``jobs`` com ``max_attempts=1`` —
V-03, sem retry automático de job destrutivo):

1. ``asyncio.Lock`` in-process compartilhado com o ``BackupRunner``
   (exclusão mútua backup×restore no mesmo processo do worker);
2. **snapshot pré-restore obrigatório**: reaproveita a rotina de backup
   (mesmo artefato ``dump.gpg``); falha do snapshot **aborta** o restore
   (fail-closed — V-04);
3. descriptografia do artefato (gpg --passphrase-file, nunca argv);
4. ``pg_restore --clean --if-exists --no-owner`` com timeout
   (``HANNA_BACKUP_RESTORE_TIMEOUT_SECONDS`` — RNF-014);
5. registro em ``activities``/``audit_logs`` e notificação in-app em
   falha (kind ``backup``), sempre com metadados (RNF-013).

SDD: REQ-059, RN-026, RNF-013, RNF-014, AC-071, AC-072
"""

# SDD: REQ-059, RN-026, RNF-013, RNF-014, AC-071, AC-072
import asyncio
import contextlib
import os
import re
import subprocess
import tempfile
from collections.abc import Callable
from pathlib import Path
from uuid import UUID

from hanna.features.activities.repository import AuditLogRepository
from hanna.features.activities.service import ActivityService
from hanna.features.backup.runner import (
    BACKUP_NOTIFICATION_KIND,
    NOTIFICATION_MESSAGE_LIMIT,
    REASON_LIMIT,
    BackupRunner,
)
from hanna.features.notifications.service import NotificationService
from hanna.shared.logging import get_logger

logger = get_logger(__name__)

#: Kind do job de restauração na fila ``jobs`` (somente endpoint autenticado).
BACKUP_RESTORE_JOB = "backup_restore"

#: Nome do artefato de dump aceito no restore (sem path traversal).
_ARTIFACT_PATTERN = re.compile(r"^hanna-\d{8}T\d{6}Z\.dump\.gpg$")

#: Tipo do executor de comandos (injetável em testes).
CommandExecutor = Callable[
    [list[str], dict[str, str], float], subprocess.CompletedProcess[str]
]


class RestoreRunner:
    """Executa o job ``backup_restore`` (chamado pelo Poller do worker)."""

    def __init__(
        self,
        *,
        backup_dir: str,
        passphrase_file: str | None,
        database_url: str,
        restore_timeout_seconds: int,
        activities: ActivityService,
        audit: AuditLogRepository,
        notifications: NotificationService,
        lock: asyncio.Lock,
        backup_runner: BackupRunner,
        executor: CommandExecutor | None = None,
    ) -> None:
        self._backup_dir = backup_dir
        self._passphrase_file = passphrase_file
        self._database_url = database_url
        self._restore_timeout = float(restore_timeout_seconds)
        self._activities = activities
        self._audit = audit
        self._notifications = notifications
        self._lock = lock
        self._backup_runner = backup_runner
        self._executor = executor

    async def run(self, payload: dict[str, object] | None = None) -> None:
        """Executa a restauração solicitada (payload ``{"artifact": ...}``)."""
        artifact = str((payload or {}).get("artifact", ""))
        activity = await self._activities.start(
            BACKUP_RESTORE_JOB,
            summary="Restauração em execução",
            payload={"artifact": artifact},
            event_type="RestoreIniciado",
        )
        activity_id = activity.activity.id

        try:
            await self._restore(artifact, activity_id)
        except Exception:
            # Falha inesperada (subprocesso, I/O): falha graciosa — nova
            # tentativa somente por nova ação humana (RN-026, sem retry).
            await self._fail(activity_id, "erro inesperado durante a restauração")

    # ------------------------------------------------------------------ internos

    async def _restore(self, artifact: str, activity_id: UUID) -> None:
        """Corpo da restauração sob o lock compartilhado."""
        if not _ARTIFACT_PATTERN.match(artifact):
            await self._fail(activity_id, "artefato de restore inválido")
            return

        async with self._lock:
            # 1) Snapshot pré-restore obrigatório (fail-closed — V-04/decisão 6).
            if not await self._backup_runner.run_snapshot():
                await self._fail(
                    activity_id, "snapshot pré-restore falhou — restore abortado"
                )
                return

            artifact_path = Path(self._backup_dir) / artifact
            if not artifact_path.is_file():
                await self._fail(activity_id, "cópia selecionada não encontrada")
                return

            tmp_fd, tmp_path = tempfile.mkstemp(
                dir=self._backup_dir, prefix=".hanna-restore-", suffix=".dump"
            )
            os.close(tmp_fd)
            try:
                # 2) Descriptografia (passphrase somente via arquivo).
                decrypted = await self._run_command(
                    [
                        "gpg",
                        "--batch",
                        "--yes",
                        "--quiet",
                        "--pinentry-mode",
                        "loopback",
                        "--passphrase-file",
                        str(self._passphrase_file),
                        "--decrypt",
                        "--output",
                        tmp_path,
                        artifact,
                    ],
                    cwd=self._backup_dir,
                )
                if decrypted.returncode != 0:
                    await self._fail(activity_id, "falha ao descriptografar a cópia")
                    return

                # 3) pg_restore destrutivo controlado (timeout — RNF-014).
                #    A credencial vai apenas pelo env (PGDATABASE), nunca
                #    em argv (RNF-013).
                restored = await self._run_command(
                    [
                        "pg_restore",
                        "--clean",
                        "--if-exists",
                        "--no-owner",
                        tmp_path,
                    ],
                    cwd=None,
                )
                if restored.returncode != 0:
                    await self._fail(
                        activity_id, "pg_restore falhou ao restaurar a cópia"
                    )
                    return
            finally:
                with contextlib.suppress(OSError):
                    os.unlink(tmp_path)

        await self._activities.complete(
            activity_id,
            summary=f"Restauração concluída a partir de {artifact}",
        )
        await self._audit.record(
            actor="user",
            action="BackupRestaurado",
            target=BACKUP_RESTORE_JOB,
            payload={"artifact": artifact},
        )
        logger.info("backup_restore_done", artifact=artifact)

    async def _run_command(
        self, args: list[str], *, cwd: str | None
    ) -> subprocess.CompletedProcess[str]:
        """Executa um comando com o env de banco e o timeout de restore."""
        if self._executor is not None:
            env = {**os.environ, "PGDATABASE": self._database_url}
            return self._executor(args, env, self._restore_timeout)

        def _run() -> subprocess.CompletedProcess[str]:
            env = {**os.environ, "PGDATABASE": self._database_url}
            return subprocess.run(  # noqa: S603 — comandos internos versionados
                args,
                env=env,
                cwd=cwd,
                capture_output=True,
                text=True,
                timeout=self._restore_timeout,
                check=False,
            )

        return await asyncio.to_thread(_run)

    async def _fail(self, activity_id: UUID, reason: str) -> None:
        reason = reason[:REASON_LIMIT]
        await self._activities.fail(
            activity_id, summary=f"Restauração falhou — {reason}"
        )
        await self._audit.record(
            actor="user",
            action="BackupRestauracaoFalhou",
            target=BACKUP_RESTORE_JOB,
            payload={"reason": reason},
        )
        await self._notify_failure(reason)
        logger.warning("backup_restore_failed", reason=reason)

    async def _notify_failure(self, reason: str) -> None:
        """Notificação in-app em falha (REQ-058; sem conteúdo sensível)."""
        try:
            await self._notifications.notify(
                kind=BACKUP_NOTIFICATION_KIND,
                message=f"Restauração falhou: {reason}"[:NOTIFICATION_MESSAGE_LIMIT],
            )
        except Exception:
            # Notificação é melhor esforço: não derruba o runner nem
            # mascara o registro FALHOU já gravado.
            logger.warning("backup_restore_notification_failed")


__all__ = [
    "BACKUP_RESTORE_JOB",
    "CommandExecutor",
    "RestoreRunner",
]

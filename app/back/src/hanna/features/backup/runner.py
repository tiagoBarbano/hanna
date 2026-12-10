"""Job ``backup_daily`` — backup agendado do banco + configuração (REQ-054).

Parte da feature ``backup-restauracao``: o worker executa a rotina de
backup (``scripts/backup.sh`` — pg_dump → gpg AES256 → verificação →
retenção) em intervalo configurável (QO-001, default 6 h), registrando
cada execução como atividade ``backup_daily`` (``EM_ANDAMENTO`` →
``CONCLUIDA``/``FALHOU``) com auditoria de metadados das cópias.

Garantias:

- cópias sempre verificadas pela rotina (REQ-056): saída ≠ 0 → ``FALHOU``;
- falha notifica o usuário in-app (REQ-058, kind ``backup``) e a próxima
  execução tenta de novo;
- logs/auditoria/notificação só com metadados (arquivo, tamanho, motivo
  curto) — nunca conteúdo de banco nem segredos (RNF-013/AC-069);
- artefato de configuração (``HANNA_BACKUP_CONFIG_FILE``) é copiado com
  redação de segredos pelo próprio script (V-01/V-02); ausência do
  arquivo com a variável definida é fail-closed.
"""

# SDD: REQ-054, REQ-055, REQ-056, REQ-058, RNF-013, AC-068, AC-069, AC-070
import asyncio
import os
import subprocess
import time
from collections.abc import Callable
from pathlib import Path
from uuid import UUID

from hanna.features.activities.repository import AuditLogRepository
from hanna.features.activities.service import ActivityService
from hanna.features.notifications.service import NotificationService
from hanna.shared.logging import get_logger

logger = get_logger(__name__)

#: Kind do job/atividade do backup (registrado no worker).
BACKUP_JOB = "backup_daily"

#: Kind da notificação in-app em falha (REQ-058).
BACKUP_NOTIFICATION_KIND = "backup"

#: Ação de auditoria registrada com os metadados das cópias verificadas
#: (payload ``artifacts``) — lida pelo BackupService para marcar cópias
#: como ``verificada`` (decisão B1 do plano).
BACKUP_AUDIT_GENERATED = "BackupGerado"

#: Timeout defensivo da rotina de backup (segundos).
BACKUP_TIMEOUT_SECONDS = 900

#: Truncamento da mensagem de notificação (padrão schedules/runner.py).
NOTIFICATION_MESSAGE_LIMIT = 500

#: Truncamento do motivo registrado em logs/auditoria.
REASON_LIMIT = 200

#: Tipo do subprocesso executado (injetável em testes).
ScriptExecutor = Callable[[], subprocess.CompletedProcess[str]]


class BackupRunner:
    """Executa o backup agendado (chamado pelo scheduler do worker).

    Fluxo: atividade ``EM_ANDAMENTO`` → subprocess ``backup.sh`` →
    sucesso: coleta metadados das cópias geradas + atividade
    ``CONCLUIDA`` + auditoria; falha: atividade ``FALHOU`` + auditoria +
    notificação in-app (motivo truncado, sem conteúdo sensível).
    """

    def __init__(
        self,
        *,
        script_path: Path,
        backup_dir: str,
        passphrase_file: str | None,
        config_file: str | None,
        retention_days: int,
        activities: ActivityService,
        audit: AuditLogRepository,
        notifications: NotificationService,
        executor: ScriptExecutor | None = None,
        lock: asyncio.Lock | None = None,
    ) -> None:
        self._script_path = script_path
        self._backup_dir = backup_dir
        self._passphrase_file = passphrase_file
        self._config_file = config_file
        self._retention_days = retention_days
        self._activities = activities
        self._audit = audit
        self._notifications = notifications
        self._executor = executor
        # Exclusão mútua in-process com o restore (decisão 5/C2 do plano):
        # o mesmo lock é compartilhado com o RestoreRunner no worker.
        self._lock = lock

    async def run(self, payload: dict[str, object] | None = None) -> bool:
        """Executa uma passagem do backup agendado (adquire o lock, se given).

        Returns:
            ``True`` se a rotina concluiu com sucesso; ``False`` em falha
            (registrada como FALHOU + notificação). O scheduler ignora o
            retorno; o ``run_snapshot`` do restore usa o valor.
        """
        if self._lock is not None:
            async with self._lock:
                return await self._execute()
        return await self._execute()

    async def run_snapshot(self) -> bool:
        """Executa a rotina como snapshot pré-restore (sem adquirir o lock).

        Usado pelo ``RestoreRunner`` **enquanto já segura o lock** — a
        rotina de backup é reaproveitada integralmente (mesmo artefato
        ``dump.gpg``, mesma verificação e retenção — decisão 6 do plano).
        """
        return await self._execute()

    async def _execute(self) -> bool:
        """Corpo da execução: atividade → subprocesso → CONCLUIDA/FALHOU."""
        activity = await self._activities.start(
            BACKUP_JOB,
            summary="Backup agendado em execução",
            payload={"backup_dir": self._backup_dir},
            event_type="BackupIniciado",
        )
        activity_id = activity.activity.id
        started_at = time.time()

        try:
            result = await self._execute_script()
        except Exception:
            # Falha inesperada do subprocesso (ex.: timeout): falha graciosa
            # — a próxima execução tenta de novo (REQ-058).
            await self._fail(activity_id, "erro inesperado ao executar o backup")
            return False

        if result.returncode != 0:
            reason = _short_reason(result.stderr) or "rotina de backup falhou"
            await self._fail(activity_id, reason)
            return False

        artifacts = self._collect_artifacts(started_at)
        await self._complete(activity_id, artifacts)
        return True

    # ------------------------------------------------------------------ internos

    async def _execute_script(self) -> subprocess.CompletedProcess[str]:
        """Executa ``backup.sh`` com as envs de backup (sem segredos em log)."""
        if self._executor is not None:
            return self._executor()

        def _run() -> subprocess.CompletedProcess[str]:
            env = {**os.environ}
            env["HANNA_BACKUP_DIR"] = self._backup_dir
            if self._passphrase_file is not None:
                env["HANNA_BACKUP_PASSPHRASE_FILE"] = self._passphrase_file
            if self._config_file is not None:
                env["HANNA_BACKUP_CONFIG_FILE"] = self._config_file
            env["HANNA_BACKUP_RETENTION_DAYS"] = str(self._retention_days)
            return subprocess.run(  # noqa: S603 — caminho interno versionado
                ["bash", str(self._script_path)],
                env=env,
                capture_output=True,
                text=True,
                timeout=BACKUP_TIMEOUT_SECONDS,
                check=False,
            )

        return await asyncio.to_thread(_run)

    def _collect_artifacts(self, started_at: float) -> list[dict[str, object]]:
        """Metadados das cópias geradas nesta execução (só metadados)."""
        artifacts: list[dict[str, object]] = []
        try:
            for path in sorted(Path(self._backup_dir).glob("hanna-*.gpg")):
                stat = path.stat()
                if stat.st_mtime < started_at - 5:
                    continue
                artifacts.append({"name": path.name, "size_bytes": stat.st_size})
        except OSError:
            logger.warning("backup_artifacts_unreadable", backup_dir=self._backup_dir)
        return artifacts

    async def _complete(
        self, activity_id: UUID, artifacts: list[dict[str, object]]
    ) -> None:
        await self._activities.complete(
            activity_id,
            summary=f"Backup concluído — {len(artifacts)} artefato(s) verificado(s)",
        )
        await self._audit.record(
            actor="system",
            action=BACKUP_AUDIT_GENERATED,
            target=f"{BACKUP_JOB}",
            payload={"artifacts": artifacts, "verified": True},
        )
        logger.info(
            "backup_daily_done",
            artifacts=[a["name"] for a in artifacts],
        )

    async def _fail(self, activity_id: UUID, reason: str) -> None:
        reason = reason[:REASON_LIMIT]
        await self._activities.fail(activity_id, summary=f"Backup falhou — {reason}")
        await self._audit.record(
            actor="system",
            action="BackupFalhou",
            target=f"{BACKUP_JOB}",
            payload={"reason": reason},
        )
        await self._notify_failure(reason)
        logger.warning("backup_daily_failed", reason=reason)

    async def _notify_failure(self, reason: str) -> None:
        """Notificação in-app em falha (REQ-058; sem conteúdo sensível)."""
        try:
            await self._notifications.notify(
                kind=BACKUP_NOTIFICATION_KIND,
                message=f"Backup agendado falhou: {reason}"[
                    :NOTIFICATION_MESSAGE_LIMIT
                ],
            )
        except Exception:
            # Notificação é melhor esforço: falha aqui não pode derrubar o
            # runner nem mascarar o registro FALHOU já gravado.
            logger.warning("backup_notification_failed")


def _short_reason(stderr: str) -> str:
    """Primeira linha útil do stderr (sem conteúdo de banco/segredos)."""
    for line in stderr.splitlines():
        line = line.strip()
        if line:
            return line
    return ""


__all__ = [
    "BACKUP_JOB",
    "BACKUP_NOTIFICATION_KIND",
    "BACKUP_TIMEOUT_SECONDS",
    "BackupRunner",
]

"""Service de backup (backup-restauracao — REQ-059/REQ-060).

Listagem: varre ``HANNA_BACKUP_DIR`` (a fonte da verdade são os arquivos em
disco — decisão B1 do plano) e cruza com os metadados ``artifacts`` das
entradas ``BackupGerado`` em ``audit_logs`` (onde o runner registra as
cópias verificadas) para marcar o estado da verificação. Cópias órfãs
(geradas fora do app, ex. cron externo legado) são exibidas com
verificação ``desconhecida`` — nunca ocultas (V-06).

Restauração (REQ-059/RN-026): o único caminho de enfileiramento do job
``backup_restore`` é ``request_restore``, chamado exclusivamente pelo
router autenticado; valida o artefato, recusa explicitamente com o backup
desabilitado (V-04 — sem job órfão) e usa ``max_attempts=1`` (V-03).

SDD: REQ-056, REQ-059, REQ-060, RN-026, AC-071, AC-074, V-03, V-04, V-06
"""

# SDD: REQ-059, REQ-060, AC-071, AC-074, RN-026, V-04, V-06
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from hanna.features.activities.repository import (
    Activity,
    ActivityRepository,
    AuditLogRepository,
)
from hanna.features.backup.restore_runner import BACKUP_RESTORE_JOB
from hanna.features.backup.runner import (
    BACKUP_AUDIT_GENERATED,
    BACKUP_JOB,
)
from hanna.features.jobs.repository import Job
from hanna.features.jobs.service import JobService
from hanna.shared.exceptions import ConflictError, NotFoundError
from hanna.shared.logging import get_logger

logger = get_logger(__name__)

#: Quantidade de entradas ``BackupGerado`` consultadas para o cruzamento de
#: verificação. Cada execução registra uma entrada com os artefatos gerados
#: (dump + config), então este valor cobre com folga a janela exibida
#: (``_MAX_COPIES`` — cópias mais antigas que o lookback podem aparecer como
#: ``desconhecida`` mesmo verificadas; B-01 da revisão independente).
_VERIFICATION_LOOKBACK = 50

#: Máximo de cópias exibidas (mais recentes primeiro).
_MAX_COPIES = 50

#: Estado da verificação de cópias cruzadas com execuções do app.
VERIFICATION_VERIFIED = "verificada"

#: Estado da verificação de cópias sem execução registrável (órfãs — V-06).
VERIFICATION_UNKNOWN = "desconhecida"

#: Nome de artefato de dump aceito no restore (sem path traversal).
_ARTIFACT_PATTERN = re.compile(r"^hanna-\d{8}T\d{6}Z\.dump\.gpg$")

#: ``max_attempts`` do job destrutivo (V-03: sem retry automático).
_RESTORE_MAX_ATTEMPTS = 1


@dataclass(frozen=True)
class BackupCopy:
    """Metadados de uma cópia encontrada no diretório (sem conteúdo)."""

    name: str
    size_bytes: int
    modified_at: datetime
    verification: str


class BackupService:
    """Estado das cópias + enfileiramento autenticado de restauração."""

    def __init__(
        self,
        *,
        backup_dir: str,
        activities: ActivityRepository,
        audit: AuditLogRepository,
        jobs: JobService,
        backup_enabled: bool,
    ) -> None:
        self._backup_dir = backup_dir
        self._activities = activities
        self._audit = audit
        self._jobs = jobs
        self._backup_enabled = backup_enabled

    async def copies(self) -> list[BackupCopy]:
        """Lista as cópias recentes do diretório com estado de verificação."""
        directory = Path(self._backup_dir)
        if not directory.is_dir():
            return []

        verified_names = await self._verified_names()
        copies: list[BackupCopy] = []
        try:
            paths = list(directory.glob("hanna-*.gpg"))
        except OSError:
            logger.warning("backup_dir_unreadable", backup_dir=self._backup_dir)
            return []
        for path in paths:
            try:
                stat = path.stat()
            except OSError:
                continue  # cópia removida no meio da varredura — ignora.
            copies.append(
                BackupCopy(
                    name=path.name,
                    size_bytes=stat.st_size,
                    modified_at=datetime.fromtimestamp(stat.st_mtime, tz=UTC),
                    verification=(
                        VERIFICATION_VERIFIED
                        if path.name in verified_names
                        else VERIFICATION_UNKNOWN
                    ),
                )
            )
        copies.sort(key=lambda c: c.modified_at, reverse=True)
        return copies[:_MAX_COPIES]

    async def last_run(self) -> Activity | None:
        """Retorna a atividade ``backup_daily`` mais recente (ou None)."""
        items, _total = await self._activities.list_page(
            kind=BACKUP_JOB, limit=1, offset=0
        )
        return items[0] if items else None

    async def request_restore(self, artifact: str) -> Job:
        """Enfileira a restauração de ``artifact`` (único caminho — RN-026).

        Chamado exclusivamente pelo router autenticado ``POST
        /backups/restore``. Validações:

        - nome do artefato no formato esperado (sem path traversal);
        - backup habilitado (``HANNA_BACKUP_ENABLED``) — com a flag desligada
          o endpoint **recusa explicitamente** (V-04: sem job órfão que o
          Poller iteraria até ``DEAD``);
        - cópia presente no diretório.

        O job é destrutivo: ``max_attempts=1`` (V-03 — nova tentativa
        somente por nova ação humana).
        """
        if not _ARTIFACT_PATTERN.match(artifact):
            raise ConflictError(
                "artefato de restore inválido (esperado hanna-<ts>.dump.gpg)",
                code="invalid_restore_artifact",
            )
        if not self._backup_enabled:
            raise ConflictError(
                "backup desabilitado (HANNA_BACKUP_ENABLED=false) — "
                "restauração indisponível",
                code="backup_disabled",
            )
        if not (Path(self._backup_dir) / artifact).is_file():
            raise NotFoundError(
                "cópia de backup não encontrada", code="backup_copy_not_found"
            )
        job: Job = await self._jobs.enqueue(
            kind=BACKUP_RESTORE_JOB,
            payload={"artifact": artifact},
            max_attempts=_RESTORE_MAX_ATTEMPTS,
        )
        logger.info("restore_enqueued", artifact=artifact, job_id=str(job.id))
        return job

    async def _verified_names(self) -> set[str]:
        """Nomes de artefatos registrados como verificados pelo app.

        Percorre as entradas ``BackupGerado`` mais recentes de
        ``audit_logs`` e coleta os nomes do payload ``artifacts`` — é o
        local onde o runner registra os metadados das cópias verificadas
        (decisão B1 do plano).
        """
        entries, _total = await self._audit.list_page(
            action=BACKUP_AUDIT_GENERATED, limit=_VERIFICATION_LOOKBACK, offset=0
        )
        verified: set[str] = set()
        for entry in entries:
            artifacts = (entry.payload or {}).get("artifacts")
            if not isinstance(artifacts, list):
                continue
            for artifact in artifacts:
                if isinstance(artifact, dict) and isinstance(artifact.get("name"), str):
                    verified.add(artifact["name"])
        return verified


__all__ = [
    "VERIFICATION_UNKNOWN",
    "VERIFICATION_VERIFIED",
    "BackupCopy",
    "BackupService",
]

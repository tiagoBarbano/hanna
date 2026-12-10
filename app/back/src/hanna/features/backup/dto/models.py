"""DTOs Pydantic v2 da feature de backup (backup-restauracao).

SDD: REQ-059 (restauração), REQ-060 (estado das cópias).
"""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field


class BackupCopyInfo(BaseModel):
    """Uma cópia de backup encontrada no diretório (REQ-060)."""

    name: str = Field(description="Nome do arquivo de cópia (hanna-<ts>.*.gpg).")
    size_bytes: int = Field(description="Tamanho da cópia em bytes.")
    modified_at: datetime = Field(description="Instante de modificação da cópia.")
    verification: str = Field(
        description=(
            "Estado da verificação: ``verificada`` (registrada por execução "
            "do app) ou ``desconhecida`` (cópia órfã, ex. cron externo — V-06)."
        )
    )


class BackupLastRun(BaseModel):
    """Último resultado de backup registrado (REQ-054/REQ-060)."""

    status: str = Field(
        description="Estado da atividade (EM_ANDAMENTO/CONCLUIDA/FALHOU)."
    )
    summary: str = Field(description="Resumo registrado na atividade.")
    updated_at: datetime | None = Field(default=None, description="Última atualização.")


class BackupStatusResponse(BaseModel):
    """Estado das cópias + último resultado (REQ-060, AC-074)."""

    copies: list[BackupCopyInfo] = Field(description="Cópias recentes no diretório.")
    last_run: BackupLastRun | None = Field(
        default=None, description="Última execução registrada (None se nunca rodou)."
    )


class RestoreRequest(BaseModel):
    """Corpo do pedido de restauração (REQ-059/RN-026)."""

    artifact: str = Field(
        min_length=1,
        max_length=120,
        description="Nome da cópia a restaurar (hanna-<ts>.dump.gpg).",
    )


class RestoreResponse(BaseModel):
    """Resposta do pedido de restauração: job enfileirado (202)."""

    job_id: UUID = Field(description="Identificador do job na fila ``jobs``.")
    status: str = Field(description="Status do job enfileirado (``PENDING``).")
    artifact: str = Field(description="Cópia selecionada para restauração.")

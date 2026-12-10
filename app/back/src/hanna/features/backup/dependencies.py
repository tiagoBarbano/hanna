"""Dependências FastAPI da feature de backup."""

from typing import cast

from fastapi import Request

from hanna.features.backup.service import BackupService


def get_backup_service(request: Request) -> BackupService:
    """Retorna o ``BackupService`` da aplicação."""
    return cast(BackupService, request.app.state.backup_service)

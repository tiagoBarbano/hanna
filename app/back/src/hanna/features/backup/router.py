"""Rotas de backup (backup-restauracao — REQ-059/REQ-060).

``GET  /backups``         — estado das cópias (lista + último resultado).
``POST /backups/restore`` — restauração **somente por ação humana**
(RN-026): valida a cópia e enfileira o job ``backup_restore`` (202).

Router apenas valida contratos e chama o Service (padrão dos demais
routers). O enqueue de ``backup_restore`` existe **somente** aqui
(camada 2 do guard RN-026 — ver ``test_restore_no_autonomous_creation.py``).

SDD: REQ-059, REQ-060, RN-026, AC-071, AC-074, RNF-013
"""

# SDD: REQ-059, REQ-060, RN-026, AC-071, AC-074
from fastapi import APIRouter, Depends, status

from hanna.features.backup.dependencies import get_backup_service
from hanna.features.backup.dto import (
    BackupCopyInfo,
    BackupLastRun,
    BackupStatusResponse,
    RestoreRequest,
    RestoreResponse,
)
from hanna.features.backup.service import BackupService

router = APIRouter(prefix="/backups", tags=["backups"])


@router.get(
    "",
    response_model=BackupStatusResponse,
    status_code=status.HTTP_200_OK,
    summary="Estado das cópias de backup",
    responses={401: {"description": "Sem sessão válida"}},
)
async def get_backup_status(
    service: BackupService = Depends(get_backup_service),
) -> BackupStatusResponse:
    """Lista as cópias recentes do diretório e o último resultado (REQ-060).

    Cópias sem execução registrável (órfãs) aparecem com verificação
    ``desconhecida`` — nunca são ocultas (V-06).
    """
    copies = await service.copies()
    last = await service.last_run()
    return BackupStatusResponse(
        copies=[
            BackupCopyInfo(
                name=copy.name,
                size_bytes=copy.size_bytes,
                modified_at=copy.modified_at,
                verification=copy.verification,
            )
            for copy in copies
        ],
        last_run=(
            BackupLastRun(
                status=last.status,
                summary=last.summary,
                updated_at=last.updated_at,
            )
            if last is not None
            else None
        ),
    )


@router.post(
    "/restore",
    response_model=RestoreResponse,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Restauração por ação humana explícita (RN-026)",
    responses={
        401: {"description": "Sem sessão válida"},
        404: {"description": "Cópia de backup não encontrada"},
        409: {"description": "Artefato inválido ou backup desabilitado"},
    },
)
async def request_restore(
    body: RestoreRequest,
    service: BackupService = Depends(get_backup_service),
) -> RestoreResponse:
    """Enfileira a restauração da cópia selecionada (202 + job ``jobs``).

    A restauração é destrutiva e **não tem retry automático** (V-03):
    uma nova tentativa exige novo ``POST`` autenticado. O resultado fica
    visível no estado das atividades (``backup_restore``).
    """
    job = await service.request_restore(body.artifact)
    return RestoreResponse(job_id=job.id, status=job.status, artifact=body.artifact)

"""Rotas de solicitações de aprovação (plano §4.2).

``GET /approval-requests`` • ``GET /approval-requests/{id}`` •
``POST .../approve`` • ``POST .../deny`` — REQ-010, RN-002..004,
AC-010/011/022/025. Router apenas valida contratos e chama o Service.
"""

# SDD: RN-002, RN-003, RN-004, REQ-010, AC-010, AC-011, AC-022, AC-025
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status

from hanna.features.approvals.dependencies import get_approval_service
from hanna.features.approvals.dto import (
    ApprovalDecisionRequest,
    ApprovalRequestListResponse,
    ApprovalRequestResponse,
)
from hanna.features.approvals.repository import ApprovalRequest
from hanna.features.approvals.service import ApprovalService

router = APIRouter(prefix="/approval-requests", tags=["approvals"])


def _to_response(request: ApprovalRequest) -> ApprovalRequestResponse:
    return ApprovalRequestResponse(
        id=request.id,
        operation=request.operation,
        status=request.status,  # type: ignore[arg-type]
        payload=request.payload,
        created_at=request.created_at,
        expires_at=request.expires_at,
        decided_at=request.decided_at,
    )


@router.get(
    "",
    response_model=ApprovalRequestListResponse,
    status_code=status.HTTP_200_OK,
    summary="Lista solicitações de aprovação",
    responses={401: {"description": "Sem sessão válida"}},
)
async def list_approval_requests(
    service: ApprovalService = Depends(get_approval_service),
    status_filter: Annotated[
        str | None,
        Query(alias="status", pattern="^(PENDENTE|APROVADA|REJEITADA|EXPIRADA)$"),
    ] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> ApprovalRequestListResponse:
    """Retorna as solicitações paginadas (filtro opcional por estado)."""
    requests, total = await service.list_page(
        status=status_filter,
        limit=limit,
        offset=offset,
    )
    return ApprovalRequestListResponse(
        items=[_to_response(item) for item in requests],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/{request_id}",
    response_model=ApprovalRequestResponse,
    status_code=status.HTTP_200_OK,
    summary="Detalha uma solicitação de aprovação",
    responses={
        401: {"description": "Sem sessão válida"},
        404: {"description": "Solicitação não encontrada"},
    },
)
async def get_approval_request(
    request_id: UUID,
    service: ApprovalService = Depends(get_approval_service),
) -> ApprovalRequestResponse:
    """Retorna a solicitação pelo id."""
    return _to_response(await service.get_request(request_id))


@router.post(
    "/{request_id}/approve",
    response_model=ApprovalRequestResponse,
    status_code=status.HTTP_200_OK,
    summary="Aprova uma solicitação pendente",
    description=(
        "Autorização explícita do usuário (RN-002). Só transiciona "
        "``PENDENTE`` dentro do prazo (RN-003); caso contrário 409."
    ),
    responses={
        401: {"description": "Sem sessão válida"},
        404: {"description": "Solicitação não encontrada"},
        409: {"description": "Solicitação não está pendente/válida"},
    },
)
async def approve_approval_request(
    request_id: UUID,
    payload: ApprovalDecisionRequest | None = None,
    service: ApprovalService = Depends(get_approval_service),
) -> ApprovalRequestResponse:
    """Aprova a solicitação e registra a decisão no histórico."""
    request = await service.approve(
        request_id,
        reason=_reason(payload),
        remember=payload.remember if payload is not None else False,
    )
    return _to_response(request)


@router.post(
    "/{request_id}/deny",
    response_model=ApprovalRequestResponse,
    status_code=status.HTTP_200_OK,
    summary="Nega uma solicitação pendente",
    description=(
        "Decisão de negação (plano §4.4/INC-02): ``PENDENTE → REJEITADA``, "
        "registrada como ``ApprovalDenied`` no histórico."
    ),
    responses={
        401: {"description": "Sem sessão válida"},
        404: {"description": "Solicitação não encontrada"},
        409: {"description": "Solicitação não está pendente/válida"},
    },
)
async def deny_approval_request(
    request_id: UUID,
    payload: ApprovalDecisionRequest | None = None,
    service: ApprovalService = Depends(get_approval_service),
) -> ApprovalRequestResponse:
    """Nega a solicitação e registra a decisão no histórico."""
    request = await service.deny(request_id, reason=_reason(payload))
    return _to_response(request)


def _reason(payload: ApprovalDecisionRequest | None) -> str | None:
    return payload.reason if payload is not None else None

"""Dependências FastAPI da feature de aprovações."""

from typing import cast

from fastapi import Request

from hanna.features.approvals.service import ApprovalService


def get_approval_service(request: Request) -> ApprovalService:
    """Retorna o ``ApprovalService`` da aplicação."""
    return cast(ApprovalService, request.app.state.approval_service)

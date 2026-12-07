"""Rotas de comandos locais em sandbox (plano §4.2).

``POST /commands`` — RNF-002/RN-008/AC-018/AC-025: execução de comando no
sistema local é operação protegida; exige permissão individual da
ferramenta e aprovação por operação válida antes da execução em sandbox.
Router apenas valida contratos e chama o Service.
"""

# SDD: RNF-002, RN-008, AC-018, AC-025
from fastapi import APIRouter, Depends, status

from hanna.features.commands.dependencies import get_command_service
from hanna.features.commands.dto import (
    CommandExecuteRequest,
    CommandExecuteResponse,
)
from hanna.features.commands.service import CommandService

router = APIRouter(prefix="/commands", tags=["commands"])


@router.post(
    "",
    response_model=CommandExecuteResponse,
    status_code=status.HTTP_200_OK,
    summary="Executa comando local em sandbox",
    description=(
        "Comando local é operação protegida (RN-008/AC-025): a execução "
        "exige permissão individual da ferramenta e aprovação por operação "
        "válida revalidada na borda de uso; o comando roda em sandbox "
        "Docker isolado (non-root, sem rede, read-only, rlimits, timeout)."
    ),
    responses={
        401: {"description": "Sem sessão válida"},
        403: {
            "description": ("Sem permissão ou sem aprovação válida (aprovação exigida)")
        },
    },
)
async def execute_command(
    body: CommandExecuteRequest,
    service: CommandService = Depends(get_command_service),
) -> CommandExecuteResponse:
    """Executa o comando local sob as travas de permissão/aprovação."""
    result = await service.execute(
        command=body.command,
        tool_id=body.tool_id,
        approval_request_id=body.approval_request_id,
    )
    return CommandExecuteResponse(
        execution_id=result.execution_id,
        status=result.status,  # type: ignore[arg-type]
        output=result.output,
        error=result.error,
        exit_code=result.exit_code,
        timed_out=result.timed_out,
    )


__all__ = ["router"]

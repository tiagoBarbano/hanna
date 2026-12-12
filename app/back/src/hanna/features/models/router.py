"""Rotas do registry de modelos de inferência (plano §1.2).

``GET /models/presets`` • ``GET/POST /models`` •
``GET/PATCH/DELETE /models/{id}`` • ``GET /models/{id}/usage`` •
``POST /models/{id}/test`` — REQ-072/073/078/079, AC-086/093/094/095/096,
QO-002. Router apenas valida contratos e chama o Service; segredos nunca
tramitam na resposta (RNF-017/019). Proteção de sessão pelo
``AuthMiddleware`` global (padrão dos routers de agente/conversa).
"""

# SDD: REQ-072, REQ-073, REQ-078, REQ-079, AC-086, AC-093, AC-094, QO-002
from uuid import UUID

from fastapi import APIRouter, Depends, Response, status

from hanna.features.models.dependencies import (
    get_copilot_device_flow,
    get_models_service,
)
from hanna.features.models.device_flow import CopilotDeviceFlow
from hanna.features.models.dto import (
    AffectedConversation,
    CopilotConnectionResponse,
    CopilotConnectRequest,
    CopilotConnectResponse,
    ModelCreateRequest,
    ModelListResponse,
    ModelPresetListResponse,
    ModelPresetResponse,
    ModelResponse,
    ModelTestResponse,
    ModelUpdateRequest,
    ModelUsageResponse,
)
from hanna.features.models.presets import list_presets
from hanna.features.models.repository import ModelRecord
from hanna.features.models.service import ModelsService

router = APIRouter(tags=["models"])


def _to_model_response(model: ModelRecord) -> ModelResponse:
    return ModelResponse(
        id=model.id,
        name=model.name,
        display_name=model.display_name,
        protocol=model.protocol,
        provider=model.provider,
        base_url=model.base_url,
        is_default=model.is_default,
        has_api_key=model.api_key_encrypted is not None,
        has_github_token=model.github_token_encrypted is not None,
        github_token_expires_at=model.github_token_expires_at,
        conversation_count=model.conversation_count,
        created_at=model.created_at,
        updated_at=model.updated_at,
    )


# -------------------------------------------------------------------- presets


@router.get(
    "/models/presets",
    response_model=ModelPresetListResponse,
    status_code=status.HTTP_200_OK,
    summary="Lista presets de provedores",
    responses={401: {"description": "Sem sessão válida"}},
)
async def list_model_presets() -> ModelPresetListResponse:
    """Catálogo de presets para cadastro "apenas configurando" (AC-096)."""
    presets = list_presets()
    return ModelPresetListResponse(
        items=[
            ModelPresetResponse(
                key=p.key,
                label=p.label,
                protocol=p.protocol,
                provider=p.provider,
                base_url=p.base_url,
                requires_key=p.requires_key,
                description=p.description,
            )
            for p in presets
        ],
        total=len(presets),
    )


# ---------------------------------------------------------------- device flow
# --------------------------------------------------------------------- models


@router.post(
    "/models/copilot/connect",
    response_model=CopilotConnectResponse,
    status_code=status.HTTP_200_OK,
    summary="Inicia conexão GitHub Copilot (device flow)",
    responses={
        401: {"description": "Sem sessão válida"},
        400: {"description": "Modelo não é Copilot"},
        403: {"description": "Opt-in de device flow desligado"},
        404: {"description": "Modelo não encontrado"},
        502: {"description": "Falha transitória com o GitHub"},
        503: {"description": "Client ID do GitHub não configurado"},
    },
)
async def copilot_connect(
    body: CopilotConnectRequest,
    device_flow: CopilotDeviceFlow = Depends(get_copilot_device_flow),
) -> CopilotConnectResponse:
    """Solicita device code ao GitHub (REQ-080; QA-002/QA-003)."""
    info = await device_flow.start_connect(body.model_id)
    return CopilotConnectResponse(
        model_id=info.model_id,
        user_code=info.user_code,
        verification_uri=info.verification_uri,
        interval=info.interval,
        expires_in=info.expires_in,
    )


@router.get(
    "/models/copilot/connection",
    response_model=CopilotConnectionResponse,
    status_code=status.HTTP_200_OK,
    summary="Poll do grant do device flow Copilot",
    responses={
        401: {"description": "Sem sessão válida"},
        404: {"description": "Nenhuma conexão pendente (QA-002)"},
        502: {"description": "Falha transitória com o GitHub"},
    },
)
async def copilot_connection(
    device_flow: CopilotDeviceFlow = Depends(get_copilot_device_flow),
) -> CopilotConnectionResponse:
    """Um poll por chamada; em ``authorized`` persiste token criptografado
    (QA-003/RNF-019). Respostas nunca contêm o token."""
    result = await device_flow.poll_connection()
    return CopilotConnectionResponse(
        state=result.state,  # type: ignore[arg-type]
        model_id=result.model_id,
        user_code=result.user_code,
        verification_uri=result.verification_uri,
        interval=result.interval,
        expires_in=result.expires_in,
        detail=result.detail,
        github_token_expires_at=result.github_token_expires_at,
    )


# --------------------------------------------------------------------- models


@router.get(
    "/models",
    response_model=ModelListResponse,
    status_code=status.HTTP_200_OK,
    summary="Lista modelos",
    responses={401: {"description": "Sem sessão válida"}},
)
async def list_models(
    service: ModelsService = Depends(get_models_service),
) -> ModelListResponse:
    """Retorna os modelos cadastrados com uso por conversa (REQ-073/QA-005)."""
    models = await service.list_models()
    return ModelListResponse(
        items=[_to_model_response(model) for model in models],
        total=len(models),
    )


@router.post(
    "/models",
    response_model=ModelResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Cadastra modelo",
    responses={
        401: {"description": "Sem sessão válida"},
        409: {"description": "Nome interno já existe"},
    },
)
async def create_model(
    body: ModelCreateRequest,
    service: ModelsService = Depends(get_models_service),
) -> ModelResponse:
    """Cadastra um modelo — via preset ou genérico (REQ-072/079, AC-086)."""
    model = await service.create_model(
        name=body.name,
        display_name=body.display_name,
        preset_key=body.preset,
        protocol=body.protocol,
        provider=body.provider,
        base_url=body.base_url,
        api_key=body.api_key,
        is_default=body.is_default,
    )
    return _to_model_response(model)


@router.get(
    "/models/{model_id}",
    response_model=ModelResponse,
    status_code=status.HTTP_200_OK,
    summary="Obtém modelo",
    responses={
        401: {"description": "Sem sessão válida"},
        404: {"description": "Modelo não encontrado"},
    },
)
async def get_model(
    model_id: UUID,
    service: ModelsService = Depends(get_models_service),
) -> ModelResponse:
    """Retorna o modelo pelo id."""
    model = await service.get_model(model_id)
    return _to_model_response(model)


@router.patch(
    "/models/{model_id}",
    response_model=ModelResponse,
    status_code=status.HTTP_200_OK,
    summary="Atualiza modelo",
    responses={
        401: {"description": "Sem sessão válida"},
        404: {"description": "Modelo não encontrado"},
        409: {"description": "Conflito (RN-030/031)"},
    },
)
async def update_model(
    model_id: UUID,
    body: ModelUpdateRequest,
    service: ModelsService = Depends(get_models_service),
) -> ModelResponse:
    """Edita um modelo (REQ-073; ``name`` imutável)."""
    model = await service.update_model(
        model_id,
        display_name=body.display_name,
        base_url=body.base_url,
        api_key=body.api_key,
        is_default=body.is_default,
    )
    return _to_model_response(model)


@router.delete(
    "/models/{model_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Remove modelo",
    responses={
        401: {"description": "Sem sessão válida"},
        404: {"description": "Modelo não encontrado"},
        409: {"description": "Modelo padrão em uso (RN-031)"},
    },
)
async def delete_model(
    model_id: UUID,
    service: ModelsService = Depends(get_models_service),
) -> Response:
    """Remove o modelo realocando conversas afetadas (REQ-078/RN-032)."""
    await service.delete_model(model_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ------------------------------------------------------------------ uso/teste


@router.get(
    "/models/{model_id}/usage",
    response_model=ModelUsageResponse,
    status_code=status.HTTP_200_OK,
    summary="Uso do modelo por conversas",
    responses={
        401: {"description": "Sem sessão válida"},
        404: {"description": "Modelo não encontrado"},
    },
)
async def get_model_usage(
    model_id: UUID,
    service: ModelsService = Depends(get_models_service),
) -> ModelUsageResponse:
    """Conversas afetadas pela remoção (aviso pré-confirmação — AC-093)."""
    total, refs = await service.usage(model_id)
    return ModelUsageResponse(
        model_id=model_id,
        total=total,
        items=[
            AffectedConversation(conversation_id=ref.id, title=ref.title)
            for ref in refs
        ],
    )


@router.post(
    "/models/{model_id}/test",
    response_model=ModelTestResponse,
    status_code=status.HTTP_200_OK,
    summary="Testa conexão do modelo",
    responses={
        401: {"description": "Sem sessão válida"},
        404: {"description": "Modelo não encontrado"},
    },
)
async def test_model_connection(
    model_id: UUID,
    service: ModelsService = Depends(get_models_service),
) -> ModelTestResponse:
    """Chamada mínima de geração auditada (QO-002; sucesso e falha informada)."""
    ok, detail, latency_ms = await service.test_connection(model_id)
    return ModelTestResponse(ok=ok, detail=detail, latency_ms=latency_ms)

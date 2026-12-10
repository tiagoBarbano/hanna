"""Garantia RN-012: criação de agendamento só por usuário autenticado.

Camadas verificáveis (plano §2.7):

1. **Transporte:** ``POST /api/v1/schedules`` sem sessão → 401;
2. **Estrutural:** nenhum módulo fora de ``features/schedules/router.py``
   referencia ``ScheduleService.create_schedule`` (scan estático);
3. **Comportamental:** o handler ``schedule_run`` só transiciona execuções
   existentes (coberto em ``test_schedule_runs_flow.py``).

SDD: REQ-016, RN-012, AC-027, AC-034
SDD: REQ-042, REQ-043 (executor de propostas — chat-que-age: criação só
após aprovação humana explícita, mantendo a intenção de "sem criação
autônoma" da RN-012)
"""

import ast
from pathlib import Path

import httpx

SRC_ROOT = Path(__file__).resolve().parents[2] / "src" / "hanna"

#: Módulos autorizados a chamar a criação (RN-012, camada 2). O executor
#: de propostas do chat só chama ``create_schedule`` após solicitação
#: ``APROVADA`` + ``validate_use`` (REQ-042/043 — chat-que-age): a criação
#: continua sendo iniciativa humana (aprovação explícita no chat).
AUTHORIZED = {
    "features/schedules/router.py",
    "features/chat/proposal_executor.py",
}


def _calls_create_schedule(path: Path) -> bool:
    """Detecta chamadas ``*.create_schedule(`` via AST."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            func = node.func
            if isinstance(func, ast.Attribute) and func.attr == "create_schedule":
                return True
    return False


async def test_create_endpoint_requires_session(client: httpx.AsyncClient) -> None:
    """Sem sessão (cookie) a criação não existe: 401 (camada 1)."""
    response = await client.post(
        "/api/v1/schedules",
        json={
            "title": "autônomo",
            "cron_expression": "0 9 * * *",
        },
    )
    assert response.status_code == 401


async def test_create_schedule_only_called_by_router() -> None:
    """Scan estático: só os módulos autorizados chamam ``create_schedule``.

    Camada 2 da RN-012: criação só por usuário autenticado (router) ou
    após aprovação humana explícita (executor de propostas do chat).
    """
    offenders = [
        str(path.relative_to(SRC_ROOT))
        for path in SRC_ROOT.rglob("*.py")
        if _calls_create_schedule(path)
        and str(path.relative_to(SRC_ROOT)) not in AUTHORIZED
    ]
    assert offenders == []


async def test_proactivity_and_runners_do_not_reference_creation() -> None:
    """Proatividade e runners não importa nem instanciam a criação (AC-034).

    A proatividade apenas sugere/notifica: nenhum módulo de notificações
    proativas ou runners referencia ``ScheduleService.create_schedule``.
    """
    forbidden_dirs = ("features/notifications", "worker", "features/agents")
    for directory in forbidden_dirs:
        for path in (SRC_ROOT / directory).rglob("*.py"):
            source = path.read_text(encoding="utf-8")
            assert "create_schedule" not in source, str(path)

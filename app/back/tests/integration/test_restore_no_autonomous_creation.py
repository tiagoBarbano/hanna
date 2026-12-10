"""Garantia RN-026: restauração somente por ação humana explícita.

Camadas verificáveis (espelhando ``test_schedule_no_autonomous_creation.py``):

1. **Transporte:** ``POST /api/v1/backups/restore`` sem sessão → 401;
2. **Estrutural:** o kind ``backup_restore`` só é referenciado pelos
   módulos autorizados (definição do kind, único enqueue no service e
   registro do handler no worker) — scan estático;
3. **Comportamental:** o scheduler **não agenda** restauração (ela vive
   apenas na fila ``jobs``, alimentada exclusivamente pelo endpoint
   autenticado); o fluxo com stubs está em ``test_backup_flow.py``.

SDD: REQ-059, RN-026, AC-071
"""

import ast
from pathlib import Path

import httpx

from hanna.features.activities.repository import ActivityRepository
from hanna.features.activities.service import ActivityService
from hanna.features.approvals.service import ApprovalService
from hanna.worker.scheduler import build_scheduler
from tests.fixtures.fakes import (
    FakeActivityRepository,
    FakeApprovalRepository,
    FakeAuditLogRepository,
)

SRC_ROOT = Path(__file__).resolve().parents[2] / "src" / "hanna"

#: Módulos autorizados a referenciar o kind ``backup_restore`` (camada 2).
#: - ``restore_runner.py``: define o kind e executa o job;
#: - ``service.py``: único enqueue (chamado exclusivamente pelo router);
#: - ``worker/__main__.py``: registra o handler na fila ``jobs``.
AUTHORIZED = {
    "features/backup/restore_runner.py",
    "features/backup/service.py",
    "worker/__main__.py",
}


def _references_restore_kind(path: Path) -> bool:
    """Detecta referências ao kind de restore (literal ou constante)."""
    try:
        tree = ast.parse(path.read_text(encoding="utf-8"))
    except SyntaxError:
        return False
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and node.value == "backup_restore":
            return True
        if isinstance(node, ast.Name) and node.id == "BACKUP_RESTORE_JOB":
            return True
    return False


async def test_restore_endpoint_requires_session(client: httpx.AsyncClient) -> None:
    """Sem sessão (cookie) a restauração não existe: 401 (camada 1)."""
    response = await client.post(
        "/api/v1/backups/restore",
        json={"artifact": "hanna-20261210T000000Z.dump.gpg"},
    )
    assert response.status_code == 401


async def test_restore_kind_only_referenced_by_authorized_modules() -> None:
    """Scan estático: só os módulos autorizados tocam ``backup_restore``.

    Camada 2 da RN-026: nenhum outro módulo (scheduler, proatividade,
    runners de outros kinds) enfileira nem agenda restauração.
    """
    offenders = [
        str(path.relative_to(SRC_ROOT))
        for path in SRC_ROOT.rglob("*.py")
        if _references_restore_kind(path)
        and str(path.relative_to(SRC_ROOT)) not in AUTHORIZED
    ]
    assert offenders == []


async def test_scheduler_never_schedules_restore() -> None:
    """Camada 3: o scheduler não cria job de restore (nem com runner given).

    A restauração só existe como job na fila ``jobs`` enfileirado pelo
    endpoint autenticado — nunca por agenda (RN-026).
    """
    approval_service = ApprovalService(
        FakeApprovalRepository(),  # type: ignore[arg-type]
        ActivityService(FakeActivityRepository()),
        FakeAuditLogRepository(),
    )
    scheduler = build_scheduler(
        approval_service,  # type: ignore[arg-type]
        backup_runner=object(),  # type: ignore[arg-type]
    )
    job_ids = {job.id for job in scheduler.get_jobs()}
    assert "backup_restore" not in job_ids
    # O backup agendado (backup_daily) continua registrado separadamente.
    assert "backup_daily" in job_ids


def test_restore_service_not_used_outside_router_chain() -> None:
    """O enqueue de restore (``request_restore``) só é chamado no router.

    Scan estático complementar: nenhum módulo fora de
    ``features/backup/router.py`` chama ``request_restore`` (a definição
    no service é permitida; apenas chamadas contaminam).
    """
    offenders = []
    for path in SRC_ROOT.rglob("*.py"):
        rel = str(path.relative_to(SRC_ROOT))
        if rel == "features/backup/router.py":
            continue
        try:
            tree = ast.parse(path.read_text(encoding="utf-8"))
        except SyntaxError:
            continue
        for node in ast.walk(tree):
            if (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Attribute)
                and node.func.attr == "request_restore"
            ):
                offenders.append(rel)
    assert offenders == []


# Garante que ActivityRepository (tipo real) permanece importável junto
# das fakes usadas acima (simetria com o guard de agendamentos).
def test_repository_imports_intact() -> None:
    assert ActivityRepository is not None

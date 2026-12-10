"""Serviço de agendamentos (REQ-016..021, plano §4.1).

Regras do domínio:
- criação validada (cron via ``croniter`` + guarda de 60 s; timezone IANA;
  gate ``comando_local`` dormente). RN-012: a única chamada de produção a
  ``create_schedule`` está no router (testado por fronteira estática);
- edição (premissa P5/V-01) em ``ATIVO``/``PAUSADO`` sem alterar ``status``;
- pausar (``ATIVO → PAUSADO``) e cancelar (``ATIVO|PAUSADO → CANCELADO``,
  terminal) — REQ-019/AC-031; transições inválidas resultam em 409;
- ``sweep`` (em transação): seleciona devidos, cria execuções
  ``PENDENTE``, enfileira o job ``schedule_run`` com idempotency_key por
  ocorrência e avança ``next_run_at`` na MESMA transação; catch-up executa
  no máximo ``catchup_max_occurrences`` ocorrências perdidas (auditando os
  saltos como ``schedule_occurrences_skipped``).
"""

# SDD: REQ-016, REQ-017, REQ-019, REQ-020, RN-012, AC-027, AC-031
# SDD: REQ-025 (validação de site_id na allowlist — plano §4.4)
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import asyncpg
from croniter import CroniterBadCronError, croniter

from hanna.features.activities.repository import AuditLogRepository
from hanna.features.external_sites.repository import ExternalSiteRepository
from hanna.features.jobs.service import JobService
from hanna.features.schedules.repository import (
    FINAL_RUN_STATUSES,
    SCHEDULE_RUN_STATUSES,
    TASK_KINDS,
    Schedule,
    ScheduleRepository,
    ScheduleRun,
    ScheduleRunRepository,
    validate_run_transition,
    validate_schedule_values,
)
from hanna.integrations.external import SITE_PROVIDER
from hanna.integrations.providers import get_provider
from hanna.shared.db import DatabasePool
from hanna.shared.exceptions import ConflictError, DomainError, NotFoundError
from hanna.shared.logging import get_logger
from hanna.shared.time import Clock, utc_now

logger = get_logger(__name__)

#: Kind do job de execução de agendamento (handler no worker — plano §4.4).
SCHEDULE_RUN_JOB = "schedule_run"

#: Guarda de granularidade: intervalo mínimo entre ocorrências (plano §3.2).
MIN_CRON_INTERVAL_SECONDS = 60

#: Teto defensivo de ocorrências perdidas varridas por agendamento.
_MAX_CAUGHT_UP_OCCURRENCES = 10_000


class ScheduleValidationError(DomainError):
    """Payload de agendamento inválido (cron/timezone/parâmetros)."""

    status_code = 422

    def __init__(self, message: str, code: str) -> None:
        super().__init__(message, code=code)


@dataclass(frozen=True)
class SweepResult:
    """Resultado de uma passada da varredura (observabilidade)."""

    schedules_seen: int
    runs_enqueued: int
    occurrences_skipped: int


def validate_cron_expression(expression: str, timezone: str) -> None:
    """Valida a expressão cron e a guarda de 60 s (plano §3.2).

    Raises:
        ScheduleValidationError: cron malformado ou granularidade excessiva.
    """
    tz = _resolve_timezone(timezone)
    try:
        occurrence = croniter(expression, datetime.now(UTC).astimezone(tz))
        first = occurrence.get_next(datetime)
        second = occurrence.get_next(datetime)
    except (CroniterBadCronError, ValueError, OverflowError) as exc:
        msg = f"expressão cron inválida: {expression!r}"
        raise ScheduleValidationError(msg, "invalid_cron_expression") from exc
    if (second - first).total_seconds() < MIN_CRON_INTERVAL_SECONDS:
        msg = (
            "granularidade de agendamento excessiva: "
            f"intervalo mínimo de {MIN_CRON_INTERVAL_SECONDS} s"
        )
        raise ScheduleValidationError(msg, "cron_interval_too_short")


def resolve_next_run_at(
    *, cron_expression: str, timezone: str, after: datetime
) -> datetime:
    """Próxima ocorrência após ``after``, avaliada no fuso do agendamento.

    O cron é interpretado no timezone do agendamento (transições de horário
    de verão tratadas pelo ``croniter``) e materializada em UTC (§2.6).
    """
    tz = _resolve_timezone(timezone)
    occurrence = croniter(cron_expression, after.astimezone(tz))
    next_occurrence = occurrence.get_next(datetime)
    return next_occurrence.astimezone(UTC)


def missed_occurrences(
    *, cron_expression: str, timezone: str, first_missed: datetime, now: datetime
) -> list[datetime]:
    """Ocorrências com ``scheduled_at <= now`` a partir de ``first_missed``.

    Retorna no máximo ``_MAX_CAUGHT_UP_OCCURRENCES`` (proteção contra crons
    patológicos); ordenada cronologicamente.
    """
    tz = _resolve_timezone(timezone)
    occurrence = croniter(cron_expression, first_missed.astimezone(tz) - _ONE_DAY)
    missed: list[datetime] = []
    while len(missed) < _MAX_CAUGHT_UP_OCCURRENCES:
        candidate = occurrence.get_next(datetime).astimezone(UTC)
        if candidate < first_missed:
            continue
        if candidate > now:
            break
        missed.append(candidate)
    return missed


_ONE_DAY = timedelta(days=1)


def _resolve_timezone(timezone: str) -> ZoneInfo:
    try:
        return ZoneInfo(timezone)
    except (ZoneInfoNotFoundError, ValueError) as exc:
        msg = f"timezone inválida: {timezone!r}"
        raise ScheduleValidationError(msg, "invalid_timezone") from exc


class ScheduleService:
    """Regras de agendamentos (plano §4.1; RN-012 na criação)."""

    def __init__(
        self,
        pool: DatabasePool,
        schedules: ScheduleRepository,
        runs: ScheduleRunRepository,
        jobs: JobService,
        audit: AuditLogRepository,
        *,
        clock: Clock | None = None,
        default_timezone: str = "UTC",
        commands_enabled: bool = False,
        catchup_max_occurrences: int = 1,
        sites: ExternalSiteRepository | None = None,
    ) -> None:
        self._pool = pool
        self._schedules = schedules
        self._runs = runs
        self._jobs = jobs
        self._audit = audit
        self._clock: Clock = clock or utc_now
        self._default_timezone = default_timezone
        self._commands_enabled = commands_enabled
        self._catchup_max = catchup_max_occurrences
        #: Allowlist de sites permitidos (validação de ``site_id`` — §4.4).
        self._sites = sites

    # ------------------------------------------------------------- consultas

    async def get(self, schedule_id: UUID) -> Schedule:
        schedule = await self._schedules.get(schedule_id)
        if schedule is None:
            raise NotFoundError("Agendamento não encontrado.")
        return schedule

    async def list_page(
        self, *, status: str | None = None, limit: int = 50, offset: int = 0
    ) -> tuple[list[Schedule], int]:
        if status is not None:
            validate_schedule_values(status=status)
        return await self._schedules.list_page(
            status=status, limit=limit, offset=offset
        )

    async def get_run(self, run_id: UUID) -> ScheduleRun:
        run = await self._runs.get(run_id)
        if run is None:
            raise NotFoundError("Execução de agendamento não encontrada.")
        return run

    async def list_runs(
        self,
        *,
        schedule_id: UUID | None = None,
        status: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[ScheduleRun], int]:
        if status is not None and status not in SCHEDULE_RUN_STATUSES:
            msg = f"status de execução inválido: {status}"
            raise ScheduleValidationError(msg, "invalid_run_status")
        return await self._runs.list_page(
            schedule_id=schedule_id, status=status, limit=limit, offset=offset
        )

    # ----------------------------------------------------------- mutações

    async def create_schedule(
        self,
        *,
        user_id: UUID,
        title: str,
        instructions: str = "",
        task_kind: str = "analise_local",
        cron_expression: str,
        timezone: str | None = None,
        external_provider: str | None = None,
        external_config: dict[str, Any] | None = None,
    ) -> Schedule:
        """Cria agendamento autenticado (RN-012).

        Pontos de entrada autorizados: o router (formulário da UI) e o
        executor de propostas do chat (``features/chat/proposal_executor``
        — somente após aprovação humana explícita, ``chat-que-age``).
        """
        if task_kind not in TASK_KINDS:
            msg = f"task_kind inválido: {task_kind}"
            raise ScheduleValidationError(msg, "invalid_task_kind")
        self._ensure_command_gate(task_kind)
        tz = timezone or self._default_timezone
        validate_schedule_values(external_provider=external_provider)
        await self._validate_external_config(external_provider, external_config)
        validate_cron_expression(cron_expression, tz)
        next_run_at = resolve_next_run_at(
            cron_expression=cron_expression, timezone=tz, after=self._clock()
        )
        async with self._pool.transaction() as conn:
            schedule = await self._schedules.create(
                conn,
                user_id=user_id,
                title=title,
                instructions=instructions,
                task_kind=task_kind,
                cron_expression=cron_expression,
                timezone=tz,
                external_provider=external_provider,
                external_config=external_config,
                next_run_at=next_run_at,
            )
        logger.info(
            "schedule_created", schedule_id=str(schedule.id), task_kind=task_kind
        )
        return schedule

    async def update_schedule(
        self,
        schedule_id: UUID,
        *,
        title: str | None = None,
        instructions: str | None = None,
        task_kind: str | None = None,
        cron_expression: str | None = None,
        timezone: str | None = None,
        external_provider: str | None | bool = None,
        external_config: dict[str, Any] | None = None,
    ) -> Schedule:
        """Edição em ``ATIVO``/``PAUSADO`` sem alterar ``status`` (V-01)."""
        now = self._clock()
        async with self._pool.transaction() as conn:
            current = await self._schedules.get_for_update(conn, schedule_id)
            if current is None:
                raise NotFoundError("Agendamento não encontrado.")
            if current.status == "CANCELADO":
                msg = "Agendamento cancelado não pode ser editado."
                raise ConflictError(msg, code="schedule_cancelled")
            if task_kind is not None:
                if task_kind not in TASK_KINDS:
                    msg = f"task_kind inválido: {task_kind}"
                    raise ScheduleValidationError(msg, "invalid_task_kind")
                self._ensure_command_gate(task_kind)
            tz = timezone or current.timezone
            new_cron = cron_expression or current.cron_expression
            if timezone is not None or cron_expression is not None:
                validate_cron_expression(new_cron, tz)
            external = external_provider
            if external is None:
                external = current.external_provider
            elif external is not False:
                validate_schedule_values(external_provider=str(external))
            if isinstance(external, str) and external:
                await self._validate_external_config(
                    external,
                    external_config
                    if external_config is not None
                    else current.external_config,
                )
            next_run_at: datetime | None = None
            cron_changed = cron_expression is not None and (
                cron_expression != current.cron_expression
            )
            if current.status == "ATIVO" and (cron_changed or timezone is not None):
                next_run_at = resolve_next_run_at(
                    cron_expression=new_cron, timezone=tz, after=now
                )
            return await self._schedules.update_fields(
                conn,
                schedule=current,
                title=title,
                instructions=instructions,
                task_kind=task_kind,
                cron_expression=cron_expression,
                timezone=timezone,
                external_provider=external_provider,
                external_config=external_config,
                next_run_at=next_run_at,
            )

    async def pause(self, schedule_id: UUID) -> Schedule:
        """``ATIVO → PAUSADO``; deixa de ser enfileirado (REQ-019)."""
        return await self._transition(schedule_id, "ATIVO", "PAUSADO")

    async def cancel(self, schedule_id: UUID) -> Schedule:
        """``ATIVO|PAUSADO → CANCELADO`` (terminal; REQ-019/AC-031)."""
        return await self._transition(schedule_id, {"ATIVO", "PAUSADO"}, "CANCELADO")

    async def cancel_run(self, run_id: UUID) -> ScheduleRun:
        """Cancela execução ``PENDENTE`` (``EM_ANDAMENTO`` não interrompe)."""
        async with self._pool.transaction() as conn:
            run = await self._runs.get_for_update(conn, run_id)
            if run is None:
                raise NotFoundError("Execução de agendamento não encontrada.")
            if run.status != "PENDENTE":
                msg = f"execução {run.status} não pode ser cancelada"
                raise ConflictError(msg, code="run_not_cancellable")
            return await self._runs.transition(conn, run=run, status="CANCELADA")

    async def _validate_external_config(
        self, external_provider: str | None, external_config: dict[str, Any] | None
    ) -> None:
        """Pré-valida ``external_config`` contra o provedor (achado R-04).

        Constrói a requisição via ``build_url`` do provedor registrado
        (validação pura — nenhum egress ocorre aqui). Erros de validação
        viram 422 na criação/edição em vez de falha tardia no fetch
        (AC-028). Provedores ausentes do registro já são recusados por
        ``validate_schedule_values`` (registro fechado). O provedor
        ``site`` valida ``site_id`` contra a allowlist (plano §4.4).
        """
        if external_provider is None:
            return
        if external_provider == SITE_PROVIDER:
            await self._validate_site_config(external_config)
            return
        spec = get_provider(external_provider)
        if spec is None:
            return
        try:
            spec.build_url(external_config or {})
        except (TypeError, ValueError) as exc:
            msg = (
                f"external_config inválido para o provedor {external_provider!r}: {exc}"
            )
            raise ScheduleValidationError(msg, "invalid_external_config") from exc

    async def _validate_site_config(
        self, external_config: dict[str, Any] | None
    ) -> None:
        """Valida ``site_id`` do provedor ``site`` (plano §4.4).

        Exige ``site_id`` presente, UUID válido e existente na allowlist
        (lookup assíncrono via repositório injetado; premissa P2 — em
        single-user o escopo por usuário se dá na criação do agendamento).
        """
        raw = (external_config or {}).get("site_id")
        site_id: UUID | None = None
        if isinstance(raw, str):
            try:
                site_id = UUID(raw)
            except ValueError:
                site_id = None
        if site_id is None or self._sites is None:
            msg = (
                "external_config do provedor 'site' exige um site_id "
                "válido da allowlist de sites permitidos"
            )
            raise ScheduleValidationError(msg, "invalid_external_config")
        site = await self._sites.get_by_id(site_id)
        if site is None:
            msg = "site_id não encontrado na allowlist de sites permitidos"
            raise ScheduleValidationError(msg, "invalid_external_config")

    def _ensure_command_gate(self, task_kind: str) -> None:
        if task_kind == "comando_local" and not self._commands_enabled:
            msg = (
                "agendamentos comando_local estão desabilitados "
                "(default-deny até a resolução de F-01/F-02)"
            )
            raise ConflictError(msg, code="commands_disabled")

    async def _transition(
        self, schedule_id: UUID, allowed_from: str | set[str], target: str
    ) -> Schedule:
        allowed = {allowed_from} if isinstance(allowed_from, str) else allowed_from
        async with self._pool.transaction() as conn:
            current = await self._schedules.get_for_update(conn, schedule_id)
            if current is None:
                raise NotFoundError("Agendamento não encontrado.")
            if current.status not in allowed:
                msg = f"agendamento {current.status} não pode ir para {target}"
                raise ConflictError(msg, code="invalid_state_transition")
            return await self._schedules.update_status(
                conn, schedule=current, status=target
            )

    # -------------------------------------------------------------- varredura

    async def sweep(self, *, now: datetime | None = None) -> SweepResult:
        """Passada da varredura: devidos → execuções ``PENDENTE`` + jobs.

        Idempotência por ocorrência (plano §2.4): ``idempotency_key`` única
        por ``scheduled_at`` + ``UNIQUE (schedule_id, scheduled_at)``;
        ``next_run_at`` avança na MESMA transação do enfileiramento.
        """
        current_time = now or self._clock()
        enqueued = 0
        skipped = 0
        seen = 0
        async with self._pool.transaction() as conn:
            due = await self._schedules.list_due(conn, now=current_time)
            seen = len(due)
            for schedule in due:
                if schedule.next_run_at is None:
                    continue
                missed = missed_occurrences(
                    cron_expression=schedule.cron_expression,
                    timezone=schedule.timezone,
                    first_missed=schedule.next_run_at,
                    now=current_time,
                )
                if not missed:
                    continue
                keep = missed[-self._catchup_max :] if self._catchup_max else []
                skipped_count = len(missed) - len(keep)
                if skipped_count:
                    await self._audit.record(
                        actor="worker",
                        action="schedule_occurrences_skipped",
                        target=str(schedule.id),
                        payload={
                            "skipped": skipped_count,
                            "window_start": schedule.next_run_at.isoformat(),
                            "window_end": current_time.isoformat(),
                        },
                        conn=conn,
                    )
                    skipped += skipped_count
                last_next: datetime | None = None
                for occurrence in keep:
                    try:
                        await self._enqueue_occurrence(
                            conn,
                            schedule=schedule,
                            scheduled_at=occurrence,
                        )
                    except asyncpg.UniqueViolationError:
                        continue  # já enfileirada em passada anterior
                    last_next = occurrence
                if last_next is not None:
                    following = resolve_next_run_at(
                        cron_expression=schedule.cron_expression,
                        timezone=schedule.timezone,
                        after=last_next,
                    )
                    await self._schedules.update_fields(
                        conn,
                        schedule=schedule,
                        title=None,
                        instructions=None,
                        task_kind=None,
                        cron_expression=None,
                        timezone=None,
                        external_provider=None,
                        external_config=None,
                        next_run_at=following,
                    )
                    enqueued += len(keep)
        if enqueued or skipped:
            logger.info(
                "schedule_sweep_done",
                schedules_seen=seen,
                runs_enqueued=enqueued,
                occurrences_skipped=skipped,
            )
        return SweepResult(
            schedules_seen=seen, runs_enqueued=enqueued, occurrences_skipped=skipped
        )

    async def _enqueue_occurrence(
        self,
        conn: asyncpg.Connection,
        *,
        schedule: Schedule,
        scheduled_at: datetime,
    ) -> None:
        """Cria a execução ``PENDENTE`` e o job na transação recebida."""
        job = await self._jobs.enqueue_in(
            conn,
            kind=SCHEDULE_RUN_JOB,
            payload={
                "schedule_id": str(schedule.id),
                "scheduled_at": scheduled_at.astimezone(UTC).isoformat(),
            },
            idempotency_key=(
                f"schedule:{schedule.id}:{scheduled_at.astimezone(UTC).isoformat()}"
            ),
        )
        run = await self._runs.create(
            conn,
            schedule_id=schedule.id,
            scheduled_at=scheduled_at,
            job_id=job.id,
        )
        del run  # a execução é consumida pelo handler schedule_run

    # ------------------------------------------------- transições do runner

    async def start_run(self, run_id: UUID) -> ScheduleRun | None:
        """``PENDENTE → EM_ANDAMENTO``; ``None`` se a execução sumiu.

        Revalida o agendamento: ``PAUSADO``/``CANCELADO`` ⇒ execução
        ``CANCELADA`` (limite da seção 8 — nada roda fora do estado ativo).
        """
        async with self._pool.transaction() as conn:
            run = await self._runs.get_for_update(conn, run_id)
            if run is None:
                return None
            validate_run_transition(run.status, "EM_ANDAMENTO")
            schedule = await self._schedules.get_for_update(conn, run.schedule_id)
            if schedule is None or schedule.status != "ATIVO":
                return await self._runs.transition(
                    conn, run=run, status="CANCELADA", mark_finished=True
                )
            return await self._runs.transition(
                conn, run=run, status="EM_ANDAMENTO", mark_started=True
            )

    async def finish_run(
        self,
        run_id: UUID,
        *,
        status: str,
        result: dict[str, Any] | None = None,
        error: str | None = None,
        activity_id: UUID | None = None,
    ) -> ScheduleRun:
        """Encerra execução em ``CONCLUIDA``/``FALHOU`` com efeito registrado."""
        async with self._pool.transaction() as conn:
            run = await self._runs.get_for_update(conn, run_id)
            if run is None:
                raise NotFoundError("Execução de agendamento não encontrada.")
            validate_run_transition(run.status, status)
            updated = await self._runs.transition(
                conn,
                run=run,
                status=status,
                result=result,
                error=error,
                activity_id=activity_id,
                mark_finished=True,
            )
            if status == "CONCLUIDA":
                schedule = await self._schedules.get_for_update(conn, run.schedule_id)
                if schedule is not None:
                    await self._schedules.mark_last_run(
                        conn, schedule_id=schedule.id, at=self._clock()
                    )
            return updated

    @staticmethod
    def is_final_run_status(status: str) -> bool:
        """Statuses terminais de execução (não reprocessam)."""
        return status in FINAL_RUN_STATUSES

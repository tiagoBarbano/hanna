"""Testes unitários do serviço de agendamentos (plano §7.2 — passo 2).

Cobre validação de cron (croniter + guarda de 60 s), resolução de
``next_run_at`` por timezone (incl. horário de verão), cálculo de
ocorrências perdidas (catch-up) e a máquina de estados de execução.

SDD: REQ-016, REQ-017, RN-012, AC-027, AC-031
"""

from datetime import UTC, datetime, timedelta

import pytest

from hanna.features.schedules.repository import validate_run_transition
from hanna.features.schedules.service import (
    MIN_CRON_INTERVAL_SECONDS,
    ScheduleValidationError,
    missed_occurrences,
    resolve_next_run_at,
    validate_cron_expression,
)


class TestCronValidation:
    """Validação de cron + guarda de granularidade (§3.2)."""

    def test_valid_cron_accepted(self) -> None:
        validate_cron_expression("0 9 * * *", "UTC")

    def test_invalid_cron_rejected(self) -> None:
        with pytest.raises(ScheduleValidationError) as excinfo:
            validate_cron_expression("não é cron", "UTC")
        assert excinfo.value.code == "invalid_cron_expression"
        assert excinfo.value.status_code == 422

    def test_excessive_granularity_rejected(self) -> None:
        """Cron a cada segundo excede a guarda de 60 s."""
        with pytest.raises(ScheduleValidationError) as excinfo:
            validate_cron_expression("* * * * * *", "UTC")
        assert excinfo.value.code == "cron_interval_too_short"

    def test_minute_granularity_allowed(self) -> None:
        validate_cron_expression("* * * * *", "UTC")
        assert MIN_CRON_INTERVAL_SECONDS == 60

    def test_invalid_timezone_rejected(self) -> None:
        with pytest.raises(ScheduleValidationError) as excinfo:
            validate_cron_expression("0 9 * * *", "Mars/Olympus")
        assert excinfo.value.code == "invalid_timezone"


class TestNextRunAt:
    """Resolução da próxima ocorrência por timezone (§2.6)."""

    def test_materialized_in_utc(self) -> None:
        after = datetime(2026, 6, 10, 11, 0, tzinfo=UTC)  # 08:00 em SP
        nxt = resolve_next_run_at(
            cron_expression="0 9 * * *", timezone="America/Sao_Paulo", after=after
        )
        # 09:00 em São Paulo (UTC-3) = 12:00 UTC do mesmo dia.
        assert nxt == datetime(2026, 6, 10, 12, 0, tzinfo=UTC)
        assert nxt.tzinfo is UTC

    def test_dst_transition_changes_materialized_utc(self) -> None:
        """O offset UTC muda na virada de horário de verão (EUA, 08/03/2026).

        Antes: 09:00 EST = 14:00 UTC; depois: 09:00 EDT = 13:00 UTC — o
        croniter avalia no fuso do agendamento e materializa em UTC.
        """
        before = resolve_next_run_at(
            cron_expression="0 9 * * *",
            timezone="America/New_York",
            after=datetime(2026, 3, 7, 12, 0, tzinfo=UTC),
        )
        after = resolve_next_run_at(
            cron_expression="0 9 * * *",
            timezone="America/New_York",
            after=datetime(2026, 3, 9, 12, 0, tzinfo=UTC),
        )
        assert before == datetime(2026, 3, 7, 14, 0, tzinfo=UTC)
        assert after == datetime(2026, 3, 9, 13, 0, tzinfo=UTC)


class TestMissedOccurrences:
    """Catch-up: ocorrências perdidas dentro da janela (§2.6)."""

    def test_single_missed(self) -> None:
        first = datetime(2026, 6, 10, 9, 0, tzinfo=UTC)
        now = datetime(2026, 6, 10, 10, 30, tzinfo=UTC)
        missed = missed_occurrences(
            cron_expression="0 * * * *",
            timezone="UTC",
            first_missed=first,
            now=now,
        )
        assert missed == [
            datetime(2026, 6, 10, 9, 0, tzinfo=UTC),
            datetime(2026, 6, 10, 10, 0, tzinfo=UTC),
        ]

    def test_occurrence_at_now_is_due(self) -> None:
        """``next_run_at == now`` é devido (``<=`` da varredura)."""
        first = datetime(2026, 6, 10, 10, 0, tzinfo=UTC)
        assert missed_occurrences(
            cron_expression="0 * * * *",
            timezone="UTC",
            first_missed=first,
            now=first,
        ) == [first]

    def test_long_window_bounded(self) -> None:
        """Janela gigante é limitada (proteção contra cron patológico)."""
        missed = missed_occurrences(
            cron_expression="* * * * *",
            timezone="UTC",
            first_missed=datetime(2026, 1, 1, tzinfo=UTC),
            now=datetime(2026, 1, 8, tzinfo=UTC),
        )
        assert len(missed) == 10_000


class TestRunStateMachine:
    """Máquina de estados de execução (plano §2.6)."""

    @pytest.mark.parametrize(
        ("current", "target"),
        [
            ("PENDENTE", "EM_ANDAMENTO"),
            ("PENDENTE", "CANCELADA"),
            ("EM_ANDAMENTO", "CONCLUIDA"),
            ("EM_ANDAMENTO", "FALHOU"),
        ],
    )
    def test_allowed_transitions(self, current: str, target: str) -> None:
        validate_run_transition(current, target)

    @pytest.mark.parametrize(
        ("current", "target"),
        [
            ("PENDENTE", "CONCLUIDA"),
            ("PENDENTE", "FALHOU"),
            ("EM_ANDAMENTO", "PENDENTE"),
            ("EM_ANDAMENTO", "CANCELADA"),
            ("CONCLUIDA", "FALHOU"),
            ("FALHOU", "EM_ANDAMENTO"),
            ("CANCELADA", "PENDENTE"),
        ],
    )
    def test_rejected_transitions(self, current: str, target: str) -> None:
        with pytest.raises(ValueError):
            validate_run_transition(current, target)


class TestSweepClock:
    """Relógio controlado sustenta a varredura (padrão ControlledClock)."""

    def test_clock_advance_moves_window(self) -> None:
        now = datetime(2026, 6, 10, 9, 0, tzinfo=UTC)
        first = now
        assert missed_occurrences(
            cron_expression="0 * * * *",
            timezone="UTC",
            first_missed=first,
            now=now,
        ) == [first]
        now = now + timedelta(hours=1)
        assert (
            len(
                missed_occurrences(
                    cron_expression="0 * * * *",
                    timezone="UTC",
                    first_missed=first,
                    now=now,
                )
            )
            == 2
        )

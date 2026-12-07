-- V011: agendamentos de tarefas e execuções (REQ-016..021, RN-011..014)
-- Agendamentos criados explicitamente pelo usuário (RN-012) com estado
-- rastreável de execuções (REQ-020); ambas as tabelas nascem com user_id
-- (RN-014 — modelo preparado para multiusuário).

CREATE TABLE schedules (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    title TEXT NOT NULL,
    instructions TEXT NOT NULL DEFAULT '',
    task_kind TEXT NOT NULL DEFAULT 'analise_local'
        CHECK (task_kind IN ('analise_local', 'comando_local')),
    cron_expression TEXT NOT NULL,
    timezone TEXT NOT NULL DEFAULT 'UTC',
    external_provider TEXT
        CHECK (external_provider IN ('coingecko')),
    external_config JSONB NOT NULL DEFAULT '{}'::jsonb,
    status TEXT NOT NULL DEFAULT 'ATIVO'
        CHECK (status IN ('ATIVO', 'PAUSADO', 'CANCELADO')),
    next_run_at TIMESTAMPTZ,
    last_run_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ
);

CREATE INDEX idx_schedules_due ON schedules (next_run_at)
    WHERE status = 'ATIVO';
CREATE INDEX idx_schedules_user ON schedules (user_id);

CREATE TABLE schedule_runs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    schedule_id UUID NOT NULL REFERENCES schedules (id) ON DELETE CASCADE,
    scheduled_at TIMESTAMPTZ NOT NULL,
    status TEXT NOT NULL DEFAULT 'PENDENTE'
        CHECK (status IN ('PENDENTE', 'EM_ANDAMENTO', 'CONCLUIDA',
                           'FALHOU', 'CANCELADA')),
    result JSONB,
    error TEXT,
    activity_id UUID REFERENCES activities (id) ON DELETE SET NULL,
    job_id UUID REFERENCES jobs (id) ON DELETE SET NULL,
    started_at TIMESTAMPTZ,
    finished_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ,
    UNIQUE (schedule_id, scheduled_at)
);

CREATE INDEX idx_schedule_runs_schedule ON schedule_runs (schedule_id, created_at DESC);
CREATE INDEX idx_schedule_runs_status ON schedule_runs (status)
    WHERE status = 'PENDENTE';

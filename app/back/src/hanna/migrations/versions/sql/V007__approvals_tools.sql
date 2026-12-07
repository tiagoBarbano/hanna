-- V007: aprovações por operação, ferramentas e permissões
-- (RN-002..004, RN-001/008, REQ-009; inclui tool_executions — emenda INC-01)
CREATE TABLE approval_requests (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    operation TEXT NOT NULL,
    payload JSONB NOT NULL DEFAULT '{}'::jsonb,
    status TEXT NOT NULL DEFAULT 'PENDENTE' CHECK (status IN ('PENDENTE', 'APROVADA', 'REJEITADA', 'EXPIRADA')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    expires_at TIMESTAMPTZ NOT NULL,
    decided_at TIMESTAMPTZ
);

CREATE INDEX idx_approval_requests_status ON approval_requests (status);
CREATE INDEX idx_approval_requests_expires_at ON approval_requests (expires_at);

CREATE TABLE tools (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name TEXT NOT NULL UNIQUE,
    description TEXT NOT NULL DEFAULT '',
    enabled BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE tool_permissions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tool_id UUID NOT NULL REFERENCES tools (id) ON DELETE CASCADE,
    agent_id UUID REFERENCES agents (id) ON DELETE CASCADE,
    permission TEXT NOT NULL DEFAULT 'CONDICIONADA' CHECK (permission IN ('LIVRE', 'CONDICIONADA', 'PROTEGIDA')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX idx_tool_permissions_tool_id ON tool_permissions (tool_id);

-- Registro de utilização de ferramentas (RN-008; emenda INC-01)
CREATE TABLE tool_executions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tool_id UUID NOT NULL REFERENCES tools (id) ON DELETE CASCADE,
    agent_run_id UUID REFERENCES agent_runs (id) ON DELETE SET NULL,
    status TEXT NOT NULL CHECK (status IN ('SUCCEEDED', 'FAILED')),
    output TEXT,
    error TEXT,
    started_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    finished_at TIMESTAMPTZ
);

CREATE INDEX idx_tool_executions_tool_id ON tool_executions (tool_id);

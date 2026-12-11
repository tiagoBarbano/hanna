-- V014: integrações MCP (REQ-061..070, RNF-015/016, RN-027..029).
-- Tokens do servidor MCP (somente hash — nunca plaintext), servidores MCP
-- externos (credencial criptografada com Fernet; chave fora do banco —
-- REQ-068), toggle do servidor da HANNA no app (linha única) e extensão
-- aditiva da tabela tools (origem + nome externo; convenção server__tool).

-- SDD: REQ-062, RNF-015
CREATE TABLE mcp_tokens (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    label TEXT NOT NULL DEFAULT '',
    token_hash TEXT NOT NULL UNIQUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    revoked_at TIMESTAMPTZ
);

CREATE INDEX idx_mcp_tokens_revoked_at ON mcp_tokens (revoked_at);

-- SDD: REQ-065, REQ-068, RN-029
-- enabled=TRUE na criação: o cadastro é ação explícita do dono (RN-029);
-- o dono pode desabilitar a qualquer momento (REQ-070/AC-083).
CREATE TABLE mcp_servers (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name TEXT NOT NULL UNIQUE,
    url TEXT NOT NULL,
    credential_encrypted TEXT,
    enabled BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- SDD: REQ-064 — toggle no app; combinado com o env HANNA_MCP_SERVER_ENABLED
-- (camada de deployment) para responder requisições (decisão 1 do plano).
CREATE TABLE mcp_server_config (
    id SMALLINT PRIMARY KEY DEFAULT 1 CHECK (id = 1),
    enabled BOOLEAN NOT NULL DEFAULT FALSE
);

INSERT INTO mcp_server_config (id, enabled) VALUES (1, FALSE)
    ON CONFLICT (id) DO NOTHING;

-- SDD: REQ-066, RN-027 — origem MCP da ferramenta + nome externo; o nome
-- interno segue tools.name = <server_slug>__<tool_name> (UNIQUE preservada).
ALTER TABLE tools
    ADD COLUMN mcp_server_id UUID REFERENCES mcp_servers (id) ON DELETE CASCADE,
    ADD COLUMN external_name TEXT;

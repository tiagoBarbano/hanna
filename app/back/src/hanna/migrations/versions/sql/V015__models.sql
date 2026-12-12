-- V015: registry de modelos de inferência e seleção por conversa
-- (ux-navegacao-selecao-modelo — REQ-072..080, RNF-017/019, RN-030..037).
-- Registry de modelos (nome interno único, protocolo/provedor, endpoint,
-- chave de API e token GitHub criptografados — nunca em texto claro),
-- índice único parcial garantindo no máximo um padrão (RN-030) e colunas
-- de seleção (modelo/agente) em conversas com FK opcional (REQ-074/076/078).

-- SDD: REQ-072, REQ-073, REQ-079, REQ-080, RNF-017, RNF-019, RN-030
CREATE TABLE inference_models (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name TEXT NOT NULL UNIQUE,
    display_name TEXT NOT NULL,
    protocol TEXT NOT NULL DEFAULT 'openai_compatible'
        CHECK (protocol IN ('openai_compatible', 'anthropic')),
    provider TEXT NOT NULL DEFAULT 'generic'
        CHECK (provider IN (
            'generic', 'chatgpt', 'claude', 'copilot', 'qwen_cloud', 'qwen_local'
        )),
    base_url TEXT NOT NULL,
    api_key_encrypted TEXT,
    github_token_encrypted TEXT,
    github_token_expires_at TIMESTAMPTZ,
    is_default BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- RN-030: no máximo um modelo padrão — defesa em profundidade no banco
-- (o serviço reforça com FOR UPDATE na transação de marcação/remoção).
CREATE UNIQUE INDEX uq_inference_models_default
    ON inference_models (is_default) WHERE is_default;

-- SDD: REQ-074, REQ-076, REQ-078, RN-032
-- Seleção por conversa; FK opcional com SET NULL como rede de segurança —
-- a realocação explícita para o padrão na remoção confirmada é feita pelo
-- serviço na mesma transação (RN-032).
ALTER TABLE conversations
    ADD COLUMN model_id UUID REFERENCES inference_models (id)
        ON DELETE SET NULL,
    ADD COLUMN agent_id UUID REFERENCES agents (id) ON DELETE SET NULL;

CREATE INDEX idx_conversations_model_id ON conversations (model_id);

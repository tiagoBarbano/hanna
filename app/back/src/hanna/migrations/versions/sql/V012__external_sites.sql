-- V012: sites permitidos para acesso externo (REQ-022..027, RN-015..019).
-- Allowlist administrada pelo usuário (QO-008: URL completa); o vínculo com
-- agendamentos usa external_provider='site' + external_config {"site_id"}.
-- Sem FK de schedules/schedule_runs para external_sites: remoção física não
-- pode apagar histórico (RN-019/REQ-026).

-- SDD: REQ-022, REQ-023, RN-014, RN-018, RN-019
CREATE TABLE external_sites (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    name TEXT NOT NULL
        CHECK (char_length(name) BETWEEN 1 AND 100),
    url TEXT NOT NULL
        CHECK (url LIKE 'https://%'),
    enabled BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ
);

-- SDD: RN-018 (allowlist não compartilhada)
CREATE INDEX idx_external_sites_user ON external_sites (user_id);

-- SDD: REQ-025 (R-06 — enum coordenado com dto Python + zod nesta entrega)
-- Schedules: extensão do registro fechado de provedores para incluir o
-- caminho "site" (REQ-025); CoinGecko permanece (QO-009).
ALTER TABLE schedules
    DROP CONSTRAINT schedules_external_provider_check;
ALTER TABLE schedules
    ADD CONSTRAINT schedules_external_provider_check
    CHECK (external_provider IN ('coingecko', 'site'));
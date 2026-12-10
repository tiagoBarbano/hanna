-- V013: digest diário do mural (REQ-049..053).
-- Um registro por dia (data local do servidor); regeneração horária faz
-- upsert. Somente leitura para o contrato do dashboard; o runner é o
-- único escritor. Sem FKs: o digest é histórico autônomo (benchmarks
-- futuros podem reaproveitar).

-- SDD: REQ-051, REQ-052, RNF-011
CREATE TABLE daily_digests (
    day DATE PRIMARY KEY,
    status VARCHAR(16) NOT NULL
        CHECK (status IN ('CONCLUIDA', 'FALHOU')),
    content TEXT,
    error TEXT,
    generated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

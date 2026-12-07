-- V010: métricas de geração nas mensagens do chat.
-- Exibe no chat a velocidade de processamento (tokens/s) e demais métricas
-- do turno (TTFT, tempo total, tokens gerados). NULL quando não há métricas
-- (mensagens do usuário/sistema ou turnos anteriores a esta migration).

ALTER TABLE messages ADD COLUMN metrics JSONB;

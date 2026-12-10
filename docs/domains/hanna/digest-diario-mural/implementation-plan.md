# Implementation Plan — Digest diário no mural

- **Run:** `digest-diario-mural`
- **Data:** 2026-12-10
- **Spec:** `docs/domains/hanna/digest-diario-mural/specification.md` (aprovada)
- **Análise:** `docs/domains/hanna/digest-diario-mural/analysis.md` (aprovada)

## 0. Decisões de projeto (da análise)

- **Alternativa A**: job APScheduler `digest_daily` no worker (intervalo
  1 h, flags idênticos aos sweeps: `max_instances=1`, `coalesce=True`,
  `misfire_grace_time=None`), lógica executada diretamente pelo APScheduler
  (sem linha na fila `jobs`).
- Persistência em tabela própria `daily_digests` (QO-003), unicidade por
  data local do servidor; upsert substitui o registro do dia.
- Saudação preservada; digest é post-it novo de destaque ao lado (QO-001).
- Parágrafo ≤ 600 caracteres, `max_tokens=300` (QO-004).
- Ativação padrão: sim, sempre ligado (não requer opt-in; degradação
  graciosa cobre modelo fora do ar). Sem nova env de configuração além de
  `HANNA_DIGEST_INTERVAL_SECONDS` (default 3600) para ajustes operacionais.
- Contrato aditivo: `digest: DigestResponse | null` em
  `GET /api/v1/dashboard` (RNF-009).

## 1. Passos de implementação

### Passo 1 — Migration `v013__daily_digests.sql` (REQ-051)

Nova migration forward-only (mesmo padrão de `v012`): tabela `daily_digests`
com `day DATE PRIMARY KEY`, `status VARCHAR` (`CONCLUIDA`/`FALHOU`),
`content TEXT NULL`, `error TEXT NULL`, `generated_at TIMESTAMPTZ`,
`created_at`. Sem FKs obrigatórias.

### Passo 2 — Backend: repositório do digest (REQ-050)

Novo módulo `src/hanna/features/dashboard/digest_repository.py` com:

- `today_facts(...)`: consultas com limites (10 por seção) para
  `schedule_runs` do dia (CONCLUIDA/FALHOU, com título e status),
  `activities` do dia (kind/status/summary), `notifications` do dia
  (kind/message truncado), `tasks` (prazo = hoje + prioritárias abertas);
- `upsert_digest(day, status, content, error)`: `INSERT ... ON CONFLICT
  (day) DO UPDATE`;
- `today_digest()`: leitura do registro do dia (`content` quando
  CONCLUIDA, senão `None`).

### Passo 3 — Backend: runner `digest_daily` (REQ-051/052/053)

`src/hanna/features/dashboard/digest_runner.py` com `DigestRunner`:

- monta prompt curto com os fatos do dia (só metadados/títulos/status);
- `InferenceClient.complete(..., max_tokens=300)`;
- valida saída: string não vazia, ≤ 600 caracteres (trunca com segurança
  se exceder levemente);
- upsert `CONCLUIDA` com conteúdo ou `FALHOU` com motivo (nunca com dados
  sensíveis);
- registra atividade `digest_daily` (CONCLUIDA/FALHOU) no padrão de
  `consult_runner`;
- log apenas metadados (status, contagens, duração); nunca o prompt ou o
  conteúdo do usuário (RN-017 por analogia).

### Passo 4 — Backend: registro no worker (REQ-051)

- `scheduler.py`: job `digest_daily` opcional (parâmetro `digest_runner`),
  intervalo `HANNA_DIGEST_INTERVAL_SECONDS` (default 3600), mesmos flags
  dos sweeps;
- `__main__.py`: instancia `DigestRunner` (reusa `InferenceClient` do
  bootstrap) e passa ao `build_scheduler`;
- constante `DIGEST_JOB = "digest_daily"` exportada do runner (mesmo
  padrão de `CHAT_CONSULT_JOB`).

### Passo 5 — Backend: contrato do dashboard (REQ-051/AC-065)

- `dto.py`: `DigestResponse(status, content, generated_at)` + campo
  `digest: DigestResponse | None = None` em `DashboardResponse`;
- `service.py`: `DashboardView` ganha `digest`; `assemble()` lê
  `today_digest()` (null quando ausente/FALHOU/erro de leitura — o mural
  nunca quebra);
- `router.py`: mapeia o campo (aditivo; consumers antigos inalterados).

### Passo 6 — Frontend: post-it de digest (REQ-049/AC-064/AC-067)

- `dashboard.api.ts`: schema zod com `digest` opcional/null + tipo;
- `dashboard-view.tsx`: novo `PostIt` de destaque ("Resumo do dia",
  `data-testid="dashboard-digest"`) renderizado **somente** quando
  `data.digest?.content` existir; mesmo critério de contraste AA e
  `prefers-reduced-motion` dos demais post-its (RNF-010/RNF-012).
  Antes de escrever código, ler a documentação Next.js local conforme
  `app/front/AGENTS.md`.

### Passo 7 — Testes e validação

- Unit: `DigestRunner` (prompt contém só metadados; saída truncada;
  upsert CONCLUIDA/FALHOU; atividade registrada); repositório (upsert por
  data);
- Integration: contrato `GET /api/v1/dashboard` com e sem digest (campo
  aditivo/null);
- Guard RN-012: teste dedicado de que `digest_daily` não cria
  agendamentos/tarefas/sites;
- Suíte completa (`pytest`, ruff, mypy) + lint/tsc/build do front;
- Validação ao vivo na stack Docker: forjar dados do dia, disparar o job,
  verificar post-it no mural (AC-064..067) e documentar em
  `testing-evidence.md`.

## 2. Ordem e dependências

Passo 1 → Passo 2 → Passo 3 → Passo 4 → Passo 5 → Passo 6 → Passo 7
(linear; Passo 6 depende do contrato do Passo 5). Reconstruir `api` e
`worker` após cada mudança de código (lição do run anterior).

## 3. Riscos de implementação

1. Modelo 7B fora de formato: sem parsing estruturado; qualquer saída não
   vazia é aceita como parágrafo;
2. Dia com muitos itens: limites de 10 por seção no prompt;
3. Contaminação de logs: log só metadados (mesma disciplina de
   `consult_runner`);
4. Container desatualizado mascarando comportamento: rebuild explícito na
   validação.

## 4. Fora do plano (coerente com a spec)

- Digest por e-mail/push, semanal/mensal, edição pelo usuário,
  configurabilidade de tamanho/formato; qualquer egress externo; mudanças
  no mural além do novo post-it.

## 5. Histórico

| Data | Alteração | Autor |
|------|-----------|-------|
| 2026-12-10 | Plano inicial (7 passos) | Agente SDD |

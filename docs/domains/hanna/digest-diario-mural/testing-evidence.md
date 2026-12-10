# Evidências de teste — Digest diário no mural

- **Run:** `digest-diario-mural`
- **Data:** 2026-12-10
- **Spec:** `docs/domains/hanna/digest-diario-mural/specification.md`
- **Plano:** `docs/domains/hanna/digest-diario-mural/implementation-plan.md`
- **Validação do plano:** `docs/domains/hanna/digest-diario-mural/plan-validation.md`
  (ressalvas V-01..V-06 incorporadas)

## 1. Suítes automatizadas

| Validação | Resultado |
|-----------|-----------|
| `pytest` (completa) | **422/422** (baseline 408 do run anterior + 14 novos) |
| `ruff check src tests` | limpo |
| `ruff format` (arquivos do run) | formatados |
| `mypy src` | limpo (158 arquivos) |
| Front (lint/tsc/build) | limpos |
| Playwright (dashboard) | 5/5 |
| Playwright (suíte completa) | 24/24 (1 flake em `chat-flow` sob carga paralela; 4/4 ao isolar) |

### Novos testes

| Arquivo | Cobertura | AC/RN |
|---------|-----------|-----|
| `tests/unit/test_digest_runner.py` (8) | digest gerado/persistido; prompt só com metadados + `max_tokens=300`; dia sem fatos → CONCLUIDA sem inferir; saída vazia → FALHOU; erro de inferência falha graciosamente sem propagar; erro de coleta falha graciosamente; truncamento em fronteira de palavras; texto curto intacto | REQ-051, REQ-052, REQ-053, RN-024, AC-064, AC-066, V-05 |
| `tests/integration/test_digest_flow.py` (6) | upsert por data + leitura (conteúdo nulo em FALHOU); fatos do dia só com metadados locais (V-01); janela por dia; contrato aditivo `digest` (nulo → preenchido); degradação graciosa do service; guard RN-012 estrutural dedicado ao runner/repositório (V-06) | REQ-049, REQ-050, REQ-051, REQ-053, RNF-011, AC-064, AC-065, AC-066 |
| `tests/integration/test_dashboard_api.py` (atualizado) | contrato estrutural passa a incluir a chave `digest` (nula sem digest do dia) | AC-065, RNF-009 |
| `tests/e2e/dashboard/dashboard-digest.spec.ts` (3) | post-it "Resumo do dia" visível com conteúdo; mural em tema escuro sem quebra (AC-067); post-it ausente quando contrato retorna `digest` nulo | REQ-049, AC-064, AC-065, AC-067 |

## 2. Validação ao vivo (stack Docker: api + worker + front + llama-server)

Executada contra a pilha real (login single-user → `GET /api/v1/dashboard`),
com estado verificado no banco (`daily_digests`, `activities`, `audit_logs`)
e runner disparado diretamente no contêiner `worker` (mesmo caminho de
código do job agendado). Modelo: Qwen2.5-7B-Instruct (local, porta 8080).

| AC | Resultado | Evidência |
|----|-----------|-----------|
| AC-064 | ✅ | Com fatos do dia no banco (484 `schedule_runs`, 486 notificações, 5 atividades), runner executado em 2,7 s → `daily_digests` linha `day=2026-12-10, status=CONCLUIDA` com conteúdo gerado localmente; atividade `digest_daily` CONCLUIDA; post-it "Resumo do dia" renderizado no mural (e2e `dashboard-digest`) |
| AC-065 | ✅ | `GET /api/v1/dashboard` retorna campo aditivo `digest` com `status`, `content` e `generated_at`; sem digest o campo é `null` e nenhum post-it é renderizado (e2e com contrato simulado nulo) |
| AC-066 | ✅ | Com inferência indisponível (porta fechada simulada), runner registrou `FALHOU` + `error='inferência local indisponível'`, atividade FALHOU, log sem dados sensíveis, sem propagar a exceção; execução seguinte (inferência de volta) restaurou `CONCLUIDA` |
| AC-067 | ✅ | Mural em tema escuro (`prefers-color-scheme: dark`): saudação e post-it de digest coexistem, conteúdo legível, página não quebra (e2e) |

### Auditoria e logs (REQ-053/RN-024)

- `audit_logs`: ação `DigestGerado`, `actor=system`, `target=digest_daily:2026-12-10`,
  `payload={day, detail}` — sem prompt, sem conteúdo de fatos, sem corpo externo.
- Log do worker: `digest_daily_done day=... detail='digest gerado'` /
  `digest_daily_failed day=... reason='inferência local indisponível'` —
  somente metadados.

## 3. Observações

- O job `digest_daily` foi registrado no scheduler do worker
  (`Added job "run_digest_daily"`, intervalo `HANNA_DIGEST_INTERVAL_SECONDS`,
  default 3600 s — QO-002), com `max_instances=1`, `coalesce=True`,
  `misfire_grace_time=None` (mesmas flags dos sweeps).
- Detecção/geração por modelo 7B é não determinística: a validação usa o
  conteúdo persistido (status/limites), não texto fixo.
- Guard RN-012: varredura AST vigente já cobre `features/dashboard`; o teste
  dedicado ao runner/repositório (V-06) confirma que nenhum deles chama
  `create_schedule`/`create_task`/`create_site`.

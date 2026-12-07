# Implementation Summary — HANNA MVP

> **Escopo:** implementação do MVP HANNA conforme `implementation-plan.md`
> §7 (passos 1–13), fechado no passo 13 (Transporte, backups e fechamento).
>
> **Run SDD:** `docs/plan/sdd-runs/hanna-escopo-produto.json` — gates
> `specification`, `analysis`, `implementationPlan` e `planValidation`
> aprovados por Tiago Ventura em 2026-12-06 (decisões Q1–Q5).
>
> **Data de fechamento:** 2026-12-07.

---

## 1. Estado geral

MVP implementado de ponta a ponta (passos 1–13 do plano §7): backend FastAPI
+ asyncpg + PostgreSQL/pgvector, worker de jobs (APScheduler + poller),
frontend Next.js/TypeScript, sandbox Docker para comandos locais, inferência
e embeddings locais, e2e Playwright. Todas as 26 AC da Specification
(AC-001..AC-026) têm ao menos um teste automatizado (confirmação do plano
§6, revalidada no fechamento).

**Gates finais (2026-12-07):**

| Gate | Resultado |
|------|-----------|
| Backend pytest (unit + integração, testcontainers) | **164/164 verdes** |
| Cobertura pytest-cov (`src/hanna`, worker incluído) | **93% total; nenhum módulo < 80%** |
| `ruff check .` + `ruff format --check .` | limpos |
| `mypy` (strict, 128 arquivos) | limpo |
| ESLint (front) | limpo |
| `tsc --noEmit` (front) | limpo |
| `next build` (front) | limpo (8 rotas estáticas) |
| Playwright e2e (11 testes, 7 specs + setup) | **11/11 verdes** |
| Docker compose (postgres/api/worker) | healthy; `GET /api/v1/health` responde `{"status":"ok"}` |

---

## 2. Entrega por passo (plano §7)

| Passo | Entrega | Verificação |
|-------|---------|-------------|
| 1 | Estrutura `app/back` + `app/front`, docker-compose (postgres+pgvector, api, worker, llama-server sob profile), migrations V001–V009, ruff/mypy/ESLint | compose saudável; migrations aplicadas em testcontainers (`test_migrations.py`); lint limpo |
| 2 | Autenticação single-user, sessões server-side, cookie HttpOnly+Secure, middleware de rotas protegidas | `test_auth_flow.py`, `test_session_required.py`, `test_auth_service.py`; `login-logout.spec.ts` (AC-017, RNF-001) |
| 3 | Permissões: ferramentas/allowlist, `PermissionGuard`, revogação | `test_permission_guard.py`, `test_tools_api.py` (AC-009, AC-024) |
| 4 | Aprovações por operação: estados, expiração 15 min (scheduler + reconciliação de boot), falha registrada | `test_approval_service.py`, `test_approvals_api.py` (AC-010, AC-011, AC-022, RN-002..004) |
| 5 | Jobs/outbox: tabela `jobs`, claim `FOR UPDATE SKIP LOCKED`, retry com backoff, reconciliação de órfãos | `test_jobs_integration.py` (base AC-008/AC-015) |
| 6 | Inferência local (cliente OpenAI-compatible) + embeddings locais MiniLM 384 | `test_inference_client.py`, `test_chat_flow.py` (AC-003); **benchmark na máquina-alvo pendente** (§5 abaixo) |
| 7 | Conversas/mensagens, memória com busca semântica, SSE, turno do assistente | `test_chat_flow.py`, `test_memory_api.py`; `chat-flow.spec.ts`, `memory-control.spec.ts` (AC-002, AC-004..006) |
| 8 | Sandbox Docker por execução (non-root, read-only, sem rede, rlimits, timeout) + integração com aprovação | `test_sandbox_commands.py`; `unrestricted-command-blocked.spec.ts` (AC-018, AC-025) |
| 9 | Agentes: cadastro, execuções com estados/logs/cancelamento | `test_agents_api.py`; `agents-manage.spec.ts` (AC-007, AC-008, AC-015) |
| 10 | Tarefas/projetos: CRUD, criação por conversa, atualização por agentes | `test_tasks_api.py`; `tasks-manage.spec.ts` (AC-012, AC-013) |
| 11 | Atividades, auditoria (`audit_logs`), notificações in-app, proatividade sugestiva | `test_activities_api.py`, `test_notifications_api.py` (AC-015, AC-016, AC-021, AC-023) |
| 12 | Dashboard (cinco elementos) + controle de dados externos (opt-in, sem egress por default) | `test_dashboard_api.py`; `dashboard-five-elements.spec.ts` (AC-014, AC-020, AC-026) |
| 13 | Transporte HTTPS, `scripts/backup.sh`, health checks, fechamento DoD | `test_transport_encryption_and_backup.py` (AC-019); gates da §1 |

---

## 3. Passo 13 — detalhamento

### 3.1 Transporte seguro (RNF-003/AC-019)

- **Settings** (`src/hanna/config/settings.py`): novos `HANNA_SERVER_HOST`,
  `HANNA_SERVER_PORT`, `HANNA_TLS_CERTFILE`, `HANNA_TLS_KEYFILE`; validador
  de modelo exige (a) `HANNA_SECURE_COOKIES=true` quando
  `HANNA_ENVIRONMENT=prod` e (b) par TLS completo quando o uvicorn termina o
  TLS (string vazia = ausente; apenas um dos dois é recusado no boot).
- **`src/hanna/serve.py`**: entrada `python -m hanna.serve` — sobe a
  aplicação com TLS direto quando configurado; sem TLS, destina-se a dev
  local http ou a execução atrás de proxy reverso.
- **Proxy reverso**: `app/back/deploy/Caddyfile` documenta terminação TLS
  com HTTP→HTTPS automático (domínio público ou `tls internal`).
- **Documentação/config**: seções "Transporte seguro" no
  `app/back/README.md`; `.env.example` com as variáveis; compose com
  `HANNA_SECURE_COOKIES` parametrizado (`${HANNA_SECURE_COOKIES:-false}` —
  dev local http; produção exige `true`, garantido pelo validador).
- **Health check** (RNF-005): `GET /api/v1/health` público (confirmado em
  `PUBLIC_PATHS` e no compose healthcheck da api; verificado em execução:
  `{"status":"ok","version":"0.1.0"}`).

### 3.2 Backup protegido (plano §5.1/§7 passo 13)

- **`app/back/scripts/backup.sh`** (modo 600): `pg_dump` (formato custom) →
  criptografia **gpg simétrica AES256** com passphrase por arquivo
  (`--passphrase-file`, nunca argv) → **verificação** descriptografando em
  temporário e validando a estrutura com `pg_restore --list` → retenção
  configurável (default 30 dias). Permissões: destino 700, backup 600;
  passphrase permissiva (>600) bloqueia o backup; temporários removidos por
  `trap` em qualquer falha; configuração 100% por ambiente (nenhum segredo
  hardcoded); exemplo de agendamento cron no cabeçalho.
- **Testes** (`tests/unit/test_transport_encryption_and_backup.py`,
  `SDD: RNF-003, AC-019`, 22 testes): settings/validação de transporte,
  opções do servidor e do script (happy path com stubs, permissões, falhas
  de pg_dump/gpg/verificação, variáveis obrigatórias, retenção) +
  **round-trip com gpg real** (destino criptografado de verdade; passphrase
  errada não descriptografa).

### 3.3 Cobertura de código crítico (≥80%)

- `worker/*` saiu da omissão de cobertura: `pyproject.toml` omite apenas
  `migrations/env.py` (glue Alembic executada em subprocesso por
  `test_migrations.py`, com evidência end-to-end).
- Novos testes: `test_worker_composition.py` (composição de handlers,
  ciclo de vida run/stop, despacho real de jobs com DONE/FAILED/DEAD) e
  `test_sqlsplit.py`, `test_chat_sse_dto.py` (contratos).
- **Resultado: 93% total; nenhum módulo com statements < 80%** (menor:
  `worker/__main__.py` 87% — apenas o entrypoint `main()` de processo,
  glue de inicialização).

---

## 4. Conformidade com o DoD (`definition-of-done.md`)

| Critério | Situação |
|----------|----------|
| Implementação concluída (passos 1–13) | ✅ |
| Regras de negócio validadas (26/26 AC com teste) | ✅ |
| Código compilando (tsc/build; mypy strict; ruff) | ✅ |
| Testes passando (164/164 backend; 11/11 e2e) | ✅ |
| Cobertura adequada (93%; nenhum módulo < 80%) | ✅ |
| Sem bugs conhecidos sem aceite formal | ✅ (pendências §5 são condicionais/fora do MVP) |
| Sem código comentado/TODO pendente | ✅ |
| Sem credenciais hardcoded (segredos só via ambiente/arquivo 600) | ✅ |
| Performance analisada (benchmark minipc condicional — §5) | ⚠️ parcial (pendência aceita Q1) |
| Segurança revisada (validação de desenho de sandbox — §8 do plano, aberta) | ⚠️ pendência aberta (não bloqueia MVP; bloqueia habilitar comando real) |
| Observabilidade (logs estruturados JSON + request_id; health checks) | ✅ |
| Documentação atualizada (README, .env.example, Caddyfile, este sumário) | ✅ |
| Arquitetura/padrões de `docs/` respeitados (router→service→repository; asyncio; standards por stack) | ✅ |
| Pronto para produção | ✅ no escopo do MVP; condicionada às pendências de §5 |

Nenhum critério de bloqueio do DoD ativo: sem erros de compilação, sem
testes falhando, sem vulnerabilidades conhecidas, sem logs com dados
sensíveis, sem alterações não documentadas.

---

## 5. Pendências conhecidas (não bloqueiam o fechamento do MVP)

1. **Benchmark na máquina-alvo (minipc)** — RN-010/Q1: TTFT ≤ 5 s e
   ≥ 10 tokens/s devem ser confirmados no hardware de produção com o modelo
   Qwen 7–8B instruct Q4_K_M. A máquina de dev (RTX 4060 8 GB) é apenas de
   desenvolvimento. Se o benchmark não confirmar, reavaliar modelo com o
   Product Owner antes de chat em produção (decisão Q1 de 2026-12-06).
2. **Seed da ferramenta `comando_local` na allowlist** — o comportamento
   default é seguro: sem a ferramenta registrada, a execução falha com
   `tool_not_in_allowlist` (PermissionDenied). O seed explícito fica para a
   fase em que comandos reais forem habilitados, condicionada à pendência 3.
3. **Validação de segurança do desenho de sandbox** (§8 do plano, aberta) —
   bloqueia habilitar ferramenta de comando real; não bloqueia a base.
4. **E2E de turno real com llama-server** — o e2e de chat roda contra a
   pilha local; um turno de inferência real exige os GGUFs em `./models`
   (profile `llama` do compose). O caminho de inferência está coberto por
   testes unitários/integração com cliente fake e contrato.
5. **Tune HNSW (`m`, `ef_search`)** — §8 do plano, aberta; baixo impacto no
   MVP, defaults documentados.

---

## 6. Registro SDD

O run `hanna-escopo-produto` **não foi alterado neste incremento** (a etapa
`implementation` permanece `in_progress` no registro). A transição de gates
(`testing`, `traceability`, `codeReview`) e o registro de evidências são
decisões humanas — apresentar este sumário como insumo e atualizar o run via
`sdd/scripts/control.py` quando o responsável confirmar.

---

## 7. Referências

- Specification: `docs/domains/hanna/mvp/specification.md` (aprovada).
- Analysis: `docs/domains/hanna/mvp/analysis.md` (aprovada).
- Implementation Plan: `docs/domains/hanna/mvp/implementation-plan.md`
  (aprovado; §7 ordem de implementação, §8 pendências).
- Plan Validation: `docs/domains/hanna/mvp/plan-validation.md` (Q1–Q5).
- Run SDD: `docs/plan/sdd-runs/hanna-escopo-produto.json`.
- Standards: `sdd/standards/quality/definition-of-done.md`,
  `quality/code-review.md`, `testing/python-pytest.md`,
  `testing/playwright-e2e.md` e demais aplicados (listados no plano §9.1).

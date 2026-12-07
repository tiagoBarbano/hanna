# Independent Review — `hanna-escopo-produto`

> **Domínio:** `hanna` • **Feature:** `mvp`
> **Run SDD:** `docs/plan/sdd-runs/hanna-escopo-produto.json`
> **Entradas recebidas:** specification aprovada
> (`docs/domains/hanna/mvp/specification.md`), código entregue
> (`app/back/src/hanna/`, `app/front/src/`), testes (`app/back/tests/`,
> `app/front/tests/e2e/`), infraestrutura (`docker-compose.yml`,
> `app/back/deploy/Caddyfile`, `app/back/scripts/backup.sh`) e standards
> relevantes em `sdd/standards/`, sem o histórico ou as conclusões do
> implementador como evidência.
>
> Este relatório não aprova o PR. A decisão de `codeReview` é humana e
> registrada no run via `sdd/scripts/control.py`.

---

## 0. Limitações do Contexto

- **Sessão nova, sem histórico da implementação.** A revisão leu diretamente a
  specification aprovada, o código, os testes e os standards. As alegações de
  `implementation-summary.md`/`checklist.md` **não** foram aceitas como
  evidência: todas as alegações verificáveis foram reexecutadas de forma
  independente nesta revisão (pytest, cobertura, ruff, mypy, tsc, ESLint,
  validador de rastreabilidade, suíte e2e Playwright, saúde da stack).
- **Workspace sem git.** Não há repositório/baseline de diff; a revisão cobre a
  árvore entregue como escopo greenfield (backend 128 arquivos Python segundo
  mypy; frontend Next.js; worker; migrations V001–V009).
- **E2E de turno real de inferência não executado.** Requer GGUFs em `./models`
  (profile `llama` do compose); pendência declarada no checklist §3 item 4. O
  caminho de inferência foi verificado por leitura de
  `inference/client.py`/`embeddings.py` e pelos testes existentes (cliente
  fake + contrato).
- **`backup.sh` revisto parcialmente** (rotação/gpg por leitura estática); sem
  execução de restore — registrado como limitação, não como bloqueio.

## 1. Diagnóstico Geral

Escopo entregue conforme plano (passos 1–13): API FastAPI (`app/back`) com
router→service→repository, PostgreSQL/pgvector com migrations versionadas,
worker APScheduler com jobs/outbox, frontend Next.js/TypeScript
(`app/front`), sandbox Docker para comandos locais, inferência e embeddings
locais, e2e Playwright. A specification (15 REQ, 5 RNF, 10 RN, 26 AC) está
integralmente rastreada: `check_traceability.py` reexecutado retorna exit 0
(`ok: marcadores consistentes com a specification`).

**Verificações independentes executadas nesta revisão (2026-12-07):**

| Verificação | Resultado desta revisão |
|-------------|-------------------------|
| Backend pytest (unit + integração, testcontainers) | **164/164 verdes** (31,65 s) |
| Cobertura pytest-cov (`src/hanna`) | **93% total**; nenhum módulo < 80% (menor 87%) |
| `ruff check .` | limpo ("All checks passed!") |
| `mypy` (strict) | limpo (128 arquivos) |
| `tsc --noEmit` + ESLint (front) | limpos |
| Playwright e2e (11 testes: 10 specs + 1 setup) | **11/11 verdes** (6,6 s) |
| `check_traceability.py` | exit 0 |
| Stack docker compose (api/postgres/worker) | healthy; `/api/v1/health` → 200 |

Conformidade geral: **alta**. Todos os AC têm ao menos um teste; as pendências
condicionais declaradas (benchmark minipc RN-010, validação de segurança do
sandbox, seed de `comando_local`, e2e com llama real, tune HNSW) são
consistentes com as decisões Q1/§8 do plano e não mascaram regressões.

Foram encontrados **dois achados de severidade alta (REQUIRED)**, ambos
**latentes** hoje porque a execução real de comandos está dormente
(`comando_local` não é semeado — default deny `tool_not_in_allowlist`) e
condicionada às pendências 2–3 do checklist. Não há bloqueadores críticos.
Detalhes na seção 2; as condições para o gate humano estão na seção 7.

## 2. Problemas Críticos

> Nenhum problema de severidade crítica (BLOCKER). Os itens abaixo são
> REQUIRED: devem ser resolvidos **antes de habilitar execução real de
> comandos** (seed + pendências 2–3 do checklist), mesmo que não bloqueiem a
> base do MVP.

| # | Problema | Evidência | Severidade |
|---|----------|-----------|------------|
| F-01 | **Aprovação não é vinculada ao comando executado.** `validate_use` compara apenas a string constante de operação (`LOCAL_COMMAND_OPERATION`), estado `APROVADA` e prazo — o `payload` da solicitação (que contém o comando) nunca é comparado. Uma aprovação concedida para o comando A pode ser reaproveitada para executar o comando B dentro da janela de 15 min. | `approvals/service.py:135-161` (sem comparação de payload); `permissions/service.py:143-160` (`confirm_approval` repassa só `action.operation`); `commands/service.py:123-147` (`action.payload={"command": command}` existe mas não valida). RN-003 ("válida apenas para aquela operação", `specification.md:198`), AC-011, AC-025. Teste de não reutilização cobre apenas mismatch de *tipo* de operação (`test_approval_service.py:225-254`, op-A vs op-B). | alta |
| F-02 | **Caminho pós-aprovação inalcançável para ferramenta PROTEGIDA.** `CommandService.execute` chama `guard.authorize()` antes de `confirm_approval`; para permissão `PROTEGIDA`, `authorize()` sempre cria uma nova solicitação e levanta `ApprovalRequiredError`. Logo, com a configuração mais natural de RN-008 (comando como PROTEGIDA), mesmo uma aprovação válida não conclui a execução — cada retry gera nova solicitação PENDENTE — e `confirm_approval` fica dead code no único call site de produção. | `commands/service.py:131` (authorize antes de 147); `permissions/service.py:125-134` (PROTEGIDA → create_request + raise incondicional); `confirm_approval` chamado apenas em `commands/service.py:147` (grep: sem outros call sites). Testes de integração usam fixture **LIVRE** (`test_sandbox_commands.py:64-83`, comentário "permissão LIVRE"); o teste unitário chama `confirm_approval` diretamente (`test_approval_service.py:215-218`) — a composição PROTEGIDA + aprovar + executar via API não é testada. | alta |

**Fatos (ambos os achados):**

- **F-01 — fato:** a validação não compara payload; o dado necessário
  (`payload.command`) está persistido na solicitação
  (`approvals/service.py:62-68`, `commands/service.py:136-139`).
  **Opinião:** RN-003 pode ser lido como exigindo vinculação ao comando
  específico (intenção de segurança) ou apenas ao tipo de operação (letra);
  essa é uma decisão interpretativa que cabe ao humano (seção 7).
- **F-02 — fato:** com `tool_id` PROTEGIDA, `execute()` nunca chega a
  `confirm_approval` (caminho determinístico pelo código). **Opinião:** há
  duas vias de enforcement redundantes (classificação da permissão vs.
  exigência incondicional em `CommandService.execute`); a composição precisa
  ser reconciliada antes de o seed de produção existir.
- **Mitigação atual (fato):** sem seed de `comando_local`, qualquer chamada
  falha em `tool_not_in_allowlist` (`permissions/service.py:109-114`); a
  execução de comandos está dormente até as pendências do checklist §3
  (itens 2 e 3). Nenhum dos achados é explorável no estado entregue.

## 3. Melhorias Recomendadas

| # | Melhoria | Evidência |
|---|----------|-----------|
| F-03 | **(média, RISK)** Indexação de polling do SSE: `poll_activity_events` filtra `activities.payload->>'conversation_id'` sem índice de expressão; cada stream SSE consulta a cada 0,4 s, e o scan cresce com a tabela. Criar índice de expressão (`(payload->>'conversation_id')`) ou coluna dedicada. | `chat/repository.py:73-96` (WHERE na linha 87); `V008__activities_notifications.sql:12-13` (índices apenas `kind`/`status`); `chat/service.py:50` (intervalo 0,4 s). Standard `python-sql-asyncpg.md` (consultas performáticas). |
| F-04 | **(baixa, SUGGESTION)** N+1 em `ToolService.list_tools`: loop `list_for_tool` por ferramenta da página (até 51 queries por página de 50). Substituir por consulta única com `tool_id = ANY($1)`. | `permissions/service.py:213-221`. |
| F-05 | **(baixa, SUGGESTION)** `_resolve_command_tool` varre até 200 ferramentas em Python para achar `comando_local` a cada execução. Consultar por nome diretamente. | `commands/service.py:207-214`. |
| F-06 | **(baixa, SUGGESTION)** `/docs`, `/openapi.json`, `/redoc` permanecem públicos em qualquer ambiente. Avaliar gate por `HANNA_ENVIRONMENT` ou decisão explícita registrada. | `auth/middleware.py:22-31` (`PUBLIC_PATHS`). |
| F-07 | **(baixa, RISK)** `delete_expired` de sessões não tem chamador: linhas de sessão expirada nunca são removidas (a expiração é aplicada na resolução, mas sem purga). Reaproveitar o scheduler do worker (padrão já usado para expiração de aprovações). | `auth/repository.py:138` (definição; grep sem callers em src/tests); `worker/scheduler.py` (padrão existante). |
| F-08 | **(baixa, SUGGESTION)** Sobrescrever `HANNA_EMBEDDINGS_MODEL` provoca download do modelo em runtime (egress vs RN-009); comportamento documentado no Dockerfile e default pré-carregado na imagem. Validar o nome contra allowlist ou logar aviso explícito. | `Dockerfile:25-30`; `inference/embeddings.py:96-117`; RN-009 (`specification.md:213` contexto). |

## 4. Verificação contra os Standards

| Standard/Seção | Evidência | Resultado | Pendência |
|----------------|-----------|-----------|-----------|
| `python-coding-standards.md` §2–3 (convenções, feature-first) | ruff + mypy strict limpos (reexecutados); `router→service→repository` em todas as features; marcadores `SDD:` consistentes | atende | — |
| `python-sql-asyncpg.md` (migrations, índices, concorrência) | TIMESTAMPTZ em todas as migrations; `FOR UPDATE SKIP LOCKED` em jobs; índice parcial `idx_jobs_pending` (`V009:15`); HNSW (`V004:13`) | parcial | F-03 (índice de expressão ausente) |
| `python-api-guidelines.md` (REST, versionamento, contratos) | prefixo `/api/v1`; Pydantic v2; OpenAPI; erros de domínio com status code | atende | — |
| `python-pytest.md` §2–4 (estrutura, fakes, testcontainers) | `tests/unit` + `tests/integration`; fakes em memória (`tests/fixtures/fakes.py`); banco real via testcontainers; markers em `pyproject.toml` | atende | — |
| `playwright-e2e.md` §18 (setup/storageState) | `tests/e2e/fixtures/auth.setup.ts` grava storageState; 7 specs; 11/11 reexecutados | atende | — |
| `nextjs-typescript.md` (strict, sem `any`, feature-first) | `tsc --noEmit` + ESLint limpos; Zod na borda (`chat-view.tsx:104`); `lib/http`, `lib/sse` centralizados | atende | — |
| `definition-of-done.md` (critérios de conclusão) | Checklist §2 reavaliado: testes/cobertura/lint/docs verificados independentemente; pendências condicionais declaradas e aceitas (Q1/§8 do plano) | atende | pendências declaradas (§1 acima) |
| `quality/code-review.md` (esta revisão) | Achados classificados BLOCKER/REQUIRED/RISK/SUGGESTION/PASS com evidência arquivo:linha | atende | F-01, F-02 (REQUIRED) |
| RNF-001..003 / `security-process.md` | Sessões server-side HttpOnly+Secure (`settings.py:37-45`); inferência loopback-only (`inference/client.py:42-64`); egress externo default-deny (`integrations/external.py:37-60`); sandbox non-root/sem rede/read-only (`worker/sandbox.py:31-41` + testes de isolamento) | atende | F-01/F-02 condicionais; validação de desenho do sandbox aberta (declarada) |

## 5. Testes

**Cobertura dos critérios de aceite:** 26/26 AC com ao menos um teste
automatizado (matriz `traceability.md` §2.4; validador reexecutado exit 0).
Execução independente nesta revisão: **164/164 backend** (31,65 s) com
cobertura **93%** (nenhum módulo < 80%) e **11/11 e2e Playwright** (6,6 s — a
contagem declarada "11 testes, 7 specs + setup" confere: 10 testes de spec +
1 teste de `auth.setup.ts`).

**Adequação (fato):**

- Integração contra PostgreSQL/pgvector real via testcontainers; sandbox testado
  com Docker real e pulado sem daemon (`test_sandbox_commands.py:31-51`);
  isolamento verificado empiricamente (non-root `65534`, sem rede, FS
  read-only, tmpfs não persiste, timeout) — `test_sandbox_commands.py:184-231`.
- Unitários com fakes e relógio controlável (`tests/fixtures/fakes.py:22-33`),
  padrão do standard.

**Lacunas identificadas (evidência):**

1. Composição **PROTEGIDA + aprovar + executar** via API não testada — o
   fixture de integração usa LIVRE (`test_sandbox_commands.py:64-83`); é
   exatamente o caminho do F-02.
2. Nenhuma teste de mismatch **comando a comando** na aprovação — apenas
   mismatch de tipo de operação (`test_approval_service.py:225-254`); é o
   caminho do F-01.
3. E2E de turno real com llama-server pendente (declarado, checklist §3 item
   4); testes de acessibilidade/carga fora do escopo com justificativa
   registrada (checklist §4) — aceito.

## 6. Segurança e Operação

**Autenticação/autorização (fato):** usuário único, sessão server-side com
token opaco armazenado como hash, cookie HttpOnly+Secure+SameSite (`settings.py:37-45`);
validador exige `secure_cookies` em produção; logout revoga; middleware exige
sessão em todas as rotas exceto `PUBLIC_PATHS` (F-06). Allowlist default-deny
com registro de utilização (`tool_executions`) e auditoria de negações
(`permissions/service.py:109-123`).

**Execução de comandos (fato):** sandbox Docker descartável por execução —
busybox, usuário non-root 65534, sem variáveis de ambiente, saída limitada a
64 KB, timeout obrigatório (`worker/sandbox.py:31-41`); rede negada e FS
read-only verificados por teste. Achados F-01/F-02 condicionam a habilitação
de comandos reais (junto com a validação de segurança do desenho, pendência
declarada do plano §8).

**Dados (fato):** inferência restrita a loopback com validação explícita
(`NonLoopbackEndpointError`, `inference/client.py:42-64`); embeddings locais
com modelo pré-carregado na imagem (`Dockerfile:29-30`); transmissão externa
opt-in com default `enabled=False` e bloqueio auditado
(`integrations/external.py:37-60`, RN-009). Proatividade estruturalmente
restrita a sugestões/notificações sem caminho de execução
(`notifications/proactivity.py:1-28`, RN-005/AC-016).

**Observabilidade/operação (fato):** logs JSON structlog com `request_id`
(`shared/logging.py:17-33`); health checks no compose (api/startup); worker
reconcilia expirações e jobs órfãos no boot (`worker/bootstrap.py:17-31`);
jobs com claim `FOR UPDATE SKIP LOCKED` + retry/backoff + índice parcial.
Backup com gpg e Caddyfile para TLS revisados por leitura (limitação §0).

**Limites conhecidos:** F-01..F-08; pendências declaradas (benchmark minipc
RN-010, sandbox review, e2e llama real, tune HNSW). Rollback: migrations
versionadas V001–V009; outbox/jobs idempotentes.

## 7. Conclusão

**Resultado da revisão independente: APROVADO COM RESSALVAS.**

- **Fatos:** nenhum bloqueador crítico; 26/26 AC com teste; suítes reexecutadas
  e verdes (164/164 backend, 93% cobertura, 11/11 e2e); lint/type-check
  limpos; rastreabilidade exit 0; stack saudável. Dois achados de severidade
  alta (F-01, F-02) na cadeia de aprovação/execução de comandos, ambos
  latentes pelo default-deny atual (execução de comandos dormente até as
  pendências declaradas do checklist).
- **Opinião:** os achados não invalidam o MVP entregue — o escopo efetivamente
  entregável (chat, memória, tarefas, agentes, atividades, aprovações,
  dashboard) está correto, testado e aderente aos standards — mas a cadeia
  protegida de comandos precisa ser resolvida antes de sair da dormência.

**Condições (para decisão humana no gate):**

1. **F-01 e F-02 devem ser resolvidos antes do seed/habilitação de
   `comando_local`** (alinha com as pendências 2–3 do checklist §3, que já
   condicionam essa habilitação à validação de segurança do sandbox).
2. F-03 (índice de expressão) antes de a tabela `activities` crescer em
   produção; F-04..F-08 como follow-ups não bloqueantes.
3. **Pontos para revisão humana:**
   - **Decisão interpretativa RN-003 (F-01):** vinculação por tipo de operação
     satisfaz "válida apenas para aquela operação", ou a exigência é de
     vinculação ao comando específico (binding por payload/hash)?
   - **Classe de permissão de produção de `comando_local` (F-02):** LIVRE
     (com enforcement no `CommandService`, caminho testado) ou PROTEGIDA
     (caminho atualmente quebrado)? A decisão define o teste que falta.
   - Aceite das pendências condicionais já registradas (benchmark minipc,
     sandbox review, e2e llama real, tune HNSW) e dos achados F-04..F-08 como
     follow-up.

Este relatório **não aprova o PR** nem registra gate: a transição `codeReview`
é decisão humana registrada no run via `sdd/scripts/control.py`. O
orquestrador deve vincular este artefato em `artifacts.independentReview`.

---

### Histórico

| Data | Alteração | Autor |
|------|-----------|-------|
| 2026-12-07 | Revisão independente pré-PR (Etapa 7): verificação das alegações de entrega, achados F-01..F-08, veredito APROVADO COM RESSALVAS. | SDD Review Agent |
| 2026-12-07 | Gate `codeReview` aprovado pelo Product Owner (Tiago Ventura) com aprovação explícita na conversa ("aprovo o CodeReview dos dois runs"); evidência: este relatório + commit `3a22fa5` (https://github.com/tiagoBarbano/hanna). Os achados F-01/F-02 permanecem como pré-condição para habilitar `comando_local`/check de GPU; F-03..F-08 seguem como follow-up registrado. | Tiago Ventura |

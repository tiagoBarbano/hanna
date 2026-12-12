# Independent Review — `ux-navegacao-selecao-modelo`

> **Domínio:** `hanna` • **Feature:** `ux-navegacao-selecao-modelo`
> **Run SDD:** `docs/plan/sdd-runs/ux-navegacao-selecao-modelo.json`
> **Entradas recebidas:** specification, implementation-plan (incl. §9
> retificações QA-001..006), traceability, diff `dbd9486..fd08732`
> (commits `9b4f323..fd08732`, 56 arquivos, +8580/−343), código-fonte e
> testes, standards em `sdd/standards/`, sem o histórico ou as conclusões
> do implementador.
>
> Este relatório não aprova o PR. A aprovação é decisão humana registrada
> no run (`codeReview`).

---

## 0. Limitações do Contexto

- A revisão foi conduzida em sessão dedicada, lendo diretamente os artefatos
  fonte (specification, diff, código, testes e standards); o histórico da
  conversa de implementação não foi usado como evidência. Ainda assim, a
  revisão consumiu o resumo de progresso de trabalho pré-existente nesta
  sessão (arquivos já lidos e candidatos a achado), o que reduz, mas não
  elimina, o risco de viés de enquadramento.
- **Suítes executadas e reproduzidas nesta revisão:**
  - `app/back/.venv/bin/python -m pytest -q` → **707 passed** (~63 s),
    confirmando o alegado na traceability;
  - `ruff check .` → limpo; `mypy src` → limpo (199 arquivos);
  - `npx tsc --noEmit` e `npx eslint .` (app/front) → limpos.
- **Não executado:** suíte e2e Playwright (requer stack completa
  app+back+banco em execução) e a alegação de "37 e2e" da traceability não
  pôde ser reproduzida aqui; os specs e2e foram inspecionados
  estaticamente. Confiança nas conclusões sobre e2e: **média**.
- Migrations foram verificadas por leitura do SQL V015 e do teste de
  migrations (testcontainer); a execução real da migration em banco foi
  indireta (via suíte de integração do backend, que usa testcontainers).

## 1. Diagnóstico Geral

A entrega implementa o registry de modelos de inferência com seleção por
conversa, em conformidade substantiva com a specification:

- **Backend**: nova feature `features/models` (service/repository/router/
  dto/presets/seed/device_flow), migration V015 (`inference_models` +
  colunas `model_id`/`agent_id` em `conversations`), vault dedicado
  (`shared/vault.py`, chave `HANNA_MODELS_CREDENTIAL_KEY`, fail-closed),
  refatoração da inferência em adaptadores de protocolo (`base`,
  `openai_compatible`, `anthropic`) + fábrica por conversa com cache LRU
  (`inference/factory.py`), seleção persistida via PATCH parcial em
  conversas, persona de agente no prompt (RN-035/RN-037) e composição do
  resolver no worker (`worker/__main__.py#L236,L360,L383`) alimentando
  turno, detecção de propostas e runner de consulta (RN-033).
- **Frontend**: menu agrupado por seções (REQ-071), página `/models`
  (CRUD + presets + padrão + teste de conexão + device flow Copilot),
  seletores de modelo/agente no cabeçalho do chat com persistência via
  PATCH, e fluxo de remoção com prévia de uso e confirmação (AC-093).
- **Retificações §9**: QA-001 (401/403 → `TokenInvalidError` nos dois
  adaptadores + expiração local antes da inferência), QA-002 (pendente
  único em memória no device flow), QA-003 (token vinculado à linha do
  modelo, criptografado), QA-004 (seed sem vault não exige chave),
  QA-005 (contagem de conversas na listagem), QA-006 (e2e dedicado de
  menu) — todas endereçadas, com exceção parcial registrada nos achados
  (concorrência RN-030 sem teste promised; ver R-1).

Nenhum segredo trafega em DTOs, auditoria, logs ou UI (verificado por
leitura dos DTOs, payloads de auditoria e redação). As garantias de RN-030
(índice único parcial + `FOR UPDATE`) e RN-032 (realocação na mesma
transação) estão implementadas. Não há BLOCKER.

## 2. Problemas Críticos

> Nenhum bloqueador identificado.

| # | Problema | Evidência | Severidade |
|---|----------|-----------|------------|
| — | (nenhum) | — | — |

## 3. Melhorias Recomendadas

| # | Achado | Classificação | Evidência |
|---|--------|---------------|-----------|
| R-1 | **Teste de concorrência prometido no plano não existe.** O plano previa "teste de concorrência com testcontainers" para os invariantes RN-030/031 e "duas marcações simultâneas de padrão" para AC-094; a traceability marca RN-030/AC-094 como `concluido` citando apenas testes sequenciais. O invariante segue garantido no banco (índice único parcial + `FOR UPDATE`), mas a evidência da matriz está acima do que foi entregue. Recomenda-se adicionar o teste prometido ou corrigir a traceability/plano. | `docs/domains/hanna/ux-navegacao-selecao-modelo/implementation-plan.md` (linhas 202, 303); `traceability.md` (linhas 27, 351); ausente em `app/back/tests/` (grep por concorrência em `test_models_*` só encontra `test_seed_concurrent_no_duplicate`) | RISK |
| R-2 | **Remoção do último modelo deixa o registry sem padrão**, tensionando o invariante da spec §10 ("sempre existe um modelo padrão — RN-031"). A regra literal de RN-031/AC-094 só bloqueia remoção do padrão "enquanto existirem outros modelos", e a implementação segue a literal; turnos subsequentes falham com erro claro apontando `/models`. Recomenda-se registrar essa decisão (registry pode ficar vazio) na spec ou bloquear a remoção do último modelo. | `app/back/src/hanna/features/models/service.py#L341-L353`; `specification.md` §8 RN-031 e §10; degradação controlada em `app/back/src/hanna/inference/factory.py#L169-L171` | RISK |
| R-3 | **Inconsistência de contagem entre listagem e endpoint de uso.** `list_all` conta conversas **sem seleção** no modelo padrão (QA-005), mas `count_conversations` (base do `/usage` e da prévia de remoção) conta apenas seleção explícita. Para o modelo padrão, a UI pode exibir contagem maior que a prévia de uso. Impacto baixo (remoção do padrão só é liberada com registry de 1 modelo), mas vale alinhar a semântica ou documentar. | `app/back/src/hanna/features/models/repository.py#L126-L130` vs `#L237-L244`; `service.py#L441-L447` | RISK (baixa) |
| R-4 | **Estado pendente do device flow é por-processo em memória.** Adequado ao deployment atual (uvicorn single worker), mas quebra sob múltiplos workers/escala horizontal (poll 404 intermitente). Documentar como limitação conhecida. | `app/back/src/hanna/features/models/device_flow.py#L186`; `docker-compose.yml#L83` (sem `--workers`) | RISK (baixa) |
| S-1 | **Resposta de marcação de padrão devolve snapshot antigo.** `update_model` retorna o `record` do UPDATE antes de `_mark_default`, e `set_default` retorna `current` capturado antes da marcação — a resposta pode trazer `is_default: false` logo após marcar como true. A UI recarrega a lista, então o impacto é cosmético. | `app/back/src/hanna/features/models/service.py#L278-L287` e `#L307-L324` | SUGGESTION |
| S-2 | **Sem índice em `conversations.agent_id`.** A V015 cria FK com `ON DELETE SET NULL` sem índice; consultas por agente farão seq-scan. Volume baixo no MVP; avaliar quando houver filtro por agente. | `app/back/src/hanna/migrations/versions/sql/V015__models.sql#L40` | SUGGESTION |
| S-3 | **`update_model` com `is_default=false` é mais estrito que RN-031.** Bloqueia desmarcar o padrão mesmo havendo outros modelos (orienta marcar outro primeiro). Divergência intencional e testada (`test_cannot_unmark_default_without_substitute`); consistente com a mensagem de orientação. Registrada aqui como divergência consciente, não como erro. | `app/back/src/hanna/features/models/service.py#L288-L296`; `tests/integration/test_models_api.py#L272` | SUGGESTION (divergência documentada) |

## 4. Verificação contra os Standards

| Standard/Seção | Evidência | Resultado | Pendência |
|----------------|-----------|-----------|-----------|
| `quality/code-review.md` — Concorrência | `FOR UPDATE` + índice único parcial em `set_default`/`delete_model`/`update_model` (`service.py#L307-L373`, `repository.py#L179-L183`, V015 `uq_inference_models_default`) | parcial | Falta teste de concorrência prometido (R-1) |
| `quality/code-review.md` — Segurança | Segredos só no vault Fernet dedicado; DTOs sem campos de segredo (`dto/models.py`); auditoria sem chave (`service.py` payloads); `redact_secret` reexportado ao vault MCP | atende | — |
| `quality/code-review.md` — Transações | Remoção + realocação de conversas na mesma transação (`service.py#L335-L367`, `repository.py` `reassess_conversations`) | atende | — |
| `quality/definition-of-done.md` — Testes | 707 backend reproduced; testes unit + integração + e2e novos em todas as superfícies tocadas | parcial | e2e não executado nesta revisão (limitação); R-1 |
| `testing/python-pytest.md` — Estrutura | `tests/unit/*` e `tests/integration/*` novos (models, inference adapters/factory, selection flow, device flow, seed); Arrange-Act-Assert e markers SDD presentes | atende | — |
| `testing/playwright-e2e.md` | `tests/e2e/models/models-manage.spec.ts` (menu + CRUD) e seleção de modelo/agente em `chat-flow.spec.ts` | parcial | execução não reproduzida aqui |
| `backend/python-coding-standards.md` / `python-api-guidelines.md` | Type hints, docstrings, DTOs Pydantic v2, camada service/repository/router; ruff+mypy limpos (reproduzido) | atende | — |
| `database/python-sql-asyncpg.md` | Queries parametrizadas; SQL estático em `V015__models.sql` com wrapper de migração forward-only consistente com o projeto | atende | S-2 (índice `agent_id`) |
| `frontend/nextjs-typescript.md` | Componentes client com hooks, zod schemas espelhando DTOs, sem `any`; tsc+eslint limpos (reproduzido) | atende | — |

## 5. Testes

- **Reproduzido**: `pytest -q` → 707 passed; ruff/mypy/tsc/eslint limpos.
- **Matriz de traceability vs testes reais** (amostragem ampla e
  sistemática dos arquivos citados): os arquivos citados existem e os
  testes cobrem os ACs amostrados — AC-085/086/089..098, RN-030..037,
  RNF-017..019, REQ-071..080 e QA-001..006 têm correspondência real, com
  exceções:
  - RN-030/AC-094: cobertos apenas sequencialmente (R-1);
  - QA-001: coberto por testes de adaptador (`test_inference_adapter_*`) e
    integração de turno com token expirado
    (`test_chat_model_selection_flow.py::TestCopilotTokenLifecycle::test_expired_github_token_blocks_turn`),
    que exercita o runner diretamente (sem worker completo) — aceitável;
  - QA-006: e2e dedicado de menu existe
    (`models-manage.spec.ts`, teste "menu agrupado exibe as seções e itens
    de REQ-071").
- **Pirâmide**: adequada — unit para domínio/fábrica/adaptadores/vault/
  device flow, integração para API/migração/seed/fluxo de seleção, e2e
  para shell e fluxos críticos.
- **Lacunas**: teste de concorrência RN-030 (R-1); e2e não executado nesta
  revisão (limitação de ambiente).

## 6. Segurança e Operação

- **Fail-closed confirmado** em toda a superfície sensível: chave de API
  sem vault (`ModelVaultUnavailableError`), token Copilot sem vault
  (`factory.py#L216-L221`), device flow sem opt-in (403) e sem client ID
  (503), endpoint não-loopback sem opt-in (`RN-034`, reusando
  `validate_loopback_url`).
- **Segredos**: nunca retornam em DTOs (`dto/models.py` apenas
  `has_api_key`/`has_github_token`), nem em auditoria (payloads
  `service.py`), nem em logs; `TokenInvalidError` não vaza corpo do
  provedor. Chave Fernet dedicada por domínio, separada da MCP.
- **RN-037**: expiração do token GitHub verificada localmente **antes** de
  qualquer chamada de inferência; 401/403 dos provedores mapeados sem
  vazamento; mensagem orienta reconectar em `/models`.
- **Operação**: migration forward-only (padrão do MVP); seed idempotente e
  seguro sem vault (QA-004); `.env.example` documenta as novas variáveis
  sem valores reais. Rollback de migration não suportado (decisão
  vigente do projeto).
- **Limites conhecidos**: R-2 (registry pode ficar vazio) e R-4 (device
  flow single-process).

## 7. Conclusão

**Veredito: apto com ressalvas.**

A implementação cobre a specification de forma substantiva (REQ-071..080,
RNF-017..019, RN-030..037, AC-085..098) e as retificações QA-001..006,
com garantias de segurança (segredos, fail-closed, transacionalidade)
verificadas diretamente no código e nos testes. Não há BLOCKER nem
REQUIRED. As ressalvas são riscos não bloqueantes (R-1..R-4) e sugestões
(S-1..S-3); recomenda-se tratá-las — em especial R-1 (teste de concorrência
prometido no plano vs traceability `concluido`) e R-2 (decisão sobre
remoção do último modelo) — antes ou logo após a aprovação humana do PR.

A aprovação do PR continua sendo decisão humana registrada no run
(`codeReview`), não neste relatório.
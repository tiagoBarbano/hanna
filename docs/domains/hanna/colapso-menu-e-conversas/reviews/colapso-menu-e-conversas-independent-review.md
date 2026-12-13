# Independent Review — `colapso-menu-e-conversas`

> **Domínio:** `hanna` • **Feature:** `colapso-menu-e-conversas`
> **Run SDD:** `docs/plan/sdd-runs/colapso-menu-e-conversas.json`
> **Data:** 2026-12-12
> **Diff revisado:** commit `9507629` ("feat(front): recolhimento do menu principal e do painel de conversas")
> **Entradas recebidas:** specification, diff, testes e standards relevantes,
> sem o histórico ou as conclusoes do implementador.
>
> Este relatório não aprova o PR.

---

## 0. Limitações do Contexto

A revisão foi conduzida em sessão/subagente novo, sem histórico da conversa de
implementação. O orquestrador forneceu um resumo de evidências (testes,
baselinas), mas **nenhum resumo foi aceito como prova**: cada afirmação
relevante foi verificada diretamente nesta sessão (ver §5 e §7). A suíte
Playwright completa e os 7 testes novos foram executados de forma
independente; `tsc --noEmit` e `eslint` foram reexecutados; o validador de
rastreabilidade (`sdd/scripts/check_traceability.py`) foi executado sobre os
arquivos alterados.

## 1. Diagnóstico Geral

O diff implementa exatamente o escopo da specification aprovada
(REQ-081..083, AC-099..101) e do plano aprovado (marcos 1–5, incluindo as
retificações QA-001..004):

- `usePersistentState` (novo hook): `useSyncExternalStore` + `localStorage`
  com `try/catch` em leitura e escrita; valores corrompidos/ausentes e
  storage indisponível caem no padrão expandido; snapshot de servidor é
  sempre o padrão (sem mismatch de hidratação; o flash pós-hidratação foi
  aceito na validação do plano — QA-004).
- Sidebar desktop (`app-shell.tsx` + `sidebar-content.tsx`): aside alterna
  `w-60` ↔ `w-14`, botão de recolhimento com `aria-label`/`aria-expanded`/
  `aria-controls`, modo só-ícones com `title` + `aria-label` em cada link,
  cabeçalhos de seção `sr-only`, marca só-ícone nomeada, e "Sair" com
  ícone + `aria-label` (QA-002). Drawer mobile não recebe `collapsed`
  (default `false`) — invariante da spec §3.2 preservada.
- Painel de conversas (`chat-view.tsx`): `<aside>` condicional, toggle com
  `aria-label`/`aria-expanded`, `selectedId` e conteúdo da conversa intactos.
- 7 testes e2e novos em `tests/e2e/` (QA-001), com marcadores `SDD:`.

Não há funcionalidade extra além do escopo aprovado; nenhum requisito dos
AC-099..101 ficou sem implementação. O commit também preenche a seção 19
(traceability) da specification — ver R-006 (observação de processo).

**Veredito: APTO COM RESSALVAS.** Nenhum bloqueador funcional; duas
ressalvas de processo/rastreabilidade (R-001, R-002) devem ser resolvidas
antes (ou registradas como ressalva) no gate humano de `codeReview`.

## 2. Problemas Críticos

> Nenhum bloqueador encontrado.

## 3. Achados (R-xxx)

| # | Achado | Severidade | Evidência | Recomendação |
|---|--------|------------|-----------|--------------|
| R-001 | **Marcadores `SDD:` em sintaxe não canônica.** Os marcadores usam `/` e `+` como separadores (`SDD: REQ-081/AC-099 + REQ-083/AC-101`). O validador oficial (`MARKER_RE` em `sdd/scripts/check_traceability.py`) só aceita IDs separados por vírgulas/espaços; portanto reconhece apenas o primeiro ID de cada marcador. Execução do validador restrito aos arquivos do diff reporta `AC-099 sem marcador`, `AC-100 sem marcador`, `AC-101 sem marcador` — ou seja, a etapa `traceability` (marcada `completed` no run) não sobrevive à verificação canônica dos ACs. | **REQUIRED** | `git show 9507629` (marcadores em `app-shell.tsx:29`, `sidebar-content.tsx`, `chat-view.tsx`, `use-persistent-state.ts:6`, specs e2e); saída do `check_traceability.py` nesta revisão | Reescrever os marcadores com separadores canônicos (ex.: `// SDD: REQ-081, AC-099`), reexecutar `python3 sdd/scripts/check_traceability.py docs/domains/hanna/colapso-menu-e-conversas/specification.md <código> <testes>` até os AC-099..101 aparecerem na semente da matriz, e corrigir a evidência da etapa `traceability` no run via `control.py`. |
| R-002 | **Run JSON não versionado.** `docs/plan/sdd-runs/colapso-menu-e-conversas.json` aparece como `??` (untracked) em `git status`, contrariando `AGENTS.md` ("registro versionado … comitado junto com os artefatos da entrega"). O commit `9507629` não o inclui. | **REQUIRED** | `git status --short` nesta revisão | Commitar o run JSON (validado com `python3 sdd/schemas/validate_run.py`), junto com este relatório e a correção de R-001. |
| R-003 | **AC-100 parcialmente asserted.** O primeiro teste de `conversation-panel-toggle.spec.ts` afirma no comentário que "a conversa selecionada continua visível no cabeçalho", mas não há assertion de que o conteúdo/seleção da conversa permanece inalterada após ocultar/restaurar o painel (só checa visibilidade do painel e do toggle). O AC-100 exige "sem alterar a conversa selecionada nem o conteúdo da conversa". | RISK (média) | `app/front/tests/e2e/chat/conversation-panel-toggle.spec.ts:9-33` | Adicionar assertion de que o conteúdo da conversa ativa (ex.: título/mensagem no cabeçalho ou área da mensagem) permanece visível após hide+show. Não bloqueia o gate (o comportamento é trivialmente preservado pelo estado em `ChatView`), mas fortalece a evidência do AC. |
| R-004 | **AC-099 "todas as rotas continuam acessíveis" coberto de forma amostral.** O teste de navegação no modo só-ícones exercita apenas o link "Chat". Como todos os links compartilham o mesmo caminho de renderização com `collapsed`, o risco é baixo, mas a literalidade do AC não é integralmente verificada. | SUGGESTION | `tests/e2e/shell/sidebar-collapse.spec.ts:10-32` | Opcional: navegar por um link de cada seção no modo ícones, ou registrar a amostragem como justificativa na traceability. |
| R-005 | **REQ-071 na seção 2 da specification.** A specification cita "REQ-071" (de outro run) no contexto; o validador o trata como requisito desta specification e exige marcador (`REQ-071 sem marcador`). Não é requisito desta feature. | SUGGESTION (baixa) | `specification.md:33`; saída do `check_traceability.py` | Ajustar a redação para referenciar sem o ID canônico (ex.: "item de navegação do run ux-navegacao-selecao-modelo") ou registrar a exceção na traceability, evitando falso positivo do validador. |
| R-006 | **Commit mistura etapas.** O commit `9507629` (feat) inclui também o preenchimento da seção 19 (traceability) da specification, que pertence à etapa `traceability` do run. | SUGGESTION (baixa, processo) | `git show --stat 9507629` | Em runs futuros, separar commits por etapa (feat vs. docs). Sem ação obrigatória aqui. |
| R-007 | **Flakiness paralelo em `chat-flow.spec.ts` (pré-existente/ambiental).** Com workers>1, os testes "seleção de modelo/agente persiste após recarregar" excedem o timeout de 30 s em `apiRequestContext.delete` (cleanup), por contenção de recursos; com `--workers=1` (modo previsto no plano §4) a suíte passa integralmente. Não é regressão deste diff (o diff não toca esses fluxos). | RISK (baixa) | Execução nesta revisão: `npx playwright test tests/e2e/chat/chat-flow.spec.ts` (2 falhas com 6 workers) e `--workers=1` (6/6 verdes); suíte completa 43/43 com 1 worker | Tratar como defeito conforme standard Playwright §44 (investigar contenção ou fixar workers=1 no CI); registrar junto à flakiness conhecida de `memory-control.spec.ts`. |
| R-008 | **`chat-view.tsx` com 836 linhas.** O standard frontend §4.1 manda avaliar arquivos >200 linhas para possível refatoração. O tamanho é pré-existente; o diff acrescenta ~20 linhas (aninhamento do aside condicional). | SUGGESTION (baixa) | `wc -l app/front/src/features/chat/chat-view.tsx` | Avaliar, em run futuro, extrair o painel de conversas para componente próprio. Fora do escopo desta entrega. |

## 4. Verificação contra os Standards

| Standard/Seção | Evidência | Resultado | Pendência |
|----------------|-----------|-----------|-----------|
| `quality/code-review.md` — checklist (SDD markers, SRP, baixo acoplamento) | Diff restrito às 5 áreas do plano; hook genérico reutilizável; marcadores presentes | parcial | R-001 (sintaxe dos marcadores) |
| `quality/definition-of-done.md` — testes passando, sem TODOs, sem credenciais | tsc/eslint limpos (reexecutados); 43/43 suíte (reexecutada); nenhum TODO/segredo no diff | atende | — |
| `frontend/nextjs-typescript.md` §5 (sem `any`), §7 (client components corretos), §11 (WCAG 2.1 AA) | Código tipado; `"use client"` nos componentes com estado; `aria-label`/`aria-expanded`/`aria-controls`, `title`, `sr-only`, HTML semântico, controles nativos operáveis por teclado | atende | — |
| `frontend/nextjs-typescript.md` §4.1 (arquivos >200 linhas) | `chat-view.tsx` 836 linhas (pré-existente) | parcial | R-008 |
| `testing/playwright-e2e.md` — locators semânticos, independence, sem `waitForTimeout`, feature-first | Specs em `tests/e2e/{shell,chat}/`, `getByRole`/`toHaveAttribute`/`toHaveURL`, sem CSS frágil/XPath/waitForTimeout; contexto isolado por teste | atende | R-003, R-004 (cobertura de assertions) |
| `sdd/core/lifecycle.md` — Marcadores de Rastreabilidade | Marcadores existentes mas com separador não canônico (`/`, `+`) | não atende | R-001 |
| `AGENTS.md` — registro SDD versionado/comitado | Run JSON untracked | não atende | R-002 |

## 5. Testes

Execução independente nesta sessão (pilha local ativa, front :3000 e API
:8001 saudáveis):

- **7/7 testes novos verdes** (`sidebar-collapse.spec.ts` +
  `conversation-panel-toggle.spec.ts`).
- **Suíte completa: 43/43 verdes com `--workers=1`** (resultado melhor que
  o reportado pelo implementador, 42/43 — `memory-control.spec.ts` também
  passou, confirmando a flakiness pré-existente).
- **Baselinas reexecutadas:** `npx tsc --noEmit` sem erros; `npx eslint
  src tests` sem erros.

Cobertura dos ACs:

- **AC-099:** recolhimento→ícones com `title`/aria, navegação funcionando,
  expansão restaura rótulos, persistência pós-reload, fallback sem
  `localStorage`. Verificado (ressalva de amostragem: R-004).
- **AC-100:** toggle oculta/restaura sem alterar seleção (assertion parcial:
  R-003).
- **AC-101:** persistência por painel + fallback com `localStorage`
  indisponível (stub via `addInitScript` que lança), ambos os specs.

Regressões verificadas: `chat-flow.spec.ts` (4 pontos que usam "Lista de
conversas") passa integralmente — o painel permanece visível por default e
cada teste usa contexto isolado (sem contaminação de `localStorage`).
Drawer mobile: `SidebarContent` sem prop `collapsed` (default `false`),
drawer inalterado (spec §3.2).

## 6. Segurança e Operação

- Sem dados sensíveis em `localStorage` (apenas booleanos de layout);
  sem nova superfície de API/backend; sem efeito em permissões ou
  inferência (spec §13).
- `localStorage` tratado com `try/catch` em leitura **e** escrita; valor
  corrompido cai no padrão (spec §17). Sem logs de depuração no diff.
- Acessibilidade: controles nomeados e operáveis por teclado (requisito
  vigente do MVP); modo só-ícones preserva identificação por tooltip +
  `aria-label`; cabeçalhos de seção permanecem acessíveis via `sr-only`.
- Rollback: reverter o commit (plano §6). Sem migração ou feature flag.
- Observabilidade: não aplicável além dos baselinas (funcionalidade puramente
  de UI, sem serviços).

## 7. Resultado da Revisão

**Apto com ressalvas.**

A implementação é fiel à specification aprovada e ao plano (incluindo as
retificações QA-001..004), sem escopo extra, com baselinas e suíte de
testes verificadas de forma independente nesta sessão. Os achados R-001 e
R-002 são de processo/rastreabilidade (não afetam o comportamento
entregue) e **devem ser corrigidos antes ou junto da registro do gate
humano de `codeReview`**; R-003..R-008 são melhorias/notebooks sem
bloqueio.

Este relatório não substitui nem define a aprovação humana do PR
(`codeReview.approved`) nem registra gates; cabe ao orquestrador vinculá-lo
em `artifacts.independentReview` e submeter o gate ao humano.
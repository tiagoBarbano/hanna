# Independent Review — `dashboard-ultima-execucao`

> **Domínio:** `hanna` • **Feature:** `dashboard-ultima-execucao`
> **Run SDD:** `docs/plan/sdd-runs/dashboard-ultima-execucao.json`
> **Entradas recebidas:** specification aprovada, implementation-plan,
> plan-validation, testing-evidence, traceability, diff/código alterado
> (backend + frontend), testes e standards relevantes, sem o histórico ou as
> conclusões do implementador.
>
> Este relatório não aprova o PR nem registra gate; a aprovação humana do PR
> permanece decisão registrada no run (`codeReview`).

---

## 0. Limitações do Contexto

Nenhuma limitação de isolamento: a revisão foi executada em sessão nova, sem
histórico da conversa de implementação, lendo diretamente os artefatos fonte
(specification, plano, validação, evidências, código e testes).

Limitações materiais:

- A suíte completa de testes (316/316 pytest) não foi reexecutada nesta
  revisão (testcontainers/Docker); foi verificado de forma independente que
  `ruff` e `mypy` estão limpos nos módulos alterados
  (`ruff check`: All checks passed; `mypy src/hanna/features/dashboard`:
  Success, 7 files) e que `npm run lint` e `npx tsc --noEmit` no frontend
  estão limpos (exit 0). O resultado da suíte completa e da verificação manual
  na stack foi tomado de `testing-evidence.md` (não reimplementado).
- O script `check_traceability.py` foi executado apontando para a specification
  desta feature; marcadores de outras features (REQ-013, RN-0xx etc.) são
  reportados como "desconhecidos" por definição do script (uma specification
  por execução) e não foram contados como achados desta revisão.

## 1. Diagnóstico Geral

A implementação entrega a Alternativa A do plano aprovado: campo aditivo
`recent_schedule_runs` no `DashboardResponse`, alimentado por consulta única
no `DashboardRepository` (`schedule_runs` JOIN `schedules`,
`status = 'CONCLUIDA'`, `ORDER BY finished_at DESC, id DESC`, `LIMIT $1`,
`COALESCE(result->>'summary', '')`), degradação graciosa no service, e card
"Últimas execuções" no dashboard com título, resumo (truncate + tooltip),
horário pt-BR e navegação para `/schedules`.

A implementação corresponde ao plano aprovado e à specification (REQ-028/029,
RNF-006/007, AC-041..043). Nenhuma funcionalidade extra foi identificada além
do escopo (sem migration, sem mudanças nas rotas de agendamentos, sem card de
falhas — coerente com QO-012 e com o §4 do plano). As ressalvas V-01..V-04 da
validação do plano foram todas tratadas (seção 7).

## 2. Problemas Críticos

Nenhum problema crítico (BLOCKER) foi identificado.

## 3. Achados

| ID | Classificação | Severidade | Achado | Evidência |
|----|---------------|------------|--------|-----------|
| R-01 | REQUIRED (traçabilidade) | Baixa | O requisito REQ-029 não possui marcador `SDD:` em código ou testes. A regra de `sdd/core/lifecycle.md` ("Marcadores de Rastreabilidade") exige ao menos um marcador por `REQ-###`. `check_traceability.py` reporta explicitamente "REQ-029 sem marcador em codigo/testes". O requisito está coberto apenas pela matriz manual em `traceability.md` (evidência manual + lint/tsc/build). | `grep -rn "REQ-029" app/` não retorna marcador `SDD:`; saída de `python3 sdd/scripts/check_traceability.py` (seção 7); card em `app/front/src/features/dashboard/dashboard-view.tsx:173-206` sem comentário `SDD:` |
| R-02 | SUGGESTION | Baixa | A navegação do card leva a `/schedules` genérico, sem identificar o agendamento correspondente (sem query/hash). Isso é coerente com o Passo 6 do plano aprovado ("Item linka para `/schedules`"), mas o texto de REQ-029 ("navega para `/schedules` (o agendamento correspondente)") sugere pré-seleção do item. Vale registrar a interpretação no traceability ou alinhar com o PO em iteração futura; não bloqueia. | `dashboard-view.tsx:184` (`router.push("/schedules")`); specification REQ-029; implementation-plan Passo 6 |
| R-03 | RISK | Baixa | A consulta não é coberta por índice dedicado (`idx_schedule_runs_status` é parcial, `WHERE status = 'PENDENTE'`); a execução depende de varredura da tabela `schedule_runs`. A análise §3 já reconheceu isso e aceitou o custo para tabela pequena, com índice dedicado futuro fora do escopo (exigiria migration). Manter como monitoramento: se `schedule_runs` crescer muito, avaliar índice `(finished_at DESC) WHERE status = 'CONCLUIDA'`. | `V011__schedules.sql:49-50`; `repository.py:170-178`; analysis §3 |
| R-04 | SUGGESTION | Baixa | Não há teste automatizado de componente no frontend para os estados vazio/erro do card (face front de AC-043). A ressalva V-04 foi tratada pela alternativa permitida pela validação do plano (verificação manual registrada), mas um teste de componente aumentaria a proteção de regressão. | `testing-evidence.md` §3; plan-validation V-04 |
| R-05 | SUGGESTION | Baixa | O teste de degradação graciosa (`test_service_degrades_gracefully_on_repository_failure`) assevera `recent_schedule_runs == []` e `greeting`, mas não as demais listas (atividades/tarefas/notificações/agentes). O plano pedía "demais seções intactas"; na prática elas dependem do repositório real (não mockado) e o teste passa, mas uma asserção explícita (ou mock de todas as consultas) deixaria a intenção registrada. | `test_dashboard_api.py:216-231` |

Nenhum achado altera o comportamento funcional entregue; R-01 é a única
ressalva recomendada para correção (adição de um comentário `# SDD: REQ-028,
REQ-029` no card de `dashboard-view.tsx`, por exemplo).

## 4. Verificação da consulta SQL (foco da revisão)

| Aspecto | Esperado (spec/plano) | Implementado | Status |
|---|---|---|---|
| Status | Apenas `CONCLUIDA`; `FALHOU` fora (REQ-028/QO-012) | `WHERE r.status = 'CONCLUIDA'` (`repository.py:176`) — exclui também `PENDENTE`/`EM_ANDAMENTO`/`CANCELADA` | PASS |
| Ordem | Mais recentes primeiro | `ORDER BY r.finished_at DESC, r.id DESC` — desempate determinístico por id | PASS |
| Limite | 5 mais recentes (AC-042) | `LIMIT $1` com `limit: int = 5` no repositório; parâmetro (sem interpolação — sem risco de SQL injection) | PASS |
| Resumo ausente | `COALESCE` para string vazia (análise §3) | `COALESCE(r.result->>'summary', '')` — cobre `result` NULL, chave ausente e JSON `null` | PASS |
| `finished_at` | Execuções concluídas têm `finished_at` preenchido (validação §3.2) | `r.finished_at IS NOT NULL` + SELECT de `finished_at` para exibição | PASS |
| Colunas | Todas existentes em V011 | `schedule_runs(id, schedule_id, scheduled_at, status, result, finished_at)` e `schedules.title` conferidos em `V011__schedules.sql:6-46` | PASS |
| JOIN | `schedules` pelo id da execução | `JOIN schedules s ON s.id = r.schedule_id` (execuções de agendamento removido caem com `ON DELETE CASCADE`, sem órfãos) | PASS |

## 5. Degradação graciosa (RNF-007) e contrato aditivo

- **Backend:** `DashboardService._recent_schedule_runs` (`service.py:64-74`)
  captura `Exception` com `# noqa: BLE001` justificado, loga `logger.exception`
  (trace apenas em log de servidor, nunca na resposta) e devolve `[]`; as
  demais consultas do `assemble` não são afetadas. O endpoint retorna 200 com
  o bloco vazio — degradação no nível correto (service), como descrito no
  plano Passo 3 e na observação da validação §4.
- **Contrato aditivo:** `DashboardResponse.recent_schedule_runs` com
  `default_factory=list` (`dto/models.py:75-81`); no front, zod com
  `.default([])` (`dashboard.api.ts:59`), tolerante a back sem o campo.
  `test_dashboard_five_elements` fixa o conjunto exato de chaves da resposta
  (`test_dashboard_api.py:107-116`), capturando regressões de contrato.
- **Autenticação (RNF-006):** nenhuma nova regra de acesso; a rota
  `GET /api/v1/dashboard` continua protegida pelo `AuthMiddleware` global
  (`features/auth/middleware.py`; `/api/v1/dashboard` não está em
  `PUBLIC_PATHS`), com 401 declarado no `router.py:29`.

## 6. Testes

- `TestRecentScheduleRuns` cobre AC-041/AC-042 com cenário rico: 7 execuções
  `CONCLUIDA` escalonadas + 1 sem summary (COALESCE) + 1 `FALHOU` com
  `minutes_ago=0` (a mais recente — garantiria falha se `FALHOU` fosse
  incluida). Verifica ordem decrescente, limite 5, título e COALESCE.
  Marcadores `SDD: REQ-028, AC-041, AC-042` presentes (linha 169).
- AC-043/RNF-007: `test_service_degrades_gracefully_on_repository_failure`
  com monkeypatch na consulta do repositório; marcador
  `SDD: RNF-007, AC-043` presente (linha 215).
- Contrato do campo novo: `test_dashboard_five_elements` atualizado (ver
  seção 5).
- A observação sobre o codec jsonb do asyncpg (evidência §4) está correta e
  comentada no teste (`test_dashboard_api.py:164-166`) — evitar string JSON
  dupla é defensável.
- Lacunas: R-04 (teste de componente front) e R-05 (asserção das demais
  seções no teste de degradação) — ambas SUGGESTION, não bloqueiam.

## 7. Tratamento das ressalvas V-01..V-04 (plan-validation)

| Ressalva | Tratamento verificado | Status |
|---|---|---|
| V-01 (status da specification desatualizado) | `specification.md:4` registra "Status: aprovada (gate `specification`, Tiago Ventura, 2026-12-09)" | Tratada |
| V-02 (QO-011/QO-012 em aberto) | `specification.md:90-91` registra as respostas do PO (mesclado, mais recente primeiro; FALHOU fora do card), com gate `implementationPlan` de 2026-12-09 | Tratada |
| V-03 (`DashboardView`/`router.py` não citados no plano) | `service.py:35` inclui `recent_schedule_runs` em `DashboardView`; `router.py:78-88` mapeia campo a campo; contrato verificado por teste | Tratada |
| V-04 (sem teste front dos estados vazio/erro) | Alternativa permitida pela validação adotada: verificação manual registrada em `testing-evidence.md` §3 (card renderiza, tooltip, pt-BR, navegação, estados sem derrubar a página) | Tratada |

## 8. Verificação contra os Standards

| Standard/Seção | Evidência | Resultado | Pendência |
|----------------|-----------|-----------|-----------|
| `quality/code-review.md` — Checklist Arquitetural (separação Router/Service/Repository; sem regra de negócio no router; SQL só no repo) | `router.py` apenas mapeia DTOs; `service.py` agrega; `repository.py` contém o SQL | atende | — |
| `quality/code-review.md` — Marcadores SDD | `service.py:9`, `test_dashboard_api.py:169,215`; REQ-029 sem marcador | parcial | R-01 |
| `quality/definition-of-done.md` — Persistência (consultas otimizadas, sem N+1) | Consulta única com LIMIT 5; sem N+1 | atende | R-03 (monitoramento de índice) |
| `quality/definition-of-done.md` — Segurança (SQL injection, sem stack trace ao cliente, sem dados sensíveis novos) | `LIMIT $1` parametrizado; `logger.exception` só em log; resumos já expostos pela API de agendamentos | atende | — |
| `quality/definition-of-done.md` — Testes (unit/integração, erro, edge cases) | Testes de integração de repo/service/router; edge case `FALHOU` mais recente; degradação simulada | parcial | R-04/R-05 (sugestões) |
| `backend/python-api-guidelines.md` (contrato, OpenAPI, status) | `response_model=DashboardResponse`, 200/401 declarados, campo documentado no `Field(description=...)` | atende | — |
| `testing/python-pytest.md` (integração com fixtures, nomes descritivos) | `TestRecentScheduleRuns` usa fixtures `pool`/`monkeypatch`; nomes descritivos | atende | — |
| `frontend/nextjs-typescript.md` (feature-first, tipagem estrita, qualidade automatizada) | Arquivos em `src/features/dashboard`; `zod` com default; lint/tsc limpos (verificados nesta revisão) | atende | R-04 |
| `ai/interaction-protocol.md` | Sem decisão bloqueante nova nesta revisão; sugestões registradas como achados | atende | — |

## 9. Segurança e Operação

- Autenticação inalterada (middleware de sessão global); nenhum dado pessoal
  novo exposto (título de agendamento e resumo já eram visíveis em
  `/schedules`).
- Falha da consulta fica apenas no log de servidor (`logger.exception`), sem
  stack trace no consumidor da API.
- Rollback simples: campo aditivo com default `[]` — um back sem o campo não
  quebra o front (zod `.default([])`) e o front com back novo degrada para
  card vazio.
- Risco operacional remanescente: crescimento de `schedule_runs` sem índice
  dedicado (R-03), já aceito na análise.

## 10. Resultado da revisão

**Veredito: APROVADO COM RESSALVAS**

A implementação é aderente à specification e ao plano aprovados, a consulta
SQL está correta (ordem, limite, COALESCE, exclusão de `FALHOU`), a degradação
graciosa de RNF-007 está no nível correto, o contrato é aditivo nos dois
lados, as ressalvas V-01..V-04 foram tratadas e as verificações independentes
(ruff, mypy, eslint, tsc) estão limpas.

Ressalva única: **R-01** — adicionar marcador `SDD:` de `REQ-029` (e ideally
`REQ-028`) no card de `dashboard-view.tsx` para conformidade integral com a
regra de Marcadores de Rastreabilidade de `sdd/core/lifecycle.md`. Os demais
achados (R-02..R-05) são sugestões/monitoramento e não bloqueiam.

A aprovação humana do PR e o registro do gate `codeReview` no run continuam
sendo responsabilidade do orquestrador/humano, fora deste relatório.

## 11. Histórico

| Data | Alteração | Autor |
|------|-----------|-------|
| 2026-12-09 | Revisão independente inicial (codeReview); veredito APROVADO COM RESSALVAS (R-01) | Agente SDD (sdd-review) |
| 2026-12-09 | R-01 corrigida: marcador `SDD: REQ-028, REQ-029` adicionado ao card em `dashboard-view.tsx`; lint/tsc revalidados | Agente SDD (pós-revisão) |
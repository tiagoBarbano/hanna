# Independent Review — `dashboard-mural-postits`

> **Domínio:** hanna / dashboard • **Feature:** dashboard-mural-postits
> **Run SDD:** `docs/plan/sdd-runs/dashboard-mural-postits.json`
> **Etapa:** codeReview (revisão independente, pré-aprovação humana)
> **Data:** 2026-12-09
> **Revisor:** subagente SDD novo, sem histórico da conversa de implementação
>
> Entradas verificadas diretamente na fonte: specification aprovada,
> implementation-plan, plan-validation, `git diff HEAD` do código alterado,
> testes, `traceability.md`, `testing-evidence.md`, standards
> (`sdd/standards/quality/code-review.md`,
> `sdd/standards/quality/definition-of-done.md`,
> `sdd/standards/frontend/nextjs-typescript.md`) e as regras de
> rastreabilidade de `sdd/core/lifecycle.md`.

---

## 0. Limitações do Contexto

Nenhuma limitação de isolamento: a revisão partiu do diff e dos artefatos
fonte, sem aceitar conclusões do implementador como evidência. Limitações
método:

- As verificações `pytest` (316/316), `ruff`/`mypy`, `lint`/`tsc`/`build` e
  e2e (21/21) foram informadas como já executadas e **não foram reexecutadas**
  nesta revisão (conforme solicitação do orquestrador); foram aceitas como
  evidência registrada em `testing-evidence.md`, não como verificação própria.
- Não houve execução em navegador nesta revisão. A conclusão sobre o mural e
  o destaque de falha baseia-se em análise estática do código, na verificação
  manual registrada (`testing-evidence.md` §3) e na evidência de runtime
  registrada (API com FALHOU no topo).
- O contraste foi **recalculado independentemente** nesta revisão (fórmula
  WCAG 2.1 de luminância relativa sRGB) para três dos cinco fundos
  (`amber-200`, `sky-200`, `rose-200`), confirmando os valores de
  `testing-evidence.md` §4 (ver §5).
- Executado `python3 sdd/scripts/check_traceability.py` sobre a specification
  desta feature e `app/back`/`app/front` — resultado relevante para R-01/R-02.

## 1. Diagnóstico Geral

A entrega transforma o dashboard em mural de post-its e integra execuções
FALHOU ao contrato e à tela. O diff (`git diff HEAD`, 6 arquivos, +295/-170)
está restrito ao escopo aprovado:

- **Backend (REQ-035):** `repository.py` — `recent_schedule_runs` passa a
  usar `WHERE r.status IN ('CONCLUIDA', 'FALHOU') AND r.finished_at IS NOT
  NULL`, com `r.status` e `r.error` no SELECT; ordenação
  (`finished_at DESC, id DESC`) e limite (`LIMIT $1`) inalterados; dataclass
  `DashboardScheduleRun` ganha `status`/`error`. `dto/models.py` e `router.py`
  propagam os campos (aditivos). `service.py` **não foi alterado** (confirmado
  no diff) — a degradação graciosa de AC-051/RNF-009 permanece intacta.
- **Testes backend:** `TestRecentScheduleRuns` reescrito conforme V-05
  (semente com 6 CONCLUIDA + 1 sem result + 1 FALHOU mais recente com `error`
  + 1 CANCELADA; asserções de limite 5, ordem, FALHOU no topo com status e
  motivo, CANCELADA fora inclusive com `limit=10`, COALESCE com 2 itens sem
  resumo).
- **Frontend (REQ-033/034, RNF-009/010):** `dashboard.api.ts` — zod ganha
  `status: z.string()` e `error: z.string().nullable()` (demais schemas
  inalterados). `dashboard-view.tsx` reescrito como mural: `PostIt` local
  (fita `aria-hidden`, `rounded-md shadow-sm`, rotação determinística ≤ 2°,
  `hover:rotate-0`, `motion-reduce:*`; `<button>` apenas quando clicável —
  V-06 atendida), saudação como post-it de destaque com `data-testid`
  preservado, `MuralSection` com `<section aria-labelledby>` + `<h2>` (mesmos
  textos/ids de heading) e grid responsivo `sm:grid-cols-2 xl:grid-cols-3`,
  post-its por tipo conforme REQ-034, FALHOU em `bg-rose-200` + Badge
  destructive + motivo persistido com fallback "Execução não concluída" (V-02
  atendida), texto fixo `slate-900/700` (lição R-01 da revisão anterior
  aplicada).

A implementação é funcionalmente aderente à specification e ao plano
(Alternativa A, 5 passos). As ressalvas V-01, V-02, V-03, V-05 e V-07 estão
tratadas com evidência verificável. **Há, porém, um problema obrigatório
(R-01): os marcadores SDD dos AC-047/049/050/051 não são reconhecidos pelo
validador canônico** (`check_traceability.py`), o gate `traceability` já está
`completed` no run e a evidência de teste (§5) afirma que V-09 foi tratada —
a afirmação não se sustenta integralmente (falta também a parte de backend de
V-09). Além disso, a reescrita removeu os marcadores SDD das features
anteriores no mesmo arquivo (R-02).

**Veredito: APROVADO COM RESSALVAS** — R-01 (REQUIRED) deve ser corrigido
antes da aprovação humana do gate `codeReview`; a correção é documental/
rastreabilidade (não funcional) e de baixo esforço.

## 2. Cobertura da Specification

| Requisito | Verificação na fonte | Status |
|---|---|---|
| REQ-033 — Dashboard como mural | `dashboard-view.tsx`: saudação como post-it de destaque maior no topo (L69-83, `max-w-2xl`, `text-xl/2xl`); seções como grupos rotulados (`MuralSection` L319-359, `<section aria-labelledby>` + `<h2 id>`); paleta `*-200` (L381-386), rotações determinísticas -2/1.5/-1/2° (≤ 2°), `shadow-sm`, fita `aria-hidden`, `hover:rotate-0`; grupos vazios permanecem com rótulo e mensagem discreta (L350-351); página rolável, sem abas | PASS |
| REQ-034 — Conteúdo por tipo | Atividade: resumo + `kind • status • created_at` (L103-109); tarefa: título + Badge de prioridade + status/prazo (L127-138); notificação: mensagem + `created_at` (L156-161); agente: nome + Badge `run_status` (mesmo contexto anterior — não havia link antes); execução: `schedule_title`, resumo com `break-words` (sem truncamento — decisão do PO), `finished_at`, clique → `/schedules` (L208-242) | PASS |
| REQ-035 — FALHOU destacada | `repository.py` L172-183: `IN ('CONCLUIDA','FALHOU')`, `r.status`/`r.error` no SELECT, ordem/limite inalterados; CANCELADA e pendentes fora (filtro por status + `finished_at IS NOT NULL`); DTO aditivo `status`/`error`; front: `bg-rose-200` + Badge "FALHOU" + `run.error ?? "Execução não concluída"` (L202-239); teste com FALHOU mais recente entra no limite 5 | PASS |
| RNF-009 — Aditividade e acesso | Diff sem alteração de auth (endpoint e `AuthMiddleware` intocados; apenas mapeamento no router); campos existentes mantidos no DTO (`id`…`summary`) com `status`/`error` adicionados; `service.py` inalterado → falha na consulta ainda retorna `[]` sem derrubar o mural (degradação graciosa de AC-051 preservada; grupo fica com estado vazio rotulado); zod v4 remove chaves desconhecidas → consumidores antigos não quebram | PASS (ver R-03 para V-04) |
| RNF-010 — Acessibilidade | Texto fixo `text-slate-900/700` em todos os post-its (independente do tema); `<button>` somente quando clicável (L284-302, V-06); `data-testid="recent-schedule-run"` no botão; `motion-reduce:transition-none motion-reduce:hover:rotate-0` (L277); headings semânticos preservados (`h1` saudação, `h2` por seção com `aria-labelledby`); contraste medido e recalculado nesta revisão (≥ 7,34:1) | PASS |
| AC-047 — Mural completo sob rótulos | Implementado (REQ-033); e2e `dashboard-five-elements` verde (headings por nome + `dashboard-greeting` preservados); verificação manual registrada | PASS |
| AC-048 — FALHOU integrada às 5 mais recentes | Query (ordem/limite inalterados) + teste `test_recent_schedule_runs_order_limit_and_coalesce` (FALHOU 0 min no topo com `status`/`error`) + verificação manual na stack | PASS |
| AC-049 — Clique → `/schedules` | `PostIt onClick={() => router.push("/schedules")}` com `testId="recent-schedule-run"` (L208-212); e2e 21/21 (aceito) | PASS |
| AC-050 — Tema escuro legível | Fundos e texto são classes fixas (tema-independentes); medição §4 de `testing-evidence.md` (7,34–14,33:1) incluindo `rose-200`; recálculo independente nesta revisão confirma (ver §5) | PASS |
| AC-051 — Degradação graciosa | `service.py` fora do diff: `_recent_schedule_runs` captura exceção e retorna `[]`; teste `test_service_degrades_gracefully_on_repository_failure` existente (316/316 aceito); front renderiza grupo vazio rotulado | PASS |
| Sem escopo extra | Diff restrito a 6 arquivos; sem novas rotas/telas, sem mudança de auth, sem fonte nova, sem edição de post-its; abas/colapso (Alternativa B) não implementados | PASS |

### Tratamento das ressalvas da validação do plano

| Ressalva | Tratamento verificado | Status |
|---|---|---|
| V-01 (status da spec / QO-014) | `specification.md` L4: "Status: aprovada (gate specification, Tiago Ventura, 2026-12-09)"; §7 L146: QO-014 com "**Respondida:** sem objeção registrada na aprovação da spec e do plano (2026-12-09); ordem atual mantida" | PASS |
| V-02 (fallback do resumo de falha) | `r.error` no SELECT/dataclass/DTO/zod; front usa motivo persistido com fallback "Execução não concluída" (L235-236); teste semeia `error="gateway indisponível"` e assera `runs[0].error`; verificação manual registra "motivo do gateway" | PASS |
| V-03 (horário em atividade/notificação) | Atividade: `formatDateTime(activity.created_at)` (L108); notificação: `formatDateTime(notification.created_at)` (L160); formatador reutilizado, sem mudança de backend | PASS |
| V-04 (`status` obrigatório no zod) | **Não tratada nem documentada**: `status: z.string()` obrigatório sem `.default("")` e sem registro da decisão (deploy atômico). Não bloqueante; ver R-03 | PARCIAL |
| V-05 (teste reescrito) | Semente e asserções conforme detalhamento do plano: FALHOU (0 min, com erro) mais recente, CANCELADA fora (inclusive `limit=10` → 8 itens), 2 itens sem resumo, ordem decrescente, limite 5 | PASS |
| V-06 (`<button>` só quando clicável) | `PostIt` renderiza `<button>` apenas com `onClick` definido; caso contrário `<div>` não focável (L284-302) | PASS |
| V-07 (medição de contraste) | Tabela §4 de `testing-evidence.md` com os 5 fundos × 2 tons de texto, incluindo `rose-200`; recálculo independente confirma (ver §5) | PASS |
| V-09 (marcadores SDD backend/teste) | **Parcial**: frontend tem marcador, mas a linha dos ACs não é parseada pelo validador (R-01); backend sem marcadores novos; teste de degradação não estendido com AC-051/RNF-009 como recomendado | NÃO ATENDIDO integralmente — R-01 |

## 3. Problemas Críticos / Achados

| # | Achado | Classificação | Evidência |
|---|---|---|---|
| R-01 | **Marcadores SDD de AC-047/049/050/051 não reconhecidos pelo validador canônico; V-09 tratada apenas parcialmente.** O marcador de `dashboard-view.tsx` (L29-30) coloca os ACs em linha de continuação de comentário de bloco (` * AC-047, …`); o regex `MARKER_RE` de `check_traceability.py` exige `[\s,]+` antes de cada ID e para em `RNF-010` — os ACs na continuação não são capturados. Execução própria do validador nesta revisão (`check_traceability.py <spec> app/back app/front`) reporta: "erro: AC-047 sem marcador", "AC-049 sem marcador", "AC-050 sem marcador", "AC-051 sem marcador" (e "REQ-029 sem marcador", ver R-02). O lifecycle exige marcador válido de todo `REQ-###`/`AC-###` antes do gate `traceability`, que está `completed` no run; `testing-evidence.md` §5 afirma V-09 tratada via marcadores do componente — a afirmação não se sustenta para os ACs. Além disso, V-09 também recomendava marcadores nos arquivos de backend (ex.: `# SDD: REQ-035, RNF-009, AC-048` em `repository.py`/`dto/models.py`/`router.py`) e a extensão do teste de degradação com `AC-051`/`RNF-009`; nenhum dos dois foi feito (o teste mantém apenas `# SDD: RNF-007, AC-043`). **Correção sugerida (não aplicada — revisão não altera código):** reescrever o marcador em linha única ou um marcador por ID (formato que o validador reconheça), adicionar os marcadores de backend e estender o marcador do teste de degradação; reexecutar o validador e registrar a saída na evidência | REQUIRED | `dashboard-view.tsx` L29-30; saída de `check_traceability.py` desta revisão; `sdd/core/lifecycle.md` §"Marcadores de Rastreabilidade"; `test_dashboard_api.py` L237; `plan-validation.md` V-09; run `stages.traceability = completed` |
| R-02 | **A reescrita removeu os marcadores SDD das features anteriores no mesmo arquivo.** `dashboard-view.tsx` em HEAD (L173-176) carregava `SDD: REQ-028, REQ-029` (dashboard-ultima-execucao) e `SDD: REQ-030, REQ-031, REQ-032, RNF-008, AC-044, AC-045, AC-046` (dashboard-execucoes-postits); a versão nova só enumera IDs desta feature. Consequência verificada: `REQ-029` não possui mais marcador em nenhum arquivo do repositório (grep em `app/`), embora a specification desta feature o referencie no corpo de REQ-034 ("clique … /schedules (REQ-029)"); os gates de rastreabilidade das specs anteriores foram concluídos com esses marcadores no código, e a remoção enfraquece a auditabilidade delas (reexecutar o validador contra as specs anteriores agora reportaria IDs sem marcador) | RISK | `git show HEAD:app/front/src/features/dashboard/dashboard-view.tsx` L173-176 vs. arquivo atual L23-33; saída do validador ("REQ-029 sem marcador"); `specification.md` L59-61 |
| R-03 | **V-04 sem decisão registrada.** `status: z.string()` é obrigatório no zod (`dashboard.api.ts` L50). Com deploy atômico (stack Docker única) o risco é baixo, mas um frontend mais novo que o backend (rollout parcial/rollback seletivo) faria o parse do dashboard inteiro falhar — erro de página inteira em vez do grupo vazio. A ressalva V-04 recomendava `.default("")` com fallback visual ou registro explícito da decisão; nenhum dos dois foi feito. Sugestão: registrar a decisão no plano/evidência ou tolerar o campo | SUGGESTION | `dashboard.api.ts` L50; `plan-validation.md` V-04 |
| R-04 | **Fallback de `error` só cobre `null`.** `run.error ?? "Execução não concluída"` (L236) não dispara para `error` string vazia persistida (o zod aceita `""` como string). Caso improvável (o runner persiste a mensagem da exceção), mas o resumo ficaria em branco. Sugestão: `||` ou checagem de trim. Nota cosmética adjacente: docstrings de `service.py` ("Últimas execuções concluídas") e da classe `TestRecentScheduleRuns` ("concluídas") ficaram levemente desatualizadas após a inclusão de FALHOU | SUGGESTION | `dashboard-view.tsx` L236; `dashboard.api.ts` L51; `service.py` L65-68; `test_dashboard_api.py` L127 |
| R-05 | **Medição de contraste não cobre os badges sobre os post-its.** A evidência §4 mede `slate-900/700` sobre os cinco fundos `*-200`. Os badges dentro dos post-its (`destructive` "FALHOU", `secondary` prioridade, `info` run_status) usam tokens temáticos do componente padrão (próprios fundo/texto), não medidos nesta entrega. Como são componentes estabelecidos no app (já presentes antes desta feature), o risco é baixo; registrar na próxima rodada de medição | SUGGESTION | `testing-evidence.md` §4; `badge.tsx` (variants); `dashboard-view.tsx` L130-134, L185, L229-232 |

Nenhum achado é BLOCKER. R-01 é obrigatório (viola regra de rastreabilidade do
lifecycle com gate já concluído e evidência que afirma o contrário); R-02 deve
ser corrigida no mesmo passo (mesmo arquivo/bloco de marcadores).

## 4. Verificação contra os Standards

| Standard/Seção | Evidência | Resultado | Pendência |
|---|---|---|---|
| `quality/code-review.md` — marcadores SDD apontam para IDs da specification | `check_traceability.py` executado nesta revisão: AC-047/049/050/051 sem marcador reconhecido; backend sem marcadores novos | parcial | R-01 |
| `lifecycle.md` — Marcadores de Rastreabilidade (todo REQ/AC com marcador antes do gate `traceability`) | Execução do validador acima; gate `traceability` já `completed` | não atende | R-01 |
| `quality/code-review.md` — checklist arquitetural / DoD (`definition-of-done.md`) | Camadas respeitadas (router→service→repository→dto, sem escrita no service; DTOs de saída; DTOs novos sem quebra); diff restrito ao escopo; sem dependências novas | atende | — |
| `frontend/nextjs-typescript.md` §11 — acessibilidade (4,5:1, foco, HTML semântico) | Texto fixo sobre pastéis (medido 7,34–14,33:1, recálculo próprio confirma); `<button>` semântico só quando clicável; `aria-hidden` decorativo; `motion-reduce` honrado; headings preservados | atende | R-05 (badges, menor) |
| `frontend/nextjs-typescript.md` §4.2/§5 — nomenclatura/TypeScript | `PostItProps` tipado, sem `any`; `POST_IT_STYLES` com `as const`; componentes locais no diretório da feature (sem componente compartilhado novo — fora do escopo do plano) | atende | — |
| `backend/python-coding-standards.md` — camadas por feature | Alterações restritas a `features/dashboard` (repository/dto/router); query com `LIMIT` parametrizado e literais de status no texto da query (mesmo padrão anterior, sem injeção) | atende | — |

## 5. Testes

- **Backend:** `TestRecentScheduleRuns` reescrito conforme V-05 — semente
  verificada linha a linha contra as asserções (6 CONCLUIDA de 1–6 min + 1
  sem result de 60 min + FALHOU 0 min com erro + CANCELADA 2 min): limite 5
  com FALHOU no topo, ordem decrescente, CANCELADA fora em `limit=5` e
  `limit=10` (8 itens), COALESCE com 2 itens sem resumo. Contrato estrutural
  (`test_dashboard_five_elements`) mantém as chaves de topo e
  `recent_schedule_runs == []` (o teste não semeia execuções — os campos
  `status`/`error` em nível de item ficam exercitados pelo teste de
  repositório, como anotado na V-05). Degradação graciosa coberta pelo teste
  existente (service intocado). Suíte 316/316 aceita como evidência.
- **Frontend:** e2e 21/21 aceito; o `dashboard-five-elements` é a regressão
  das restrições mapeadas (headings por nome + `dashboard-greeting`), e o
  e2e de schedules não referencia o dashboard (verificado por grep).
  Verificação manual na stack registrada (FALHOU no topo da API, mural,
  degradação).
- **Contraste (recálculo independente desta revisão):** fórmula WCAG 2.1
  (luminância relativa sRGB) sobre os valores da paleta: `slate-900`/
  `slate-700` sobre `amber-200` = 14,33/8,32:1; sobre `sky-200` = 13,45/7,80:1;
  sobre `rose-200` = 12,65/7,34:1 — coincidência com a tabela de
  `testing-evidence.md` §4 (incluindo rose-200, exigência de V-07). Margens
  amplamente acima de 4,5:1; como fundos e texto são classes fixas, o
  resultado vale para ambos os temas. Nota: o projeto usa Tailwind 4.3.3
  (paleta oklch); pequenas variações de paleta não alteram a conclusão AA.
- **Lacuna de cobertura:** nenhum teste automatizado cobre os ACs visuais
  (aceitável para refinamento visual, conforme prática dos runs anteriores e
  `plan-validation.md` §4); a validação de marcadores (R-01) é a verificação
  própria desta revisão que exige correção.

## 6. Segurança e Operação

Sem novas superfícies: autenticação/autorização intocadas (diff sem `main.py`,
middlewares ou auth); sem dados pessoais novos; o campo `error` exposto no
contrato e na tela contém a mensagem persistida da falha de agendamento —
exibição intencional aprovada em REQ-035, em aplicação local-first
single-user. Operacional: deploy atômico; rollback trivial (reverter os 6
arquivos); sem migração de banco (colunas `status`/`error` já existem em
`schedule_runs`). Observabilidade: log de exceção na degradação mantido sem
alteração. Nenhum problema de segurança relevante encontrado.

## 7. Conclusão

**Veredito: APROVADO COM RESSALVAS.**

A implementação é aderente à specification e ao plano: REQ-033/034/035,
RNF-009/010 e AC-047..051 verificados na fonte, SQL correto (FALHOU entra,
CANCELADA/pendentes fora, ordem/limite inalterados), contrato aditivo,
degradação graciosa preservada (`service.py` intocado), headings/testids do
e2e preservados e as ressalvas V-01/V-02/V-03/V-05/V-06/V-07 tratadas com
evidência verificável (contraste inclusive recalculado independentemente).

O desfecho depende da correção de **R-01 (REQUIRED)** — marcadores SDD dos
AC-047/049/050/051 reconhecidos pelo validador, marcadores de backend e
teste de degradação de V-09 — antes da aprovação humana do gate `codeReview`;
R-02 (marcadores das features anteriores) deve ser corrigida no mesmo passo.
R-03..R-05 são sugestões não bloqueantes.

A aprovação do gate `codeReview` continua sendo decisão humana registrada no
run; este relatório não a registra nem aprova PR.

## 8. Histórico

| Data | Alteração | Autor |
|------|-----------|-------|
| 2026-12-09 | Revisão independente inicial; veredito APROVADO COM RESSALVAS (R-01 REQUIRED; R-02 RISK; R-03..R-05 SUGGESTION) | Agente SDD (sdd-review) |
| 2026-12-09 | R-01 CORRIGIDO: marcadores SDD em linha única no front (REQ-033/034/035, RNF-009/010, AC-047..051); adicionados no backend (repository `# SDD: REQ-028, REQ-035, AC-042, AC-048`; DTO `# SDD: REQ-028, REQ-035, RNF-009`) e no teste de degradação (`AC-051`). `check_traceability.py` confirma todos os IDs mapeados; pytest/ruff/mypy/lint/tsc revalidados | Agente SDD (pós-revisão) |
| 2026-12-09 | R-02 CORRIGIDO: marcadores das features anteriores (REQ-028/029/030/031/032, RNF-008, AC-044/045/046) preservados no cabeçalho de `dashboard-view.tsx` — REQ-029 volta a ter marcador no repositório | Agente SDD (pós-revisão) |
| 2026-12-09 | R-03..R-05 (SUGGESTION) sem ação nesta entrega: V-04 registrada como decisão (campo `status` obrigatório no zod — aderente ao contrato testado); fallback de string vazia e medição de badges ficam para evolução futura se o PO notar | Agente SDD (pós-revisão) |
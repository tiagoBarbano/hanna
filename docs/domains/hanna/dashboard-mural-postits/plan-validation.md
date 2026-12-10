# Plan Validation — Dashboard orientado a post-its (mural completo)

- **Run:** `dashboard-mural-postits`
- **Etapa:** planValidation
- **Data:** 2026-12-09
- **Validador:** Agente SDD (sdd-validation)
- **Pré-condição verificada:** run registra `specification`, `analysis` e
  `implementationPlan` como `approved` (Tiago Ventura, 2026-12-09) e
  `planValidation` como `not_started` (`docs/plan/sdd-runs/dashboard-mural-postits.json`).
- **Artefatos validados:**
  - Specification: `docs/domains/hanna/dashboard-mural-postits/specification.md`
    (REQ-033/034/035, RNF-009/010, AC-047..051)
  - Analysis: `docs/domains/hanna/dashboard-mural-postits/analysis.md`
  - Implementation Plan: `docs/domains/hanna/dashboard-mural-postits/implementation-plan.md`
    (Alternativa A — `PostIt` local + grupos rotulados, 5 passos)

## 1. Veredito

**APROVADO COM RESSALVAS**

O plano (Alternativa A) cobre integralmente REQ-033, RNF-009 e AC-047..049,
e cobre REQ-034/REQ-035/RNF-010/AC-050/AC-051 com duas lacunas de detalhe
comportamental a resolver durante a implementação (V-02: fallback do resumo de
falha de REQ-035; V-03: horário nos post-its de atividade/notificação de
REQ-034). As premissas de código foram verificadas diretamente no
repositório e estão corretas (consulta SQL atual, DTOs, zod v4 com strip
padrão, dependências do e2e, precedente visual da feature anterior, comandos
de validação existentes). O escopo não excede a specification (abas/colapso,
novas rotas, mudança de autenticação e fonte nova ficam fora do plano). As
ressalvas (V-01..V-09) não bloqueiam o início da implementação, mas V-02 e
V-03 devem ser resolvidas e registradas antes do gate `codeReview`, e V-05
(degradação dos testes existentes de `TestRecentScheduleRuns`) é condição
necessária para o gate `testing`.

## 2. Cobertura de requisitos (spec → plano)

| Requisito | Onde o plano cobre | Status |
|---|---|---|
| REQ-033 — Dashboard como mural (saudação post-it de destaque; seções como grupos rotulados; linguagem visual post-it; grupo visível com estado vazio; rolagem natural sem abas) | Passo 5 (PostIt local, saudação destaque com `dashboard-greeting` preservado, `<section>` + heading por seção, estados vazio com rótulo); §4 rejeita abas (Alternativa B) | PASS |
| REQ-034 — Conteúdo dos post-its por tipo | Passo 5 "post-its por tipo conforme REQ-034" (mapeadores por tipo, `break-words` no resumo de execução) | PARTIAL — V-02 (fallback de resumo de falha) e V-03 (horário de atividade/notificação não hoje exibido) |
| REQ-035 — FALHOU integrada ao mural (`IN ('CONCLUIDA','FALHOU')`, limite 5, campo aditivo `status`, paleta de alerta, CANCELADA/pendentes fora) | Passo 1 (repository), Passo 2 (DTO/router), Passo 5 (paleta de alerta + status visível), Passo 3 (testes) | PARTIAL — V-02 (o plano não cobre "mensagem/erro já persistidos ou texto padrão 'Execução não concluída'") |
| RNF-009 — Aditividade e acesso | Passo 2 (`status` aditivo no DTO, sem remoção de campos); sem mudança de autenticação; `service.py` intocado (degradação graciosa mantida) | PASS — com recomendação V-04 (tolerância do zod) |
| RNF-010 — Acessibilidade e legibilidade | Passo 5: texto fixo `text-slate-900`/`text-slate-700` (lição R-01 anterior, já aplicada no código), `motion-reduce:*`, headings e `data-testid` preservados | PARTIAL — V-06 (PostIt com `onClick?`: só renderizar `<button>` quando clicável) e V-07 (medição WCAG explícita) |
| AC-047 — Mural completo sob rótulos, página rolável | Passo 5 + verificação manual (§3) | PASS |
| AC-048 — FALHOU como post-it de alerta integrado às 5 mais recentes | Passo 1 (ordem/limite inalterados, FALHOU entra), Passo 2 (status), Passo 3 (teste FALHOU com `status == "FALHOU"`), Passo 5 (alerta) | PASS |
| AC-049 — Clique em execução navega para `/schedules` | Passo 5 (`data-testid="recent-schedule-run"` e `router.push("/schedules")` preservados) + verificação manual | PASS |
| AC-050 — Tema escuro legível (AA medido), página não quebra | Passo 5 (texto fixo em ambos os temas) + §3 (verificação manual tema claro e escuro) + análise §4 (medição WCAG na evidência) | PASS (evidência condicionada a V-07) |
| AC-051 — Degradação graciosa (falha na consulta não derruba o mural; grupo vazio) | Análise §3 (`service.py` sem mudança — degradação existente atende); Passo 5 (grupo com rótulo e mensagem discreta); teste backend de degradação já existente | PASS — V-09 (marcadores SDD do teste existentes referem-se à spec anterior) |
| Sem escopo extra | §4: abas/colapso (Alternativa B), componente compartilhado novo fora do feature dir, mudança de autenticação e novas rotas excluídos; §6 da spec reitera | PASS |

AC-047..051: todos os cinco critérios têm cobertura no plano (tabela acima).

## 3. Verificação das premissas de código

Verificações feitas diretamente no repositório (2026-12-09):

1. **Consulta atual (`repository.py` L161-191):** `recent_schedule_runs` usa
   `WHERE r.status = 'CONCLUIDA' AND r.finished_at IS NOT NULL ORDER BY
   r.finished_at DESC, r.id DESC LIMIT $1` — exatamente como descrito na
   análise §1 (a citação "L171-177" corresponde ao texto da query). A
   dataclass `DashboardScheduleRun` não tem `status`. A mudança proposta
   (`IN ('CONCLUIDA', 'FALHOU')` + `r.status` no SELECT, ordenação/limite
   inalterados) é mínima e viável. **Confirmado.**
2. **DTO/router (`dto/models.py`, `router.py`):** `DashboardScheduleRunResponse`
   não tem `status`; o router mapeia seis campos e precisa mapear o sétimo.
   `dto/__init__.py` já exporta o modelo (nenhuma mudança de export necessária
   além do campo). **Confirmado.**
3. **Degradação graciosa (`service.py` L64-74):** `_recent_schedule_runs`
   captura exceção, loga e retorna `[]` — AC-051/RNF-007 atendidos sem
   mudança; o plano está correto ao não tocar o service. **Confirmado.**
4. **Contrato frontend (`dashboard.api.ts`):** `dashboardScheduleRunSchema`
   sem `status`; `recent_schedule_runs` usa `.default([])` com comentário
   "tolerante a back sem o campo". Zod é `^4.6.7` (`package.json`): `z.object`
   **remove chaves desconhecidas por padrão**, logo consumidores antigos
   (frontend sem `status`) não quebram com o campo novo (RNF-009). **Confirmado.**
5. **Restrições de e2e (`tests/e2e/dashboard/dashboard-five-elements.spec.ts`):**
   depende de `data-testid="dashboard-greeting"` visível e sem "Carregando…" e
   de quatro headings por nome ("Atividades em andamento", "Tarefas
   prioritárias", "Notificações", "Agentes ativos"); não assestra classes nem
   estrutura dos itens. O plano preserva todos (incluindo o heading "Últimas
   execuções", que o e2e não checa mas a spec mantém). **Confirmado.**
6. **Precedente visual da feature anterior (`dashboard-view.tsx` L184-251):**
   `POST_IT_STYLES` com paleta `*-200` (amber/pink/sky/emerald), rotações
   determinísticas ≤ 2° (`i % 4`), fita adesiva `aria-hidden`, texto fixo
   `text-slate-900`/`text-slate-700` (correção R-01 da revisão independente,
   contraste re-medido 7,49–14,33:1 conforme histórico da revisão) e
   variantes `motion-reduce:*`. O plano reaproveita exatamente essa
   linguagem. **Confirmado.**
7. **Onde o erro de falha é persistido (`migrations/versions/sql/V011__schedules.sql`,
   `schedules/runner.py` L101-103 e L162-169):** `schedule_runs` tem colunas
   `result JSONB` e `error TEXT` separadas; `_fail` marca `FALHOU` passando
   `error=...` sem `result` (que fica NULL). A query do dashboard lê apenas
   `COALESCE(r.result->>'summary', '')` — portanto, para FALHOU, `summary`
   será `""`. Este é o fato que sustenta o achado V-02. **Confirmado.**
8. **Testes existentes que quebram com a mudança
   (`tests/integration/test_dashboard_api.py`, `TestRecentScheduleRuns`):**
   `test_recent_schedule_runs_order_limit_and_coalesce` semeia FALHOU com
   `minutes_ago=0` (a mais recente) com o comentário "não deve aparecer —
   QO-012" e asserta `runs[0].summary == "resumo 1"` e, com `limit=10`,
   `len(no_summary) == 1`. Com FALHOU passando a entrar no resultado, a mais
   recente passa a ser a falha (summary `""`) e os itens sem resumo passam a
   ser dois (FALHOU + a CONCLUIDA de 60 min) — **ambas asserções quebram**.
   Não há caso CANCELADA semeado hoje. O Passo 3 do plano cobre a atualização
   da classe, mas a explicitação está detalhada em V-05. **Confirmado.**
9. **Consumidores limitados:** no backend, `DashboardScheduleRun` é usado só
   em `repository.py`, `service.py`, `dto/` e `router.py` (grep); no frontend,
   `recent_schedule_runs` só em `dashboard.api.ts` e `dashboard-view.tsx`.
   Nenhum outro consumidor é afetado pela adição do campo. **Confirmado.**
10. **Comandos de validação existem:** frontend possui `lint`, `build`,
    `e2e` e `typecheck` (`package.json` scripts); backend possui pytest
    (`testpaths = ["tests"]`) com ruff e mypy em dev-dependencies
    (`pyproject.toml`). Os comandos do §3 do plano são executáveis.
    **Confirmado.**

## 4. Validação proposta (suficiência)

- **Backend:** pytest (suíte completa, inclui `TestRecentScheduleRuns` e o
  contrato estrutural) + ruff + mypy — adequado para a mudança SQL/DTO.
- **Frontend:** `npm run lint`, `npx tsc --noEmit`, `npm run build`,
  `npm run e2e` com destaque em `dashboard-five-elements` — adequado; o e2e
  existente é a regressão barata das restrições mapeadas.
- **Manual:** stack Docker reconstruída; mural completo, falha destacada,
  tema claro e escuro, telas pequenas — cobre AC-047..051, que são em sua
  maioria visuais/interativos, sem precedente de automação para ACs visuais
  (conforme práticas dos runs anteriores).
- **Lacunas pontuais:** (a) a medição de contraste (RNF-010/AC-050) deve ser
  explícita na evidência, incluindo o post-it de alerta `bg-rose-200` e o
  tema escuro — ver V-07; (b) o plano não menciona a atualização das
  asserções quebradas de `TestRecentScheduleRuns` em detalhe — ver V-05.

## 5. Achados

| ID | Severidade | Achado | Recomendação |
|----|------------|--------|--------------|
| V-01 | Menor | A specification ainda consta "Status: rascunho para aprovação do Product Owner" (cabeçalho), embora o run registre `specification` como `approved` (Tiago Ventura, 2026-12-09). Além disso, QO-014 (ordem dos grupos) permanece em aberto sem resposta formal registrada, embora a análise proponha manter a ordem atual "sem objeção do PO na aprovação da spec". Mesma divergência artefato × run já tratada nos runs anteriores (V-01 de `dashboard-execucoes-postits`; R-02). | Atualizar a linha de status da specification e registrar formalmente a resolução de QO-014 (proposta adotada) em §7, como feito com QO-013 no run anterior. |
| V-02 | Média | **REQ-035 — fallback do resumo de falha não coberto pelo plano.** A spec exige: "resumo de falha usa a mensagem/erro já persistidos ou o texto padrão 'Execução não concluída'". Verificado no código: FALHOU persiste o erro na coluna `error` (`result` fica NULL — `runner._fail` → `finish_run(status="FALHOU", error=...)`), e a query lê apenas `result->>'summary'` com COALESCE vazio. Os Passos 1 e 5 não mencionam `r.error` nem o texto padrão; implementado literalmente, o post-it de falha exibiria o fallback atual "Resumo indisponível", em divergência com a spec. | Decidir e registrar antes de `codeReview`: (a) estender o SELECT com `r.error` e encadear COALESCE (`result->>'summary'` → `error` → texto padrão), ou (b) fallback no front para `status === "FALHOU"` com resumo vazio exibindo "Execução não concluída". Cobrir com teste (Passo 3) na opção escolhida. |
| V-03 | Menor | **REQ-034 — horário nos post-its de atividade e notificação.** A spec lista para Atividade "tipo/kind, resumo, status e horário" e para Notificação "mensagem e horário"; hoje a UI não exibe horário para nenhum dos dois (ver `dashboard-view.tsx` L87-104 e L140-147). O Passo 5 diz "conteúdo já exibido hoje é reaproveitado", sem explicitar a inclusão do horário (o dado `created_at` já existe nos dois contratos, sem mudança de backend). | Explicitar no plano (ou registrar na implementação) a inclusão do horário em atividade e notificação, reutilizando `created_at` e o formatador `formatDateTime` já existente. |
| V-04 | Menor | **RNF-009 — zod `status: z.string()` obrigatório vs. conveniência de tolerância.** O Passo 4 torna `status` obrigatório no schema. Rigorosamente, RNF-009 só exige que consumidores antigos continuem funcionando — satisfeito (zod v4 remove chaves desconhecidas; verificação §3 item 4) — e o deploy é atômico (stack Docker única). Porém a conveniência estabelecida neste contrato é tolerância (`recent_schedule_runs: ....default([])` com comentário "tolerante a back sem o campo"), e um `status` obrigatório quebraria o parse total do dashboard (não só o item) em cenários de frontend mais novo que o backend (rollout parcial ou rollback seletivo). | Recomendação (não bloqueante): usar `status: z.string().default("")` com fallback visual para status vazio, ou registrar explicitamente a decisão de exigir o campo justificando o deploy atômico. |
| V-05 | Menor | **Testes existentes de `TestRecentScheduleRuns` quebram com FALHOU no limite 5.** Com a mudança, a FALHOU semeada em `minutes_ago=0` passa a ser a mais recente: `runs[0].summary == "resumo 1"` falha (runs[0] passa a ser a falha, summary `""`) e `len(no_summary) == 1` com `limit=10` falha (passa a ser 2). Além disso, não há caso CANCELADA semeado hoje ("CANCELADA continua fora" do Passo 3 implica novo caso). O Passo 3 cobre a atualização da classe, mas sem explicitar essas duas asserções. Obs.: `test_dashboard_five_elements` está em outra classe e assera chaves de topo nível + `recent_schedule_runs == []` — a adição de campo em nível de item não altera essas asserções; o `status` em nível de item só fica exercitado se o teste semear execuções. | No Passo 3 (ou na implementação), reescrever as asserções considerando FALHOU mais recente no topo (esperar `status == "FALHOU"` e summary da falha conforme V-02), ajustar a contagem de itens sem resumo e adicionar um caso CANCELADA fora do resultado. |
| V-06 | Menor | **RNF-010 — PostIt com `onClick?` opcional.** O plano propõe `PostIt` com `onClick?` para os seis consumidores. Post-its puramente informativos (notificação, agente, atividade) não devem ser `<button>` focável sem ação (anti-padrão de acessibilidade — foco preso em elemento sem comportamento); apenas post-its clicáveis (execução) devem ser `<button>`/`<a>` focáveis com `data-testid`. | Especificar no Passo 5 (ou na implementação): renderizar `<button>` somente quando `onClick` estiver presente; caso contrário, elemento não focável (ex.: `<div>`/`<li>`). |
| V-07 | Menor | **Validação — medição de contraste deve ser evidência explícita.** RNF-010/AC-050 exigem contraste AA medido em tema claro e escuro; a lição R-01/V-02 do run anterior mostra que verificação manual sem medição deixa falhar exatamente o tema escuro. O §3 do plano menciona "tema claro e escuro" apenas como verificação manual; a medição WCAG aparece só na análise (§4). Estimativa calculada nesta validação (fórmula WCAG sRGB, a confirmar por medição na stack): `text-slate-900` ≈ 12,7:1 e `text-slate-700` ≈ 7,3:1 sobre `bg-rose-200` — ambos ≥ 4,5:1; sobre os `*-200` existentes a medição anterior foi 7,49–14,33:1. | Na etapa `testing`, registrar medição de contraste (ferramenta ou cálculo documentado) para os pastéis da paleta e para o post-it de alerta, nos dois temas, como evidência dos AC-050 e RNF-010. |
| V-08 | Informativo | **Governança do run.** O histórico do run mostra `implementationPlan` transitando `in_progress → approved` sem o evento `awaiting_approval` (diferente de `specification` e `analysis`, que registraram o passo). A aprovação humana com evidência está registrada; a observação é apenas de alinhamento de processo com o lifecycle (Etapa 2). | Sem ação para esta validação (não registrei gates). Manter o padrão `request` → confirmação humana → `gate` nos próximos ciclos. |
| V-09 | Menor | **Rastreabilidade SDD dos passos de backend.** O Passo 5 menciona "marcadores `SDD:` com IDs enumerados" apenas no frontend; os Passos 1-3 (backend) não mencionam marcadores. Além disso, o teste de degradação existente está marcado com IDs da spec anterior (RNF-007/AC-043 de `dashboard-ultima-execucao`); para o gate `traceability` desta spec, `REQ-035`/`RNF-009`/`AC-048`/`AC-051` precisam de marcadores nesta feature. Lembrete da lição V-05 do run anterior: enumerar IDs explicitamente (intervalos como "AC-047..051" não são reconhecidos por `check_traceability.py`). | Incluir marcadores SDD nos arquivos de backend (ex.: `# SDD: REQ-035, RNF-009, AC-048`) e estender os marcadores do teste de degradação para incluir `AC-051`/`RNF-009` desta spec, enumerando os IDs. |

Nenhum achado é bloqueante: nenhum altera a viabilidade da Alternativa A nem
introduz risco funcional/não funcional não mitigado. V-02 e V-03 devem ser
resolvidos e registrados antes do gate `codeReview`; V-05 é condição para o
gate `testing`.

## 6. Tabela de validação

| Item | Esperado | Evidência | Status |
|---|---|---|---|
| Plano cobre todos os REQ/RNF/AC (incluindo AC-047..051) sem escopo extra | Cobertura integral | Seção 2 deste relatório | PARTIAL (V-02, V-03 — lacunas de detalhe em REQ-034/035) |
| Premissas de código corretas (SQL atual, DTO, zod, e2e, precedente visual) | Correspondência com o repositório | Seção 3 (itens 1-10) | PASS |
| Aditividade do contrato (RNF-009): campo `status` não quebra consumidores | Zod v4 strip padrão; consumidores limitados à feature | Seção 3, itens 4 e 9; V-04 | PASS (com recomendação V-04) |
| Acessibilidade/contraste (RNF-010): texto fixo sobre pastel em ambos os temas; prefers-reduced-motion | AA medido; motion-reduce honrado | Passo 5 do plano + análise §4; V-06/V-07 | PARTIAL (V-06, V-07) |
| Degradação graciosa (AC-051) preservada | Service intocado; grupo vazio com rótulo | Seção 3, item 3; Passo 5; teste existente | PASS |
| Plano cobre atualização dos testes existentes (FALHOU entra no limite 5) | Asserções de `TestRecentScheduleRuns` reescritas; CANCELADA fora | Seção 3, item 8; Passo 3 | PASS (com explicitação V-05) |
| Validação proposta suficiente | Suítes + e2e + manual com evidência de contraste | Seção 4; V-07 | PARTIAL (V-07) |
| Coerência artefato × run (status da spec, QO-014) | Artefatos alinhados ao run | V-01, V-08 | PARTIAL |

## 7. Histórico

| Data | Alteração | Autor |
|------|-----------|-------|
| 2026-12-09 | Validação inicial do plano (Alternativa A, 5 passos); veredito APROVADO COM RESSALVAS (V-01..V-09) | Agente SDD (sdd-validation) |
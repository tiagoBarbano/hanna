# Plan Validation — HANNA Agendamentos de Tarefas com APIs Externas

> **Domínio:** `hanna` • **Feature:** `agendamentos-tarefas`
>
> **Etapa:** Etapa 3 — Validação do plano (`sdd/core/lifecycle.md`, seção "Etapa 3 — Validação")
>
> **Artefatos comparados:**
>
> - Specification: `docs/domains/hanna/agendamentos-tarefas/specification.md` (aprovada — gate do run, aprovador Tiago Ventura, 2026-12-07)
> - Analysis: `docs/domains/hanna/agendamentos-tarefas/analysis.md` (aprovada — mapa de impactos seção 2, alternativas seção 6, questões técnicas seção 7)
> - Implementation Plan: `docs/domains/hanna/agendamentos-tarefas/implementation-plan.md` (aprovado — gate `implementationPlan`, aprovador Tiago Ventura, 2026-12-07)
> - Referências: `docs/domains/hanna/mvp/specification.md` (MVP vigente), `docs/domains/hanna/mvp/independent-review.md` (F-01/F-02), código em `app/back` e `app/front`
>
> **Run SDD:** `docs/plan/sdd-runs/hanna-agendamentos-tarefas.json`

---

## Veredito

**APROVADO COM RESSALVAS.**

O plano cobre todos os requisitos (REQ-016 a REQ-021) e regras de negócio (RN-011 a RN-014) da specification, respeita as invariantes do MVP (RN-007, RN-008, RN-009, RNF-004), avalia as alternativas técnicas 6.A–6.E da análise com trade-offs, resolve as questões técnicas da seção 7 da análise, registra riscos/limites/mitigações com responsáveis, é coerente com o estado atual do código (fatos verificados na seção 3 deste relatório) e apresenta rastreabilidade crível dos 8 ACs para testes.

Uma ressalva relevante impede o veredito integralmente aprovado: o plano inclui o endpoint de **edição** (`PATCH /schedules/{id}`) enquanto a questão **QO-007** (que lista explicitamente "editar" entre as operações a decidir) permanece **aberta** para o Product Owner — ver achado V-01. A ressalva não é bloqueante (a inclusão é reversível e foi marcada pelo próprio plano como premissa), mas exige confirmação explícita do humano no gate `planValidation` (aprovar a edição como parte do escopo ou removê-la até decisão da QO-007). Os demais achados (V-02 a V-06) são de severidade baixa/informativa e não impedem a aprovação.

Nenhuma inconsistência crítica impede a avaliação; não há recomendação de bloqueio.

---

## 1. Checklist dos critérios de validação

### 1.1 Cobertura de todos os requisitos (REQ-016 a REQ-021) — ATENDIDO

| Requisito | Cobertura no plano (evidência) |
|-----------|-------------------------------|
| REQ-016 (criação de qualquer tarefa pela interface Web) | Plano §1.1 (API + painel `/schedules`), §4.1 (`POST /schedules` autenticado), §5.1 (página e view), §7.2 (AC-027). Ver ressalva de escopo do enum `task_kind` em V-02. |
| REQ-017 (execução em horários/recorrência definidos) | Plano §2.1 (cron por agendamento — QO-001 respondida; `croniter` + `next_run_at` UTC), §1.2 passo 2 (varredura `schedules_sweep`), §7.2 (AC-027). |
| REQ-018 (acesso opcional a APIs externas com configuração explícita e divulgação) | Plano §2.2 (extensão do gateway; opt-in global + por agendamento; divulgação `ExternalDataUsed`), §3.1 (`external_provider`/`external_config`, `NULL` = sem acesso), §4.3 (`fetch_json`), §7.2 (AC-028/AC-029). |
| REQ-019 (pausar e cancelar) | Plano §1.3 (transições ATIVO→PAUSADO; ATIVO\|PAUSADO→CANCELADO), §4.1 (`POST /schedules/{id}/pause`, `POST /schedules/{id}/cancel`), §7.2 (AC-031). Retomar/excluir/duplicar ficam fora até QO-007 (premissa P5). |
| REQ-020 (estado rastreável, histórico, cancelamento quando aplicável, registro como atividade) | Plano §2.3 (tabela `schedule_runs` + `activities`), §3.1 (estados `PENDENTE/EM_ANDAMENTO/CONCLUIDA/FALHOU/CANCELADA`, `UNIQUE (schedule_id, scheduled_at)`), §4.1 (`GET /schedules/{id}/runs`, `POST /schedule-runs/{id}/cancel`), §7.2 (AC-032). |
| REQ-021 (resultados/notificações apenas in-app) | Plano §5.3 (somente `notifications` + painel/dashboard; nenhum adaptador externo), §1.2 passo 6, §7.2 (AC-033). |

### 1.2 Cobertura das regras de negócio (RN-011 a RN-014) — ATENDIDO

| Regra | Cobertura no plano (evidência) |
|-------|-------------------------------|
| RN-011 (APIs externas só para consulta, opt-in explícito, divulgação; inferência 100% local) | Plano §2.2 (somente GET; opt-in duplo; divulgação antes/depois em `audit_logs`), §1.4 e §4.2 (inferência exclusivamente loopback), §4.3. |
| RN-012 (criação apenas por usuário; sem criação autônoma) | Plano §2.7 (três camadas de garantia: AuthMiddleware, chamada de produção só no router, teste `test_schedule_no_autonomous_creation` incluindo `proactivity.py`), §1.1. |
| RN-013 (a) externo = autonomia condicionada; (b) comando local = operação protegida default-deny) | Plano §1.2 passo 4 (classificação explícita), §4.2 (`task_kind=comando_local` delega ao `CommandService`; gate `HANNA_SCHEDULES_COMMANDS_ENABLED=False`), §1.3 (aprovação expirada reaproveita RN-003/RN-004). |
| RN-014 (entidades nascem com usuário) | Plano §3.1 (`user_id UUID NOT NULL REFERENCES users (id)` em `schedules` e `schedule_runs`), §3.2 (aceite registrado da assimetria com tabelas legadas sem `user_id`, FKs novas não dependem delas — coerente com a exigência da Analysis, seção 4). |

### 1.3 Invariantes do MVP referenciadas (RN-007, RN-008, RN-009, RNF-004) — ATENDIDO

- **RN-007 (notificações exclusivamente in-app):** plano §5.3 (nenhum adaptador de canal externo; reaproveita `notifications` in-app por desenho).
- **RN-008 (comando local = operação protegida):** plano §4.2 (delegação integral ao `CommandService` existente — permissão individual + aprovação por operação + sandbox); §8 (habilitação condicionada a F-01/F-02).
- **RN-009/RNF-004 (nenhum envio externo por padrão; divulgação obrigatória):** plano §2.2 e §4.3 (`HANNA_EXTERNAL_ENABLED` existente permanece como trava global default `False`; opt-in por agendamento; divulgação `ExternalDataUsed` obrigatória; bloqueio default auditado — AC-029).
- RNFs do MVP restantes: RNF-001 (autenticação — §2.7, via `AuthMiddleware`); RNF-002 (isolamento de comandos — reuso do sandbox, sem alteração); RNF-005 (observabilidade/auditoria — `audit_logs`, `jobs`, §1.1/§4.2). RNF-003 (criptografia em trânsito) não é tratado explicitamente para as novas consultas externas — ver V-03 (baixa).

### 1.4 Ausência de funcionalidade extra — ATENDIDO COM RESSALVA (V-01)

- As questões QO-002, QO-003, QO-005, QO-006 e QO-007 **não são respondidas** como requisito pelo plano; as dependências estão formalizadas como premissas P3–P7 na seção 10 com responsável Product Owner (plano, cabeçalho linhas 31–35 e seção 10).
- P3 (falha: sem desativação automática), P4 (sem criação de `tasks`), P6 (formato genérico de resultado), P7 (`comando_local` dormente, nenhum conteúdo de check de GPU) — todas coerentes com "pendente do PO".
- **Ressalva (V-01):** a premissa P5 inclui por conta própria a **edição** (`PATCH /schedules/{id}` e formulário de edição no front), embora "editar" esteja listado na specification (REQ-019, classificação DERIVED + QO-007) como questão em aberto do PO. Não há promoção a requisito (`REQ-###` novo), mas há decisão de escopo além do estritamente aprovado — exige confirmação humana no gate.
- Estados nomeados (`ATIVO/PAUSADO/CANCELADO`; `PENDENTE/EM_ANDAMENTO/CONCLUIDA/FALHOU/CANCELADA`) são decisão legítima do plano: a specification seção 11 define apenas ativo/pausado/cancelado e encaminha nomenclatura/estados adicionais ao Implementation Plan.
- Retomar, excluir e duplicar agendamentos **não** são implementados (premissa P5) — coerente.
- Guarda de intervalo mínimo de cron (60 s), enum fechado de provedores e `HANNA_SCHEDULES_ENABLED` default `False` são salvaguardas técnicas com default seguro; não introduzem comportamento de produto além do aprovado.

### 1.5 Omissão de regras de negócio — ATENDIDO (nenhuma omissão)

Todas as regras referenciadas pela feature estão mapeadas (1.2 e 1.3 acima). RN-001 (autonomia condicionada sem camada extra de aprovação) é atendida pelo plano §1.2 passo 4. A tensão RN-014 x tabelas legadas sem `user_id` é tratada como risco baixo registrado (plano §8, última linha), conforme orientação da Analysis seção 4.

### 1.6 Alternativas técnicas e trade-offs (6.A–6.E da Analysis) — ATENDIDO

| Alternativa (Analysis) | Avaliação no plano |
|------------------------|--------------------|
| 6.A agendamento (4 opções) | Plano §2.1: tabela `schedules` + varredura escolhida; job por agendamento, `pg_cron` e fila externa descartados com trade-offs explícitos. |
| 6.B acesso externo (3 opções) | Plano §2.2: gateway estendido escolhido; adaptadores por provedor adotado em forma mínima; cliente HTTP direto **rejeitado** com registro (exigência da Analysis). |
| 6.C persistência | Plano §2.3: `schedule_runs` + `activities` escolhido; "apenas activities" descartado; relação com `tasks` adiada via P4 (QO-005). |
| 6.D worker/outbox | Plano §2.4: job `schedule_run` no poller escolhido; execução direta na varredura descartada. |
| 6.E UI/canais | Plano §2.5: painel dedicado escolhido; chat como canal exclusivo descartado; polling simples escolhido em vez de SSE novo (questão deixada em aberto pela Analysis, decidida). |

### 1.7 Riscos, limites e mitigações com lacunas e responsáveis — ATENDIDO

- O plano §8 cobre os 9 riscos da Analysis seção 5 (verificação um a um): F-01/F-02 (linha 1), QO-006 (linha 3), questões em aberto (P6/P7 e linha 2), catch-up (linha 5), exposição externa (linha 4), sandbox (linha 2), RN-014 x legado (linha 9), sobrecarga do worker (linha 8), notificações in-app (linha 10) — cada um com mitigação/controle e responsável explícito (responsável técnico e/ou Product Owner).
- "Limites conhecidos" declarados (plano §8, parágrafo final): precisão de disparo, execuções em andamento não interrompidas, um único provedor, sem automações além do agendamento, sem canais externos — coerentes com o escopo da specification (seções 3.2 e 17).
- Lacunas com responsáveis: QO-002/003/005/006/007 (Product Owner), F-01/F-02 (run anterior/responsável técnico) — todos explícitos na seção 10.

### 1.8 Coerência com o estado atual do código — ATENDIDO (fatos verificados)

Verificação independente realizada nesta etapa (seção 3 deste relatório): não há código de agendamento existente; APScheduler/poller/outbox funcionam como descritos; `ExternalDataGateway` é audit-only sem cliente HTTP; sandbox busybox sem rede; tabelas centrais sem `user_id`; `httpx` já é dependência; `croniter` é de fato nova dependência; prefixo `/api/v1` e padrão de feature confirmados; frontend sem módulo `schedules` e com os padrões citados (`app-shell.tsx`, `tasks-view.tsx`, `lib/http/client.ts`). O plano não contradiz nenhum fato observado.

### 1.9 Questões técnicas da seção 7 da Analysis resolvidas ou justificadas — ATENDIDO

Todas as 6 questões técnicas endereçáveis ao plano foram resolvidas na seção 2.6 do plano: política de catch-up (máx. 1 ocorrência retroativa, auditada), timezone (UTC + `timezone` IANA por agendamento, croniter), granularidade/idempotência da varredura (30 s, `max_instances=1`, `coalesce=True`, dupla chave de idempotência), nomenclatura/estados, ponto de imposição de RN-012 (§2.7) e segredos/config (nenhuma credencial no escopo inicial; padrão `HANNA_*` sem default para futuras). As questões funcionais QO-001 a QO-007 permanecem na alçada do PO; QO-001 e QO-004 foram respondidas pelo PO (2026-12-07) e o plano as aplica corretamente.

### 1.10 Rastreabilidade AC → testes (8/8) — ATENDIDO COM NOTA (V-05)

A tabela do plano §7.2 mapeia os 8 ACs (AC-027 a AC-034) para testes nomeados, com tipo (unitário/integração/e2e) e comportamento observado por critério; a declaração "8/8 AC cobertos" é crível: cada teste valida exatamente o comportamento do AC correspondente e nenhum teste mira funcionalidade fora da specification (seção 7.2, parágrafo final). Os e2e citados (`schedule-manage.spec.ts`) são compatíveis com a estrutura existente (`app/front/tests/e2e/` com `auth.setup.ts`/`storageState`). A nota relevante: **AC-030 é entregue e testado apenas no estado default-deny** (bloqueio), pois a aprovação por operação de `comando_local` está inalcançável até a resolução de F-01/F-02 — limitação correta e documentada (plano §8 e §10), que o aprovador deve aceitar explicitamente no gate (V-05).

---

## 2. Achados

| ID | Severidade | Achado | Recomendação |
|----|-----------|--------|--------------|
| V-01 | **Média** | **Edição incluída sem decisão do PO (QO-007).** O plano inclui `PATCH /schedules/{id}` (§4.1) e formulário de edição no front (§5.1), justificando pela premissa P5 ("inclusão por estar no escopo de gestão da feature conforme decisão deste plano"). contudo, a specification lista "editar" explicitamente na QO-007 (seção 18: "Operações de gerenciamento além de pausar/cancelar (editar, excluir, duplicar, retomar)?") como questão **aberta** do Product Owner, e o REQ-019 (classificação DERIVED) limita o que foi aprovado a pausar/cancelar. O plano, portanto, decide escopo além do aprovado, ainda que sem promovê-lo a requisito. Há tensão interna: o cabeçalho do plano (linhas 31–35) descreve P3–P7 como "pendência do Product Owner", mas P5 contém uma decisão já tomada pelo plano. | Exigir confirmação explícita do humano no gate `planValidation`: (a) o PO aprova a edição como parte desta entrega (registrando a decisão), ou (b) o endpoint `PATCH` e a edição no front saem do escopo e ficam adiados até a decisão da QO-007 (retomar/excluir/duplicar já estão corretamente fora). Não recomendo alterar o plano nesta etapa; a decisão é humana. |
| V-02 | Baixa | **Enum `task_kind` restrito a `('analise_local', 'comando_local')`** (plano §3.1, CHECK na migration V011). REQ-016 exige "agendamentos de **qualquer** tarefa definida por ele". O campo `instructions` TEXT cobre tarefas arbitrárias via análise local + inferência local, o que é uma leitura razoável (as únicas capacidades de execução do produto são inferência local e comandos locais), mas o enum fixa tecnicamente a taxonomia sem registro explícito de como atende ao "qualquer tarefa". | No gate, confirmar a interpretação (qualquer tarefa = instruções livres executadas por análise local; novos `task_kind` exigem migration + decisão, como já previsto em §3.2 para provedores). Se o PO interpretar "qualquer tarefa" de forma mais ampla, registrar a questão antes da implementação. |
| V-03 | Baixa | **RNF-003 (criptografia em trânsito) não tratado explicitamente** para as novas consultas externas. O plano garante GET-only e base URL `https://api.coingecko.com/api/v3` por default (§2.2, §4.5), mas não registra exigência de TLS/validação de certificado nem impõe `https://` no registro de provedores. | Recomendação (não bloqueante): no gate ou na implementação, registrar explicitamente que o gateway só resolve provedores com base URL `https://` e que o transporte externo é TLS. |
| V-04 | Informativa | **Timezone por agendamento vs decisão adiada do MVP.** A specification do MVP (seção 18) adiou "fuso horário em agendamentos" para a Fase 5 "usando o fuso do perfil do usuário". O plano adota `timezone` IANA por agendamento com default de configuração (§2.6/§3.2) — resolução técnica razoável (não há entidade de perfil de usuário no modelo atual), mas diferente do texto adiado. | Registrar a resolução no gate/run para manter a cadeia de decisões auditável (a feature é, ela própria, a antecipação da Fase 5). |
| V-05 | Informativa | **AC-030 testado apenas no estado default-deny** até a resolução de F-01/F-02 (plano §7.2 e §10). Correto e honesto frente à revisão independente do run anterior (`mvp/independent-review.md`, linhas 80–81: F-01 aprovação não vinculada ao comando; F-02 caminho pós-aprovação inalcançável), mas significa que o comportamento completo de aprovação por operação de `comando_local` via agendamento não será exercitado nesta entrega. | O aprovador deve aceitar explicitamente essa limitação no gate (já condicionada por F-01/F-02 como pré-requisito de habilitação no plano §8). |
| V-06 | Informativa | **Vinculação de artefato `planValidation` não suportada pelo `control.py`.** A tarefa solicitou `artifact ... planValidation ...`, mas as chaves aceitas pelo validador (`sdd/schemas/validate_run.py`, `ARTIFACT_MD_KEYS`) e pelo script são: `specification`, `analysis`, `implementationPlan`, `traceability`, `independentReview`, `checklist` (+ `pullRequest`). Não existe chave `planValidation` no contrato. | Este relatório foi vinculado ao run como **evidência de submissão** do gate via `control.py request hanna-agendamentos-tarefas planValidation --evidence docs/domains/hanna/agendamentos-tarefas/plan-validation.md` (mecanismo previsto para artefatos sem chave própria). Registrado aqui para transparência. |

---

## 3. Verificação independente dos fatos do estado atual (seção da análise usada pelo plano)

Fatos conferidos por inspeção direta do código nesta etapa de validação:

1. **Ausência de código de agendamento:** busca por `schedul|cron|recorr|agendamento` em `app/back/src` e `app/front/src` não retorna implementação de agendamentos de usuário (apenas APScheduler de expirações de aprovações e exemplos de cron em documentação/scripts de backup). Confirma Analysis §3.2 e premissa 0 do plano.
2. **APScheduler:** `app/back/src/hanna/worker/scheduler.py:35-48` — job único `reconcile_expirations` a cada 30 s, `max_instances=1`, `coalesce=True`, `replace_existing=True`. Confirma a base do job `schedules_sweep` proposto.
3. **Outbox/jobs:** `migrations/versions/sql/V009__jobs_audit.sql:9-10` — `idempotency_key TEXT UNIQUE` e `run_after TIMESTAMPTZ`; `worker/poller.py` — claim com `FOR UPDATE SKIP LOCKED`. Confirma a mecânica de idempotência por ocorrência proposta no plano §2.4.
4. **`ExternalDataGateway` audit-only:** `integrations/external.py:12-15,106-107` — sem cliente HTTP; "transmissão" registrada/divulgada, nunca executada; `external_enabled: bool = Field(...)` default `False` (`config/settings.py:231`). Confirma a extensão proposta (`fetch_json`) e a preservação do caminho de bloqueio (AC-029).
5. **Sandbox:** `worker/sandbox.py:32` (`busybox:stable-musl`), linhas 190/210-214 (non-root `--user`; `--network none` por padrão). Confirma o risco de QO-003 e a linha de risco do plano §8.
6. **Tabelas sem `user_id`:** `user_id` existe apenas em `user_sessions` (V002), `conversations` (V003) e `memories` (V004); `tasks`, `activities`, `notifications`, `jobs` não possuem. Confirma a assimetria registrada (Analysis §4; plano §3.2/§8).
7. **Dependências:** `pyproject.toml:18` — `httpx>=0.27` já é dependência (afirmação do plano §2.2/§4.3 correta); `croniter` ausente (de fato nova dependência, como declarado).
8. **Montagem de rotas:** `main.py:315-326` — prefixo `/api/v1` confirmado; nenhum router `schedules`.
9. **Frontend:** páginas `(shell)` existentes sem `schedules`; `features/notifications/proactivity.py` existe no backend (alvo de verificação RN-012 do plano §2.7); padrões citados confirmados: `src/components/shell/app-shell.tsx`, `src/features/tasks/tasks-view.tsx`, `src/lib/http/client.ts`, `tests/e2e/` com `auth.setup.ts`.
10. **F-01/F-02:** `docs/domains/hanna/mvp/independent-review.md:80-81,207` — achados e condição 1 ("resolvidos antes do seed/habilitação de `comando_local`") confirmados; o plano os trata corretamente como condicionante externo.

Nenhuma divergência entre plano e código foi localizada.

---

## 4. Conclusões

1. O plano é aderente à specification aprovada: cobre REQ-016 a REQ-021 e RN-011 a RN-014, respeita as invariantes do MVP (RN-007, RN-008, RN-009, RNF-004 e demais RNFs aplicáveis) e não duplica nem altera requisitos.
2. As alternativas 6.A–6.E foram avaliadas com trade-offs e decisão; a alternativa rejeitada exigida pela Analysis (cliente HTTP direto fora do gateway) está registrada como rejeitada.
3. Os riscos da análise estão cobertos com mitigações e responsáveis; as questões técnicas da seção 7 da análise foram resolvidas; as questões funcionais QO-002/003/005/006/007 permanecem corretamente com o Product Owner via premissas P3–P7.
4. A rastreabilidade 8/8 AC → testes é completa e crível, com a limitação documentada de AC-030 (default-deny até F-01/F-02).
5. A única ressalva substantiva é a inclusão da **edição** de agendamentos sem decisão do PO (QO-007) — achado V-01. Recomenda-se que o aprovador do gate `planValidation` confirme explicitamente a edição como incremento desta entrega ou a remova do escopo até a decisão da QO-007. Os achados V-02 a V-06 são recomendações não bloqueantes.
6. Este relatório não altera o plano nem qualquer outro artefato; o gate `planValidation` permanece `awaiting_approval` até confirmação humana.

---

## 5. Histórico

| Data | Alteração | Autor |
|------|-----------|-------|
| 2026-12-07 | Validação do Implementation Plan (Etapa 3): veredito APROVADO COM RESSALVAS; achados V-01 a V-06; verificação independente dos fatos do código. | SDD Plan Validation Agent (agente SDD) |
| 2026-12-07 | Gate `planValidation` aprovado pelo Product Owner (Tiago Ventura) com aprovação explícita na conversa: V-01 resolvido (edição incluída nesta entrega); V-02 confirmado (interpretação de "qualquer tarefa"); V-05 aceito (AC-030 em default-deny); V-03 e V-04 adotados como recomendações para a implementação. | Tiago Ventura |

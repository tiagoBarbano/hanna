# Plan Validation — Chat que age: propostas de ações com aprovação

- **Run:** `chat-que-age`
- **Etapa:** `planValidation`
- **Data:** 2026-12-09
- **Validado contra:**
  - Specification: `docs/domains/hanna/chat-que-age/specification.md`
    (aprovada; REQ-040..044, RN-022/023, AC-056..059)
  - Analysis: `docs/domains/hanna/chat-que-age/analysis.md`
    (Alternativa A aprovada)
  - Implementation Plan: `docs/domains/hanna/chat-que-age/implementation-plan.md`
    (6 passos, aprovado)
- **Veredito:** **APROVADO COM RESSALVAS**

O plano é arquiteturalmente coerente com a specification e a análise, reutiliza
a infraestrutura existente sem migração de banco e preserva RN-023 (TTFT). As
ressalvas V-01..V-03 devem ser resolvidas (correção do plano ou decisão
documentada no início da implementação) **antes** de `implementation.in_progress`;
V-04..V-07 são recomendações que podem ser tratadas durante a implementação.

## 1. Cobertura de requisitos (spec → plano)

| Requisito | Cobertura no plano | Status |
|---|---|---|
| REQ-040 (proposta no chat: tipo, parâmetros, justificativa, cartões) | Passo 1 (detecção), Passo 4 (GET propostas), Passo 6 (cartões com Aprovar/Recusar) | PASS |
| REQ-041 (lista fechada: 3 tipos; fora → descarte registrado) | Passo 1 (filtro + atividade de descarte); `comando_local` fora | PASS |
| REQ-042 (aprovação explícita via approvals; recusa sem efeito; registro; expiração) | Passo 2 (create_request `chat_proposal`), Passo 3 (REJEITADA/EXPIRADA encerram), aprovação/recusa pelos endpoints existentes | PARTIAL — ver V-01 (prazo) e V-06 (payload no registro) |
| REQ-043 (revalidação nos serviços de destino; paridade de código; erro no chat + atividades) | Passo 3 (validate_use + despacho aos serviços existentes + FALHOU + mensagem no chat) | PASS |
| REQ-044 (sem execução autônoma; sem egress novo) | Execução só após APROVADA; serviços reutilizam opt-in/allowlist/SSRF vigentes; nada novo de rede | PASS |
| RN-022 (interpretação exclusivamente local) | Segunda inferência pelo `InferenceClient` local (mesmo cliente do turno); nenhuma saída externa | PASS |
| RN-023 (TTFT não degradado; máx. 2 propostas/turno) | Detecção em job `chat_proposal_detect` **após** a persistência do turno — zero tokens a mais no streaming; limite de 2 no parse | PASS |
| AC-056 (agendamento aprovado cria registro idêntico ao formulário + atividades) | Passo 5 (teste de integração com paridade de formulário) | PASS |
| AC-057 (recusa sem efeito + registro) | Passo 3 (REJEITADA encerra) + Passo 5 (teste) | PASS |
| AC-058 (tipo fora da lista descartado com registro) | Passo 1 (atividade de descarte) + Passo 5 (teste unit) | PASS |
| AC-059 (turno sem intenção → nenhuma proposta) | Passo 5 (teste de integração) | PASS |

Nenhuma funcionalidade extra foi identificada no plano; o §4 do plano replica
fielmente o fora de escopo da spec §6. Nenhuma regra de negócio da spec foi
omitida (exceto os pontos de V-01/V-06, que são de mecanismo, não de escopo).

## 2. Verificação das premissas de código (análise §1 e briefing)

Premissas confirmadas no código:

- `ApprovalService` é genérico: `create_request(operation, payload)`,
  `approve`/`deny`, `validate_use` (estado `APROVADA` + prazo + operação exata),
  `expire_pending` — `app/back/src/hanna/features/approvals/service.py`.
- `expire_pending` é varrido pelo APScheduler a cada 30 s
  (`worker/scheduler.py::reconcile_expirations`) e reconciliado no boot
  (`worker/bootstrap.py`); a transição `PENDENTE → EXPIRADA` é atômica no
  repositório (`repository.py`).
- Estados `PENDENTE/APROVADA/REJEITADA/EXPIRADA` e transições `decide` só a
  partir de `PENDENTE` não vencida (`repository.py`).
- Chat: turnos via job `assistant_turn` (`AssistantTurnRunner`), SSE via
  tailer do banco (`ChatService.event_stream`: `connected`/`message`/
  `activity`), métricas com `memories_used` — `features/chat/service.py`,
  `features/chat/router.py`.
- Memória semântica já existe (`ConversationService.build_context`,
  REQ-004/005) — o plano não a recria.
- Padrão de aprovação na borda de uso confirmado no `CommandService`
  (`create_request` + `PermissionGuard.confirm_approval` → `validate_use`).
- Serviços de destino validam internamente na criação:
  `ScheduleService.create_schedule` (task_kind, opt-in externo,
  `external_config`, cron/timezone), `TaskService.create`
  (`validate_task_values`, projeto existente, evento transacional),
  `ExternalSiteService.create` (normalização + SSRF) — paridade de
  formulário estruturalmente garantida (mesmo código).
- Jobs: `JobService.enqueue/enqueue_in` com `idempotency_key`
  (`ON CONFLICT ... DO NOTHING`), `run_after`, retry com backoff,
  `DEAD` terminal; poller com `FOR UPDATE SKIP LOCKED` e handlers por
  `kind` — padrão dos agendamentos replicável.
- Front: `lib/sse/client.ts` (frames `event:`/`data:` genéricos) e
  `chat.api.ts` (schemas zod) dão suporte ao evento `proposal` e ao
  fetch aditivo; `chat-view.tsx` consome o stream (hoje só trata
  `message`, extensão prevista no Passo 6).

Correção factual na análise: a afirmação "prazo configurável no repositório"
é imprecisa — o TTL é parâmetro de **construção do serviço**
(`DEFAULT_APPROVAL_TTL = 15 min`, RN-003 do MVP), não do repositório; o
repositório opera sobre o `expires_at` recebido. Isso fundamenta V-01.

## 3. Segurança

- Cadeia de execução correta: job só executa após `APROVADA`; `validate_use`
  revalida estado/prazo/operação na borda de uso (mesma borda do
  `CommandService`); serviços de destino revalidam parâmetros na criação
  (REQ-043). Consistente com RN-003 (defesa em profundidade mesmo com
  atraso do agendador).
- Lista fechada de `action_type` aplicada na criação da solicitação
  (Passo 1), com descarte registrado (AC-058) — o tipo fora da lista nunca
  vira solicitação.
- Sem egress novo: agendamentos com site externo passam pelo opt-in/allowlist
  e gateway vigentes; `comando_local` permanece dormente; inferência local
  (RN-022).
- Recomendação de defesa adicional: ver V-03 (idempotência de efeito de
  negócio na execução).

## 4. RN-023 — TTFT

Confirmado: a segunda inferência roda no job `chat_proposal_detect`, após a
persistência da resposta do turno; o streaming do turno não recebe token
adicional. O limite de 2 propostas (QO-018) é imposto no parse. A alternativa
B (parse na mesma geração) foi corretamente rejeitada na análise.

## 5. Coerência proposta pendente × expiração

O Passo 3 reage a `EXPIRADA` encerrando sem efeito, e `expire_pending` é
atômico e varrido pelo worker — coerente. Contudo, o **mecanismo de espera**
do job executor contradiz a semântica de idempotência existente (V-02) e o
**prazo** de expiração das propostas de chat conflita com o TTL vigente (V-01).
Ambos devem ser resolvidos antes da implementação.

## 6. Qualidade dos testes propostos

A estratégia cobre os AC-056..059 e os cenários de erro/revalidação/expiração
e é adequada (unit + integração + suítes + e2e + manual na stack). Lacunas
menores a incorporar (não bloqueantes):

- teste de entrega do evento SSE `proposal` (criação) e do resultado de
  execução ao front (hoje só `message` é tratado no `chat-view.tsx`);
- teste do registro de aprovação/recusa incluindo o payload da proposta
  (REQ-042 — ver V-06);
- teste do erro de execução → mensagem no chat + atividade `FALHOU`
  (REQ-043) como cenário dedicado;
- teste de reexecução do job executor com efeito já aplicado (V-03), se a
  decisão de idempotência for a deduplicação.

## 7. Suficiência da validação proposta

`pytest + ruff + mypy`, `lint/tsc/build` + e2e do fluxo no chat e validação
manual na stack Docker (conversa real → aprovação → registro criado com
evidência em testing-evidence) é suficiente para o escopo e coerente com as
entregas anteriores do MVP. Recomenda-se que a evidência manual cubra
também: recusa (AC-057), expiração (REQ-042) e tipo fora da lista (AC-058).

## 8. Achados (ressalvas e recomendações)

### V-01 — Prazo de expiração das propostas (ressalva, alta)

A spec (REQ-042, default QO-017) propõe expiração de **24 h**, mas o
`ApprovalService` vigente aplica TTL **de serviço** de 15 min
(`DEFAULT_APPROVAL_TTL`, RN-003 do MVP) e `create_request` não aceita TTL
por solicitação. Como o plano está escrito (Passo 2 chama
`create_request` sem mecanismo de prazo), propostas de chat expirariam em
15 min, contrariando a spec. Mecanismo disponível sem migração: criar as
solicitações com uma instância dedicada de `ApprovalService` com
`ttl=24h` — `expire_pending`/`validate_use`/`decide` operam sobre o
`expires_at` da linha, então a varredura existente do worker as expira
corretamente, sem alterar o TTL das aprovações de comando. O plano deve
explicitar essa decisão (e a dependência da confirmação do QO-017 pelo PO;
enquanto pendente, o default proposto vale e deve ser registrado como
decisão implementável).

### V-02 — Mecanismo de espera do job executor (ressalva, alta)

O Passo 3 descreve `PENDENTE → reagendamento curto (aguarda decisão)`, mas o
`JobRepository.enqueue` deduplica por `idempotency_key`
(`ON CONFLICT ... DO NOTHING` e retorno do job existente): reenfileirar com
a mesma chave `approval_request_id` após `DONE` não cria novo job, e o plano
declara idempotência por essa chave. O plano deve escolher um mecanismo
explícito, por exemplo: (a) job periódico do APScheduler que varre
aprovações `chat_proposal` pendentes (padrão `schedules_sweep`); ou (b)
reenfileiramento com chave única por ciclo (`run_after`) +
`reconcile_orphans` no boot. Definir também a interação com `max_attempts`/
`DEAD` (espera não pode virar falha terminal) e o comportamento em restart
do worker.

### V-03 — Idempotência de negócio da execução (ressalva, média)

`validate_use` não consome a aprovação; entre o efeito de negócio (registro
criado) e o `DONE` do job há janela de crash em que o retry pode duplicar a
criação. O executor deve deduplicar por `approval_request_id` (ex.:
verificar atividade/auditoria anterior antes de criar), alinhado à filosofia
de defesa em profundidade do código existente.

### V-04 — Origem do `user_id` na execução (recomendação, baixa)

`ScheduleService.create_schedule` e `ExternalSiteService.create` exigem
`user_id`, ausente do payload proposto. O plano deve explicitar que o
executor deriva o dono da conversa (single-user) e que passa a ser uma
segunda entrada desses serviços (hoje `create_schedule` documenta "só o
router chama"); seguir o precedente do `CommandService` (API + worker) e
atualizar a nota no código.

### V-05 — Mecanismo de entrega do evento SSE `proposal` (recomendação, baixa)

O `event_stream` atual só faz tail de `messages` e `activity_events`. O
plano deve explicitar como o evento `proposal` (e o resultado de execução)
é entregue: extensão do tailer para aprovações `chat_proposal` ou mapeamento
de evento de atividade; e que o resultado de execução vira mensagem normal
via persistência de mensagem assistente (mecanismo existente).

### V-06 — Payload da proposta no registro de aprovação/recusa (recomendação, baixa)

REQ-042 exige registro em atividades/auditoria **incluindo o payload da
proposta**; o registro de auditoria de `_decide` grava apenas
`{operation, status}`. O plano deve garantir que o payload validado fique
recuperável do registro (linha `approval_requests.payload` referenciada
pela atividade) ou estender o payload do evento de decisão.

### V-07 — Status do cabeçalho da specification (recomendação, baixa)

O cabeçalho de `specification.md` ainda consta "rascunho para aprovação do
Product Owner", embora o run registre a aprovação explícita (aprovador
Tiago Ventura, 2026-12-09). Atualizar o status do documento para refletir a
aprovação (correção documental, sem alteração de conteúdo).

## 9. Matriz de validação

| Item | Esperado | Evidência | Status |
|---|---|---|---|
| Specification aprovada e vinculada ao run | gate `specification.approved` | `docs/plan/sdd-runs/chat-que-age.json` (2026-12-09/10) | PASS |
| Analysis corresponde à demanda, fatos com evidência | gate `analysis.approved` | `analysis.md` + verificação de código (§2 deste relatório) | PASS |
| Plano cobrir todos os requisitos sem escopo extra | cobertura §1 acima | `implementation-plan.md` vs `specification.md` | PARTIAL (V-01, V-06) |
| Alternativas e trade-offs justificados | análise §2 (A/B/C) | `analysis.md` | PASS |
| Riscos, limites e mitigações registrados | análise §4 | `analysis.md` (4 riscos com mitigação) | PASS |
| Premissas de código corretas | verificação direta | §2 deste relatório | PARTIAL (V-02; afirmação de TTL imprecisa na análise) |
| Segurança (aprovação + revalidação + lista fechada + sem egress) | §3 acima | código + plano | PASS |
| RN-023 (TTFT) | §4 acima | plano Passo 1-2 (job pós-turno) | PASS |
| Testes propostos cobrem os AC | §6 acima | plano Passo 5 + lacunas listadas | PARTIAL |
| Validação proposta suficiente | §7 acima | plano §3 | PASS |
| Sem gate registrado por esta etapa | — | nenhum gate acionado; run permanece `planValidation.in_progress` | PASS |

## 10. Histórico

| Data | Alteração | Autor |
|------|-----------|-------|
| 2026-12-09 | Validação inicial do plano (etapa planValidation); veredito APROVADO COM RESSALVAS (V-01..V-07) | Agente SDD Validation |

---

**Validação concluída** (com ressalvas). **Pendências:** resolver V-01 e V-02
(correção do plano ou decisão documentada antes de `implementation.in_progress`);
V-03..V-07 podem ser tratados durante a implementação. **Bloqueios:** nenhum
para a submissão desta validação; a implementação permanece bloqueada até a
aprovação humana deste relatório (`planValidation.approved`). **Próximo
passo:** submeter este relatório ao aprovador humano via
`sdd/scripts/control.py request chat-que-age planValidation` e aguardar
confirmação explícita antes de registrar o gate.
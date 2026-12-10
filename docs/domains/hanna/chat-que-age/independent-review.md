# Independent Review — `chat-que-age`

> **Domínio:** `hanna` • **Feature:** `chat-que-age`
> **Run SDD:** `docs/plan/sdd-runs/chat-que-age.json`
> **Etapa:** Etapa 7 — Revisão independente (`sdd/agents/sdd-review.agent.md`)
> **Entradas recebidas:** specification aprovada (REQ-040..044, RN-022/023,
> AC-056..059, QO-017/018/019), background, analysis, plano aprovado (6
> passos, Alternativa A), validação do plano (ressalvas V-01..V-07),
> testing-evidence, traceability, diff completo (backend + frontend) e
> testes novos — verificados diretamente nos artefatos fonte, sem conclusão
> do implementador como evidência.

---

## Veredito

**AJUSTES OBRIGATÓRIOS ANTES DA REVISÃO HUMANA DO PR** (1 achado
obrigatório: R-01; nenhum bloqueante).

A implementação é aderente à specification aprovada, ao plano e ao tratamento
das ressalvas V-01..V-07 da validação do plano; os controles de segurança
(REQ-044/RN-012: execução só após aprovação humana explícita, lista fechada
sem caminho de escape, sem egress novo, sem segredos em prompts/registros)
estão presentes e verificados; as suítes reexecutadas nesta revisão passam
(371/371 pytest, ruff/mypy limpos, lint/tsc/build do front limpos) e os
marcadores SDD cobrem os 11 IDs da spec. As adições feitas durante a
validação ao vivo (reparo determinístico de JSON, fallback de justificativa
em `params`, `misfire_grace_time=None`) foram avaliadas e julgadas dentro do
escopo de REQ-041/AC-058 e da robustez da varredura, sem mudança de contrato
(R-07). O achado obrigatório R-01 é um defeito latente de esgotamento do
batch da varredura de execução que deve ser corrigido (ou formalmente aceito
como risco) antes do avanço. Este relatório não aprova o PR nem registra
gate — a transição `codeReview.approved` exige revisão humana observada.

---

## 0. Limitações do Contexto

- A revisão foi executada em sessão/subagente novo, sem histórico da
  implementação; todas as conclusões foram verificadas por leitura direta do
  código, dos testes e dos artefatos SDD (evidências com arquivo/linha nas
  seções 2 e 4).
- **Validação manual na stack Docker** (testing-evidence §2: AC-056 duas
  execuções, AC-057, AC-059, TTFT 0,357 s, correção `misfire_grace_time`):
  não foi reproduzida nesta revisão (evidência humana/ambiental registrada
  no artefato); aceita como reportada.
- **Qualidade de detecção do modelo local** (falsos positivos/negativos,
  aderência ao JSON estrito) não é reproduzível com stubs; os testes validam
  parse/estrutura e a evidência manual cobre o fluxo real — limite já
  previsto na análise §4 (risco "falso positivo").
- **Contraste AA claro/escuro** dos badges de status (`chat-view.tsx`):
  verificado apenas por inspeção das classes (paletas âmbar/esmeralda/
  muted com pares fundo/texto convencionais); não foi feito checking
  visual/automatizado no browser.
- **Ausência de egress novo**: verificada por leitura de código (nenhuma
  chamada de rede nova no diff; destinos reutilizam gateway/SSRF/opt-in
  vigentes); não foi feita captura de tráfego dinâmica.
- `check_traceability.py` valida contra uma specification por feature: os
  104 erros "marcador desconhecido" reportados referem-se a IDs de outras
  features (REQ-024..039, RN-001..020 etc.) varridas contra esta spec —
  limitação inerente à validação por spec, idêntica à registrada na revisão
  de `sites-conteudo-livre` (R-05). Os 11 IDs desta spec estão todos
  cobertos (seção 5).

## 1. Diagnóstico Geral

A feature transforma o chat em assistente que propõe ações, mantendo
"nenhuma ação executada sem aprovação explícita". O escopo entregue é o do
plano (Alternativa A), sem migração de banco (carrier
`approval_requests` com `operation="chat_proposal"`), sem dependências
novas e sem funcionalidade extra fora do §6 da spec:

1. **Backend — detecção** (`features/chat/proposals.py`, novo): prompt de
   classificação + JSON estrito; parse defensivo com reparo determinístico
   (`_repair_json`) e fallback de justificativa em `params` (adições pós-
   plano, ver R-07); lista fechada (`PROPOSAL_ACTION_TYPES`,
   `proposals.py:58-60`); cap 2/turno (`MAX_PROPOSALS_PER_TURN`); TTL 24 h
   via instância dedicada de `ApprovalService` (`worker/__main__.py`,
   `ttl=CHAT_PROPOSAL_TTL` — V-01); descarte registrado em auditoria sem
   parâmetros; atividade `chat_proposal` na conversa (V-05).
2. **Backend — execução** (`features/chat/proposal_executor.py`, novo):
   varredura periódica 30 s/batch 50 (V-02); `validate_use` na borda;
   despacho para `ScheduleService`/`TaskService`/`ExternalSiteService` com
   os mesmos serviços/validações dos formulários (paridade — REQ-043);
   `user_id` no payload (V-04); marcador de idempotência
   `chat_proposal_exec` + `approval_request_id` (V-03); sucesso/falha como
   atividade + mensagem no chat + auditoria.
3. **Backend — wiring/leitura**: job `chat_proposal_detect` enfileirado
   após a persistência do turno com chave de idempotência por mensagem
   (`chat/service.py:214-221`); handler registrado no poller;
   `GET /conversations/{conversation_id}/proposals` com autorização e DTO
   próprio (`dto/proposals.py`); job `proposal_sweep` no scheduler com
   `misfire_grace_time=None` nos três jobs (correção pós-defeito ao vivo —
   R-07).
4. **Frontend** (`chat.api.ts` + `chat-view.tsx`): schemas zod aditivos +
   `listProposals`; cartões com tipo/parâmetros legíveis/justificativa/
   status; Aprovar/Recusar via endpoints vigentes de aprovações; refetch a
   cada evento SSE `activity` (V-05); badges pt-BR; acessibilidade declarada
   (foco nativo, `aria-label`, ícones `aria-hidden`, sem animações).
5. **Testes**: 24 unit (`test_chat_proposals.py`) + 9 integração
   (`test_chat_proposals_flow.py`) + 1 composição + 1 tolerância a misfire;
   guard RN-012 atualizado com whitelist documentada.

Nenhuma alteração de banco (migrations intactas no diff), nenhuma mudança de
contrato existente (adições aditivas), nenhuma regra de negócio em controller
(o router só projeta DTO e autoriza).

## 2. Cobertura da Specification

| Requisito/AC | Verificação na implementação | Status |
|--------------|------------------------------|--------|
| REQ-040 (proposta com tipo, parâmetros, justificativa; cartões com Aprovar/Recusar) | Detecção pós-turno (`proposals.py:299-378`); payload com `action_type`/`params`/`justification` (`proposals.py:388-399`); endpoint de leitura (`router.py:67-96`); cartões no front com ações (`chat-view.tsx:553-630`) e decisão via endpoints vigentes (`chat-view.tsx:309-341`) | Atende |
| REQ-041 (lista fechada; fora → descartado com registro) | `PROPOSAL_ACTION_TYPES` frozenset (`proposals.py:58-60`); tipo fora → descarte com motivo e auditoria sem parâmetros (`proposals.py:148-153`, `419-437`); `_dispatch` rejeita tipo desconhecido na execução (`proposal_executor.py:176-177`); `comando_local` ausente da lista (dormente) | Atende |
| REQ-042 (aprovação explícita; recusa sem efeito; registro; expiração 24 h) | Carrier `approval_requests` sem migração; decisões pelos endpoints vigentes (`service.py::_decide` intocado); recusa → varredura só processa `APROVADA` (`proposal_executor.py:88-92`) + teste `test_sweep_ignores_denied_proposal`; TTL 24 h por instância dedicada (`worker/__main__.py` `CHAT_PROPOSAL_TTL`; teste `test_detector_creates_proposal_with_24h_ttl`); expiração via `expire_pending` vigente sobre `expires_at` da linha | Atende (ver R-05 para V-06) |
| REQ-043 (revalidação nos serviços de destino; paridade; erro no chat + atividades) | `validate_use` na borda (`proposal_executor.py:113-115`); despacho aos mesmos serviços dos formulários com os mesmos parâmetros default (`proposal_executor.py:125-177`; `task_kind` default `analise_local` idêntico ao DTO do formulário — `schedules/dto/models.py:27-30`); falha → atividade FALHOU + mensagem no chat + auditoria (`proposal_executor.py:234-276`); teste `test_sweep_records_failure_without_partial_effect` | Atende (ver R-02, R-03) |
| REQ-044 (sem execução autônoma; sem egress novo; sem segredos) | Execução só após `APROVADA` + `validate_use`; nenhuma rota/endpoint novo dispara execução; `comando_local` fora da lista fechada; prompt instrui nunca incluir segredos (`proposals.py:83`); logs de criação/execução sem params/conteúdo (`proposals.py:412-417`, `proposal_executor.py:228-232`); descarte sem parâmetros (`proposals.py:422-431`) | Atende |
| RN-022 (interpretação exclusivamente local) | Detecção só via `InferenceClient` local (`proposals.py:350-354`); prompt apenas com conteúdo da conversa; `inference/client.py` inalterado | Atende |
| RN-023 (TTFT não degradado; máx. 2 propostas/turno) | Detecção em job assíncrono **pós**-persistência do turno, fora do streaming (`chat/service.py:211-221`), idempotente por mensagem; cap 2 no parse com descarte dos excedentes (`proposals.py:176-180`); evidência manual TTFT 0,357 s (testing-evidence §2.2 — não reproduzida aqui) | Atende |
| AC-056 (aprovar → registro idêntico ao formulário + atividades) | `test_sweep_executes_approved_agendamento_proposal` (registro ATIVO + cron idêntico + mensagem no chat); manual §2.1 (duas execuções) | Atende |
| AC-057 (recusa sem efeito + registro) | `test_sweep_ignores_denied_proposal` + manual §2.3; decisão registrada pela atividade `aprovacao` vigente | Atende |
| AC-058 (tipo fora da lista descartado com registro) | `test_unknown_action_type_discarded`, `test_detector_discards_unknown_action_type` (auditoria `chat_proposal_discarded` ≥ 1, zero solicitações) | Atende |
| AC-059 (sem intenção → nenhuma proposta) | `test_detector_without_intent_creates_nothing` + `test_detector_with_invalid_json_is_safe`; manual §2.4 | Atende |
| V-01..V-07 (ressalvas da validação) | V-01: instância dedicada ttl=24 h (teste de TTL); V-02: varredura periódica sem reenfileiramento; V-03: marcador `chat_proposal_exec` (teste de não duplicação); V-04: `user_id` no payload e passado aos serviços (nota de código pendente — R-03); V-05: proposta/execução como atividade entregue pelo tailer vigente (`chat/repository.py:74-97` casa com `payload->>'conversation_id'`); V-06: payload recuperável pela linha referenciada (opção (a) da validação — R-05); V-07: cabeçalho da spec atualizado ("aprovada", `specification.md:4`) | Atende (R-03, R-05) |

## 3. Problemas Críticos (bloqueantes)

Nenhum bloqueador identificado. Não há violação dos critérios de bloqueio
do DoD além do R-01 (defeito latente, não reproduzido nas suítes porque o
cenário de acumulação > 50 propostas aprovadas não é exercitado).

## 4. Achados

| ID | Severidade | Achado | Evidência | Recomendação |
|----|-----------|--------|-----------|--------------|
| R-01 | OBRIGATÓRIO (alta) | **Esgotamento do batch da varredura (starvation).** Solicitações `chat_proposal` processadas (sucesso **ou** falha) permanecem com `status="APROVADA"` para sempre — nada transiciona/consum a solicitação após a execução. `list_by_operation_status` retorna as 50 mais antigas por `created_at, id` e o marcador `_already_executed` faz `continue` sem excluí-las do conjunto. Acumulado ≥ 50 solicitações processadas, uma nova proposta aprovada além do limite **nunca será executada**; abaixo disso, cada ciclo de 30 s reexecuta até 50 consultas ao marcador (seq scan em `activities` — sem índice sobre `payload->>'approval_request_id'`). | `proposal_executor.py:88-99` (batch + skip sem exclusão), `proposal_executor.py:179-194` (marcador), `approvals/repository.py:149-157` (`ORDER BY created_at, id LIMIT`), `V008__activities_notifications.sql` (só índices `kind`/`status`) | Excluir os já marcados na própria consulta (ex.: `AND NOT EXISTS (SELECT 1 FROM activities a WHERE a.kind='chat_proposal_exec' AND a.payload->>'approval_request_id' = approval_requests.id::text)`), ou transicionar a solicitação para um estado terminal pós-execução, ou paginar por cursor. Adicionar teste de acumulação (≥ batch) garante que proposta nova ainda executa. Baixo custo; corrige também o custo por ciclo. |
| R-02 | SUGESTÃO (baixa) | **Extração do payload fora do `try` em `_execute`.** `payload["conversation_id"]`/`payload["user_id"]` (`proposal_executor.py:106-109`) levantam `KeyError` fora do bloco protegido: a exceção interrompe a varredura inteira (APScheduler loga e segue), a solicitação fica `APROVADA` sem marcador e é reprocessada **infinitamente** a cada 30 s, travando as demais propostas do batch. | `proposal_executor.py:103-121` | Mover a extração/conversão para dentro do `try` (falha vira registro via `_record_failure`, que também marca o marcador) ou validar o payload e registrar falha sem effect. |
| R-03 | SUGESTÃO (baixa) | **Notas de código da RN-012 desatualizadas (item V-04 do plano).** O plano pedia explicitamente "atualizar a nota no código" ao tornar o executor segunda entrada de `create_schedule`, mas o docstring de `create_schedule` ainda afirma "só o router chama" e o cabeçalho do router afirma "a criação é o ÚNICO ponto de entrada de `create_schedule`". O guard estático foi atualizado (whitelist), mas as notas contradizem o código. | `schedules/service.py:228`; `schedules/router.py:6-8`; plano `implementation-plan.md` (V-04) | Atualizar os dois docstrings citando o executor como segunda entrada autorizada pós-aprovação (mesmo raciocínio do comentário do guard em `test_schedule_no_autonomous_creation.py:24-28`). |
| R-04 | SUGESTÃO (baixa) | **`# type: ignore` sem justificativa documentada.** `status=request.status,  # type: ignore[arg-type]` no projector do DTO: o standard proíbe ignore sem justificativa. A causa é `ApprovalStatus = str` vs `Literal` do DTO. | `chat/router.py:106`; `sdd/standards/backend/python-coding-standards.md:45`; `approvals/repository.py:17` | Adicionar comentário justificando (ou, preferencialmente, tipar `ApprovalRequest.status`/expor `ProposalStatus` no domínio para eliminar o ignore). |
| R-05 | Informativo | **V-06 tratada pela opção (a): payload recuperável, não embutido.** O registro de decisão (audit `{operation, status}` + evento da atividade) não inclui o resumo/payload da proposta, embora o Passo 2 do plano dissesse "decisão passa a incluir o resumo da proposta no registro de decisão". A validação do plano (§8 V-06) aceitava expressamente a opção "payload recuperável da linha `approval_requests.payload` referenciada pela atividade", e é essa opção que a traceability documenta. Dependência residual: a recuperabilidade pressupõe que a linha `approval_requests` nunca seja purgada (nenhum mecanismo de purge observado no código). | `approvals/service.py:188-193`; `traceability.md:33`; `plan-validation.md:193-199` | Aceitar como está (decisão pré-aprovada na validação do plano). Se no futuro houver purge de `approval_requests`, embutir o resumo no evento de decisão. |
| R-06 | Informativo | **Guard RN-012 agora é whitelist.** A varredura estática autoriza `features/chat/proposal_executor.py`, e o docstring do teste afirma que ele "só chama após APROVADA + validate_use" — a varredura em si não verifica essa premissa (é um whitelist de caminhos). A garantia permanece real por outros meios: `validate_use` na borda (`proposal_executor.py:113-115`) e os testes de integração (recusa/falha sem efeito). Decisão documentada e coerente com o plano (V-02/V-04). | `test_schedule_no_autonomous_creation.py:24-31,55-70`; `proposal_executor.py:111-121` | Sem ação; manter o comentário do whitelist como registro da decisão. |
| R-07 | Informativo | **Adições pós-plano avaliadas como dentro do escopo.** (a) `_repair_json` (`proposals.py:185-254`): reparo determinístico e conservador — só aceita a cadeia se parseia como JSON; irrecuperável continua descarte com registro; 6 testes dedicados. Dentro do "parse defensivo" de REQ-041/AC-058, sem mudança de contrato. (b) Fallback de justificativa aninhada em `params` (`proposals.py:158-164`): aceita a mesma saída no contrato existente (`justification: string`), com teste. (c) `misfire_grace_time=None` nos três jobs (`scheduler.py:94,106,118`): adequado e seguro — os jobs são idempotentes, `max_instances=1` + `coalesce=True` limitam catch-up, e há teste de regressão (`test_all_scheduled_jobs_tolerate_misfire`); a correção responde a defeito documentado na validação ao vivo (testing-evidence §2.2). | `proposals.py:185-254,158-164`; `scheduler.py:78-82,94,106,118`; `test_chat_proposals.py:226-298` | Sem ação. Registrar no histórico do run que as adições foram revalidadas na revisão (este relatório cumpre esse papel). |
| R-08 | Informativo | **Observações de UX/operação sem ação exigida.** (a) O front recarrega os cartões a **cada** evento `activity` da conversa (não só de proposta) — fetch barato e alinhado à fonte de verdade (banco), aceitável. (b) Proposta `APROVADA` que expire antes de ser varrida (ex.: worker parado > 24 h após a aprovação) vira mensagem "Não foi possível executar…" no chat via `validate_use` ("Approval expired") — comportamento defensivo aceitável, embora "expirada" não seja um estado da solicitação. (c) Detecção é at-most-once: crash do worker entre persistência do turno e enqueue do job perde a detecção daquele turno (sem retry do enqueue) — resíduo menor, coerente com a natureza best-effort da feature. | `chat-view.tsx:189-198`; `proposal_executor.py:113-115,254-260`; `chat/service.py:214-221` | Sem ação obrigatória. Se (b) incomodar, mapear `Approval expired` para mensagem específica no futuro. |

Observações verificadas e sem achado (PASS):

- **Sem egress novo (RN-022/REQ-044):** nenhum client de rede novo no diff;
  o detector usa o `InferenceClient` local já existente; os destinos
  reutilizam opt-in/allowlist/SSRF vigentes (`ExternalSiteService.create`
  com normalização + SSRF — `external_sites/service.py:59-67`).
- **Sem segredos em prompts/registros (REQ-044):** prompt instrui nunca
  incluir segredos; logs de criação/execução/descarte não incluem
  parâmetros; descarte auditado sem params (`proposals.py:422-431`).
- **Paridade de execução (REQ-043):** mesmos serviços, mesmos defaults do
  formulário (`task_kind="analise_local"` default do serviço = default do
  DTO `ScheduleCreateRequest`; `instructions` default `""`; prioridade
  default `media`); `user_id` derivado da conversa (single-user) passed by
  payload (V-04).
- **Idempotência de detecção:** job enfileirado com chave
  `chat_proposal_detect:{assistant_message_id}` (`chat/service.py:218-221`)
  — retry do turno não duplica proposta.
- **Idempotência de negócio (V-03):** marcador verificado antes de qualquer
  efeito; teste `test_sweep_does_not_duplicate_on_second_pass` cobre a
  segunda passagem (ver R-01 para o limite do batch).
- **Autorização do endpoint novo:** `service.authorize` antes da listagem
  (`router.py:92`); nenhuma entidade de persistência exposta (DTO próprio).
- **Front:** schemas zod estritos (`z.record(z.string(), z.unknown())`,
  enum fechado de status); decisão com guarda contra duplo clique
  (`decidingId`); erros via `ApiError` com mensagem pt-BR; cartões usam
  `dl/dt/dd`, `aria-label`, ícones `aria-hidden`; sem animações novas.

## 5. Testes

Verificações executadas nesta revisão (reexecução própria):

| Validação | Resultado |
|-----------|-----------|
| `pytest -q` (suíte completa, `app/back`) | **371/371 passed** (33,8 s) — confere com testing-evidence §1 |
| `ruff check src tests` | limpo |
| `mypy src` | limpo (153 arquivos) |
| `npm run lint` + `npx tsc --noEmit` + `npm run build` (`app/front`) | limpos |
| `check_traceability.py` (spec da feature × código/testes) | 11/11 IDs cobertos: REQ-040..044, RN-022/023, AC-056..059 têm marcador em código e/ou teste (semente conferida); erros "marcador desconhecido" = IDs de outras features (limitação da seção 0) |
| Contagem de testes novos | 24 unit + 9 integração + 1 composição + 1 misfire = 35; 336 + 35 = 371 — confere |

Cobertura dos ACs: AC-056 (integração + manual), AC-057 (integração +
manual), AC-058 (unit fechado-lista + integração descarte + manual), AC-059
(integração + manual) — todos com teste correspondente, conforme exigência
do lifecycle. Cenários de erro cobertos: JSON inválido, tipo fora da lista,
parâmetros insuficientes, limite por turno, falha de execução sem efeito
parcial, recusa, segunda passagem sem duplicação.

Lacunas de teste (não bloqueantes, alinhadas aos achados):

1. Acumulação ≥ `PROPOSAL_SWEEP_BATCH` de solicitações processadas não é
   exercitada — seria o teste que captura R-01;
2. Solicitação `chat_proposal` com payload malformado (sem
   `conversation_id`/`user_id`) não é exercitada — capturaria R-02;
3. Entrega do evento `activity` de proposta/execução pelo SSE até o front
   (recomendação da validação do plano §6) fica coberta apenas pela
   estrutura do tailer (consulta por `payload->>'conversation_id'` já
   existente) + código do front, sem teste de contrato dedicado.

## 6. Segurança e Operação

- **REQ-044/RN-012:** cadeia de execução correta e verificada — job de
  detecção cria apenas `PENDENTE` com tipo da lista fechada; a varredura só
  processa `APROVADA`; `validate_use` revalida estado/prazo/operação exata
  na borda; serviços de destino revalidam parâmetros na criação.
  `comando_local` permanece fora da lista fechada (dormente). O whitelist do
  guard RN-012 é decisão documentada (R-06).
- **RN-022:** nenhuma saída externa na detecção; inferência local única.
- **REQ-044 (segredos):** prompt com instrução explícita; registros/logs sem
  parâmetros de proposta; descarte sem conteúdo.
- **TTL/expiração (REQ-042):** coerente — `expires_at` criado com TTL 24 h
  pela instância dedicada; `expire_pending` vigente opera sobre a linha;
  `validate_use` bloqueia uso vencido.
- **Observabilidade:** logs estruturados por etapa (criação/descarte/
  execução/falha com `approval_request_id`); atividades + auditoria em
  criação, decisão (vigente), execução e falha; rollback trivial (reverter
  diff; sem migração).
- **Operação:** varredura idempotente tolerante a misfire (R-07c); custo por
  ciclo cresce com o histórico de `APROVADA` processadas até o limite do
  batch (mesma causa de R-01 — corrigir R-01 resolve ambos).

## 7. Verificação contra os Standards

| Standard/Seção | Evidência | Resultado | Pendência |
|----------------|-----------|-----------|-----------|
| `quality/code-review.md` — Checklist Arquitetural | Detecção/execução em `features/chat`; router sem regra de negócio (projeta DTO + autoriza); repositórios com SQL parametrizado; reuso de serviços existentes | atende | — |
| `quality/code-review.md` — Marcadores SDD | 11/11 IDs da spec marcados (seção 5) | atende | — |
| `quality/code-review.md` — Segurança | Sem segredos em logs/prompts; SSRF/opt-in vigentes intactos; autorização no endpoint novo | atende | — |
| `quality/code-review.md` — Concorrência | `asyncio` mantido; jobs com `max_instances=1`; sem locks novos; `noqa: BLE001` justificado no `_execute` (falha vira registro, não crash) | atende | R-02 (extração fora do try) |
| `quality/definition-of-done.md` — Testes | Unit + integração + erro + edge; lacunas listadas na seção 5 | parcial | R-01/R-02 (testes de acumulação e payload malformado) |
| `quality/definition-of-done.md` — Qualidade do Código | ruff/mypy/build limpos; sem TODO/código morto no diff; sem credenciais | atende | R-04 (`type: ignore` sem justificativa) |
| `backend/python-coding-standards.md` §45 | Demais `type: ignore` novos têm comentário justificando | parcial | R-04 |
| `testing/python-pytest.md` | Estrutura unit/integration correta; fakes determinísticos; fixtures de limpeza | atende | — |
| `architecture/project-structure.md` | Novos módulos dentro de `features/chat`; wiring no `worker/__main__.py` (padrão existente) | atende | — |

## 8. Riscos

- **R-01 (starvation do batch):** defeito latente de correção — a única
  exigência concreta desta revisão; corrigir antes do PR ou registrar
  aceite formal como risco (critério de bloqueio do DoD).
- **Falso positivo de detecção** (risco já registrado na análise §4):
  mitigado por recusa sem efeito + AC-059; resíduo aceito.
- **Qualidade do JSON por modelo local** (risco da análise §4): mitigado por
  parse defensivo + reparo + descarte registrado; evidência manual confirma
  o fluxo real; resíduo aceito.
- **Deriva de relógio do host** (testing-evidence §3): não é regressão do
  código; a correção `misfire_grace_time=None` torna o worker robusto; a
  investigação de sincronização do host ficou registrada como pendência
  fora deste run.

## 9. Conclusão

**AJUSTES OBRIGATÓRIOS ANTES DA REVISÃO HUMANA DO PR.** A implementação
cobre integralmente a specification (REQ-040..044, RN-022/023, AC-056..059),
o plano de 6 passos e as ressalvas V-01..V-07; segurança (execução só após
aprovação humana, lista fechada, sem egress novo, sem segredos) verificada
por leitura de código; suítes reexecutadas e ferramentas de lint/type/build
limpas; rastreabilidade por marcadores completa para os IDs desta spec. As
adições pós-plano feitas durante a validação ao vivo foram avaliadas e
julgadas dentro do escopo e sem mudança de contrato (R-07).

Pendências antes do avanço: **R-01** (obrigatório — esgotamento do batch da
varredura, com teste de acumulação). R-02/R-03/R-04 são sugestões de baixo
custo recomendadas na mesma janela; R-05..R-08 são informativos/aceites.

A aprovação do PR continua sendo decisão humana registrada no run
(`codeReview`), não neste relatório; nenhum gate foi registrado nem o run
JSON editado por esta revisão. O orquestrador deve vincular este caminho em
`artifacts.independentReview`.

## 10. Adendo — correções pós-revisão (2026-12-10)

Os achados acionáveis foram corrigidos pelo implementador após este
relatório; as correções não foram reavaliadas pelo revisor independente:

- **R-01 (obrigatório):** a varredura passou a excluir no banco as
  solicitações já marcadas (`list_by_operation_status` com
  `exclude_marked_by=(kind, "approval_request_id")` — `NOT EXISTS` sobre
  `activities`); o cheque em loop por solicitação foi removido. Regression
  test `test_sweep_batch_is_not_blocked_by_marked_proposals` (batch de 1,
  proposta marcada mais antiga não consome o slot).
- **R-02:** extração de `conversation_id`/`user_id` movida para dentro do
  `try` de `_execute`; payload malformado vira falha registrada sem
  interromper a varredura.
- **R-03:** docstrings de `schedules/service.py` (`create_schedule`) e
  `schedules/router.py` atualizadas para os dois pontos de entrada
  autorizados (router + executor de propostas pós-aprovação).
- **R-04:** justificativa documentada no `type: ignore` de `chat/router.py`
  (`ApprovalStatus` é `str` controlado pelo domínio; `ProposalStatus` é
  `Literal` com os mesmos valores).

Revalidação pós-correção: **372/372 pytest**, `ruff check`/`mypy src`
limpos. R-05..R-08 permanecem informativos/aceites.

## Histórico

| Data | Alteração | Autor |
|------|-----------|-------|
| 2026-12-10 | Revisão independente da implementação (Etapa 7): aderência à spec/plano/V-01..V-07, segurança REQ-044/RN-012, paridade REQ-043, reexecução das suítes (371/371), ruff/mypy/lint/tsc/build, marcadores SDD, avaliação das adições pós-plano; veredito AJUSTES OBRIGATÓRIOS com achado R-01 (obrigatório) e R-02..R-08 | SDD Review Agent (subagente isolado) |
| 2026-12-10 | Adendo §10: correções R-01..R-04 aplicadas pelo implementador; suíte 372/372; sem reavaliação do revisor | Agente SDD (implementador) |
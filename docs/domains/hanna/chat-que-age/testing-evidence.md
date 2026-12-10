# Evidências de teste — Chat que age: propostas de ações com aprovação

- **Run:** `chat-que-age`
- **Data:** 2026-12-10
- **Spec:** `docs/domains/hanna/chat-que-age/specification.md`
- **Plano:** `docs/domains/hanna/chat-que-age/implementation-plan.md`
- **Validação do plano:** `docs/domains/hanna/chat-que-age/plan-validation.md`
  (ressalvas V-01..V-07 incorporadas)

## 1. Suítes automatizadas

| Validação | Resultado |
|-----------|-----------|
| `pytest` (completa) | **372/372** (baseline 336 + 36 novos) |
| `ruff check src tests` | limpo |
| `ruff format` (arquivos do run) | formatados |
| `mypy src` | limpo (153 arquivos) |
| Front (lint/tsc/build) | limpos |

### Novos testes

| Arquivo | Cobertura | AC/RN |
|---------|-----------|-----|
| `tests/unit/test_chat_proposals.py` (24) | prompt de classificação; parse válido; parse defensivo (JSON inválido/não-objeto/campo ausente); lista fechada (REQ-041); validação superficial de parâmetros por tipo; limite de 2 propostas por turno (QO-018); **reparo determinístico de JSON** (6 — caso observado ao vivo: chave de fechamento omitida, truncamento, JSON em prosa, irrecuperável permanece descarte; fallback de justificativa aninhada em `params`) | REQ-040/041/044, AC-058, RN-022 |
| `tests/integration/test_chat_proposals_flow.py` (10) | detector: solicitação com TTL 24 h (V-01), descarte de tipo fora da lista (AC-058), sem intenção nada é criado (AC-059), JSON inválido não falha o turno; executor: sweep executa proposta aprovada (AC-056), não duplica na segunda passagem (V-03), ignora recusada (AC-057), falha registrada sem efeito parcial (REQ-043), tarefa + site executam pelos serviços vigentes (REQ-043), **marcador não ocupa o batch — starvation (R-01)** | REQ-040..043, AC-056..059 |
| `tests/integration/test_worker_composition.py` (+1) | composição do worker registra a varredura de propostas | REQ-042, V-02 |
| `tests/unit/test_approval_service.py` (+1) | os três jobs do scheduler toleram misfire (`misfire_grace_time=None`) — ver §2.3 | REQ-017/042 (robustez) |
| `tests/integration/test_schedule_no_autonomous_creation.py` (atualizado) | guard RN-012: `features/chat/proposal_executor.py` só pode criar registros após aprovação humana explícita | REQ-044, RN-012 |

## 2. Validação na stack (Docker, 2026-12-10)

Stack reconstruída (`api` + `worker`; banco na porta publicada 5433). Fluxo
ao vivo completo via API (login single-user → conversa → mensagem →
resposta do assistente → detecção → aprovação → varredura → efeito).

### 2.1 AC-056 — fluxo completo (duas execuções)

**Execução A (03:52 UTC).** Primeiro teste ao vivo expôs a fragilidade do
modelo local: saída com JSON **desbalanceado** (chave de fechamento do
objeto de proposta omitida) → descarte defensivo com registro de auditoria
(`chat_proposal_discarded`), sem falhar o turno (comportamento projetado,
REQ-041/AC-058). Endurecimento aplicado no parser (reparo determinístico +
exemplo completo no prompt + fallback de justificativa), coberto por 6
testes novos.

Depois do endurecimento, fluxo completo na execução A:

- proposta `criar_agendamento` criada em 2 s após o fim do turno
  (job `chat_proposal_detect`, TTL 24 h — `expires_at` = criação + 24 h,
  V-01 confirmado ao vivo);
- aprovação humana via endpoint vigente → `APROVADA` + `decided_at`;
- varredura do worker → agendamento "Resumo da Manhã" **ATIVO**
  (`0 9 * * *`) + atividade `chat_proposal_exec` CONCLUIDA + mensagem do
  assistente na conversa ("Agendamento criado: … próxima execução …").

### 2.2 Defeito descoberto na execução A e correção

A execução A demorou **2 min 20 s** entre aprovação e efeito (esperado
≤ 30 s): o default de `misfire_grace_time` do APScheduler (1 s) descartava
ciclos inteiros da varredura porque o relógio do host adianta ~7 %
(passos de ~2,1 s a cada 30 s, mesmo com NTP ativo — observação de
ambiente, documentada abaixo). Em 20 minutos de observação: 21 gatilhos
descartados, 3 execuções.

**Correção:** `misfire_grace_time=None` nos três jobs do worker
(`reconcile_expirations`, `schedules_sweep`, `proposal_sweep`) — varreduras
idempotentes devem executar sempre que o gatilho dispara; teste de
regressão `test_all_scheduled_jobs_tolerate_misfire`.

**Execução B (04:01 UTC), com a correção:** proposta 04:01:36 → aprovação
04:01:41 → **execução em 11 s** (04:01:52, primeiro ciclo da varredura);
agendamento ATIVO, `next_run_at` 09:00 UTC; resultado no chat. Após a
correção, 0 gatilhos descartados em observação contínua (6/6 jobs
executados nos ciclos iniciais). TTFT do turno: **0,357 s** (RN-023 — a
detecção não degrada o turno, rodando como job pós-turno).

### 2.3 AC-057 — recusa sem efeito (ao vivo)

Proposta de `criar_tarefa` recusada via endpoint vigente: status
`REJEITADA`, `decided_at` registrado; após passagem da varredura, **zero**
tarefas e **zero** agendamentos criados (contagem no banco). Decisão
recuperável do registro de aprovação (V-06 — payload na linha referenciada
pela atividade).

### 2.4 AC-059 — turno sem intenção (ao vivo)

Mensagem sem intenção de ação ("O que você pode fazer por mim?"): resposta
do assistente gerada normalmente e **zero** propostas após a margem do job
de detecção (sem falso positivo que exija aprovação desnecessária).

### 2.5 Limpeza dos artefatos de teste

Conversas de teste ("E2E chat-que-age" ×2, "E2E recusa chat-que-age",
"E2E sem intencao chat-que-age"), mensagens, agendamentos "Resumo da
manh(ã)" e execuções, solicitações de aprovação `chat_proposal` e
atividades `chat_proposal`/`chat_proposal_exec`/`aprovacao` vinculadas
foram removidos após a verificação. `audit_logs` e `jobs` preservados
(registros operacionais append-only).

## 3. Observação de ambiente: deriva do relógio do host

O relógio de tempo real (wall clock) do host adianta ~7 % em passos de
~2,1 s a cada 30 s (medido com sonda monotônico × wall; `timedatectl`
mostra NTP ativo). Efeito colateral: APScheduler (que agenda por wall
clock) marcava gatilhos como "missed". Não é regressão do código; a
correção de §2.2 torna o worker robusto a essa condição. Recomenda-se
investigar a sincronização de relógio do host fora deste run.

## 4. Questões em aberto

QO-017 (TTL 24 h), QO-018 (máx. 2 propostas/turno) e QO-019 (três tipos
de ação) adotados como default da spec aprovada; sem objeção registrada
até agora. `comando_local`/sandbox (F-01/F-02) permanecem fora do escopo
da v1.

## 5. Correções pós-revisão independente (2026-12-10)

A revisão independente (`independent-review.md`) retornou veredito
"AJUSTES OBRIGATÓRIOS" com um achado obrigatório; todos os achados
acionáveis foram corrigidos e a suíte reexecutada (**372/372**, ruff e
mypy limpos):

- **R-01 (obrigatório, alta) — starvation do batch da varredura:**
  propostas processadas permaneciam `APROVADA` para sempre e ocupavam o
  `LIMIT 50` por `created_at`, bloqueando propostas novas além do limite.
  Correção: a exclusão por marcador (`NOT EXISTS` sobre a atividade
  `chat_proposal_exec`) passou para a consulta da varredura
  (`list_by_operation_status(..., exclude_marked_by=...)`); o cheque
  em loop por solicitação foi removido. Regression test
  `test_sweep_batch_is_not_blocked_by_marked_proposals` (batch de 1 com
  marcação antiga: a pendente é alcançada).
- **R-02 (sugestão) — payload malformado derrubava a varredura:**
  extração de `conversation_id`/`user_id` movida para dentro do `try`;
  payload corrompido vira falha registrada (atividade + auditoria), sem
  interromper o batch.
- **R-03 (sugestão) — notas RN-012 desatualizadas:** docstrings de
  `schedules/service.py` e `schedules/router.py` agora refletem os dois
  pontos de entrada autorizados (router + executor de propostas, este
  apenas após aprovação humana explícita).
- **R-04 (sugestão) — `type: ignore` sem justificativa:** comentário de
  justificativa adicionado em `chat/router.py` (domínio garante os quatro
  estados; `ProposalStatus` é `Literal` com os mesmos valores).

R-05..R-08 são informativos/sugestões sem ação obrigatória (decisões já
registradas na validação do plano ou observações sem impacto).

## 6. Histórico

| Data | Alteração | Autor |
|------|-----------|-------|
| 2026-12-10 | Evidências iniciais: suítes (371/371), fluxo ao vivo AC-056/057/059; correção `misfire_grace_time` após defeito descoberto na execução A; endurecimento do parse defensivo após descarte ao vivo | Agente SDD |
| 2026-12-10 | Pós-revisão independente: R-01..R-04 corrigidos; suíte 372/372 com teste de regressão do starvation (R-01) | Agente SDD |

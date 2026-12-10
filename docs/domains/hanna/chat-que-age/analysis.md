# Analysis — Chat que age: propostas de ações com aprovação

- **Run:** `chat-que-age`
- **Spec:** `docs/domains/hanna/chat-que-age/specification.md` (aprovada)
- **Data:** 2026-12-09

## 1. Estado atual (verificado no código)

- **Chat:** turnos executados como jobs; `ChatService` faz streaming da
  inferência local, persiste a mensagem assistente com métricas e emite
  eventos por SSE (`GET /conversations/{id}/events`:
  ``connected``/``message``/``activity``); o banco é a fonte de verdade;
- **Aprovações:** `ApprovalService` é genérico —
  ``create_request(operation, payload)``, ``approve``/``deny``,
  ``validate_use`` (revalidação na borda de uso, já usada pelo
  CommandService) e ``expire_pending`` varrido pelo worker a cada 30 s
  (atende REQ-042 com prazo configurável no repositório);
- **Serviços de destino:** `ScheduleService`/`TaskService`/
  `ExternalSiteService` já validam tudo (regras vigentes, opt-in
  externo, SSRF) — basta chamá-los com paridade de UI;
- **Jobs/worker:** APScheduler + poller de jobs com idempotência e
  retry (padrão dos agendamentos/sweeps).

## 2. Opções avaliadas

### Alternativa A — segunda inferência local + aprovação como carrier (recomendada)

- **Geração:** após o turno persistir a resposta, um **job**
  (`chat_proposal_detect`) executa uma segunda inferência local curta
  (classificação + saída estruturada JSON) sobre o par
  (última mensagem do usuário, resposta da HANNA); nenhum token a mais
  no streaming do turno → **TTFT intacto** (RN-023);
- **Carrier:** cada proposta vira uma solicitação em
  ``approval_requests`` com ``operation="chat_proposal"`` e payload
  ``{conversation_id, message_id, action_type, params, justification}``
  — **sem migração de banco** (aprovações já são a fonte de verdade de
  propostas pendentes);
- **Cartões:** endpoint novo ``GET /conversations/{id}/proposals``
  (propostas da conversa, estado atual) + evento SSE ``proposal``
  quando uma proposta é criada; o front renderiza cartões com
  "Aprovar"/"Recusar" chamando os endpoints de aprovação existentes;
- **Execução:** job ``chat_proposal_execute`` (criado junto com a
  proposta, idempotente) observa o estado da aprovação:
  ``PENDENTE`` → aguarda (reagendamento); ``APROVADA`` →
  ``validate_use`` + revalidação de parâmetros nos serviços de destino +
  criação real + registro em atividades + evento SSE de resultado;
  ``REJEITADA``/``EXPIRADA`` → encerra sem efeito;
- **Lista fechada:** ``action_type`` fora de
  ``{criar_agendamento, criar_tarefa, cadastrar_site}`` é descartado na
  criação (nunca vira solicitação) com registro em atividade
  (REQ-041/AC-058).

**Prós:** zero migração; TTFT preservado; revalidação na borda de uso
mesmo padrão do CommandService (RN-003); expiração já varrida pelo
worker; paridade total de execução com os formulários da UI.
**Contras:** uma inferência extra por turno com intenção de ação
(custo local moderado; mitigado por classificação barata e prompt
curto); dois jobs novos.

### Alternativa B — saída estruturada na mesma geração

**Rejeitada:** parse frágil durante o streaming e risco de degradar o
TTFT (RN-023); misturar resposta ao usuário com blocos de controle
complica o front.

### Alternativa C — tabela própria ``proposals``

**Rejeitada:** duplicaria o ciclo de vida de aprovação (estados,
expiração, histórico) já resolvido por ``approval_requests``; exigiria
migração sem ganho.

## 3. Segurança

- Execução **só** após ``APROVADA`` + ``validate_use`` (mesma borda do
  CommandService); parâmetros revalidados pelos serviços de destino na
  execução (REQ-043) — proposta envelhecida/inválida falha sem efeito
  parcial;
- lista fechada de tipos (defesa em profundidade); prompt de detecção
  instrui o modelo a nunca incluir segredos e a propor no máximo 2
  ações (QO-018);
- nenhum egress novo: agendamentos seguem opt-in/allowlist vigentes;
  ``comando_local`` fora da lista fechada (dormente, F-01/F-02).

## 4. Riscos

| Risco | Mitigação |
|-------|-----------|
| Falso positivo de detecção (proposta indesejada) | Prompt conservador + AC-059 (teste com turno sem intenção); usuário sempre pode recusar sem efeito |
| Modelo local não seguir JSON estrito | Parse defensivo: JSON inválido → descarte registrado, turno não falha |
| Custo de inferência extra | Job só roda quando a resposta do turno existir; prompt curto; limite de 2 propostas |
| Proposta executada com dados envelhecidos | Revalidação nos serviços de destino na execução (REQ-043) |

## 5. Questões em aberto

QO-017 (expiração 24 h — já atendida pelo ``expire_pending`` vigente,
configurável), QO-018 (máx. 2 propostas/turno) e QO-019 (tipos da v1)
seguem como default proposto na spec aprovada.

## 6. Histórico

| Data | Alteração | Autor |
|------|-----------|-------|
| 2026-12-09 | Análise inicial; Alternativa A recomendada | Agente SDD |

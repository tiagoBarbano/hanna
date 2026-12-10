# Implementation Plan — Chat que age

- **Run:** `chat-que-age`
- **Decisão:** Alternativa A (análise §2) — segunda inferência local +
  aprovação como carrier + jobs de detecção/execução
- **Data:** 2026-12-09

## 1. Backend (`app/back`)

### Passo 1 — detecção de propostas (`features/chat/proposals.py`)

- prompt curto de classificação + saída JSON estrita
  ``{"proposals": [{action_type, params, justification}]}`` (máx. 2 —
  QO-018); parse defensivo (JSON inválido → descarte registrado, sem
  falhar o turno);
- filtro de lista fechada: ``criar_agendamento``/``criar_tarefa``/
  ``cadastrar_site``; tipo fora → atividade de descarte (AC-058);
- validação superficial de parâmetros antes da solicitação (campos
  obrigatórios/tipos) — revalidação completa acontece na execução.

### Passo 2 — criação das solicitações (`features/approvals` reutilizado)

- ``ApprovalService.create_request(operation="chat_proposal",
  payload={conversation_id, message_id, action_type, params,
  justification})`` — sem migração;
- evento SSE ``proposal`` na conversa (mesmo canal de eventos do chat);
- job ``chat_proposal_execute`` criado com idempotência por
  ``approval_request_id``.

### Passo 3 — execução (`features/chat/proposal_executor.py`)

- handler do job: lê a solicitação;
  - ``PENDENTE`` → reagendamento curto (aguarda decisão);
  - ``APROVADA`` → ``validate_use`` → despacho por ``action_type`` para
    os serviços existentes (`ScheduleService`/`TaskService`/
    `ExternalSiteService`) com os mesmos DTOs/validações dos formulários
    → registro em atividades → evento SSE de resultado no chat;
  - ``REJEITADA``/``EXPIRADA`` → encerra sem efeito (AC-057);
- erro de execução → atividade ``FALHOU`` + mensagem no chat (REQ-043).

### Passo 4 — leitura no chat (`features/chat/router.py` + dto)

- ``GET /conversations/{id}/proposals`` — propostas da conversa
  (autorização igual às demais rotas); resposta aditiva
  (id, action_type, params, justification, status, created_at);
- SSE: evento ``proposal`` (criação) e resultado de execução.

### Passo 5 — testes

- unit: parser defensivo + lista fechada (AC-058) + limite de 2
  (QO-018);
- integration: turno sem intenção → zero propostas (AC-059); proposta
  de agendamento aprovada → registro criado com paridade de formulário
  (AC-056); recusa → sem efeito (AC-057); tipo fora da lista →
  descartado; execução com parâmetro inválido (revalidação) → erro sem
  efeito parcial; expiração → cancelada.

## 2. Frontend (`app/front`)

### Passo 6 — cartões de proposta (`features/chat`)

- `chat.api.ts`: schema zod aditivo + fetch de propostas + ações
  aprovar/recusar (endpoints existentes de approvals);
- `chat-view.tsx`: renderiza cartões (tipo, parâmetros legíveis,
  justificativa, status) com "Aprovar"/"Recusar"; evento SSE ``proposal``
  adiciona cartão sem recarregar; estados pendente/aprovada/recusada/
  expirada; acessibilidade (contraste AA, foco de teclado,
  ``prefers-reduced-motion``);
- resultado de execução aparece como mensagem normal do turno.

## 3. Validação

- suíte completa pytest + ruff + mypy;
- front: lint/tsc/build + e2e (fluxo de proposta no chat);
- stack Docker: conversa real propondo agendamento → aprovação →
  registro criado (evidência na testing-evidence).

## 4. Fora do escopo

Idêntico ao §6 da spec: `comando_local`, aprovação automática, propostas
em cadeia, edição de registros, novos tipos de ação.

## 5. Histórico

| Data | Alteração | Autor |
|------|-----------|-------|
| 2026-12-09 | Plano inicial (6 passos + validação) | Agente SDD |

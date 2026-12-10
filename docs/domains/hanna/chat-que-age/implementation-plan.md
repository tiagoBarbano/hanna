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

### Passo 2 — criação das solicitações (resalvas V-01/V-04/V-05/V-06)

- **V-01 (TTL):** instância dedicada de ``ApprovalService`` com
  ``ttl=timedelta(hours=24)`` para propostas (a varredura vigente de
  ``expire_pending`` opera sobre ``expires_at`` da linha; TTL de 15 min
  do serviço compartilhado não se aplica); QO-017;
- payload da solicitação inclui ``user_id`` da conversa (**V-04**) e
  ``action_type``/``params``/``justification``;
- criação registra também uma **atividade** ``chat_proposal`` na
  conversa — é o canal que o tailer SSE vigente entrega (**V-05**:
  evento ``proposal`` derivado da atividade, sem mexer no tailer) e
  também o rastro de auditoria da criação;
- decisão (aprovar/recusar) passa a incluir o resumo da proposta no
  registro de decisão (**V-06**).

### Passo 3 — execução por varredura (`features/chat/proposal_executor.py`)

- **V-02:** sem job por proposta com reenfileiramento (conflita com a
  idempotência ``ON CONFLICT DO NOTHING``); em vez disso, **varredura
  periódica** no worker (padrão ``schedules_sweep``, intervalo curto)
  que processa ``approval_requests`` com
  ``operation='chat_proposal'`` e ``status='APROVADA'``:
  - ``APROVADA`` → ``validate_use`` → despacho por ``action_type`` para
    os serviços existentes (`ScheduleService`/`TaskService`/
    `ExternalSiteService`) com os mesmos DTOs/validações dos formulários
    (``user_id`` vem do payload — V-04) → registro em atividades →
    atividade de resultado na conversa (SSE);
  - **V-03 (idempotência de negócio):** antes de criar o registro, a
    varredura verifica marcador de execução prévio (atividade/auditoria
    com o ``approval_request_id``); já executado → pula (janela crash
    entre efeito e marcação não duplica);
  - ``REJEITADA``/``EXPIRADA`` não são processadas (sem efeito —
    AC-057; expiração já vem do ``expire_pending`` vigente);
- erro de execução → atividade ``FALHOU`` + mensagem no chat (REQ-043);
  a varredura não reprocessa erro registrado (marcador de falha).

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
  efeito parcial; expiração → cancelada;
- adicionais (recomendações da validação): entrega do evento de
  atividade ``chat_proposal`` pelo SSE (V-05); payload da proposta no
  registro de decisão (V-06); erro de execução → mensagem no chat;
  reprocessamento não duplica após marcador (V-03).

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
| 2026-12-09 | Pós-validação: V-01 (instância dedicada ttl=24h), V-02 (execução por varredura periódica, sem reenfileiramento), V-03 (marcador de idempotência de negócio), V-04 (user_id no payload), V-05 (proposta como atividade → SSE pelo tailer vigente), V-06 (payload no registro de decisão); testes adicionais | Agente SDD |

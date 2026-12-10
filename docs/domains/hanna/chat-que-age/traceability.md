# Traceability — Chat que age: propostas de ações com aprovação

- **Run:** `chat-que-age`
- **Data:** 2026-12-10
- **Spec:** `docs/domains/hanna/chat-que-age/specification.md`
- **Evidências:** `docs/domains/hanna/chat-que-age/testing-evidence.md`

## Matriz requisito → implementação → teste

| Requisito | Implementação | Teste/evidência |
|-----------|---------------|-----------------|
| REQ-040 (proposta de ação no chat) | `features/chat/proposals.py` (detector pós-turno + atividade `chat_proposal`); `GET /conversations/{id}/proposals`; cartões no `chat-view.tsx` com recarga a cada atividade SSE (V-05) | `TestProposalDetector` (integração); `TestParseProposalsValid` (unitário); manual §2.1 (cartão → aprovação → efeito) |
| REQ-041 (lista fechada v1) | `PROPOSAL_ACTION_TYPES` (`criar_agendamento`/`criar_tarefa`/`cadastrar_site`); parse defensivo com descarte registrado; reparo determinístico de JSON malformado sem falhar o turno | `TestParseProposalsClosedList`, `TestParseProposalsJsonRepair` (6), `test_detector_discards_unknown_action_type`, `test_detector_with_invalid_json_is_safe`; manual §2.1 (descarte ao vivo + endurecimento) |
| REQ-042 (aprovação explícita) | carrier `approval_requests` com `operation="chat_proposal"` (sem migração); decisões pelos endpoints vigentes; executor só processa `APROVADA` | `test_sweep_ignores_denied_proposal`; manual §2.3 (recusa ao vivo sem efeito); `test_detector_creates_proposal_with_24h_ttl` (V-01) |
| REQ-043 (validação e isolamento da execução) | `proposal_executor.py`: `validate_use` na borda; despacho aos serviços vigentes com os mesmos DTOs dos formulários (paridade); falha → atividade FALHOU + mensagem no chat | `test_sweep_records_failure_without_partial_effect`, `test_sweep_executes_task_and_site_proposals`, `test_sweep_executes_approved_agendamento_proposal` |
| REQ-044 (sem execução autônoma, sem egress novo) | criação só após decisão humana; `proposal_executor` incluído no conjunto autorizado do guard RN-012 (criação exclusivamente pós-aprovação); inferência local, nada novo de rede | `test_schedule_no_autonomous_creation.py` (guard atualizado); `test_compose_registers_proposal_sweep`; suíte verde sem egress |
| RN-022 (interpretação exclusivamente local) | `build_detection_prompt` + `InferenceClient` local (sem fallback externo); prompt com conteúdo apenas da conversa | `TestBuildDetectionPrompt`; código (`inference/client.py` inalterado) |
| RN-023 (desempenho e UX do turno) | detecção em job assíncrono pós-turno (TTFT intacto); máx. 2 propostas/turno (QO-018); resultado chega por SSE + mensagem persistida | manual §2.2 (TTFT 0,357 s ao vivo); `test_all_three_action_types_accepted` (limite) |
| AC-056 (pedido → cartão → aprovar → registro criado) | fluxo completo detector → aprovação → sweep → serviço de destino | `test_sweep_executes_approved_agendamento_proposal`; manual §2.1/§2.2 (duas execuções ao vivo; 11 s após a correção) |
| AC-057 (recusa sem efeito + registro) | `deny` → REJEITADA; varredura ignora; decisão recuperável (V-06) | `test_sweep_ignores_denied_proposal`; manual §2.3 |
| AC-058 (tipo fora da lista não executa + descarte registrado) | lista fechada no parse + descarte com auditoria (`chat_proposal_discarded`) | `test_unknown_action_type_discarded`, `test_detector_discards_unknown_action_type`; manual §2.1 (descarte ao vivo) |
| AC-059 (sem intenção → sem proposta) | parse sem proposta válida → nada criado | `test_detector_without_intent_creates_nothing`; manual §2.4 |

## Ressalvas da validação do plano (V-01..V-07)

| Ressalva | Tratamento | Evidência |
|----------|-----------|-----------|
| V-01 (TTL 24 h vs 15 min vigentes) | instância dedicada de `ApprovalService` com `ttl=24 h` (`CHAT_PROPOSAL_TTL`); varredura vigente opera sobre `expires_at` da linha | `test_detector_creates_proposal_with_24h_ttl`; manual §2.1 (`expires_at` = +24 h ao vivo) |
| V-02 (mecanismo de espera) | varredura periódica `proposal_sweep` (30 s, batch 50) — padrão `schedules_sweep`, sem reenfileiramento por proposta | `test_compose_registers_proposal_sweep`; manual §2.2 |
| V-03 (idempotência de negócio) | marcador por atividade `chat_proposal_exec` + `approval_request_id`; após R-01 da revisão independente, a exclusão por marcador ocorre na própria consulta da varredura (`exclude_marked_by`), sem reconsulta em loop | `test_sweep_does_not_duplicate_on_second_pass`, `test_sweep_batch_is_not_blocked_by_marked_proposals` |
| V-04 (`user_id` na execução) | payload da proposta carrega `user_id` da conversa; executor passa aos serviços de destino (precedente `CommandService`) | `test_sweep_executes_approved_agendamento_proposal`; código (`proposal_executor.py`) |
| V-05 (entrega SSE) | proposta registrada como atividade `chat_proposal` entregue pelo tailer vigente; front recarrega cartões a cada evento `activity` | cartões ao vivo (manual §2.1); `chat-view.tsx` |
| V-06 (payload no registro de decisão) | payload validado fica na linha `approval_requests.payload` referenciada pela atividade; decisão registra `ApprovalApproved`/`ApprovalDenied` | manual §2.3 (decisão recuperável) |
| V-07 (status da spec) | cabeçalho atualizado para "aprovada (gate `specification`, Tiago Ventura, 2026-12-09)" | `specification.md` §cabeçalho |

## Cobertura

- 5/5 requisitos funcionais mapeados (REQ-040..044);
- 2/2 requisitos não funcionais mapeados (RN-022, RN-023);
- 4/4 critérios de aceitação mapeados (AC-056..059);
- 7/7 ressalvas da validação do plano tratadas (V-01..V-07).

## Histórico

| Data | Alteração | Autor |
|------|-----------|-------|
| 2026-12-10 | Matriz inicial | Agente SDD |
| 2026-12-10 | Pós-revisão independente: V-03 atualizada (exclusão por marcador na consulta — R-01) | Agente SDD |

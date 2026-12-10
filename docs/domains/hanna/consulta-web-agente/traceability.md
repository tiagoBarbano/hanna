# Traceability — Consulta à internet pelo agente com aprovação por domínio

- **Run:** `consulta-web-agente`
- **Data:** 2026-12-10
- **Spec:** `docs/domains/hanna/consulta-web-agente/specification.md`
- **Evidências:** `docs/domains/hanna/consulta-web-agente/testing-evidence.md`

## Matriz requisito → implementação → teste

| Requisito | Implementação | Teste/evidência |
|-----------|---------------|-----------------|
| REQ-045 (proposta `consultar_site` no chat) | `features/chat/proposals.py`: tipo na lista fechada (`PROPOSAL_ACTION_TYPES`), validação superficial (`urls` 1–3 https, `remember` bool — QO-021), detecção pelo job pós-turno vigente; cartão com URL(s)/justificativa/Aprovar/Recusar no `chat-view.tsx` (`consultar_site: "Consultar site"`) | `TestConsultarSiteParamValidation` (8), `TestParseProposals*`; manual §AC-060/AC-063 |
| REQ-046 (aprovação por domínio — uma vez ou lembrar) | Caminho 1: `fetch_approved_url` (opt-in por aprovação, `integrations/external.py`); caminho 2: `ApprovalDecisionRequest.remember` com merge atômico no payload (V-01/D-3, `approvals/repository.py` + `service.py`), consumido pelo `proposal_executor._dispatch_consult` (cadastra via `ExternalSiteService.create` reutilizando site habilitado) + cartão com checkbox "Lembrar este(s) domínio(s)" (`chat-view.tsx`) | `test_approve_remember_merges_into_payload`, `test_remember_ignored_for_other_operations` (unit), `test_dispatch_with_remember_creates_site_and_uses_site_id` (integração); manual §AC-061 |
| REQ-047 (execução segura do fetch) | Job `chat_consult` (`features/chat/consult_runner.py`): fetch após aprovação/allowlist pelo gateway vigente (SSRF, limites, https); conteúdo como DADOS entre delimitadores compartilhados (`integrations/content_guard.py` — V-03); resposta pelo modelo local citando origens; falha parcial continua / falha total = mensagem clara + atividade FALHOU; corpo nunca em atividades/auditoria (só metadados) | `tests/integration/test_chat_consult_flow.py` (6); delimitadores compartilhados cobertos indiretamente por `test_audit_records_request_and_response_without_body` (RN-017); manual §AC-062 |
| REQ-048 (local-first, sem egress não intencional) | Inferência só por `InferenceClient` local (`consult_runner._generate_answer`); egress apenas `fetch_approved_url`/`fetch_json(site)` após aprovação; sem buscador (QO-022 v2); propostas sem conteúdo externo | código (`consult_runner.py` sem fallback); suíte verde sem egress |
| RN-024 (interpretação exclusivamente local) | `ConsultRunner` + detector usam apenas `InferenceClient` local; fetch é transporte de dados | código; suíte sem egress (`providers={}` nos testes) |
| RN-025 (desempenho e UX do turno) | Detecção em job pós-turno (TTFT intacto — mesmo padrão `chat-que-age`); fetch assíncrono via `chat_consult`; resultado por SSE (atividade `chat_consult`) + mensagem persistida; máx. 3 URLs (QO-021) | `test_more_than_three_urls_discarded`; manual (TTFT do turno) |
| AC-060 (cartão → aprovar sem lembrar → resposta citando origem, site fora da allowlist) | fluxo detector → aprovação → `_dispatch_consult` (sem remember ⇒ alvo `url`) → `chat_consult` → `fetch_approved_url` → resposta | `test_single_url_fetch_generates_answer_citing_source`; manual §AC-060 |
| AC-061 (aprovar com lembrar → allowlist; 2ª pergunta sem cartão) | remember ⇒ `ExternalSiteService.create`/reuso + alvo `site_id`; fast path `find_enabled_by_host` no detector (QO-020) sem novo cartão | `test_dispatch_with_remember_creates_site_and_uses_site_id`, `TestAllowlistFastpath` (cobre `find_enabled_by_host` indirectly); manual §AC-061 |
| AC-062 (SSRF/limites: sem conteúdo, erro no chat, atividade, sem efeito) | `ExternalTransmissionBlockedError`/`ExternalFetchError` capturados por alvo; falha total ⇒ mensagem "Não foi possível consultar…" + atividade FALHOU; bloqueio antes de qualquer requisição de rede | `test_ssrf_private_target_blocked_without_content`, `test_all_targets_fail_persists_error_and_fails_activity`, `test_partial_failure_continues_with_remaining_targets` |
| AC-063 (turno sem necessidade → sem proposta) | parser exige `urls` válida em `consultar_site`; turno sem intenção não gera proposta (comportamento vigente) | `test_urls_missing_discarded` e companhia; `test_detector_without_intent_creates_nothing` (vigente) |

## Ressalvas da validação do plano (V-01..V-07)

| Ressalva | Tratamento | Evidência |
|----------|-----------|-----------|
| V-01 (atomicidade do merge "lembrar") | `decide` mescla `decision_options` no `payload` no **mesmo** UPDATE (`payload \|\| COALESCE($4::jsonb, '{}')`) | código (`approvals/repository.py`); `test_approve_remember_merges_into_payload` |
| V-02 (host normalizado + só sites habilitados) | `ExternalSiteService.find_enabled_by_host` compara host **normalizado** (`normalize_url`) e ignora `enabled=false` | `TestAllowlistFastpath` (integração, cobre o serviço via detector); manual §AC-061 |
| V-03 (delimitadores compartilhados — obrigatório) | extraídos para `integrations/content_guard.py`; `schedules/runner.py` e `consult_runner.py` consomem o mesmo módulo | código; suíte de schedules + `test_chat_consult_flow.py` |
| V-04 (`question` no payload) | detector grava `question` truncado (2000 chars) no payload da proposta; executor repassa ao job `chat_consult` | código (`proposals._create_proposal`, `proposal_executor._dispatch_consult`) |
| V-05 (checkbox no refetch SSE) | `rememberChoices` é estado separado por id de proposta; recargas do painel não o apagam | código (`chat-view.tsx`) |
| V-06 (guard RN-012) | `consult_runner` não cria agendamentos/tarefas/sites fora dos caminhos pós-aprovação; conjunto autorizado do guard inalterado | `test_schedule_no_autonomous_creation.py` (verde) |
| V-07 (QO-023 encerrável) | rate limit por host já coberto pela infra vigente (`min_request_interval_seconds=2.0` — `integrations/external.py`); zero código novo | código; `ExternalFetchLimits` vigente |

## Decisões do PO aplicadas

| Questão | Decisão | Onde |
|---------|---------|------|
| QO-020 | Sim — allowlist dispensa novo cartão | fast path no detector (`proposals._try_allowlist_fastpath`) |
| QO-021 | Máx. 3 URLs por proposta | `MAX_CONSULT_URLS_PER_PROPOSAL` (`proposals.py`) |
| QO-022 | Buscador web fica para v2 | fora de escopo (§6 da spec); nada implementado |
| QO-023 | Rate limit pela infra vigente | `ExternalFetchLimits` (sem código novo) |

## Cobertura

- 4/4 requisitos funcionais mapeados (REQ-045..048);
- 2/2 requisitos não funcionais mapeados (RN-024, RN-025);
- 4/4 critérios de aceitação mapeados (AC-060..063);
- 7/7 ressalvas da validação do plano tratadas (V-01..V-07).

## Histórico

| Data | Alteração | Autor |
|------|-----------|-------|
| 2026-12-10 | Matriz inicial | Agente SDD |
# Traceability — Digest diário no mural

- **Run:** `digest-diario-mural`
- **Data:** 2026-12-10
- **Spec:** `docs/domains/hanna/digest-diario-mural/specification.md`
- **Evidências:** `docs/domains/hanna/digest-diario-mural/testing-evidence.md`

## Matriz requisito → implementação → teste

| Requisito | Implementação | Teste/evidência |
|-----------|---------------|-----------------|
| REQ-049 (post-it "Resumo do dia" no mural) | `dashboard-view.tsx`: post-it de destaque `dashboard-digest` ao lado da saudação (QO-001), só renderiza com `digest.content` preenchido; `dashboard.api.ts`: schema zod `dashboardDigestSchema` + campo aditivo `digest` com default `null` | e2e `dashboard-digest.spec.ts` (visível com conteúdo; ausente quando nulo); manual §AC-064/AC-067 |
| REQ-050 (fonte: dados locais do dia) | `digest_repository.py`: `today_facts` com janela local `[00h, 24h)` — `schedule_runs` (CONCLUIDA/FALHOU), `activities`, `notifications`, `tasks` (prazo hoje ou prioridade alta), propostas do dia (só metadados — V-01); limite `SECTION_LIMIT=10` por seção | `test_today_facts_only_local_metadata`, `test_today_facts_window_is_per_day` (integração) |
| REQ-051 (geração/atualização + contrato aditivo) | Job `digest_daily` no worker (`scheduler.py` + `__main__.py`, intervalo `HANNA_DIGEST_INTERVAL_SECONDS` default 3600 — QO-002; flags dos sweeps); upsert por data em `daily_digests` (migration `v013` + `sql/V013__daily_digests.sql`); campo aditivo `digest` em `DashboardResponse`/`DashboardService.assemble`/router | `test_upsert_roundtrip_and_today_digest`, `test_dashboard_contract_aditive_digest`, contrato estrutural atualizado em `test_dashboard_api.py`; manual §AC-064/AC-065 |
| REQ-052 (degradação graciosa) | `digest_runner.py`: erro de inferência/coleta → registro `FALHOU` + atividade FALHOU + log só metadados, sem propagar; service do dashboard degrada leitura com `None` (`_today_digest`); próxima execução horária tenta de novo | `test_inference_error_fails_gracefully`, `test_facts_collection_error_fails_gracefully`, `test_service_degrades_gracefully_without_digest`; manual §AC-066 |
| REQ-053 (conteúdo seguro e auditável) | Prompt só com metadados (títulos/kinds/statuses/horários); auditoria `DigestGerado`/`DigestFalhou` com payload `{day, detail}`; logs sem prompt/conteúdo; guard RN-012 (não cria agendamentos/tarefas/sites) | `test_prompt_contains_only_metadata_and_local_limits`, `test_digest_modules_do_not_create_autonomous_entities` (guard dedicado — V-06); varredura AST vigente; auditoria verificada ao vivo |
| RNF-011 (desempenho/custo local) | `complete` (não streaming), `max_tokens=300`, prompt curto com limites por seção; leitura barata no contrato; geração assíncrona no worker; inferência 100 % local (`InferenceClient`) | `test_prompt_contains_only_metadata_and_local_limits` (`max_tokens`); runner ao vivo em ~2,5 s |
| RNF-012 (acessibilidade/linguagem visual) | Post-it reusa componente `PostIt` (contraste AA, `motion-reduce`, foco); `whitespace-pre-line break-words` no conteúdo; `data-testid="dashboard-digest"` | e2e tema escuro (AC-067); componentes vigentes do mural |
| AC-064 | runner → persistência → mural | manual §AC-064 (runner executado ao vivo: CONCLUIDA + post-it renderizado) |
| AC-065 | contrato aditivo `digest` (preenchido ou `null`) | `test_dashboard_contract_aditive_digest`; e2e (nulo ⇒ sem post-it) |
| AC-066 | falha graciosa + retry na próxima hora | unit (erro de inferência) + manual (porta fechada simulada → FALHOU, mural segue) |
| AC-067 | post-it em tema escuro sem quebra | e2e `não quebra com o mural em tema escuro` |

## Ressalvas da validação do plano (V-01..V-06)

| Ressalva | Tratamento | Evidência |
|----------|-----------|-----------|
| V-01 (propostas só com metadados) | `today_facts` seleciona `payload->>'action_type'` + status, nunca o payload completo | `test_today_facts_only_local_metadata` |
| V-02 (flags do job) | `max_instances=1`, `coalesce=True`, `misfire_grace_time=None` (mesmas flags dos sweeps) | código (`scheduler.py`); registro no worker ao vivo |
| V-03 (delimitadores) | prompt usa fatos já estruturados como linhas de metadados; corpo externo não chega ao runner (nenhuma fonte externa no caminho) | código (`digest_runner._render_facts`) |
| V-04 (pacote `dto/`) | `DigestResponse` no pacote `dto/` (`models.py` + `__init__.py`), não em módulo solto | código (`dto/`) |
| V-05 (regra de saída) | vazia → FALHOU; >600 chars → truncar em fronteira de palavras (`_truncate`) | `test_empty_model_output_fails`, `test_truncate_respects_word_boundary`, `test_truncate_keeps_short_text` |
| V-06 (guard RN-012 dedicado) | teste dedicado verifica ausência de `create_schedule`/`create_task`/`create_site` nos módulos do digest; varredura AST vigente cobre `features/dashboard` | `TestDigestGuardRN012` + `test_schedule_no_autonomous_creation.py` (verde) |

## Decisões do PO aplicadas

| Questão | Decisão | Onde |
|---------|---------|------|
| QO-001 | Manter saudação + post-it de digest novo ao lado | `dashboard-view.tsx` |
| QO-002 | Job horário direto no worker (sem linha na fila `jobs`) | `scheduler.py` (`DIGEST_JOB_ID`) |
| QO-003 | Tabela própria `daily_digests` (sem FK) | migration `v013` |
| QO-004 | Parágrafo ≤ 600 chars, `max_tokens=300` | `digest_runner.py` (`MAX_DIGEST_CHARS`) |

## Cobertura

- 5/5 requisitos funcionais mapeados (REQ-049..053);
- 2/2 requisitos não funcionais mapeados (RNF-011, RNF-012);
- 4/4 critérios de aceitação mapeados (AC-064..067);
- 6/6 ressalvas da validação do plano tratadas (V-01..V-06).

## Histórico

| Data | Alteração | Autor |
|------|-----------|-------|
| 2026-12-10 | Matriz inicial | Agente SDD |

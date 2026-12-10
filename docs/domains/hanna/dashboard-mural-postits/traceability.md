# Traceability — Dashboard orientado a post-its (mural completo)

- **Run:** `dashboard-mural-postits`
- **Data:** 2026-12-09
- **Spec:** `docs/domains/hanna/dashboard-mural-postits/specification.md`

## Matriz requisito → implementação → teste

| Requisito | Implementação | Teste/evidência |
|-----------|---------------|-----------------|
| REQ-033 (dashboard como mural) | `dashboard-view.tsx`: saudação como post-it de destaque; `MuralSection` (grupos rotulados com headings preservados) + grid responsivo; `PostIt` com paleta cíclica/rotação | e2e 21/21 (cinco-elementos); verificação manual (testing-evidence §3) |
| REQ-034 (conteúdo por tipo) | Post-its por seção: atividade (kind/status/horário), tarefa (título/prioridade/prazo), notificação (mensagem/horário), agente (nome/status), execução (título/resumo/horário, quebra de linha) | Verificação manual; lint/tsc/build |
| REQ-035 (FALHOU destacada) | `repository.py` (`status IN ('CONCLUIDA','FALHOU')` + `r.status`/`r.error`); DTO/router `status`+`error` (aditivos); zod `status`/`error`; post-it `bg-rose-200` + Badge "FALHOU" + motivo persistido com fallback | `test_recent_schedule_runs_order_limit_and_coalesce` (V-05); verificação manual na stack (API com FALHOU no topo) |
| RNF-009 (aditividade e acesso) | Campos novos opcionais/aditivos em DTO e zod; auth intocada | `test_dashboard_five_elements` (chaves de topo intactas); suíte completa 316/316 |
| RNF-010 (acessibilidade) | Texto fixo `slate-900/700` sobre pastéis; `<button>` só quando clicável; `motion-reduce:*`; headings semânticos com `aria-labelledby` | Medição WCAG testing-evidence §4; e2e |
| AC-047 (mural completo) | Implementado em REQ-033 | Verificação manual §3; e2e |
| AC-048 (falha destacada no limite 5) | Query com FALHOU + ordem/limite inalterados | Teste de repositório (V-05); manual na stack |
| AC-049 (clique → /schedules) | `PostIt onClick` com `data-testid="recent-schedule-run"` preservado | Manual; e2e schedules |
| AC-050 (legível no escuro) | Fundos/texto fixos independentes de tema | WCAG §4 (7,34–14,33:1) |
| AC-051 (degradação graciosa) | Service inalterado (falha → `[]`) | `test_service_degrades_gracefully_on_repository_failure` |

## Cobertura

- 3/3 requisitos funcionais mapeados;
- 2/2 requisitos não funcionais mapeados;
- 5/5 critérios de aceitação mapeados.

## Histórico

| Data | Alteração | Autor |
|------|-----------|-------|
| 2026-12-09 | Matriz inicial | Agente SDD |
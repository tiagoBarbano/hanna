# Traceability — Integrações MCP (servidor read-only + conectores externos)

- **Run:** `integracoes-mcp`
- **Data:** 2026-12-11
- **Spec:** `docs/domains/hanna/integracoes-mcp/specification.md` (aprovada)
- **Analysis:** `docs/domains/hanna/integracoes-mcp/analysis.md` (aprovada)
- **Implementation Plan:** `docs/domains/hanna/integracoes-mcp/implementation-plan.md`
  (aprovado; ressalvas V-01..V-09 incorporadas na revisão de 2026-12-11)
- **Plan Validation:** `docs/domains/hanna/integracoes-mcp/plan-validation.md`
- **Avaliação de dependências:** `docs/domains/hanna/integracoes-mcp/dependency-assessment.md`
- **Evidências de teste:** `docs/domains/hanna/integracoes-mcp/testing-evidence.md`
- **Commits da implementação:** `284721d` (passo 1), `0844d56` (passo 2),
  `5848cd4` (passo 3), `8cdc829` (passo 4), `475d641` (passo 5), `77c90d3`
  (passo 6), `c298594` (passo 7), `966dc23` (gate implementation)

---

## 1. Método

1. Marcadores `SDD:` no código de implementação e nos testes, conforme
   `sdd/core/lifecycle.md`.
2. Validação automática:

   ```bash
   python3 sdd/scripts/check_traceability.py \
     docs/domains/hanna/integracoes-mcp/specification.md \
     app/back/src app/back/tests app/front/src app/front/tests
   ```

**Resultado do validador (execução desta etapa):** todos os IDs desta feature
(REQ-061..REQ-070, RNF-015/RNF-016, RN-027..RN-029, AC-075..AC-084)
**possuem marcadores** na semente impressa; **zero erros `sem marcador`**. Os
158 erros `marcador desconhecido` referem-se a IDs de outras specifications
(`mvp`, `sites-permitidos`, `agendamentos-tarefas`, `digest-diario-mural`,
`backup-restauracao` etc.) marcados em código/testes compartilhados entre
features — ruído esperado do cruzamento uma-specie-contra-todo-o-código,
mesmo padrão registrado em `backup-restauracao/traceability.md` e afins.

Nenhuma correção de marcador foi necessária nesta etapa.

## 2. Matriz Requisito → Implementação → Testes

| Requisito | Critério | Código | Testes | Status |
|-----------|----------|--------|--------|--------|
| REQ-061 — servidor MCP somente leitura | AC-075, AC-084 | `features/mcp/server.py`, `tools.py`, `main.py`, `config/settings.py` | `test_mcp_server_tools.py` (8), `test_mcp_server_endpoint.py` (6), `test_mcp_server_tools.py` (RN-028) | concluido |
| REQ-062 — token bearer gerado pelo dono | AC-075, AC-076 | `features/mcp/service.py`, `repository.py`, `models.py`, `router.py`, `V014__mcp.sql` | `test_mcp_tokens.py` (13), `test_mcp_guard.py` (6), `mcp.spec.ts` | concluido |
| REQ-063 — auditoria de toda chamada MCP | AC-077 | `features/mcp/server.py` (middleware `mcp_tool_called`), `service.py`, `router.py` | `test_mcp_server_endpoint.py` (varredura de segredos), `test_mcp_tokens.py` | concluido |
| REQ-064 — habilitar/desabilitar pelo dono | AC-078 | `features/mcp/server_auth.py` (três camadas), `router.py` (`GET/PATCH /mcp/config`) | `test_mcp_guard.py` (6), `test_session_required.py`, `mcp.spec.ts` (toggle) | concluido |
| REQ-065 — cadastro de servidores externos | AC-079 | `features/mcp/connector.py`, `repository.py`, `router.py`, `V014__mcp.sql` | `test_mcp_connector_import.py` (12), `mcp.spec.ts` | concluido |
| REQ-066 — descoberta das ferramentas | AC-079 | `features/mcp/connector.py` (`discover_tools`), `naming.py` | `test_mcp_connector_import.py`, `test_mcp_naming.py` (14), validação ao vivo (`test` 200) | concluido |
| REQ-067 — chamadas externas por agentes | AC-080 | `features/chat/proposals.py` (branch `ferramenta_externa`), `features/mcp/runner.py`, `worker/__main__.py` | `test_external_tool_flow.py` (12), `test_worker_composition.py` | concluido |
| REQ-068 — credenciais criptografadas | AC-081 | `features/mcp/vault.py` (Fernet fail-closed), `connector.py`, `repository.py` | `test_mcp_vault.py` (11), `test_mcp_connector_import.py`, validação ao vivo (API sem claro) | concluido |
| REQ-069 — falha de conector não derruba o chat | AC-082 | `features/mcp/runner.py` (DEAD sem retry — V-02) | `test_external_tool_flow.py` (conector inatingível/timeout) | concluido |
| REQ-070 — desabilitar servidor/revogar ferramenta | AC-083 | `features/mcp/router.py`, `runner.py` (revalidação V-06), `permissions/router.py` (`PATCH`/`DELETE /tools/{id}/permission`) | `test_tools_api.py` (+2), `test_external_tool_flow.py`, `test_mcp_connector_import.py` (cascade) | concluido |
| RNF-015 — segurança (bearer, segredos fora de logs) | AC-077, AC-081 | `features/mcp/models.py`, `server_auth.py`, `vault.py` | `test_mcp_tokens.py`, `test_mcp_vault.py`, `test_mcp_server_endpoint.py` | concluido |
| RNF-016 — local-first, sem nuvem obrigatória | — | `features/mcp/server.py` (montagem local na API existente) | `test_mcp_server_endpoint.py` (app real in-process), validação ao vivo em compose local | concluido |
| RN-027 — permissões reusadas (PermissionGuard) | AC-079, AC-080, AC-083 | `features/chat/proposals.py` | `test_external_tool_flow.py` (LIVRE/CONDICIONADA/PROTEGIDA/negado) | concluido |
| RN-028 — somente leitura (sem escrita/execução) | AC-075, AC-084 | `features/mcp/tools.py` | `test_mcp_server_tools.py` (8), validação ao vivo (`tools/list` = 5 ferramentas `read_only_hint=True`) | concluido |
| RN-029 — sem uso sem cadastro explícito | — | `features/mcp/connector.py` (validação de URL + cadastro) | `test_mcp_connector_import.py` (V-07), `test_external_tool_flow.py` (nome desconhecido descartado) | concluido |

### Critérios de aceite (spec §19 atualizada)

| AC | Requisito | Evidência principal | Status |
|----|-----------|---------------------|--------|
| AC-075 | REQ-061/062, RN-028 | `test_mcp_server_endpoint.py` (handshake SDK real) + validação ao vivo (initialize/list/call; bearer inválido 401) | concluido |
| AC-076 | REQ-062 | `test_mcp_tokens.py` + `mcp.spec.ts` (criar/revogar, segredo 1×) + validação ao vivo (revogação 204) | concluido |
| AC-077 | REQ-063, RNF-015 | `test_mcp_server_endpoint.py` (auditoria sem segredos) + `test_mcp_tokens.py` | concluido |
| AC-078 | REQ-064 | `test_mcp_guard.py` + `mcp.spec.ts` (toggle com restauração) | concluido |
| AC-079 | REQ-065/066, RN-027 | `test_mcp_connector_import.py` + `mcp.spec.ts` + validação ao vivo (cadastro/test/import com classificação) | concluido |
| AC-080 | REQ-067, RN-027 | `test_external_tool_flow.py` (LIVRE/CONDICIONADA/PROTEGIDA + resultado no chat) | concluido |
| AC-081 | REQ-068, RNF-015 | `test_mcp_vault.py` + `test_mcp_connector_import.py` (API sem claro) + validação ao vivo | concluido |
| AC-082 | REQ-069 | `test_external_tool_flow.py` (conector fora do ar: chat continua, ferramenta reporta erro) | concluido |
| AC-083 | REQ-070, RN-027 | `test_external_tool_flow.py` (revogação bloqueia execução) + `test_tools_api.py` (DELETE permission) | concluido |
| AC-084 | RN-028, REQ-061 | `test_mcp_server_tools.py` + validação ao vivo (`tools/list` somente as 5 de leitura) | concluido |

## 3. Checklist da Entrega

- [x] Escopo implementado conforme specification aprovada (REQ-061..070,
      RNF-015/016, RN-027..029 — matriz acima; desvios registrados no §9 do
      plano: rota `DELETE /tools/{id}/permission` e setting `mcp_allowed_hosts`)
- [x] Critérios de aceite cobertos por testes (AC-075..084 — tabela acima;
      90 testes novos dedicated ao run + ajustes em suítes vigentes)
- [x] Standards aplicáveis verificados (ruff `E,F,I,UP,B,SIM,ANN` limpo;
      mypy strict limpo; Playwright standard; marcadores `SDD:` validados por
      `check_traceability.py`)
- [x] Segurança, observabilidade e operação consideradas (bearer fail-closed
      em 3 camadas; vault Fernet fail-closed; auditoria sem segredos;
      `HANNA_MCP_ALLOWED_HOSTS`/DNS rebinding; redação no backup; seção MCP
      no README com cenário LAN)
- [x] Documentação atualizada (README, `.env.example` raiz + back,
      `testing-evidence.md`, guias in-app V-05)
- [x] Revisão independente pré-PR realizada em contexto novo —
      `docs/domains/hanna/integracoes-mcp/reviews/integracoes-mcp-independent-review.md`
      (veredito **Apto para PR**: 0 BLOCKER, 0 REQUIRED, 1 RISK, 3 SUGGESTION).
      RISK 1 (escopo de `user_id` em `hanna_get_conversation`), SUGGESTION 2
      (origens `https://` em hosts extras) e SUGGESTION 3 (restauração de
      estado no e2e de toggle) **corrigidos**; SUGGESTION 4 (default `''` de
      `mcp_tokens.label`) aceita como dívida técnica documentada no §9 do
      plano. Relatório não aprova o PR — a aprovação é o gate `codeReview`.

## 4. Justificativas de Não Aplicabilidade

| Item | Justificativa |
|------|---------------|
| — | Nenhum item não aplicável nesta entrega. |

## 5. Evidências

- `docs/domains/hanna/integracoes-mcp/testing-evidence.md` — suítes
  (551/551 backend; Playwright 31/31 com `mcp.spec.ts` 6/6), validação ao
  vivo do servidor e do conector com SDK oficial `mcp` v2.
- `python3 sdd/scripts/check_traceability.py` (execução desta etapa) — zero
  `sem marcador` para os IDs da feature; ruído `marcador desconhecido` de
  outras features documentado na seção 1.
- Commits `284721d..966dc23` (passos 1–7 + gate implementation aprovado pelo
  PO em 2026-12-11).

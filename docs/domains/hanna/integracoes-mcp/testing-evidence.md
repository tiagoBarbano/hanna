# Evidências de teste — Integrações MCP

- **Run:** `integracoes-mcp`
- **Data:** 2026-12-11
- **Spec:** `docs/domains/hanna/integracoes-mcp/specification.md`
- **Plano:** `docs/domains/hanna/integracoes-mcp/implementation-plan.md`
  (ressalvas V-01..V-09 incorporadas na revisão de 2026-12-11)
- **Avaliação de dependências:** `docs/domains/hanna/integracoes-mcp/dependency-assessment.md`
  (`sdd-vulnerability` + `sdd-license-compliance`, ambas APROVADO COM RESSALVAS)

## 1. Suítes automatizadas

| Validação | Resultado |
|-----------|-----------|
| `pytest` (completa, testcontainers pgvector) | **551/551** (baseline 466 + 85 novos/ajustados do run) |
| `ruff check` / `mypy src` | limpos |
| Front `npm run lint` / `typecheck` / `build` | limpos (rota `/mcp` estática no build) |
| Playwright `mcp.spec.ts` | **6/6** contra a pilha compose real |
| Playwright (suíte completa) | **31/31** (primeira rodada completa teve 5 falhas de timing sob carga paralela do worker — chat/agent_run concorrentes; 9/9 ao isolar os specs afetados e 31/31 na re-execução completa; flakes pré-existentes não relacionados ao run) |

### Novos testes do run

| Arquivo | Cobertura | AC/RN |
|---------|-----------|-----|
| `tests/unit/test_mcp_vault.py` (11) | Fernet fail-closed sem chave; roundtrip; redação `<redacted>` em logs/exceções | REQ-068, RNF-015, AC-081 (parcial) |
| `tests/unit/test_mcp_naming.py` (14) | convenção `<server_slug>__<tool_slug>` (lower-ascii), colisão, sanização | decisão 8, AC-079 (parcial) |
| `tests/unit/test_mcp_tokens.py` (13) | segredo `token_urlsafe(32)` exibido 1×; hash SHA-256 only; validação em tempo constante; revogação idempotente; auditoria sem segredos | REQ-062/063, AC-076/077, RNF-015 |
| `tests/unit/test_mcp_server_tools.py` (8) | clamp 1–100; `ToolError` legível; sem vazamento de user_id/embedding | REQ-061, AC-078 (parcial) |
| `tests/integration/test_mcp_guard.py` (6) | guarda bearer em 3 camadas (env ∧ toggle ∧ token); recusas 401/403 auditadas `mcp_request_denied` | decisão 5, AC-075, AC-084 |
| `tests/integration/test_mcp_server_endpoint.py` (6) | handshake SDK real (initialize/list/call) no app montado; varredura de segredos na auditoria | AC-075/077/078, RNF-016 |
| `tests/integration/test_mcp_connector_import.py` (12) | servidor externo SDK real in-process (`httpx2.ASGITransport`): credencial criptografada/API sem claro; V-07 (URL inválida recusada com mensagem clara); 409 nome duplicado; descoberta real; classificação por annotation; reimportação preserva grant (V-09); cascade de remoção; auditoria sem segredos; fail-closed sem chave | REQ-065..070, AC-079/081/083 (parcial) |
| `tests/integration/test_external_tool_flow.py` (12) | branch `ferramenta_externa`: LIVRE sem cartão; CONDICIONADA com registro; PROTEGIDA cartão; negado descarte auditado; nome desconhecido descartado; aprovação→sweep→job→runner end-to-end (resultado no chat + atividade + auditoria); revogação de grant e servidor desabilitado bloqueiam execução (V-06); conector inatingível/timeout falham sem vazar credencial; job DEAD sem retry (V-02/AC-082); aprovação expirada não executa (RN-003) | RN-027, decisão 6, AC-080/082/083, V-02/V-06 |
| `tests/integration/test_tools_api.py` (+2 = 8) | `DELETE /api/v1/tools/{id}/permission`: revogação remove grant e audita `tool_permission_revoked`; idempotência sem grant | AC-083 (desvio registrado no §9) |
| `tests/integration/test_session_required.py` (ajustado) | `PROTECTED_PATHS` estendido com `/api/v1/mcp` | V-04 |
| `tests/e2e/mcp/mcp.spec.ts` (5 specs, 6 execuções) | token criar/revogar (segredo 1×, ausente da listagem); guias com endpoints corretos (V-05); conector CRUD sem expor credencial + confirmação de cascade; URL inválida com mensagem amigável; toggle com restauração do estado | REQ-061..070, AC-076/079/081/083 |

## 2. Validação ao vivo — servidor MCP (cliente real, pilha compose)

Executada contra a pilha Docker real (`hanna-api-1` healthy, `localhost:8001`),
com **SDK oficial `mcp` v2** (`streamable_http_client` + `ClientSession`) —
exatamente a forma documentada no README. Camadas habilitadas temporariamente
para a validação (`HANNA_MCP_SERVER_ENABLED=true` via `.env` + toggle do app
via `PATCH /api/v1/mcp/config`), **restauradas ao default (off) ao final**.

| Verificação | Resultado | Evidência |
|-------------|-----------|-----------|
| Handshake Streamable HTTP com bearer | ✅ | `initialize: server='hanna' protocol=2025-11-25` |
| `tools/list` | ✅ | 5 ferramentas: `hanna_search_memory`, `hanna_list_conversations`, `hanna_get_conversation`, `hanna_list_schedules`, `hanna_list_tasks` |
| Annotations read-only | ✅ | `read_only_hint=True` nas 5 ferramentas |
| `tools/call hanna_list_tasks` | ✅ | `is_error=False`; retornou 1 tarefa real do dono (`{"count": 1, "tasks": [...]}`) |
| Sem vazamento de segredos | ✅ | varredura de `sk-`/`token=`/`credential`/`Bearer` nos artefatos de `tools/list` + resposta → negativo |
| Token inválido (negativo) | ✅ | `POST /mcp` com bearer inválido → **HTTP 401** (guarda fail-closed, decisão 5) |
| Token de validação revogado | ✅ | `DELETE /api/v1/mcp/tokens/{id}` → 204; listagem mostra `revoked=true` |

## 3. Validação ao vivo — conector externo (servidor MCP real)

Mini servidor MCP (SDK oficial, processo standalone na porta 8123 do host,
tools `get_weather` `read_only_hint=True` e `create_issue`
`destructive_hint=True`) registrado como conector na pilha via API real,
alcançado pelo contêiner api pelo gateway do bridge (`172.18.0.1`).

| Verificação | Resultado | Evidência |
|-------------|-----------|-----------|
| `POST /mcp/servers` (cadastro) | ✅ | servidor criado (URL http válida — V-07) |
| `POST /mcp/servers/{id}/test` | ✅ | HTTP 200 — `tool_count=2`, tools descobertas: `get_weather`, `create_issue` |
| `POST /mcp/servers/{id}/import` | ✅ | classificação por annotation (decisão 8): `mock-externo-validacao__get_weather` → **CONDICIONADA**; `mock-externo-validacao__create_issue` → **PROTEGIDA**; nomes `<server_slug>__<tool>` + `external_name` corretos |
| `GET /mcp/servers/{id}/tools` | ✅ | 2 ferramentas habilitadas com permissões classificadas |
| `DELETE /mcp/servers/{id}` (cascade) | ✅ | HTTP 204 — ferramentas/permissões removidas em cascata (V014); auditoria `mcp_server_deleted` |

## 4. Docs e configuração (passo 7)

- `app/README.md` — seção **"MCP — servidor e conectores externos"**:
  habilitação em duas camadas, exemplo com SDK oficial, tabela de envs
  (`HANNA_MCP_CREDENTIAL_KEY`, `HANNA_MCP_ALLOWED_HOSTS`), geração da chave
  Fernet (**correção factual**: `openssl rand -base64 32` puro não é sempre
  urlsafe — usar `Fernet.generate_key()` ou `openssl rand -base64 32 | tr '+/' '-_'`),
  redação da chave no backup (denylist vigente de `scripts/backup.sh`:
  nomes contendo `KEY`/`CREDENTIAL`/`TOKEN` viram `<redacted>` no
  `config.gpg`; credenciais ficam criptografadas e nunca entram no dump),
  cenário LAN documentado (QO-002: mudança no mapeamento de porta do compose
  + bearer obrigatório + `HANNA_MCP_ALLOWED_HOSTS` + 421 fora da allowlist),
  resumo dos guias GitHub/Jira/Figma (V-05) e limites do conector v1
  (somente Streamable HTTP; sem stdio/SSE; URLs `http`/`https` sem
  credenciais embutidas nem fragmento — V-07);
- `app/back/.env.example` — seção "Integrações MCP" com as três variáveis
  comentadas, geração da chave e nota de fail-closed;
- `.env.example` (raiz) + `docker-compose.yml` — mesma seção/interpolação
  (passo 6); `HANNA_MCP_SERVER_ENABLED` default `false` em ambas as camadas.

## 5. Pendências registradas (não bloqueantes para o gate)

| Item | Estado |
|------|--------|
| VULN-001 — lockfile/hash pinning em `app/back` | aberta (recomendação de processo; `dependency-assessment.md`) |
| LIC-001 — licença do repositório | aberta (exigida antes de exposição pública; PoC interno sem distribuição) |
| Aceite de "falha de conector sem notificação in-app" (§3 da spec) | registrado no gate `planValidation` |

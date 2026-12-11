# HANNA Backend

API FastAPI do assistente pessoal local HANNA (MVP).
Planejamento e requisitos: `docs/domains/hanna/mvp/` (raiz do workspace).

## Stack

- Python 3.12+ (testado em 3.13), FastAPI, asyncpg, PostgreSQL + pgvector
- Argon2 para hash de senha; sessões server-side com token opaco em cookie
- Alembic para migrations (V001–V009)
- ruff (lint/format) + mypy (strict) + pytest (unit/integration)

## Desenvolvimento local

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"

# Banco (docker compose na raiz do workspace):
#   docker compose up -d postgres   (host 5433 -> container 5432)
export HANNA_DATABASE_URL=postgresql://hanna:hanna_dev@localhost:5433/hanna
export HANNA_SINGLE_USER_PASSWORD=<senha-do-usuario-single-user>

# Migrations:
alembic upgrade head

# API:
uvicorn --factory hanna.main:create_app --reload --port 8000

# Qualidade:
ruff check . && ruff format --check . && mypy
pytest
```

## Autenticação (passo 2 do plano §7)

- Usuário single-user bootstrapped no startup a partir de
  `HANNA_SINGLE_USER_USERNAME`/`HANNA_SINGLE_USER_PASSWORD` (RN-006).
- `POST /api/v1/auth/login` → cookie HttpOnly+Secure+SameSite com token
  opaco (hash SHA-256 armazenado em `user_sessions.token_hash`).
- Middleware protege todas as rotas exceto `/api/v1/health`,
  `/api/v1/auth/login`, docs OpenAPI (AC-017).
- Configuração exclusivamente via ambiente (prefixo `HANNA_`); ver
  `.env.example`. Nenhum segredo hardcoded.

## Transporte seguro — HTTPS (passo 13; RNF-003/AC-019)

O trânsito deve ser criptografado fora do ambiente de desenvolvimento local.
Duas formas suportadas:

1. **Proxy reverso termina o TLS** (recomendado em produção): o Caddy faz
   HTTP→HTTPS automático e encaminha para a API em `127.0.0.1:8001`.
   Exemplo em `deploy/Caddyfile`. A API continua em http local, mas exige
   `HANNA_SECURE_COOKIES=true` para que o cookie de sessão só trafegue
   sobre HTTPS.
2. **TLS direto no uvicorn**: defina o par `HANNA_TLS_CERTFILE` +
   `HANNA_TLS_KEYFILE` (PEM) e suba com `python -m hanna.serve` — o uvicorn
   termina o HTTPS nas settings `server_host`/`server_port`. O par é
   obrigatório: apenas um dos dois é recusado na validação de settings.

Regras aplicadas por validação de settings (falha no boot se violadas):

- `HANNA_ENVIRONMENT=prod` exige `HANNA_SECURE_COOKIES=true` (sem cookie
  de sessão em trânsito não criptografado);
- dev local pode usar `HANNA_SECURE_COOKIES=false` com http (documentado
  no `.env.example`; o compose local usa default `false`).

Health check público (sem sessão): `GET /api/v1/health` (RNF-005) — usado
pelos healthchecks do compose e pelo proxy.

## Backup protegido (passo 13; RNF-003/AC-019)

`scripts/backup.sh` — rotina agendável de backup do PostgreSQL:

- `pg_dump` (formato custom, comprimido) → criptografia **gpg simétrica
  AES256** no destino → **verificação** (descriptografa em temporário e
  valida a estrutura com `pg_restore --list`) → retenção;
- permissões restritas: destino `700`, backup `600`, passphrase obrigatoriamente `600`
  (o script falha se a passphrase estiver permissiva); temporários removidos
  por `trap` em qualquer caminho de falha;
- configuração exclusivamente por ambiente (ver `.env.example`):
  `HANNA_BACKUP_DIR`, `HANNA_BACKUP_PASSPHRASE_FILE`, `HANNA_POSTGRES_PASSWORD`,
  `HANNA_BACKUP_RETENTION_DAYS` (default 30 dias); nenhum segredo hardcoded;
- o destino deve residir em armazenamento criptografado (ex.: LUKS) ou com
  acesso restrito ao host — a criptografia gpg protege em trânsito/repouso,
  mas a passphrase é a raiz de confiança;
- agendamento (cron diário às 03:00, exemplo completo no cabeçalho do
  script):
  `0 3 * * * ... bash /caminho/app/back/scripts/backup.sh >> /var/log/hanna-backup.log 2>&1`;
- o script deve ficar com modo `600` (`chmod 600 scripts/backup.sh`); a
  execução é via `bash scripts/backup.sh`.

Testes: `tests/unit/test_transport_encryption_and_backup.py` (SDD:
RNF-003/AC-019) — inclui round-trip com gpg real quando disponível.

## Backup e restauração no app (backup-restauracao)

Feature `docs/domains/hanna/backup-restauracao/` (REQ-054..060): backup
agendado pelo worker com verificação e restauração **somente por ação
humana** (RN-026) pela página `/backup`. Complementa o `scripts/backup.sh`
da seção anterior (o app o utiliza como rotina).

### Habilitação (opt-in; produção)

A feature é **desligada por padrão**. Para habilitar (dev ou produção):

```bash
HANNA_BACKUP_ENABLED=true                # liga o job backup_daily no worker
HANNA_BACKUP_INTERVAL_SECONDS=21600      # default 6 h (QO-001)
HANNA_BACKUP_RETENTION_DAYS=30           # retenção (0 = mantém tudo)
HANNA_BACKUP_RESTORE_TIMEOUT_SECONDS=300 # timeout do restore
HANNA_BACKUP_CONFIG_FILE=/run/hanna/backup-config.env  # ver abaixo
```

Infra (já no `docker-compose.yml` da raiz): volume `hanna_backups`
(worker rw, api ro) + passphrase gpg via bind-mount read-only com modo
`600` no host (`secrets/backup.pass`, uid 10001). O destino deve residir
em armazenamento criptografado ou com acesso restrito ao host.

**Arquivo de configuração (V-01):** `HANNA_BACKUP_CONFIG_FILE` aponta o
arquivo copiado a cada execução como artefato `hanna-<ts>.config.gpg`
(**redigido**: chaves sensíveis e valores com credencial embutida viram
`<redacted>`). No dev compose, o `.env` da raiz é montado read-only no
worker em `/run/hanna/backup-config.env`. Em produção, fixe a fonte por
forma de deploy (ex.: arquivo dedicado montado read-only) — a ausência do
arquivo com a variável definida **falha a execução (fail-closed)**, nunca
silencia.

### Restauração pelo app (REQ-059)

`POST /api/v1/backups/restore` (autenticado) enfileira o job
`backup_restore` com `max_attempts=1` — **sem retry automático**: uma nova
tentativa exige nova ação humana. O job gera primeiro um snapshot do banco
atual (fail-closed: falha do snapshot aborta o restore) e então executa
`pg_restore --clean --if-exists --no-owner` sob lock compartilhado com o
backup. O resultado fica visível na página `/backup` (lista de cópias +
último resultado; cópias órfãs aparecem como verificação `desconhecida`).

Limite operacional (B-03 da revisão independente): **não desligue
`HANNA_BACKUP_ENABLED` com jobs `backup_restore` pendentes** — após um
restart com a flag desligada o handler não é registrado e o job enfileirado
fica órfão até `DEAD` (falha sem efeito destrutivo).

### Restauração manual do `.env` (QO-002)

O artefato `hanna-<ts>.config.gpg` tem os segredos **redigidos** por
design (RNF-013): ele serve para recuperação de configuração não sensível,
não das credenciais. Para restaurar o `.env` após um desastre:

1. Descriptografe o artefato com a passphrase vigente:
   `gpg --batch --pinentry-mode loopback --passphrase-file secrets/backup.pass --decrypt hanna-<ts>.config.gpg > config-restaurado.env`;
2. Revise o arquivo e **re-preencha manualmente** os valores que estão
   como `<redacted>` (senhas, URLs com credencial etc.) — eles não
   estiveram no artefato;
3. Substitua o arquivo de configuração usado pelo deploy (ex.: o `.env` da
   raiz no dev) e **reinicie os contêineres** (`docker compose up -d
   --force-recreate`) para que as novas variáveis sejam carregadas;
4. Confirme que o banco restaurado está acessível e que o próximo job
   `backup_daily` conclui com sucesso (página `/backup`).

Observação: o restore pelo app recria as tabelas a partir do dump —
registros de `jobs`/`activities` criados após o snapshot do artefato
restaurado são perdidos (comportamento esperado de restauração destrutiva;
o rastro auditável é `audit_logs` → `BackupRestaurado`).

## Agendamentos de tarefas (agendamentos-tarefas)

Rotinas recorrentes criadas pelo usuário autenticado (REQ-016..021). A
feature é **opt-in** no worker: nada roda sem `HANNA_SCHEDULES_ENABLED`.

Variáveis novas (defaults seguros — plano §4.5):

| Variável | Default | Descrição |
|----------|---------|-----------|
| `HANNA_SCHEDULES_ENABLED` | `false` | Habilita varredura + execução no worker |
| `HANNA_SCHEDULES_SWEEP_INTERVAL_SECONDS` | `30` | Intervalo da varredura |
| `HANNA_SCHEDULES_DEFAULT_TIMEZONE` | `UTC` | Timezone padrão (IANA) |
| `HANNA_SCHEDULES_CATCHUP_MAX_OCCURRENCES` | `1` | Ocorrências perdidas retomadas (`0` desliga) |
| `HANNA_SCHEDULES_COMMANDS_ENABLED` | `false` | Libera `comando_local` (só após F-01/F-02) |
| `HANNA_EXTERNAL_ENABLED` | `false` | Trava global de divulgação externa (existente) |
| `HANNA_EXTERNAL_TIMEOUT_SECONDS` | `10` | Timeout de leitura do fetch externo |
| `HANNA_EXTERNAL_CONNECT_TIMEOUT_SECONDS` | `5` | Timeout de conexão |
| `HANNA_EXTERNAL_MAX_RETRIES` | `2` | Retries limitados (429/5xx) |
| `HANNA_EXTERNAL_MAX_RESPONSE_BYTES` | `1048576` | Teto de resposta (1 MiB) |
| `HANNA_EXTERNAL_MIN_REQUEST_INTERVAL_SECONDS` | `2.0` | Rate limit por host |
| `HANNA_COINGECKO_BASE_URL` | `https://api.coingecko.com/api/v3` | Base URL do CoinGecko |

Garantias: inferência 100% local; acesso externo somente por agendamento
com `external_provider` declarado **e** `HANNA_EXTERNAL_ENABLED=true`
(divulgação auditada antes/depois da requisição — AC-028/AC-029);
provedores limitados a registro fechado com `https://` (V-03).

## MCP — servidor e conectores externos (integracoes-mcp)

Feature `docs/domains/hanna/integracoes-mcp/` (REQ-061..070): expõe o HANNA
como servidor MCP **somente leitura** no path `/mcp` da API existente
(QO-002/decisão 2 — sem porta/serviço novo) e conecta **servidores MCP
externos** (GitHub, Jira, Figma, outros) como fonte de ferramentas no chat.
Ambos são **opt-in**, desligados por padrão (REQ-061).

### Servidor MCP — habilitação (duas camadas)

O mount só responde com **as duas camadas ligadas** (decisão 5 —
fail-closed; recusas são auditadas como `mcp_request_denied`):

| Camada | Como ligar |
|--------|------------|
| Deployment | `HANNA_MCP_SERVER_ENABLED=true` (env — `docker-compose.yml` já interpola do `.env`) |
| App | toggle na página **MCP** (`/mcp`) — REQ-064 |

O acesso exige **token bearer** criado na página (segredo exibido **uma
única vez** na criação; no banco só o hash SHA-256 — REQ-062/063/
AC-076/077). Ferramentas expostas (somente leitura, annotation
`read_only_hint=true`): `hanna_search_memory`, `hanna_list_conversations`,
`hanna_get_conversation`, `hanna_list_schedules`, `hanna_list_tasks`.

Exemplo com o SDK oficial (`mcp` v2, Streamable HTTP — mesma forma usada
nos testes de integração):

```python
import httpx2
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

async with httpx2.AsyncClient(
    headers={"Authorization": f"Bearer {token}"}
) as http_client, streamable_http_client(
    "http://localhost:8001/mcp", http_client=http_client
) as (read_stream, write_stream):
    async with ClientSession(read_stream, write_stream) as session:
        await session.initialize()
        tools = await session.list_tools()
```

### Conectores externos e chave de credenciais (REQ-065..070)

| Variável | Default | Descrição |
|----------|---------|-----------|
| `HANNA_MCP_CREDENTIAL_KEY` | — | Chave Fernet das credenciais de conectores (32 bytes base64 **urlsafe**); vive **fora do banco**; ausente → salvar/atualizar credencial **falha fechado** (REQ-068) |
| `HANNA_MCP_ALLOWED_HOSTS` | — | Hosts extras aceitos no header `Host` do servidor (CSV, ex.: `192.168.1.50:8001`); loopbacks sempre permitidos (DNS rebinding — V-03) |

Geração da chave — o Fernet **rejeita** base64 padrão com `+`/`/`
(`openssl rand -base64 32` puro nem sempre serve):

```bash
python3 -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
# alternativa: openssl rand -base64 32 | tr '+/' '-_'
```

- O backup **redige** a chave pela denylist vigente de
  `app/back/scripts/backup.sh` (nomes contendo `KEY`/`CREDENTIAL`/`TOKEN`
  viram `<redacted>` no artefato `config.gpg`); a chave também nunca entra
  no dump do banco (credenciais ficam criptografadas em repouso).
- A credencial do conector **nunca** é retornada pela API após salva (a UI
  exibe apenas o indicador `has_credential`).
- Ferramentas importadas seguem a convenção `<server_slug>__<tool>` e são
  classificadas por annotation MCP na importação (`read_only_hint=true` →
  `CONDICIONADA`; demais → `PROTEGIDA`), ajustáveis por ferramenta na
  página **MCP** (V-09; revogação via `DELETE /api/v1/tools/{id}/permission`).
  Remover o servidor cascateia ferramentas/permissões/histórico de execuções
  (`audit_logs` sobrevivem).
- Chamadas externas no chat passam pelo `PermissionGuard` (RN-027):
  LIVRE/CONDICIONADA executam imediato (job `external_tool_call` com
  `max_attempts=1` — **sem reexecução automática**, V-02); PROTEGIDA gera
  cartão de aprovação; o runner **revalida** ferramenta/permissão/servidor
  no instante da execução (V-06).

### Exposição em LAN (QO-002 — mudança documentada)

Por padrão o compose publica a API **somente em loopback**
(`127.0.0.1:8001`). Para expor na LAN, altere o mapeamento de porta no
`docker-compose.yml` (ex.: `"8001:8000"` ou um IP específico),
**mantendo o bearer obrigatório** (`/mcp` não usa autenticação por cookie).
Declare o host em `HANNA_MCP_ALLOWED_HOSTS` — o `transport_security` do SDK
recusa com **421** pedidos cujo header `Host` está fora da allowlist
(proteção contra DNS rebinding):

```bash
HANNA_MCP_SERVER_ENABLED=true
HANNA_MCP_ALLOWED_HOSTS=192.168.1.50:8001   # host:port como os clientes verão
```

### Guias de conexão (resumo — V-05)

Os guias completos com passo a passo ficam na página **MCP** (`/mcp`).
Fatos verificados na plan-validation §2.5:

| Serviço | Endpoint (Streamable HTTP) | Autenticação | Observações |
|---------|----------------------------|--------------|-------------|
| GitHub | `https://api.githubcopilot.com/mcp/` | Bearer (PAT ou OAuth) | Variante somente leitura `…/mcp/readonly`; o repo open-source `github/github-mcp-server` usa **stdio** (container local) e não se encaixa no conector v1 (somente HTTP) |
| Jira (Atlassian) | `https://mcp.atlassian.com/v1/mcp` | OAuth 2.1 ou API token via Basic (`email:token`) | O endpoint legado `/v1/sse` foi **descontinuado em 2026-06-30** |
| Figma (Dev Mode) | `http://127.0.0.1:3845/mcp` | Nenhuma (app desktop local) | Exige o app desktop do Figma com o Dev Mode MCP Server ativo; com a HANNA em contêiner → `http://host.docker.internal:3845/mcp` |

O conector v1 alcança apenas **Streamable HTTP** (sem stdio/SSE); URLs de
conector devem ser `http`/`https`, sem credenciais embutidas nem fragmento
(V-07 — recusa com mensagem clara).

## Estrutura

```
src/hanna/
  main.py            # fábrica da aplicação (create_app)
  config/            # settings (pydantic-settings, prefixo HANNA_)
  shared/            # db, security, exceptions, logging, events
  features/<feature>/# router → service → repository + dto/
  migrations/        # Alembic (async) + SQL V001–V009
tests/
  unit/              # sem banco
  integration/       # testcontainers (pgvector/pgvector:pg16)
```

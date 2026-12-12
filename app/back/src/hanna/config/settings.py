"""Settings da aplicação por ambiente.

Todas as variáveis usam o prefixo ``HANNA_``. Nenhuma credencial é
hardcoded: a senha do usuário single-user e a senha do banco devem vir
de configuração/ambiente (ver ``.env.example``).
"""

from functools import lru_cache
from typing import Literal

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Configuração da aplicação HANNA."""

    model_config = SettingsConfigDict(
        env_prefix="HANNA_",
        env_file=".env",
        extra="ignore",
    )

    environment: str = Field(default="dev", description="Ambiente (dev/prod).")
    database_url: str = Field(
        default="",
        description=(
            "DSN asyncpg do PostgreSQL (HANNA_DATABASE_URL). Obrigatório em runtime; "
            "validado ao criar a aplicação (ver ``main.create_app``)."
        ),
    )
    cors_origins: list[str] = Field(
        default_factory=lambda: ["http://localhost:3000"],
        description="Origens permitidas do frontend (JSON no ambiente).",
    )

    session_cookie_name: str = Field(default="hanna_session")
    session_ttl_hours: int = Field(default=12, ge=1, le=720)
    secure_cookies: bool = Field(
        default=True,
        description=(
            "True em produção (HTTPS). Pode ser False apenas em dev local http."
        ),
    )
    samesite_cookie: Literal["lax", "strict", "none"] = Field(default="lax")

    # Transporte seguro (passo 13 — RNF-003/AC-019).
    # SDD: RNF-003, AC-019
    server_host: str = Field(
        default="0.0.0.0",
        description="Host de escuta do servidor da API (HANNA_SERVER_HOST).",
    )
    server_port: int = Field(
        default=8000, ge=1, le=65535, description="Porta do servidor da API."
    )
    tls_certfile: str | None = Field(
        default=None,
        description=(
            "Certificado TLS (PEM) para HTTPS direto no uvicorn "
            "(HANNA_TLS_CERTFILE). Par obrigatório com HANNA_TLS_KEYFILE; "
            "alternativa: reverse proxy termina o TLS (ver README/deploy)."
        ),
    )
    tls_keyfile: str | None = Field(
        default=None,
        description="Chave TLS (PEM) — par de HANNA_TLS_CERTFILE (HANNA_TLS_KEYFILE).",
    )

    @field_validator("tls_certfile", "tls_keyfile", mode="before")
    @classmethod
    def _empty_tls_value_is_none(cls, value: object) -> object:
        """Trata string vazia como ausente (compose passa defaults vazios)."""
        if isinstance(value, str) and not value.strip():
            return None
        return value

    @model_validator(mode="after")
    def _validate_transport_security(self) -> "Settings":
        """Exige trânsito criptografado em produção (RNF-003/AC-019).

        - ``HANNA_ENVIRONMENT=prod`` exige ``HANNA_SECURE_COOKIES=true``
          (cookie de sessão só via HTTPS);
        - TLS direto exige o par certificado+chave (nenhum dos dois = proxy
          reverso termina o TLS, configuração documentada no README).
        """
        if self.environment == "prod" and not self.secure_cookies:
            raise ValueError(
                "HANNA_SECURE_COOKIES deve ser True quando HANNA_ENVIRONMENT=prod "
                "(trânsito HTTPS exigido — RNF-003/AC-019)."
            )
        if (self.tls_certfile is None) != (self.tls_keyfile is None):
            raise ValueError(
                "HANNA_TLS_CERTFILE e HANNA_TLS_KEYFILE devem ser definidos em par "
                "(ou nenhum dos dois — nesse caso o TLS é terminado por um proxy "
                "reverso, ver app/back/deploy/Caddyfile)."
            )
        return self

    single_user_username: str = Field(default="owner")
    single_user_password: str | None = Field(
        default=None,
        description=(
            "Senha inicial do usuário single-user (RN-006). Definida via ambiente; "
            "sem valor padrão — o boot cria o usuário apenas se esta senha existir."
        ),
    )

    # SDD: RN-003 — prazo fixado pela Specification (15 min) como default;
    # configurável em código conforme o plano §2.3.
    approval_ttl_minutes: int = Field(
        default=15,
        ge=1,
        le=24 * 60,
        description="Prazo de expiração de aprovações por operação (RN-003).",
    )

    # Inferência local (passo 6 — REQ-003; RN-009: apenas loopback).
    # SDD: REQ-003, RN-009
    inference_base_url: str = Field(
        default="http://127.0.0.1:8080/v1",
        description=(
            "Endpoint OpenAI-compatible do servidor de inferência local "
            "(llama-server). Obrigatoriamente loopback (RN-009)."
        ),
    )
    inference_model: str = Field(
        default="qwen2.5-7b-instruct-q4_k_m",
        description="Nome do modelo servido pelo servidor local.",
    )
    inference_api_key: str | None = Field(
        default=None,
        description=(
            "Token bearer opcional para endpoints OpenAI-compatible que "
            "exigem autenticação (nenhum valor é registrado em logs)."
        ),
    )
    inference_allow_non_loopback: bool = Field(
        default=False,
        description=(
            "Permite endpoint NÃO-loopback (decisão explícita do dono — "
            "desvia de RN-009, que exige inferência local; o default "
            "preserva RN-009). Logs registram o desvio no boot."
        ),
    )
    inference_timeout_seconds: float = Field(
        default=120.0, gt=0, description="Timeout por requisição de inferência."
    )
    inference_connect_timeout_seconds: float = Field(
        default=10.0, gt=0, description="Timeout de conexão com o servidor local."
    )
    inference_max_retries: int = Field(
        default=2,
        ge=0,
        le=5,
        description=(
            "Retries limitados em erros de transporte/5xx (sem fallback externo)."
        ),
    )
    inference_max_tokens: int = Field(default=512, ge=1, le=8192)
    inference_context_messages: int = Field(
        default=20,
        ge=2,
        le=200,
        description="Janela de histórico usada na montagem de contexto (REQ-004).",
    )
    inference_memory_limit: int = Field(
        default=5,
        ge=0,
        le=50,
        description="Quantidade de memórias recuperadas por similaridade (REQ-005).",
    )

    # Embeddings locais (passo 6 — REQ-005; RN-009: geração local).
    # SDD: REQ-005, RN-009
    embeddings_model: str = Field(
        default="paraphrase-multilingual-MiniLM-L12-v2",
        description="Modelo sentence-transformers local (multilingual, 384 dims).",
    )
    embeddings_device: str = Field(
        default="auto",
        description="Device do sentence-transformers (auto/cpu/cuda).",
    )

    # Sandbox Docker de comandos locais (passo 8 — RNF-002/RN-008/AC-018).
    # SDD: RNF-002, RN-008, AC-018
    sandbox_image: str = Field(
        default="busybox:stable-musl",
        description="Imagem mínima do contêiner de sandbox (plano §2.8).",
    )
    sandbox_timeout_seconds: float = Field(
        default=30.0,
        gt=0,
        le=600,
        description="Timeout obrigatório de execução no sandbox (AC-018).",
    )
    sandbox_cpus: float = Field(
        default=1.0,
        gt=0,
        le=8,
        description="Limite de CPU (fração) do contêiner de sandbox.",
    )
    sandbox_memory_limit: str = Field(
        default="256m",
        description="Limite de memória do contêiner (ex. ``256m``).",
    )
    sandbox_pids_limit: int = Field(
        default=128,
        ge=1,
        le=4096,
        description="Limite de PIDs (rlimit) do contêiner de sandbox.",
    )

    # SSE do chat (passo 7 — REQ-002).
    chat_sse_poll_interval_seconds: float = Field(
        default=0.4,
        gt=0,
        le=5,
        description="Intervalo do tailer do banco no stream SSE da conversa.",
    )

    # Worker (plano §1.1/§2.2/§2.3).
    worker_poll_interval_seconds: float = Field(
        default=1.0,
        gt=0,
        le=60,
        description="Intervalo do poller de jobs (despacho ~1 s).",
    )
    worker_job_batch_size: int = Field(default=5, ge=1, le=100)
    worker_job_max_attempts: int = Field(default=3, ge=1, le=10)
    worker_job_retry_base_seconds: float = Field(
        default=5.0,
        gt=0,
        description="Base do backoff exponencial de retry de jobs.",
    )
    worker_orphan_stale_seconds: float = Field(
        default=300.0,
        gt=0,
        description=(
            "Jobs RUNNING sem atualização há mais que este limite são "
            "reconciliados como órfãos no boot do worker."
        ),
    )

    # Controle de dados externos (passo 12 — RNF-004/RN-009).
    # SDD: RNF-004, RN-009, AC-020, AC-026
    external_enabled: bool = Field(
        default=False,
        description=(
            "Opt-in explícito para envio a serviços externos (RN-009). "
            "False por padrão: nenhum dado sai do ambiente local."
        ),
    )

    # Fetch externo somente-leitura do gateway (plano §4.5 — agendamentos).
    # SDD: REQ-018, RN-011, AC-028, AC-029
    external_timeout_seconds: float = Field(
        default=10.0, gt=0, description="Timeout de leitura do fetch externo."
    )
    external_connect_timeout_seconds: float = Field(
        default=5.0, gt=0, description="Timeout de conexão do fetch externo."
    )
    external_max_retries: int = Field(
        default=2,
        ge=0,
        le=5,
        description="Retries limitados em 429/5xx do fetch externo.",
    )
    external_max_response_bytes: int = Field(
        default=1_048_576,
        gt=0,
        description="Teto de resposta do fetch externo (1 MiB; streaming + abort).",
    )
    external_min_request_interval_seconds: float = Field(
        default=2.0,
        gt=0,
        description="Rate limit por host: intervalo mínimo entre requisições.",
    )
    coingecko_base_url: str = Field(
        default="https://api.coingecko.com/api/v3",
        description="Base URL do provedor CoinGecko (deve ser https:// — V-03).",
    )

    # Agendamentos de tarefas (plano §4.5 — agendamentos-tarefas).
    # SDD: REQ-016, REQ-017, RN-012, AC-027, AC-031
    schedules_enabled: bool = Field(
        default=False,
        description=(
            "Habilita a varredura e a execução de agendamentos no worker "
            "(opt-in; False por padrão)."
        ),
    )
    schedules_sweep_interval_seconds: float = Field(
        default=30.0,
        gt=0,
        le=600,
        description="Intervalo da varredura de ocorrências vencidas.",
    )
    schedules_default_timezone: str = Field(
        default="UTC",
        description="Timezone padrão (IANA) dos novos agendamentos.",
    )
    schedules_catchup_max_occurrences: int = Field(
        default=1,
        ge=0,
        le=10,
        description=(
            "Máximo de ocorrências perdidas executadas na retomada do worker "
            "(0 desliga; demais são auditadas como saltos)."
        ),
    )
    # Digest diário no mural (digest-diario-mural).
    # SDD: REQ-051, RNF-011
    digest_interval_seconds: float = Field(
        default=3600.0,
        gt=0,
        le=86400,
        description=(
            "Intervalo de regeneração do digest do dia no worker (QO-002; default 1 h)."
        ),
    )
    # Backup e restauração agendados (backup-restauracao).
    # SDD: REQ-054..060, RNF-013, RN-026
    backup_enabled: bool = Field(
        default=False,
        description=(
            "Habilita o job agendado de backup no worker e o handler de "
            "restauração na fila jobs (opt-in; False por padrão — "
            "precedente schedules_enabled)."
        ),
    )
    backup_dir: str = Field(
        default="/var/backups/hanna",
        description="Diretório destino dos backups (REQ-055/REQ-060).",
    )
    backup_passphrase_file: str | None = Field(
        default=None,
        description=(
            "Arquivo com a passphrase gpg (chmod 600 no host; apenas via "
            "arquivo, nunca em linha de comando — RNF-013)."
        ),
    )
    backup_config_file: str | None = Field(
        default=None,
        description=(
            "Arquivo de configuração copiado ao backup com redação de "
            "segredos (V-01/V-02); ausente → execução fail-closed (FALHOU)."
        ),
    )
    backup_interval_seconds: float = Field(
        default=21600.0,
        gt=0,
        le=604800,
        description=("Intervalo do backup agendado no worker (QO-001; default 6 h)."),
    )
    backup_retention_days: int = Field(
        default=30,
        ge=0,
        description="Retenção de cópias em dias (0 = não apaga — REQ-057).",
    )
    backup_restore_timeout_seconds: int = Field(
        default=300,
        gt=0,
        description=(
            "Timeout do pg_restore no job de restauração (RNF-014; banco de "
            "pequeno porte)."
        ),
    )
    schedules_commands_enabled: bool = Field(
        default=False,
        description=(
            "Libera criação de agendamentos ``comando_local`` (só após "
            "resolução de F-01/F-02 e seed da ferramenta)."
        ),
    )

    # Integrações MCP (integracoes-mcp — servidor read-only + conectores).
    # SDD: REQ-061..070, RNF-015/016, RN-027..029
    mcp_server_enabled: bool = Field(
        default=False,
        description=(
            "Habilita o servidor MCP da HANNA (opt-in; camada de deployment — "
            "a segunda camada é o toggle no app, REQ-064; só responde com "
            "ambas ligadas). Precedente backup_enabled/schedules_enabled."
        ),
    )
    mcp_credential_key: str | None = Field(
        default=None,
        description=(
            "Chave Fernet (32 bytes base64 urlsafe — ``python3 -c \"from "
            "cryptography.fernet import Fernet; "
            "print(Fernet.generate_key().decode())\"``; ``openssl rand "
            "-base64 32`` só vale com ``tr '+/' '-_'``) para "
            "as credenciais de servidores MCP externos (REQ-068). Chave fora "
            "do banco; ausente ao salvar/atualizar credencial → fail-closed. "
            "Geração e redação no backup documentadas no README."
        ),
    )
    mcp_allowed_hosts: str = Field(
        default="",
        description=(
            "Hosts adicionais aceitos no header Host do servidor MCP "
            "(separados por vírgula; ``:***`` aceita qualquer porta), além dos "
            "loopbacks sempre permitidos. Proteção contra DNS rebinding do "
            "SDK (421 fora do allowlist); usado no cenário LAN documentado no "
            "README (ex.: ``192.168.1.50:8001``). Vazio = somente loopback."
        ),
    )

    # Registry de modelos de inferência (ux-navegacao-selecao-modelo).
    # SDD: REQ-072..080, RNF-017/019, RN-034
    models_credential_key: str | None = Field(
        default=None,
        description=(
            "Chave Fernet (32 bytes base64 urlsafe) para as credenciais do "
            "registry de modelos (chaves de API e tokens GitHub — RNF-017/019). "
            "Chave DEDICADA (blast radius separado da chave MCP); fora do "
            "banco; ausente → salvar/editar modelo com chave ou token é "
            "fail-closed (o seed do modelo de ambiente não a exige — QA-004)."
        ),
    )
    copilot_device_flow_enabled: bool = Field(
        default=False,
        description=(
            "Opt-in dedicado de egress de AUTENTICAÇÃO (github.com) para o "
            "device flow do GitHub Copilot (REQ-080). Separado do desvio de "
            "inferência não-loopback (RN-034); fail-closed (default False)."
        ),
    )
    copilot_github_client_id: str | None = Field(
        default=None,
        description=(
            "Client ID público do app OAuth do GitHub do dono para o device "
            "flow do Copilot (client público — sem client secret no produto)."
        ),
    )

    log_level: str = Field(default="INFO")


@lru_cache
def get_settings() -> Settings:
    """Retorna as settings carregadas do ambiente (cached)."""
    return Settings()

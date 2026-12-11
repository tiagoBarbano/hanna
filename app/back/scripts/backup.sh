#!/usr/bin/env bash
# HANNA — backup protegido do PostgreSQL (RNF-003/AC-019).
#
# Routine: pg_dump (formato custom, comprimido) → criptografia gpg
# simétrica AES256 no destino → verificação pós-backup → retenção.
# Permissões restritas: umask 077 (diretório 700, arquivos 600); este
# script deve ficar com modo 600 (execução via `bash scripts/backup.sh`).
#
# Configuração (variáveis de ambiente — nenhum segredo hardcoded):
#   HANNA_BACKUP_DIR              destino dos backups            [obrigatório]
#   HANNA_BACKUP_PASSPHRASE_FILE  arquivo com a passphrase gpg   [obrigatório]
#   HANNA_POSTGRES_PASSWORD       senha do banco                 [obrigatório]
#   HANNA_POSTGRES_HOST           host do banco    (default 127.0.0.1)
#   HANNA_POSTGRES_PORT           porta            (default 5432)
#   HANNA_POSTGRES_USER           usuário          (default hanna)
#   HANNA_POSTGRES_DB             database         (default hanna)
#   HANNA_BACKUP_RETENTION_DAYS   retenção em dias (default 30; 0 = não apaga)
#   HANNA_BACKUP_CONFIG_FILE      arquivo de configuração copiado ao backup
#                                 com redação de segredos (opcional; se
#                                 definido, a ausência do arquivo falha a
#                                 execução — fail-closed). A cópia redige
#                                 chaves sensíveis (PASSWORD/SECRET/TOKEN/KEY/
#                                 PASSPHRASE/PRIVATE/CREDENTIAL/DATABASE_URL/
#                                 DSN) e valores com credencial embutida
#                                 (scheme://usuario:segredo@) — V-01/V-02.
#
# Agendamento (exemplo cron — diário às 03:00; ajuste os caminhos):
#   0 3 * * * HANNA_BACKUP_DIR=/var/backups/hanna \
#     HANNA_BACKUP_PASSPHRASE_FILE=/etc/hanna/backup.pass \
#     HANNA_POSTGRES_PASSWORD=... \
#     bash /caminho/app/back/scripts/backup.sh \
#     >> /var/log/hanna-backup.log 2>&1
#
# Verificação ("rotina verificável"): após criptografar, o script
# descriptografa o arquivo em temporário (600) e valida a estrutura com
# `pg_restore --list` quando disponível (falha se inválido); a descriptografia
# só tem sucesso se o arquivo íntegro e a passphrase correta. Temporários são
# removidos por trap (incluindo em falha).
#
# Segurança do destino: manter em volume criptografado (ex.: LUKS) ou com
# acesso restrito ao host; a passphrase NUNCA é registrada em logs nem
# passada em linha de comando (apenas --passphrase-file).

set -euo pipefail
umask 077

log() { printf '%s %s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$*"; }

fail() {
    log "ERRO: $*" >&2
    exit 1
}

: "${HANNA_BACKUP_DIR:?HANNA_BACKUP_DIR não definido (destino dos backups)}"
: "${HANNA_BACKUP_PASSPHRASE_FILE:?HANNA_BACKUP_PASSPHRASE_FILE não definido}"
: "${HANNA_POSTGRES_PASSWORD:?HANNA_POSTGRES_PASSWORD não definido}"

PGHOST_="${HANNA_POSTGRES_HOST:-127.0.0.1}"
PGPORT_="${HANNA_POSTGRES_PORT:-5432}"
PGUSER_="${HANNA_POSTGRES_USER:-hanna}"
PGDB_="${HANNA_POSTGRES_DB:-hanna}"
RETENTION_DAYS_="${HANNA_BACKUP_RETENTION_DAYS:-30}"

[ -f "$HANNA_BACKUP_PASSPHRASE_FILE" ] ||
    fail "arquivo de passphrase não encontrado: $HANNA_BACKUP_PASSPHRASE_FILE"

# Fail-closed antecipado (V-01): com HANNA_BACKUP_CONFIG_FILE definido, a
# ausência do arquivo de configuração falha a execução antes de qualquer
# artefato (REQ-055/RNF-013).
if [ -n "${HANNA_BACKUP_CONFIG_FILE:-}" ] &&
    [ ! -f "$HANNA_BACKUP_CONFIG_FILE" ]; then
    fail "HANNA_BACKUP_CONFIG_FILE definido mas arquivo ausente: $HANNA_BACKUP_CONFIG_FILE"
fi

# Passphrase com permissão permissiva (grupo/ouros) compromete o backup.
PASS_MODE="$(stat -c '%a' "$HANNA_BACKUP_PASSPHRASE_FILE" 2>/dev/null)" ||
    fail "não foi possível verificar as permissões de $HANNA_BACKUP_PASSPHRASE_FILE"
if [ $((8#$PASS_MODE & 0077)) -ne 0 ]; then
    fail "permissões de $HANNA_BACKUP_PASSPHRASE_FILE estão permissivas ($PASS_MODE); use chmod 600"
fi

mkdir -p "$HANNA_BACKUP_DIR"
chmod 700 "$HANNA_BACKUP_DIR"

TIMESTAMP="$(date -u +%Y%m%dT%H%M%SZ)"
OUT="$HANNA_BACKUP_DIR/hanna-$TIMESTAMP.dump.gpg"
TMP_DUMP="$(mktemp "$HANNA_BACKUP_DIR/.hanna-dump.XXXXXX")"
TMP_VERIFY="$(mktemp "$HANNA_BACKUP_DIR/.hanna-verify.XXXXXX")"
TMP_CONFIG="$(mktemp "$HANNA_BACKUP_DIR/.hanna-config.XXXXXX")"
trap 'rm -f "$TMP_DUMP" "$TMP_VERIFY" "$TMP_CONFIG"' EXIT

# Redação do arquivo de configuração (V-01/V-02): valores de chaves sensíveis
# e valores com credencial embutida (scheme://usuario:segredo@) viram
# <redacted>. Nenhum valor real é impresso em logs.
redact_config() {
    sed -E \
        -e 's/^(([A-Za-z_][A-Za-z0-9_]*(PASSWORD|SECRET|TOKEN|KEY|PASSPHRASE|PRIVATE|CREDENTIAL|DATABASE_URL|DSN)[A-Za-z0-9_]*=)).*/\1<redacted>/' \
        -e 's#(://[^/[:space:]:]*:)[^@[:space:]]*@#\1<redacted>@#g' \
        "$1"
}

log "backup iniciado: host=$PGHOST_ porta=$PGPORT_ db=$PGDB_ usuário=$PGUSER_"

# 1) Dump lógico (formato custom = comprimido; --no-password nunca interage).
PGPASSWORD="$HANNA_POSTGRES_PASSWORD" pg_dump \
    --host="$PGHOST_" \
    --port="$PGPORT_" \
    --username="$PGUSER_" \
    --dbname="$PGDB_" \
    --format=custom \
    --no-password \
    --file="$TMP_DUMP" \
    || fail "pg_dump falhou"

[ -s "$TMP_DUMP" ] || fail "pg_dump gerou arquivo vazio (banco acessível?)"

# 2) Criptografia gpg simétrica AES256 no destino (arquivo 600 via umask).
gpg --batch --yes --quiet --pinentry-mode loopback \
    --passphrase-file "$HANNA_BACKUP_PASSPHRASE_FILE" \
    --symmetric --cipher-algo AES256 \
    --output "$OUT" "$TMP_DUMP" \
    || fail "falha ao criptografar o backup"
chmod 600 "$OUT"

# 3) Verificação: descriptografa em temporário e valida a estrutura.
gpg --batch --yes --quiet --pinentry-mode loopback \
    --passphrase-file "$HANNA_BACKUP_PASSPHRASE_FILE" \
    --decrypt --output "$TMP_VERIFY" "$OUT" \
    || fail "verificação falhou: não foi possível descriptografar $OUT"

if command -v pg_restore >/dev/null 2>&1; then
    pg_restore --list "$TMP_VERIFY" >/dev/null \
        || fail "verificação falhou: $OUT não é um dump pg_restore válido"
fi

# 3b) Artefato de configuração (opcional — HANNA_BACKUP_CONFIG_FILE): cópia
# redigida (V-01/V-02), criptografada e verificada. Ausência do arquivo com
# a variável definida é fail-closed (REQ-055/RNF-013).
if [ -n "${HANNA_BACKUP_CONFIG_FILE:-}" ]; then
    [ -f "$HANNA_BACKUP_CONFIG_FILE" ] ||
        fail "HANNA_BACKUP_CONFIG_FILE definido mas arquivo ausente: $HANNA_BACKUP_CONFIG_FILE"
    CONFIG_OUT="$HANNA_BACKUP_DIR/hanna-$TIMESTAMP.config.gpg"
    redact_config "$HANNA_BACKUP_CONFIG_FILE" >"$TMP_CONFIG" \
        || fail "falha ao redigir o arquivo de configuração"
    gpg --batch --yes --quiet --pinentry-mode loopback \
        --passphrase-file "$HANNA_BACKUP_PASSPHRASE_FILE" \
        --symmetric --cipher-algo AES256 \
        --output "$CONFIG_OUT" "$TMP_CONFIG" \
        || fail "falha ao criptografar o artefato de configuração"
    chmod 600 "$CONFIG_OUT"
    # Verificação: descriptografia em temporário (reusa TMP_VERIFY).
    gpg --batch --yes --quiet --pinentry-mode loopback \
        --passphrase-file "$HANNA_BACKUP_PASSPHRASE_FILE" \
        --decrypt --output "$TMP_VERIFY" "$CONFIG_OUT" \
        || fail "verificação falhou: não foi possível descriptografar $CONFIG_OUT"
    CONFIG_SIZE_BYTES="$(stat -c '%s' "$CONFIG_OUT" 2>/dev/null || wc -c <"$CONFIG_OUT")"
    log "artefato de configuração: $CONFIG_OUT ($CONFIG_SIZE_BYTES bytes)"
fi

SIZE_BYTES="$(stat -c '%s' "$OUT" 2>/dev/null || wc -c <"$OUT")"
log "backup concluído: $OUT ($SIZE_BYTES bytes)"

# 4) Retenção: remove backups mais antigos que o limite (0 = mantém todos).
# SDD: REQ-057, AC-072
if [ "$RETENTION_DAYS_" -gt 0 ]; then
    find "$HANNA_BACKUP_DIR" -maxdepth 1 -type f -name 'hanna-*.gpg' \
        -mtime "+$RETENTION_DAYS_" -delete
    log "retenção aplicada: $RETENTION_DAYS_ dias"
fi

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
trap 'rm -f "$TMP_DUMP" "$TMP_VERIFY"' EXIT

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

SIZE_BYTES="$(stat -c '%s' "$OUT" 2>/dev/null || wc -c <"$OUT")"
log "backup concluído: $OUT ($SIZE_BYTES bytes)"

# 4) Retenção: remove backups mais antigos que o limite (0 = mantém todos).
if [ "$RETENTION_DAYS_" -gt 0 ]; then
    find "$HANNA_BACKUP_DIR" -maxdepth 1 -type f -name 'hanna-*.dump.gpg' \
        -mtime "+$RETENTION_DAYS_" -delete
    log "retenção aplicada: $RETENTION_DAYS_ dias"
fi

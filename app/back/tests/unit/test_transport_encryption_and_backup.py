"""Testes do passo 13 — transporte HTTPS e backup protegido (plano §7).

Cobre RNF-003/AC-019 em duas frentes, sem serviços externos e sem segredos
hardcoded:

1. **Transporte seguro**: validação de settings (``HANNA_ENVIRONMENT=prod``
   exige ``HANNA_SECURE_COOKIES=true``; par TLS certificado+chave obrigatório
   quando o uvicorn termina o TLS) e montagem das opções do servidor
   (``hanna.serve.build_server_options``).
2. **Backup protegido**: rotina ``scripts/backup.sh`` — ``pg_dump`` →
   criptografia gpg simétrica AES256 no destino → verificação por
   descriptografia (+ ``pg_restore --list``) → retenção; permissões
   restritas (diretório 700, arquivo 600) e falha segura (temporários
   removidos por ``trap``). Os testes usam stubs de ``pg_dump``/``gpg``/
   ``pg_restore`` no ``PATH``; um teste adicional faz round-trip com o gpg
   **real** do ambiente quando disponível.
"""

# SDD: RNF-003, AC-019
import os
import shutil
import stat
import subprocess
import time
from collections.abc import Iterator
from pathlib import Path

import pytest
from pydantic import ValidationError

from hanna import serve as serve_module
from hanna.config.settings import Settings
from hanna.features.auth.middleware import PUBLIC_PATHS
from hanna.serve import build_server_options

# tests/unit/<este arquivo> → app/back (raiz do backend).
PROJECT_ROOT = Path(__file__).resolve().parents[2]
BACKUP_SCRIPT = PROJECT_ROOT / "scripts" / "backup.sh"


def _base_env() -> dict[str, str]:
    """Ambiente sem variáveis ``HANNA_*`` (evita herdar config do host)."""
    return {k: v for k, v in os.environ.items() if not k.startswith("HANNA_")}


def _make_settings(**overrides: object) -> Settings:
    """Settings isolada do ambiente (defaults controlados + overrides)."""
    kwargs: dict[str, object] = {
        "environment": "dev",
        "database_url": "postgresql://hanna:hanna@127.0.0.1:5432/hanna",
        "single_user_username": "owner",
        "single_user_password": "test-password",
    }
    kwargs.update(overrides)
    return Settings(**kwargs)  # type: ignore[arg-type]


# --------------------------------------------------------------------------
# 1) Transporte seguro — RNF-003/AC-019 (settings + opções do servidor)
# --------------------------------------------------------------------------


class TestTransportSettings:
    """Configuração de trânsito criptografado (RNF-003/AC-019)."""

    def test_health_is_public_path(self) -> None:
        """/api/v1/health é público (health check sem sessão — RNF-005)."""
        assert "/api/v1/health" in PUBLIC_PATHS

    def test_prod_requires_secure_cookies(self) -> None:
        """prod + secure_cookies=False é recusado (HTTPS exigido)."""
        with pytest.raises(ValidationError, match="HANNA_SECURE_COOKIES"):
            _make_settings(environment="prod", secure_cookies=False)

    def test_prod_with_secure_cookies_is_valid(self) -> None:
        """prod + secure_cookies=True é aceito."""
        settings = _make_settings(environment="prod", secure_cookies=True)
        assert settings.secure_cookies is True

    def test_dev_allows_insecure_cookies(self) -> None:
        """dev local http pode usar secure_cookies=False (documentado)."""
        settings = _make_settings(environment="dev", secure_cookies=False)
        assert settings.secure_cookies is False

    def test_tls_certfile_without_keyfile_rejected(self) -> None:
        """TLS direto exige o par certificado+chave."""
        with pytest.raises(ValidationError, match="HANNA_TLS_CERTFILE"):
            _make_settings(tls_certfile="/etc/tls/cert.pem", tls_keyfile=None)

    def test_tls_keyfile_without_certfile_rejected(self) -> None:
        """TLS direto exige o par certificado+chave."""
        with pytest.raises(ValidationError, match="HANNA_TLS_CERTFILE"):
            _make_settings(tls_certfile=None, tls_keyfile="/etc/tls/key.pem")

    def test_tls_pair_is_valid(self) -> None:
        """Par completo de TLS é aceito."""
        settings = _make_settings(
            environment="prod",
            secure_cookies=True,
            tls_certfile="/etc/tls/cert.pem",
            tls_keyfile="/etc/tls/key.pem",
        )
        assert settings.tls_certfile == "/etc/tls/cert.pem"
        assert settings.tls_keyfile == "/etc/tls/key.pem"

    def test_empty_tls_env_values_are_treated_as_missing(self) -> None:
        """String vazia (default de compose) é tratada como ausente."""
        settings = _make_settings(tls_certfile="  ", tls_keyfile="")
        assert settings.tls_certfile is None
        assert settings.tls_keyfile is None

    def test_server_host_and_port_are_configurable(self) -> None:
        """Host/porta do servidor são configuráveis por ambiente."""
        settings = _make_settings(server_host="127.0.0.1", server_port=9000)
        assert settings.server_host == "127.0.0.1"
        assert settings.server_port == 9000


class TestServerOptions:
    """Opções do uvicorn montadas por ``hanna.serve`` (AC-019)."""

    def test_without_tls_no_ssl_options(self) -> None:
        """Sem TLS configurado: nenhuma opção ssl (proxy reverso ou dev http)."""
        settings = _make_settings(server_host="127.0.0.1", server_port=8001)
        options = build_server_options(settings)
        assert options["factory"] is True
        assert options["host"] == "127.0.0.1"
        assert options["port"] == 8001
        assert "ssl_certfile" not in options
        assert "ssl_keyfile" not in options

    def test_with_tls_includes_ssl_options(self) -> None:
        """Com TLS configurado: uvicorn termina o HTTPS diretamente."""
        settings = _make_settings(
            environment="prod",
            secure_cookies=True,
            tls_certfile="/etc/tls/cert.pem",
            tls_keyfile="/etc/tls/key.pem",
        )
        options = build_server_options(settings)
        assert options["ssl_certfile"] == "/etc/tls/cert.pem"
        assert options["ssl_keyfile"] == "/etc/tls/key.pem"

    def test_main_starts_uvicorn_with_app_factory(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """``serve.main`` sobe a fábrica ``create_app`` com as opções."""
        calls: list[tuple[str, dict[str, object]]] = []

        def fake_run(app: str, **kwargs: object) -> None:
            calls.append((app, kwargs))

        monkeypatch.setattr(serve_module.uvicorn, "run", fake_run)
        settings = _make_settings(server_host="127.0.0.1", server_port=8001)

        serve_module.main(settings)

        assert len(calls) == 1
        app, kwargs = calls[0]
        assert app == "hanna.main:create_app"
        assert kwargs["host"] == "127.0.0.1"
        assert kwargs["port"] == 8001
        assert "ssl_certfile" not in kwargs


# --------------------------------------------------------------------------
# 2) Backup protegido — scripts/backup.sh (RNF-003/AC-019, plano §5.1)
# --------------------------------------------------------------------------


@pytest.fixture
def backup_sandbox(tmp_path: Path) -> Iterator[dict[str, str]]:
    """Prepara destino, passphrase (600) e stubs de pg_dump/gpg/pg_restore.

    Yields:
        Variáveis de ambiente para o subprocesso do backup (stubs no PATH).
    """
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    log_dir = tmp_path / "log"
    log_dir.mkdir()

    def _stub(name: str, body: str) -> None:
        stub = bin_dir / name
        stub.write_text(f"#!/usr/bin/env bash\n{body}")
        stub.chmod(0o755)

    # pg_dump stub: registra argumentos e grava um dump falso no --file=.
    _stub(
        "pg_dump",
        """
echo "pg_dump $*" >> "$STUB_LOG/pg_dump.args"
out=""
for a in "$@"; do
  case "$a" in --file=*) out="${a#--file=}";; esac
done
[ -n "$out" ] || { echo "stub: sem --file=" >&2; exit 1; }
printf 'DUMPDATA' > "$out"
""",
    )
    # gpg stub: criptografia/verificação simuladas (log + payload marcado).
    _stub(
        "gpg",
        """
echo "gpg $*" >> "$STUB_LOG/gpg.args"
out=""; prev=""; input=""; decrypt=0
for a in "$@"; do
  case "$prev" in --output) out="$a";; esac
  case "$a" in
    --decrypt) decrypt=1;;
    --batch|--yes|--quiet|--pinentry-mode|loopback) ;;
    --passphrase-file|--passphrase|--symmetric|--cipher-algo|AES256|--output) ;;
    -*) ;;
    *) input="$a";;
  esac
  prev="$a"
done
[ -n "$out" ] || { echo "stub: sem --output" >&2; exit 1; }
if [ "$decrypt" = 1 ]; then
  cat "$input" > "$out"
else
  printf 'GPG-STUB:' > "$out"
  cat "$input" >> "$out"
fi
""",
    )
    # pg_restore stub: aceita --list (estrutura do dump verificável).
    _stub(
        "pg_restore",
        """
echo "pg_restore $*" >> "$STUB_LOG/pg_restore.args"
exit 0
""",
    )

    backup_dir = tmp_path / "backups"
    backup_dir.mkdir()
    passphrase_file = tmp_path / "backup.pass"
    passphrase_file.write_text("test-passphrase-not-a-secret")
    passphrase_file.chmod(0o600)

    yield {
        "PATH": f"{bin_dir}:{os.environ.get('PATH', '')}",
        "STUB_LOG": str(log_dir),
        "HANNA_BACKUP_DIR": str(backup_dir),
        "HANNA_BACKUP_PASSPHRASE_FILE": str(passphrase_file),
        "HANNA_POSTGRES_PASSWORD": "test-password-not-a-secret",
        "HANNA_POSTGRES_HOST": "127.0.0.1",
        "HANNA_POSTGRES_PORT": "5432",
        "HANNA_POSTGRES_USER": "hanna",
        "HANNA_POSTGRES_DB": "hanna",
    }


def _run_backup(env: dict[str, str]) -> subprocess.CompletedProcess[str]:
    """Executa o script de backup com o ambiente dado."""
    full_env = {**_base_env(), **env}
    return subprocess.run(
        ["bash", str(BACKUP_SCRIPT)],
        env=full_env,
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )


def _read_args(sandbox: dict[str, str], name: str) -> str:
    """Lê o log de argumentos gravado por um stub no PATH."""
    log_path = Path(sandbox["STUB_LOG"]) / f"{name}.args"
    return log_path.read_text() if log_path.exists() else ""


def _stub_bin(sandbox: dict[str, str]) -> Path:
    """Diretório de stubs (primeiro elemento do PATH do sandbox)."""
    return Path(sandbox["PATH"].split(":")[0])


class TestBackupScript:
    """Rotina de backup protegido (plano §5.1/§7 passo 13)."""

    def test_script_exists_with_shebang(self) -> None:
        """O script existe e inicia com shebang (executável via bash)."""
        assert BACKUP_SCRIPT.is_file()
        first_line = BACKUP_SCRIPT.read_text().splitlines()[0]
        assert first_line.startswith("#!")

    def test_happy_path_dump_encrypt_verify(
        self, backup_sandbox: dict[str, str]
    ) -> None:
        """pg_dump → gpg AES256 → verificação → retenção, com 600/700."""
        result = _run_backup(backup_sandbox)
        assert result.returncode == 0, result.stderr

        backup_dir = Path(backup_sandbox["HANNA_BACKUP_DIR"])
        dumps = list(backup_dir.glob("hanna-*.dump.gpg"))
        assert len(dumps) == 1
        assert stat.S_IMODE(backup_dir.stat().st_mode) == 0o700
        assert stat.S_IMODE(dumps[0].stat().st_mode) == 0o600
        assert dumps[0].read_text().startswith("GPG-STUB:DUMPDATA")

        # pg_dump: formato custom, sem interação, banco correto.
        dump_args = _read_args(backup_sandbox, "pg_dump")
        assert "--format=custom" in dump_args
        assert "--no-password" in dump_args
        assert "--dbname=hanna" in dump_args

        # gpg: simétrica AES256 com passphrase por arquivo (nunca argv).
        gpg_args = _read_args(backup_sandbox, "gpg")
        assert "--symmetric" in gpg_args
        assert "--cipher-algo" in gpg_args and "AES256" in gpg_args
        assert "--passphrase-file" in gpg_args
        assert "--decrypt" in gpg_args  # verificação pós-backup

        # pg_restore --list valida a estrutura do dump descriptografado.
        restore_args = _read_args(backup_sandbox, "pg_restore")
        assert "--list" in restore_args

    def test_permissive_passphrase_rejected(
        self, backup_sandbox: dict[str, str]
    ) -> None:
        """Passphrase com permissão permissiva compromete o backup: falha."""
        passphrase = Path(backup_sandbox["HANNA_BACKUP_PASSPHRASE_FILE"])
        passphrase.chmod(0o644)
        result = _run_backup(backup_sandbox)
        assert result.returncode == 1
        assert "permissivas" in result.stderr

    def test_missing_passphrase_file_fails(
        self, backup_sandbox: dict[str, str]
    ) -> None:
        """Arquivo de passphrase inexistente: falha sem criar backup."""
        Path(backup_sandbox["HANNA_BACKUP_PASSPHRASE_FILE"]).unlink()
        result = _run_backup(backup_sandbox)
        assert result.returncode == 1
        assert not list(Path(backup_sandbox["HANNA_BACKUP_DIR"]).glob("hanna-*"))

    def test_missing_required_env_fails(self) -> None:
        """Variáveis obrigatórias ausentes: falha com mensagem explícita."""
        env = {"PATH": os.environ.get("PATH", ""), "STUB_LOG": "/tmp/unused"}
        result = _run_backup(env)
        assert result.returncode == 1
        assert "HANNA_BACKUP_DIR" in result.stderr

    def test_pg_dump_failure_fails_and_cleans_temporaries(
        self, backup_sandbox: dict[str, str]
    ) -> None:
        """Falha do pg_dump: exit != 0 e nenhum temporário residua (trap)."""
        (_stub_bin(backup_sandbox) / "pg_dump").write_text(
            "#!/usr/bin/env bash\nexit 1\n"
        )
        result = _run_backup(backup_sandbox)
        assert result.returncode == 1
        leftovers = list(Path(backup_sandbox["HANNA_BACKUP_DIR"]).glob(".hanna-*"))
        assert leftovers == []

    def test_gpg_encrypt_failure_fails(self, backup_sandbox: dict[str, str]) -> None:
        """Falha na criptografia: exit != 0 (backup não é aceito como OK)."""
        (_stub_bin(backup_sandbox) / "gpg").write_text("#!/usr/bin/env bash\nexit 2\n")
        result = _run_backup(backup_sandbox)
        assert result.returncode == 1
        assert not list(Path(backup_sandbox["HANNA_BACKUP_DIR"]).glob("hanna-*"))

    def test_verify_failure_fails(self, backup_sandbox: dict[str, str]) -> None:
        """Verificação (descriptografia) falha: exit != 0."""
        (_stub_bin(backup_sandbox) / "gpg").write_text(
            """#!/usr/bin/env bash
out=""; prev=""
for a in "$@"; do case "$prev" in --output) out="$a";; esac; prev="$a"; done
if printf '%s\\n' "$*" | grep -q -- '--decrypt'; then exit 2; fi
printf 'GPG-STUB:' > "$out"; cat "${!#}" >> "$out" 2>/dev/null
"""
        )
        result = _run_backup(backup_sandbox)
        assert result.returncode == 1
        assert "verificação falhou" in result.stderr.lower()

    def test_retention_deletes_old_backups(
        self, backup_sandbox: dict[str, str]
    ) -> None:
        """Retenção: arquivos ``hanna-*`` mais antigos que o limite somem."""
        backup_dir = Path(backup_sandbox["HANNA_BACKUP_DIR"])
        old = backup_dir / "hanna-old.dump.gpg"
        old.write_text("old")
        old.chmod(0o600)
        past = time.time() - 45 * 24 * 3600  # 45 dias (> retenção default 30)
        os.utime(old, (past, past))

        env = {**backup_sandbox, "HANNA_BACKUP_RETENTION_DAYS": "30"}
        result = _run_backup(env)
        assert result.returncode == 0, result.stderr
        assert not old.exists()
        assert len(list(backup_dir.glob("hanna-*.dump.gpg"))) == 1

    def test_real_gpg_roundtrip(self, backup_sandbox: dict[str, str]) -> None:
        """Round-trip com gpg REAL: o destino é criptografado de verdade.

        Usa apenas o stub de ``pg_dump``; criptografia/descriptografia são
        feitas pelo gpg do ambiente (skip se indisponível). Evidência de que
        o backup em repouso não está em claro.
        """
        if shutil.which("gpg") is None:
            pytest.skip("gpg não disponível no ambiente")
        (_stub_bin(backup_sandbox) / "gpg").unlink()  # usa o gpg real do PATH

        result = _run_backup(backup_sandbox)
        assert result.returncode == 0, result.stderr

        dumps = list(Path(backup_sandbox["HANNA_BACKUP_DIR"]).glob("hanna-*.dump.gpg"))
        assert len(dumps) == 1
        content = dumps[0].read_bytes()
        # O destino NÃO contém o dump em claro.
        assert b"DUMPDATA" not in content

        def _decrypt(passphrase_file: Path) -> subprocess.CompletedProcess[bytes]:
            return subprocess.run(
                [
                    "gpg",
                    "--batch",
                    "--yes",
                    "--quiet",
                    "--pinentry-mode",
                    "loopback",
                    "--passphrase-file",
                    str(passphrase_file),
                    "--decrypt",
                    str(dumps[0]),
                ],
                capture_output=True,
                check=False,
                timeout=60,
            )

        # Passphrase correta recupera o dump íntegro.
        decrypted = _decrypt(Path(backup_sandbox["HANNA_BACKUP_PASSPHRASE_FILE"]))
        assert decrypted.returncode == 0, decrypted.stderr
        assert decrypted.stdout == b"DUMPDATA"

        # Passphrase errada NÃO descriptografa (proteção real em repouso).
        wrong_pass = Path(backup_sandbox["HANNA_BACKUP_PASSPHRASE_FILE"]).parent / (
            "wrong.pass"
        )
        wrong_pass.write_text("wrong-passphrase")
        wrong_pass.chmod(0o600)
        failed = _decrypt(wrong_pass)
        assert failed.returncode != 0

"""Testes do artefato de configuração redigido do backup (backup-restauracao).

Cobre REQ-055 (banco + `.env` sem segredos), RNF-013 (sem dados sensíveis em
logs) e as resalvas V-01/V-02 da validação do plano:

- origem do arquivo via ``HANNA_BACKUP_CONFIG_FILE`` (ausência com a variável
  definida → fail-closed, sem artefato);
- redação por denylist de chaves (incl. ``DATABASE_URL``/``DSN``) e de
  valores com credencial embutida (``scheme://usuario:segredo@``);
- artefato ``hanna-<ts>.config.gpg`` criptografado, verificado e com
  permissões 600;
- retenção cobre os dois artefatos (``hanna-*.gpg``);
- sem a variável, comportamento legado intacto (somente ``dump.gpg``).

Usa os mesmos stubs de pg_dump/gpg/pg_restore do módulo
``test_transport_encryption_and_backup`` (reuso do fixture).

# SDD: REQ-055, RNF-013, AC-069
"""

import os
import shutil
import stat
import subprocess
from pathlib import Path

import pytest

from tests.unit.test_transport_encryption_and_backup import (
    _read_args,
    _run_backup,
    _stub_bin,
    backup_sandbox,  # noqa: F401 — fixture reusada (stubs no PATH)
)

_CONFIG_CONTENT = """# configuração de referência (dev)
HANNA_POSTGRES_PASSWORD=super-secret-db-pass
HANNA_DATABASE_URL=postgresql://hanna:hanna_dev@localhost:5433/hanna
MY_SERVICE_URL=postgresql://admin:s3cret@db.internal:5432/app
HANNA_SINGLE_USER_PASSWORD=owner-pass-123
HANNA_LOG_LEVEL=INFO
HANNA_CORS_ORIGINS=["http://localhost:3000"]
"""


def _config_sandbox(backup_sandbox: dict[str, str], tmp_path: Path) -> dict[str, str]:
    """Grava o arquivo de configuração e o referencia via env."""
    config_file = tmp_path / "config.env"
    config_file.write_text(_CONFIG_CONTENT)
    return {**backup_sandbox, "HANNA_BACKUP_CONFIG_FILE": str(config_file)}


class TestBackupConfigRedaction:
    """Artefato de configuração sem segredos (REQ-055, RNF-013, V-01/V-02)."""

    def test_config_artifact_created_verified_and_restricted(
        self, backup_sandbox: dict[str, str], tmp_path: Path
    ) -> None:
        """Com HANNA_BACKUP_CONFIG_FILE: artefato config.gpg 600 + verificado."""
        env = _config_sandbox(backup_sandbox, tmp_path)
        result = _run_backup(env)
        assert result.returncode == 0, result.stderr

        backup_dir = Path(env["HANNA_BACKUP_DIR"])
        dumps = list(backup_dir.glob("hanna-*.dump.gpg"))
        configs = list(backup_dir.glob("hanna-*.config.gpg"))
        assert len(dumps) == 1
        assert len(configs) == 1
        assert stat.S_IMODE(configs[0].stat().st_mode) == 0o600

        # O artefato foi criptografado e verificado (duas chamadas gpg com
        # --output para ele: symmetric + decrypt).
        gpg_args = _read_args(env, "gpg")
        assert gpg_args.count(str(configs[0])) >= 2
        assert "--decrypt" in gpg_args

    def test_secrets_redacted_in_config_artifact(
        self, backup_sandbox: dict[str, str], tmp_path: Path
    ) -> None:
        """Nenhum segredo real aparece em stdout/stderr nem no artefato (AC-069)."""
        env = _config_sandbox(backup_sandbox, tmp_path)
        result = _run_backup(env)
        assert result.returncode == 0, result.stderr

        config_artifact = next(Path(env["HANNA_BACKUP_DIR"]).glob("hanna-*.config.gpg"))
        for secret in (
            "super-secret-db-pass",
            "hanna_dev",
            "s3cret",
            "owner-pass-123",
        ):
            assert secret not in result.stdout
            assert secret not in result.stderr
            assert secret.encode() not in config_artifact.read_bytes()

    def test_redaction_masks_denylist_and_credential_urls(
        self, backup_sandbox: dict[str, str], tmp_path: Path
    ) -> None:
        """Redação: denylist de chaves + padrão de credencial em valor.

        Reproduz localmente a mesma transformação do ``redact_config`` do
        backup.sh (mesmo sed) e verifica o resultado sobre o conteúdo real.
        """
        config_file = tmp_path / "config.env"
        config_file.write_text(_CONFIG_CONTENT)
        # Mesmo pipeline do script (extraído de scripts/backup.sh).
        import subprocess as sp

        proc = sp.run(
            [
                "sed",
                "-E",
                "-e",
                "s/^(([A-Za-z_][A-Za-z0-9_]*(PASSWORD|SECRET|TOKEN|KEY|PASSPHRASE|PRIVATE|CREDENTIAL|DATABASE_URL|DSN)[A-Za-z0-9_]*=)).*/\\1<redacted>/",
                "-e",
                "s#(://[^/[:space:]:]*:)[^@[:space:]]*@#\\1<redacted>@#g",
                str(config_file),
            ],
            capture_output=True,
            text=True,
            check=True,
            timeout=30,
        )
        redacted = proc.stdout
        # Chaves da denylist redigidas.
        assert "HANNA_POSTGRES_PASSWORD=<redacted>" in redacted
        assert "HANNA_SINGLE_USER_PASSWORD=<redacted>" in redacted
        assert "HANNA_DATABASE_URL=<redacted>" in redacted
        # Valor com credencial embutida em chave fora da denylist (V-02).
        assert "s3cret" not in redacted
        assert "<redacted>@db.internal" in redacted
        # Chaves não sensíveis preservadas.
        assert "HANNA_LOG_LEVEL=INFO" in redacted
        assert 'HANNA_CORS_ORIGINS=["http://localhost:3000"]' in redacted

    def test_missing_config_file_fails_closed_before_artifacts(
        self, backup_sandbox: dict[str, str], tmp_path: Path
    ) -> None:
        """Variável definida + arquivo ausente: fail-closed, sem artefatos."""
        env = {
            **backup_sandbox,
            "HANNA_BACKUP_CONFIG_FILE": str(tmp_path / "nao-existe.env"),
        }
        result = _run_backup(env)
        assert result.returncode == 1
        assert "HANNA_BACKUP_CONFIG_FILE" in result.stderr
        backup_dir = Path(env["HANNA_BACKUP_DIR"])
        assert list(backup_dir.glob("hanna-*")) == []

    def test_without_config_env_only_dump_artifact(
        self, backup_sandbox: dict[str, str]
    ) -> None:
        """Sem HANNA_BACKUP_CONFIG_FILE: comportamento legado (só dump)."""
        result = _run_backup(backup_sandbox)
        assert result.returncode == 0, result.stderr
        backup_dir = Path(backup_sandbox["HANNA_BACKUP_DIR"])
        assert len(list(backup_dir.glob("hanna-*.dump.gpg"))) == 1
        assert list(backup_dir.glob("hanna-*.config.gpg")) == []

    def test_retention_covers_config_artifacts(
        self, backup_sandbox: dict[str, str], tmp_path: Path
    ) -> None:
        """Retenção (hanna-*.gpg) remove config.gpg antigos também.

        SDD: REQ-057, AC-072
        """
        import time as _time

        backup_dir = Path(backup_sandbox["HANNA_BACKUP_DIR"])
        old = backup_dir / "hanna-old.config.gpg"
        old.write_text("old")
        old.chmod(0o600)
        past = _time.time() - 45 * 24 * 3600
        os.utime(old, (past, past))

        env = _config_sandbox(backup_sandbox, tmp_path)
        result = _run_backup({**env, "HANNA_BACKUP_RETENTION_DAYS": "30"})
        assert result.returncode == 0, result.stderr
        assert not old.exists()
        assert len(list(backup_dir.glob("hanna-*.config.gpg"))) == 1

    def test_real_gpg_roundtrip_config_artifact(
        self, backup_sandbox: dict[str, str], tmp_path: Path
    ) -> None:
        """Round-trip com gpg REAL: artefato de config criptografado de verdade."""
        if shutil.which("gpg") is None:
            pytest.skip("gpg não disponível no ambiente")
        (_stub_bin(backup_sandbox) / "gpg").unlink()  # gpg real do PATH
        env = _config_sandbox(backup_sandbox, tmp_path)

        result = _run_backup(env)
        assert result.returncode == 0, result.stderr

        config_artifact = next(Path(env["HANNA_BACKUP_DIR"]).glob("hanna-*.config.gpg"))
        content = config_artifact.read_bytes()
        for secret in (b"super-secret-db-pass", b"owner-pass-123", b"s3cret"):
            assert secret not in content

        decrypted = subprocess.run(
            [
                "gpg",
                "--batch",
                "--yes",
                "--quiet",
                "--pinentry-mode",
                "loopback",
                "--passphrase-file",
                env["HANNA_BACKUP_PASSPHRASE_FILE"],
                "--decrypt",
                str(config_artifact),
            ],
            capture_output=True,
            check=False,
            timeout=60,
        )
        assert decrypted.returncode == 0, decrypted.stderr
        text = decrypted.stdout.decode()
        # Segredos redigidos; configuração não sensível preservada.
        assert "super-secret-db-pass" not in text
        assert "HANNA_LOG_LEVEL=INFO" in text
        assert "<redacted>" in text

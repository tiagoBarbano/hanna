"""Testes unitários do serviço de tokens do servidor MCP (plano §7 passo 2).

Cobre AC-076/AC-077 (unitário): geração com hash SHA-256 (token cru nunca
persistido), validação em tempo constante (desconhecido/revogado → None),
revogação idempotente e auditoria sem segredos (REQ-063/RNF-015).
Persistência real é coberta na integração.

SDD: REQ-062, REQ-063, RNF-015, AC-076, AC-077
"""

import hashlib
from uuid import UUID

from hanna.features.mcp.repository import McpTokenRepository
from hanna.features.mcp.service import McpTokenService, hash_token
from tests.fixtures.fakes import (
    FakeAuditLogRepository,
    FakeMcpTokenRepository,
    FakeTransactionPool,
)


def _service() -> tuple[
    McpTokenService, FakeMcpTokenRepository, FakeAuditLogRepository
]:
    tokens = FakeMcpTokenRepository()
    audit = FakeAuditLogRepository()
    service = McpTokenService(
        FakeTransactionPool(),  # type: ignore[arg-type]
        tokens,  # type: ignore[arg-type]
        audit,  # type: ignore[arg-type]
    )
    return service, tokens, audit


class TestCreate:
    """Geração: hash only no banco; segredo exibido uma única vez (AC-076)."""

    async def test_stores_only_hash_not_plaintext(self) -> None:
        service, tokens, _audit = _service()
        created = await service.create(label="Claude Desktop")
        # O banco guarda apenas o hash SHA-256 do token, nunca o cru.
        assert created.token.token_hash == hash_token(created.plaintext)
        assert created.token.token_hash != created.plaintext
        stored = tokens.rows[0]
        assert stored.token_hash == created.token.token_hash
        assert created.plaintext not in repr(stored)

    async def test_hash_is_sha256_hex(self) -> None:
        digest = hash_token("abc")
        assert digest == hashlib.sha256(b"abc").hexdigest()
        assert len(digest) == 64

    async def test_audit_records_label_without_secrets(self) -> None:
        """Auditoria de criação sem token nem hash (REQ-063/RNF-015)."""
        service, _tokens, audit = _service()
        created = await service.create(label="Claude Desktop")
        entry = audit.entries[-1]
        assert entry.action == "mcp_token_created"
        assert entry.target == str(created.token.id)
        assert entry.payload == {"label": "Claude Desktop"}
        # Segredos jamais em payload/auditoria.
        blob = f"{entry}"
        assert created.plaintext not in blob
        assert created.token.token_hash not in blob


class TestVerify:
    """Validação em tempo constante (AC-077)."""

    async def test_valid_token_returns_token(self) -> None:
        service, _tokens, _audit = _service()
        created = await service.create(label="x")
        verified = await service.verify(created.plaintext)
        assert verified is not None
        assert verified.id == created.token.id

    async def test_unknown_token_returns_none(self) -> None:
        service, _tokens, _audit = _service()
        await service.create(label="x")
        assert await service.verify("token-desconhecido") is None

    async def test_empty_token_returns_none(self) -> None:
        service, _tokens, _audit = _service()
        await service.create(label="x")
        assert await service.verify("") is None

    async def test_revoked_token_returns_none(self) -> None:
        service, tokens, _audit = _service()
        created = await service.create(label="x")
        await service.revoke(created.token.id)
        assert await service.verify(created.plaintext) is None


class TestRevoke:
    """Revogação idempotente + auditoria (AC-076)."""

    async def test_revoke_active_token_returns_true(self) -> None:
        service, _tokens, audit = _service()
        created = await service.create(label="x")
        assert await service.revoke(created.token.id) is True
        entry = audit.entries[-1]
        assert entry.action == "mcp_token_revoked"
        assert entry.target == str(created.token.id)

    async def test_revoke_is_idempotent(self) -> None:
        service, _tokens, _audit = _service()
        created = await service.create(label="x")
        assert await service.revoke(created.token.id) is True
        assert await service.revoke(created.token.id) is False

    async def test_revoke_unknown_token_returns_false(self) -> None:
        service, _tokens, _audit = _service()
        await service.create(label="x")
        unknown = UUID("00000000-0000-0000-0000-000000000000")
        assert await service.revoke(unknown) is False

    async def test_audit_only_on_actual_transition(self) -> None:
        """Revogação repetida não gera nova entrada de auditoria."""
        service, _tokens, audit = _service()
        created = await service.create(label="x")
        await service.revoke(created.token.id)
        before = len(audit.entries)
        await service.revoke(created.token.id)
        assert len(audit.entries) == before


class TestList:
    """Listagem sem segredos (RNF-015)."""

    async def test_list_never_exposes_hash_or_plaintext(self) -> None:
        service, _tokens, _audit = _service()
        created = await service.create(label="meu-token")
        summaries = await service.list_tokens()
        assert len(summaries) == 1
        summary = summaries[0]
        assert summary.id == created.token.id
        assert summary.label == "meu-token"
        assert summary.revoked is False
        blob = repr(summary)
        assert created.token.token_hash not in blob
        assert created.plaintext not in blob


# Repositório real: superfície esperada pelo serviço (tipagem estática).
def test_repository_surface() -> None:
    assert hasattr(McpTokenRepository, "create")
    assert hasattr(McpTokenRepository, "find_by_token_hash")
    assert hasattr(McpTokenRepository, "revoke")

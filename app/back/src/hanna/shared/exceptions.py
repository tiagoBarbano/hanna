"""Exceções de domínio com resposta padronizada."""


class DomainError(Exception):
    """Erro de domínio com código estável e status HTTP mapeado.

    Attributes:
        message: Mensagem segura para o cliente.
        code: Código de erro estável (snake_case).
        status_code: Status HTTP a ser retornado.
        details: Detalhes estruturados opcionais (ex.: id da aprovação criada).
    """

    status_code: int = 400

    def __init__(
        self, message: str, code: str, details: dict[str, object] | None = None
    ) -> None:
        super().__init__(message)
        self.message = message
        self.code = code
        self.details = details


class InvalidCredentialsError(DomainError):
    """Credenciais inválidas no login."""

    status_code = 401

    def __init__(self) -> None:
        super().__init__("Invalid credentials", code="invalid_credentials")


class SessionRequiredError(DomainError):
    """Sessão ausente, expirada ou revogada."""

    status_code = 401

    def __init__(self, message: str = "Authentication required") -> None:
        super().__init__(message, code="session_required")


class NotFoundError(DomainError):
    """Recurso não encontrado."""

    status_code = 404

    def __init__(self, message: str = "Not found", code: str = "not_found") -> None:
        super().__init__(message, code=code)


# SDD: RN-001, RN-008, AC-009
class PermissionDeniedError(DomainError):
    """Ação bloqueada pela guarda de permissões (fora da allowlist/sem grant)."""

    status_code = 403

    def __init__(
        self, message: str = "Action not permitted", **details: object
    ) -> None:
        super().__init__(message, code="permission_denied", details=details or None)


# SDD: RN-002, AC-010
class ApprovalRequiredError(DomainError):
    """Operação protegida exige aprovação por operação válida antes de executar."""

    status_code = 403

    def __init__(self, message: str = "Approval required", **details: object) -> None:
        super().__init__(message, code="approval_required", details=details or None)


# SDD: RN-003, AC-011, AC-022
class ConflictError(DomainError):
    """Conflito de estado (ex.: aprovação já decidida/expirada ou reutilizada)."""

    status_code = 409

    def __init__(self, message: str, code: str = "conflict") -> None:
        super().__init__(message, code=code)

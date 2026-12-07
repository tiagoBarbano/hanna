"""DTOs Pydantic v2 da feature de autenticação.

Separados em Request/Response; entidades de banco nunca são expostas.
"""

from datetime import datetime

from pydantic import BaseModel, Field


class LoginRequest(BaseModel):
    """Corpo da requisição de login (senha única do usuário single-user)."""

    password: str = Field(
        min_length=1,
        max_length=1024,
        description="Senha do usuário single-user.",
    )


class SessionResponse(BaseModel):
    """Resposta com a sessão autenticada corrente."""

    user_id: str = Field(description="Identificador do usuário autenticado.")
    username: str = Field(description="Nome do usuário autenticado.")
    expires_at: datetime = Field(description="Instante de expiração da sessão.")

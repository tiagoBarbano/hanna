# Padrões de API REST e FastAPI

Este documento define as diretrizes obrigatórias para o desenvolvimento de APIs REST utilizando **Python 3.12+**, **FastAPI**, **Pydantic v2** e **Starlette**.

O objetivo é garantir APIs consistentes, previsíveis, seguras, performáticas e de fácil evolução.

---

## 1. Princípios

Toda API deve ser:

- RESTful;
- consistente;
- idempotente quando aplicável;
- versionada;
- segura;
- observável;
- bem documentada;
- compatível com OpenAPI.

Evite criar APIs orientadas a ações.

Priorize recursos.

---

## 2. Design REST

### Recursos

As URIs representam recursos.

Utilize substantivos no plural.

✅ Correto

```
/api/v1/customers

/api/v1/orders

/api/v1/payment-methods
```

❌ Evitar

```
/api/v1/getCustomers

/api/v1/createCustomer

/api/v1/processOrder
```

---

### Versionamento

Toda API deve possuir versão explícita.

```
/api/v1/customers
```

Evite alterar contratos existentes.

Prefira criar novas versões.

---

### Kebab Case

Utilizar sempre:

```
payment-methods

credit-cards

customer-addresses
```

Nunca utilizar:

```
payment_methods

PaymentMethods

paymentMethods
```

---

### Hierarquia

Utilizar no máximo dois níveis.

Exemplo:

```
/customers/{customer_id}/addresses

/orders/{order_id}/items
```

Evitar:

```
/orders/{order_id}/items/{item_id}/discounts/{discount_id}
```

---

## 3. Verbos HTTP

| Método | Uso |
|---------|-----|
| GET | Consulta |
| POST | Criação |
| PUT | Atualização completa |
| PATCH | Atualização parcial |
| DELETE | Remoção |

Sempre respeitar a semântica HTTP.

---

## 4. Status HTTP

Utilizar corretamente.

| Código | Quando utilizar |
|---------|-----------------|
| 200 | Consulta |
| 201 | Recurso criado |
| 202 | Processamento assíncrono |
| 204 | Operação sem conteúdo |
| 400 | Requisição inválida |
| 401 | Não autenticado |
| 403 | Sem autorização |
| 404 | Recurso inexistente |
| 409 | Conflito |
| 422 | Violação de regra de negócio |
| 429 | Limite excedido |
| 500 | Erro inesperado |

Nunca retornar:

```json
{
   "success": false
}
```

para representar erro.

---

## 5. Routers e Controllers

Routers devem apenas:

- receber requisições;
- validar entrada via Pydantic;
- chamar Services;
- retornar Responses.

Nunca conter:

- regras de negócio;
- acesso ao banco;
- chamadas HTTP;
- cálculos;
- manipulação de entidades.

Exemplo:

```python
from fastapi import APIRouter, Depends, HTTPException, status

router = APIRouter(prefix="/customers", tags=["customers"])

@router.get(
    "/{customer_id}",
    response_model=CustomerResponse,
    status_code=status.HTTP_200_OK,
)
async def get_customer(
    customer_id: str,
    service: CustomerService = Depends(get_customer_service),
) -> CustomerResponse:
    customer = await service.find_by_id(customer_id)
    if not customer:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Customer not found",
        )
    return CustomerResponse.model_validate(customer)
```

---

## 6. Pydantic DTOs

Toda comunicação deve utilizar Pydantic models.

Nunca expor entidades de banco.

Preferir obrigatoriamente:

```python
from pydantic import BaseModel, Field, EmailStr

class CustomerResponse(BaseModel):
    id: str = Field(description="Unique customer identifier")
    name: str = Field(min_length=1, max_length=255)
    email: EmailStr

class CustomerCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    email: EmailStr
```

### Convenções

- Utilizar `Field()` para validações e descrições.
- Utilizar `model_config = ConfigDict(from_attributes=True)` para conversão de entidades.
- Preferir `model_validate()` e `model_validate_python()` para conversão.
- Utilizar `model_dump()` para serialização.
- Separar `Request` e `Response` models — nunca reutilizar o mesmo model para entrada e saída.

---

## 7. Validação de Entrada

Validar toda entrada do cliente via Pydantic.

Utilizar validadores para regras específicas:

```python
from pydantic import field_validator

class CustomerCreateRequest(BaseModel):
    email: EmailStr

    @field_validator("email")
    @classmethod
    def validate_email_domain(cls, v: str) -> str:
        domain = v.split("@")[-1]
        allowed_domains = {"company.com", "partner.com"}
        if domain not in allowed_domains:
            raise ValueError("Email domain not allowed")
        return v
```

---

## 8. Paginação

Utilizar paginação consistente.

Exemplo:

```python
from typing import Generic, TypeVar
from pydantic import BaseModel

T = TypeVar("T")

class PaginatedResponse(BaseModel, Generic[T]):
    items: list[T]
    total: int
    page: int
    page_size: int
    has_next: bool
    has_prev: bool

class PaginationParams(BaseModel):
    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=20, ge=1, le=100)
```

---

## 9. Filtros e Query Parameters

Utilizar query parameters tipados.

Exemplo:

```python
from enum import Enum

class CustomerStatus(str, Enum):
    ACTIVE = "ACTIVE"
    INACTIVE = "INACTIVE"
    ARCHIVED = "ARCHIVED"

class CustomerFilter(BaseModel):
    status: CustomerStatus | None = None
    name_contains: str | None = None
    created_after: datetime | None = None
    created_before: datetime | None = None
```

---

## 10. Headers e Metadados

Incluir metadados de resposta:

```python
from fastapi import Response

@router.get("/{customer_id}")
async def get_customer(
    customer_id: str,
    response: Response,
    service: CustomerService = Depends(get_customer_service),
) -> CustomerResponse:
    customer = await service.find_by_id(customer_id)
    if not customer:
        raise HTTPException(status_code=404, detail="Not found")
    response.headers["X-Request-Id"] = get_current_request_id()
    return CustomerResponse.model_validate(customer)
```

---

## 11. OpenAPI e Documentação

- Utilizar `summary` e `description` em todos os endpoints.
- Utilizar `tags` para agrupar endpoints por domínio.
- Manter `responses` documentados.
- Utilizar `examples` para casos complexos.

Exemplo:

```python
@router.post(
    "/",
    response_model=CustomerResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new customer",
    description="Creates a customer with the provided data.",
    tags=["customers"],
)
async def create_customer(
    payload: CustomerCreateRequest,
    service: CustomerService = Depends(get_customer_service),
) -> CustomerResponse:
    ...
```

---

## 12. Segurança

- Utilizar HTTPS em produção.
- Autenticação via JWT ou OAuth2.
- Autorização baseada em roles/scopes.
- Rate limiting por endpoint ou recurso.
- Validação de input em todas as fronteiras.
- Sanitização de output.

Exemplo de autenticação:

```python
from fastapi.security import OAuth2PasswordBearer

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/token")

async def get_current_user(
    token: str = Depends(oauth2_scheme),
) -> User:
    payload = decode_token(token)
    if not payload:
        raise HTTPException(status_code=401, detail="Invalid token")
    return await UserRepository.find_by_id(payload.sub)
```

---

## 13. Middleware

Utilizar middleware para preocupações transversais:

```python
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
    allow_headers=["Authorization", "Content-Type"],
)

app.add_middleware(TrustedHostMiddleware, allowed_hosts=["api.example.com"])
```

---

## 14. Checklist Rápido

- [ ] URIs com substantivos no plural
- [ ] Kebab case em todos os caminhos
- [ ] Versão explícita na URL
- [ ] Status HTTP corretos
- [ ] DTOs Pydantic para entrada e saída
- [ ] Validação de input
- [ ] Paginação consistente
- [ ] Documentação OpenAPI
- [ ] Segurança em todas as fronteiras
- [ ] Sem regra de negócio em Router

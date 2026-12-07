# Padrões de Código Python

Este documento define os padrões mínimos de implementação para aplicações Python 3.12+ com FastAPI.

O objetivo é garantir legibilidade, consistência e manutenção sustentável em produção.

---

## 1. Princípios

Todo código deve priorizar:

- simplicidade;
- legibilidade;
- baixo acoplamento;
- alta coesão;
- previsibilidade;
- testabilidade.

Evite abstrações prematuras e complexidade desnecessária.

---

## 2. Convenções Gerais

Utilizar:

- Python 3.12+
- `ruff` para linting e formatação
- `mypy` para verificação de tipos estática
- nomes claros seguindo `snake_case` para funções e variáveis
- `PascalCase` para classes
- `UPPER_SNAKE_CASE` para constantes
- type hints em todas as assinaturas de função e método
- imutabilidade quando possível
- `dataclass(frozen=True)` para DTOs imutáveis

Evitar:

- classes utilitárias gigantes
- funções com múltiplas responsabilidades
- efeitos colaterais ocultos
- acoplamento entre camadas
- `any` como tipo quando um tipo mais específico for aplicável
- `# type: ignore` sem justificativa documentada

---

## 3. Estrutura de Código

Seguir organização **feature-first** definida em arquitetura.

- Cada feature deve conter suas camadas internas (router, service, repository, domain, dto, integration).
- Componentes compartilhados devem permanecer fora da feature (ex.: config, exception, telemetry).
- Dependências entre features devem ser minimizadas e explícitas.

Responsabilidades por camada:

- Router: entrada/saída HTTP e validação de contrato.
- Service: regras de negócio e orquestração.
- Repository: persistência.
- Integration: chamadas externas.

Nunca colocar regra de negócio em Router.

---

## 4. Injeção de Dependências

Utilizar o sistema de dependências do FastAPI via `Depends`.

Quando existir um contrato de interface, injetar a interface em vez da implementação concreta.

Não criar interfaces redundantes apenas para espelhar cada classe ou facilitar mocks. A interface deve representar um contrato independente ou uma fronteira com possibilidade real de variação/substituição.

Exemplo:

```python
from fastapi import APIRouter, Depends

router = APIRouter()

async def get_current_user(
    token: str = Header(...),
) -> User:
    ...

@router.get("/customers/{customer_id}")
async def get_customer(
    customer_id: str,
    user: User = Depends(get_current_user),
    service: CustomerService = Depends(get_customer_service),
) -> CustomerResponse:
    ...
```

---

## 5. DTOs e Entidades

- Nunca expor entidade de banco em API.
- Usar DTOs para contratos de entrada e saída.
- Preferir `pydantic.BaseModel` para DTOs.
- Preferir `dataclass(frozen=True)` para valores imutáveis.
- Entidades devem representar domínio e invariantes.

Exemplo:

```python
from pydantic import BaseModel, EmailStr

class CustomerResponse(BaseModel):
    id: str
    name: str
    email: EmailStr

class CustomerCreateRequest(BaseModel):
    name: str
    email: EmailStr
```

---

## 6. Tratamento de Erros

- Utilizar exceções específicas do domínio.
- Centralizar tratamento em middleware ou exception handlers globais.
- Padronizar respostas de erro com estrutura consistente.
- Nunca expor stack trace para cliente.

Exemplo:

```python
from fastapi import HTTPException, status
from http import HTTPStatus

class DomainError(Exception):
    def __init__(self, message: str, code: str):
        super().__init__(message)
        self.message = message
        self.code = code

@router.exception_handler(DomainError)
async def domain_error_handler(request: Request, exc: DomainError) -> JSONResponse:
    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        content={
            "error": exc.code,
            "message": exc.message,
        },
    )
```

---

## 7. Logging e Observabilidade

- Preferir logs estruturados com `structlog` ou `logging` com JSON.
- Incluir `request_id` e `correlation_id` quando disponíveis.
- Não registrar dados sensíveis.
- Evitar logs redundantes em alto volume.
- Utilizar OpenTelemetry para tracing distribuído.

Exemplo:

```python
import structlog

logger = structlog.get_logger()

logger.info(
    "customer.created",
    customer_id=customer.id,
    tenant_id=tenant.id,
)
```

---

## 8. Async e Concorrência

- Utilizar `async/await` para operações de I/O (banco, HTTP, cache).
- Evitar operações bloqueantes em handlers assíncronos.
- Para operações CPU-intensivas, utilizar `run_in_executor` ou Celery/ARQ.
- Definir timeouts em todas as chamadas externas.
- Utilizar connection pools para banco de dados e cache.

Exemplo:

```python
import asyncio
from contextlib import asynccontextmanager

@asynccontextmanager
async def get_db_connection(db_url: str):
    async with asyncpg.create_pool(dsn=db_url) as pool:
        yield pool

async def fetch_with_timeout(coro, timeout: float = 5.0):
    try:
        return await asyncio.wait_for(coro, timeout=timeout)
    except asyncio.TimeoutError:
        raise ExternalServiceTimeoutError("Request timed out")
```

---

## 9. Qualidade de Código

Antes de abrir PR:

- remover código morto
- remover TODO temporário sem tratativa
- remover logs de depuração
- garantir ausência de credenciais hardcoded
- garantir nomes claros e consistentes
- executar `ruff check` e `mypy` sem erros
- garantir que testes passam

---

## 10. Comentários

Comentários devem ser raros e úteis.

Comentar apenas quando a intenção de negócio ou técnica não estiver óbvia no código.

Documentar APIs públicas com docstrings seguindo o padrão Google ou Sphinx.

Exemplo:

```python
def calculate_discount(
    customer: Customer,
    order: Order,
) -> Decimal:
    """Calculate the discount for a customer order.

    Args:
        customer: The customer applying the discount.
        order: The order to calculate discount for.

    Returns:
        The discount amount as a Decimal.

    Raises:
        DiscountValidationError: When discount criteria are not met.
    """
    ...
```

---

## 11. Checklist Rápido

- [ ] Código simples e legível
- [ ] Responsabilidade única por classe/módulo
- [ ] Sem regra de negócio em Router
- [ ] Sem acesso a banco fora de Repository
- [ ] Erros tratados com estrutura consistente
- [ ] Logs sem dados sensíveis
- [ ] Type hints em todas as funções
- [ ] `ruff` e `mypy` limpos
- [ ] Pronto para testes

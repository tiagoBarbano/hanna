# Testes em Python (pytest + pytest-asyncio)

Este documento define as diretrizes obrigatórias para testes em aplicações Python 3.12+ com FastAPI, utilizando **pytest**, **pytest-asyncio** e **testcontainers**.

O objetivo garantir que toda aplicação tenha testes **confiáveis, isolados, reproduzíveis e com cobertura adequada**.

---

## 1. Princípios

Toda aplicação Python deve ter:

- testes unitários para lógica de domínio;
- testes de integração para acesso a dados e chamadas externas;
- testes E2E para fluxos completos;
- cobertura mínima de 80% em código crítico;
- fixtures reutilizáveis e nomes descritivos.

---

## 2. Estrutura de Testes

```
tests/
├── unit/
│   ├── test_domain.py
│   └── test_services.py
├── integration/
│   ├── test_repository.py
│   └── test_api.py
├── e2e/
│   └── test_flow.py
├── conftest.py
└── fixtures/
    ├── database.py
    └── factories.py
```

---

## 3. Configuração do pytest

### pytest.ini

```ini
[pytest]
testpaths = tests
python_files = test_*.py
python_classes = Test*
python_functions = test_*
asyncio_mode = auto
markers =
    unit: unit tests
    integration: integration tests
    e2e: end-to-end tests
    slow: slow tests
```

### requirements-test.txt

```
pytest>=8.0
pytest-asyncio>=0.23
pytest-mock>=3.14
pytest-cov>=5.0
testcontainers>=4.0
httpx>=0.27
factory-boy>=3.3
```

---

## 4. Testes Unitários

### Teste de Domínio

```python
import pytest
from src.domain.customer import Customer

class TestCustomer:
    def test_create_customer(self):
        customer = Customer(id="cust_001", name="John Doe", email="john@example.com")
        assert customer.id == "cust_001"
        assert customer.is_active is True

    def test_customer_invalid_email(self):
        with pytest.raises(ValueError, match="invalid email"):
            Customer(id="cust_002", name="Jane", email="invalid-email")

    def test_customer_deactivate(self):
        customer = Customer(id="cust_003", name="Bob", email="bob@example.com")
        customer.deactivate()
        assert customer.is_active is False
```

### Teste de Serviço com Mock

```python
import pytest
from unittest.mock import AsyncMock, MagicMock
from src.services.customer_service import CustomerService

class TestCustomerService:
    @pytest.fixture
    def mock_repository(self):
        repo = MagicMock()
        repo.find_by_id = AsyncMock()
        return repo

    @pytest.fixture
    def service(self, mock_repository):
        return CustomerService(repository=mock_repository)

    @pytest.mark.asyncio
    async def test_get_customer_found(self, service, mock_repository):
        mock_repository.find_by_id.return_value = Customer(
            id="cust_001", name="John", email="john@example.com"
        )
        result = await service.get_customer("cust_001")
        assert result is not None
        assert result.name == "John"

    @pytest.mark.asyncio
    async def test_get_customer_not_found(self, service, mock_repository):
        mock_repository.find_by_id.return_value = None
        result = await service.get_customer("cust_999")
        assert result is None
```

---

## 5. Testes Assíncronos

### pytest-asyncio

```python
import pytest

@pytest.mark.asyncio
async def test_async_function():
    result = await some_async_function()
    assert result == expected

## Ou usar asyncio_mode = auto em pytest.ini
@pytest.mark.asyncio
async def test_with_auto_mode():
    result = await some_async_function()
    assert result == expected
```

### Teste de Repository Assíncrono

```python
import pytest
from src.repositories.customer_repository import CustomerRepository

class TestCustomerRepository:
    @pytest.fixture
    def repository(self, async_session):
        return CustomerRepository(session=async_session)

    @pytest.mark.asyncio
    async def test_find_by_id(self, repository):
        customer = await repository.find_by_id("cust_001")
        assert customer is not None
        assert customer.email == "john@example.com"
```

---

## 6. Testes de Integração com testcontainers

### Configuração

```python
import pytest
from testcontainers.postgres import PostgresContainer
from testcontainers.mongodb import MongoDBContainer

@pytest.fixture(scope="session")
def postgres_container():
    with PostgresContainer(
        image="postgres:16",
        username="test",
        password="test",
        dbname="testdb",
    ) as postgres:
        yield postgres

@pytest.fixture(scope="session")
def mongodb_container():
    with MongoDBContainer(image="mongo:7") as mongo:
        yield mongo
```

### Fixture de Banco de Dados

```python
import pytest
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from src.models.base import Base

@pytest.fixture
async def async_engine(postgres_container):
    url = postgres_container.get_connection_url()
    engine = create_async_engine(url)

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    yield engine

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)

    await engine.dispose()

@pytest.fixture
async def async_session(async_engine):
    async with AsyncSession(async_engine) as session:
        yield session
```

---

## 7. Testes de API

### Teste com httpx

```python
import pytest
import httpx
from fastapi.testclient import TestClient
from src.main import app

@pytest.fixture
def client():
    return TestClient(app)

def test_get_customer(client):
    response = client.get("/api/v1/customers/cust_001")
    assert response.status_code == 200
    data = response.json()
    assert data["id"] == "cust_001"
    assert data["name"] == "John Doe"

def test_create_customer(client):
    response = client.post(
        "/api/v1/customers",
        json={"name": "Jane", "email": "jane@example.com"},
    )
    assert response.status_code == 201
    data = response.json()
    assert "id" in data

def test_invalid_customer(client):
    response = client.post(
        "/api/v1/customers",
        json={"name": "Jane", "email": "invalid"},
    )
    assert response.status_code == 422
```

---

## 8. Fixtures e Fatorias

### Fixtures em conftest.py

```python
import pytest

@pytest.fixture
def sample_customer_data():
    return {
        "name": "John Doe",
        "email": "john@example.com",
        "tenant_id": "tenant_001",
    }

@pytest.fixture
def sample_order_data():
    return {
        "customer_id": "cust_001",
        "items": [{"product_id": "prod_001", "quantity": 2}],
        "total": 99.99,
    }
```

### Fatorias com factory-boy

```python
import factory
from src.domain.customer import Customer

class CustomerFactory(factory.Factory):
    class Meta:
        model = Customer

    id = factory.Sequence(lambda n: f"cust_{n:04d}")
    name = factory.Faker("name")
    email = factory.Faker("email")
    tenant_id = "tenant_001"
    is_active = True
```

---

## 9. Cobertura

### Configuração de Cobertura

```ini
## .coveragerc
[run]
source = src
omit =
    tests/*
    */__pycache__/*
    setup.py

[report]
exclude_lines =
    pragma: no cover
    if TYPE_CHECKING:
    @abstractmethod

fail_under = 80
```

### Execução

```bash
## Executar todos os testes
pytest

## Executar apenas testes unitários
pytest -m unit

## Executar apenas testes de integração
pytest -m integration

## Executar com cobertura
pytest --cov=src --cov-report=html --cov-report=term-missing

## Executar testes lentos
pytest -m slow
```

---

## 10. Naming Conventions

### Testes Unitários

```python
def test_create_customer_with_valid_data(self):
    ...

def test_create_customer_with_invalid_email_raises(self):
    ...

def test_get_customer_returns_none_when_not_found(self):
    ...
```

### Testes de Integração

```python
async def test_repository_saves_and_retrieves_customer(self):
    ...

async def test_repository_raises_on_duplicate(self):
    ...
```

### Testes E2E

```python
def test_full_customer_creation_flow(self):
    ...

def test_customer_update_and_delete_flow(self):
    ...
```

---

## 11. Anti-patterns

Rejeitar em review:

- testes que dependem de ordem;
- testes que acessam serviços externos reais;
- testes que não fazem assertions;
- testes com lógica de setup complexa (usar fixtures);
- testes que testam mais de um conceito;
- testes com nomes não descritivos;
- testes que não são isolados;
- cobertura abaixo de 80% em código crítico.

---

## 12. Checklist Rápido

- [ ] Testes unitários para lógica de domínio
- [ ] Testes de integração para acesso a dados
- [ ] Testes E2E para fluxos completos
- [ ] Cobertura mínima de 80%
- [ ] Fixtures reutilizáveis
- [ ] Nomes descritivos
- [ ] Testes assíncronos com pytest-asyncio
- [ ] Bancos de teste com testcontainers
- [ ] Sem dependência de ordem
- [ ] Sem acessos a serviços externos reais

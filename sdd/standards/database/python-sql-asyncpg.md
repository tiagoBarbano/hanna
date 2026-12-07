# Banco de Dados SQL, asyncpg e Concorrência Assíncrona

Este documento define as diretrizes obrigatórias para modelagem de dados, persistência SQL, asyncpg, migrations, connection pooling e uso de operações assíncronas em aplicações Python 3.12+ com FastAPI.

O objetivo é garantir uma camada de persistência **performática**, **escalável**, **segura** e **previsível** em ambientes de produção.

---

## 1. Princípios

Toda persistência deve priorizar:

- simplicidade;
- previsibilidade;
- baixa latência;
- consistência;
- escalabilidade;
- baixo consumo de recursos.

O banco de dados é normalmente o recurso mais caro da aplicação.

Evitar:

- consultas desnecessárias;
- transações longas;
- carregamento excessivo de entidades;
- bloqueios prolongados;
- uso excessivo de memória.

---

## 2. Migrations de Banco

### Controle do Schema

O ORM **nunca** deve alterar automaticamente a estrutura do banco.

Sempre utilizar migrations versionadas.

```python
## Alembic configuration
[alembic]
script_location = migrations
version_locations = relative_to migrations
```

---

### Convenção

Nome dos scripts:

```
V001__create_customers.sql

V002__add_index_customers_email.sql

V003__create_policies_table.sql
```

Formato:

```
V<VERSAO_PADORIZADA>__<DESCRICAO>.sql
```

---

### Convenções SQL

Utilizar:

- snake_case
- constraints nomeadas
- foreign keys
- índices necessários
- NOT NULL quando aplicável

---

## 3. asyncpg Connection Pool

### Configuração

Utilizar connection pool com configurações explícitas.

```python
import asyncpg
from contextlib import asynccontextmanager

class DatabasePool:
    def __init__(self, dsn: str, pool_size: int = 20):
        self._pool: asyncpg.Pool | None = None
        self._dsn = dsn
        self._pool_size = pool_size

    async def init(self) -> None:
        self._pool = await asyncpg.create_pool(
            dsn=self._dsn,
            min_size=5,
            max_size=self._pool_size,
            max_queries=10000,
            max_inactive_connection_lifetime=300.0,
        )

    async def close(self) -> None:
        if self._pool:
            await self._pool.close()

    @asynccontextmanager
    async def connection(self):
        if not self._pool:
            raise RuntimeError("Database pool not initialized")
        async with self._pool.acquire() as conn:
            yield conn
```

---

## 4. Consultas

### Prioridade

1. Consultas parametrizadas com asyncpg
2. DTO Projection com mapeamento manual
3. Consultas nativas (apenas quando necessário)

Nunca utilizar ORMs pesados em aplicações assíncronas.

---

### Consultas Parametrizadas

Sempre utilizar consultas parametrizadas para prevenir SQL injection.

```python
class CustomerRepository:
    def __init__(self, pool: DatabasePool):
        self._pool = pool

    async def find_by_id(self, customer_id: str) -> Customer | None:
        async with self._pool.connection() as conn:
            row = await conn.fetchrow(
                "SELECT id, name, email, created_at "
                "FROM customers "
                "WHERE id = $1",
                customer_id,
            )
            if row is None:
                return None
            return Customer(
                id=row["id"],
                name=row["name"],
                email=row["email"],
                created_at=row["created_at"],
            )
```

---

### DTO Projection

Sempre preferir DTOs para consultas de leitura.

```python
from dataclasses import dataclass

@dataclass(frozen=True)
class CustomerSummary:
    id: str
    name: str
    email: str

async def find_customers_summary(self) -> list[CustomerSummary]:
    async with self._pool.connection() as conn:
        rows = await conn.fetch(
            "SELECT id, name, email FROM customers"
        )
        return [
            CustomerSummary(
                id=row["id"],
                name=row["name"],
                email=row["email"],
            )
            for row in rows
        ]
```

---

## 5. Transações

Utilizar transações para operações que exigem atomicidade.

```python
async def transfer_funds(
    self,
    from_account: str,
    to_account: str,
    amount: Decimal,
) -> None:
    async with self._pool.connection() as conn:
        async with conn.transaction():
            await conn.execute(
                "UPDATE accounts SET balance = balance - $1 "
                "WHERE id = $2",
                amount, from_account,
            )
            await conn.execute(
                "UPDATE accounts SET balance = balance + $1 "
                "WHERE id = $2",
                amount, to_account,
            )
```

---

## 6. Batch Operations

Utilizar batch operations para operações em massa.

```python
async def bulk_insert_customers(
    self,
    customers: list[CustomerCreate],
) -> int:
    async with self._pool.connection() as conn:
        rows = [
            (c.name, c.email, c.tenant_id)
            for c in customers
        ]
        result = await conn.executemany(
            "INSERT INTO customers (name, email, tenant_id) "
            "VALUES ($1, $2, $3)",
            rows,
        )
        return int(result.split()[-1])
```

---

## 7. Índices

Criar índices para colunas frequentemente consultadas.

```sql
CREATE INDEX idx_customers_email ON customers (email);
CREATE INDEX idx_customers_tenant_id ON customers (tenant_id);
CREATE INDEX idx_customers_tenant_status ON customers (tenant_id, status);
```

---

## 8. Conexões e Tempo de Vida

- Definir timeout explícito para todas as consultas.
- Utilizar connection pool com limites adequados.
- Fechar conexões após o uso.
- Evitar transações de longa duração.

Exemplo com timeout:

```python
import asyncio

async def find_with_timeout(self, customer_id: str) -> Customer | None:
    try:
        return await asyncio.wait_for(
            self.find_by_id(customer_id),
            timeout=5.0,
        )
    except asyncio.TimeoutError:
        raise DatabaseTimeoutError("Query exceeded timeout")
```

---

## 9. Mapeamento de Entidades

Utilizar dataclasses ou Pydantic models para mapeamento.

```python
from dataclasses import dataclass
from datetime import datetime

@dataclass(frozen=True)
class Customer:
    id: str
    name: str
    email: str
    tenant_id: str
    status: str
    created_at: datetime
    updated_at: datetime | None = None
```

---

## 10. Logging de Consultas

Em desenvolvimento, logar consultas lentas.

```python
import time

async def query_with_timing(self, sql: str, *args):
    start = time.monotonic()
    try:
        result = await self._pool.connection().fetch(sql, *args)
        elapsed = time.monotonic() - start
        if elapsed > 1.0:
            logger.warning(
                "slow_query",
                sql=sql,
                elapsed_seconds=elapsed,
            )
        return result
    finally:
        pass
```

---

## 11. Checklist Rápido

- [ ] Migrations versionadas com Alembic
- [ ] Consultas parametrizadas (sem string formatting)
- [ ] Connection pool configurado
- [ ] Transações para operações atômicas
- [ ] Índices para consultas frequentes
- [ ] DTOs para consultas de leitura
- [ ] Timeout em todas as consultas externas
- [ ] Logs de consultas lentas em desenvolvimento
- [ ] Sem ORM pesado em produção

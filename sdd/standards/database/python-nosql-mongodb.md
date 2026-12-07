# Banco de Dados MongoDB, PyMongo e Performance

Este documento define as diretrizes obrigatórias para modelagem, persistência, consultas, índices, transações, versionamento, segurança e performance utilizando MongoDB com PyMongo.

O objetivo é garantir uma camada de persistência **simples, performática, escalável, segura e previsível**.

---

## 1. Princípios

Toda persistência deve priorizar:

- simplicidade;
- previsibilidade;
- baixa latência;
- consistência;
- escalabilidade;
- baixo consumo de recursos.

Evitar:

- consultas desnecessárias;
- documentos excessivamente grandes;
- índices desnecessários;
- collection scans;
- operações sem filtros;
- transações longas;
- carregamento de grandes volumes.

MongoDB é **schema-flexible**, mas não deve ser tratado como **schema-less**.

O schema da aplicação deve ser explicitamente definido.

---

## 2. Persistência

- PyMongo (motor síncrono) ou Motor (motor assíncrono para asyncio);
- migrations para versionamento de schema, índices e dados.

O acesso ao MongoDB deve permanecer isolado na camada de persistência.

Evitar acesso direto ao banco em:

- Routers;
- handlers;
- componentes de apresentação;
- regras de negócio.

Exemplo:

```python
class ProductRepository:

    def __init__(self, database: MongoClient):
        self._db = database["main"]
        self._products = self._db["PRODUCTS"]

    async def find_by_id(
        self,
        tenant_id: str,
        product_id: str,
    ) -> dict | None:
        return await self._products.find_one({
            "_id": product_id,
            "tenant_id": tenant_id,
        })
```

---

## 3. Modelagem de Documentos

A modelagem deve ser baseada nos **padrões de acesso**, e não na reprodução de um modelo relacional.

Considerar:

- agregados;
- frequência de leitura;
- frequência de escrita;
- cardinalidade;
- tamanho dos documentos;
- necessidade de consistência;
- ciclo de vida dos dados.

### Embedded Documents

Preferir documentos embutidos quando os dados:

- pertencem ao mesmo agregado;
- são normalmente consultados juntos;
- possuem ciclo de vida semelhante;
- não precisam ser consultados independentemente;
- possuem crescimento controlado.

### References

Utilizar referências quando:

- a entidade possui ciclo de vida independente;
- os dados são compartilhados;
- a cardinalidade pode crescer significativamente;
- os dados são consultados independentemente;
- o documento poderia crescer excessivamente.

### Arrays

Arrays devem possuir crescimento controlado.

Nunca criar arrays que possam crescer indefinidamente.

Eventos, logs, histórico ou grandes coleções de itens devem normalmente utilizar collections próprias.

---

## 4. Collections

Utilizar nomenclatura consistente.

Preferir:

```text
PRODUCTS
CUSTOMERS
OFFERS
RULES
WORKFLOWS
AUDIT_LOGS
PRODUCT_VERSIONS
```

Padrão:

- uppercase;
- plural;
- nome representando entidade ou agregado.

Evitar nomes inconsistentes ou derivados de classes técnicas.

---

## 5. Identificadores

Todo documento deve possuir `_id`.

Pode-se utilizar:

- ObjectId;
- identificador gerado pela aplicação;
- identificador com prefixo quando houver benefício arquitetural.

Exemplos:

```text
usr_
prd_
ten_
wsp_
rule_
offer_
```

Não utilizar múltiplos padrões de identificação sem justificativa arquitetural.

---

## 6. Multi-Tenancy

Entidades tenant-scoped devem possuir:

```json
{
  "tenant_id": "tenant_001"
}
```

Quando houver segregação por workspace:

```json
{
  "tenant_id": "tenant_001",
  "workspace_id": "workspace_001"
}
```

Toda consulta tenant-scoped deve considerar o tenant.

Preferir:

```python
collection.find({
    "tenant_id": tenant_id,
    "status": "ACTIVE"
})
```

Nunca confiar exclusivamente em `tenant_id` fornecido pelo cliente.

O tenant deve ser obtido do contexto autenticado e autorizado da requisição.

Testes de isolamento entre tenants são obrigatórios em aplicações multi-tenant.

---

## 7. Schema

Toda entidade persistida deve possuir schema definido na aplicação.

O schema deve definir:

- campos obrigatórios;
- campos opcionais;
- tipos;
- valores permitidos;
- versionamento;
- regras de atualização.

Para collections críticas, avaliar `$jsonSchema` no próprio MongoDB.

A validação do MongoDB não substitui a validação da API.

---

## 8. Tipos de Dados

Utilizar os tipos nativos do MongoDB sempre que possível.

| Tipo lógico | MongoDB |
|---|---|
| String | string |
| Integer | int32 / int64 |
| Decimal | Decimal128 |
| Boolean | bool |
| Data | Date |
| Lista | array |
| Objeto | document |
| Identificador | string / ObjectId |

Valores monetários devem utilizar `Decimal128` quando precisão decimal for necessária.

Evitar `double` para valores monetários.

---

## 9. Datas

Datas devem ser armazenadas como `ISODate`.

Utilizar UTC.

Exemplo:

```json
{
    "created_at": ISODate("2026-09-16T10:00:00Z")
}
```

A conversão para timezone local deve ocorrer na camada de apresentação.

Evitar armazenar datas formatadas como texto.

---

## 10. Enumerações e Campos Opcionais

Valores controlados devem utilizar enums definidos pelo domínio.

Exemplo:

```text
DRAFT
ACTIVE
INACTIVE
ARCHIVED
```

Evitar múltiplas representações do mesmo estado.

Para campos opcionais:

- preferir ausência do campo quando isso representar corretamente o domínio;
- utilizar `null` somente quando possuir significado semântico.

---

## 11. Índices

Toda query relevante deve possuir estratégia de índice adequada.

Índices devem ser definidos com base nos **padrões reais de consulta**.

Considerar:

- filtros;
- ordenação;
- cardinalidade;
- frequência de uso;
- tamanho da collection.

Não criar índices indiscriminadamente.

### Índices Compostos

A ordem dos campos deve considerar os filtros e a ordenação da consulta.

Exemplo:

```python
collection.create_index([
    ("tenant_id", ASCENDING),
    ("status", ASCENDING),
    ("created_at", DESCENDING),
])
```

### Índices Únicos

Utilizar índices únicos quando existir uma regra de unicidade.

Exemplo:

```python
collection.create_index([
    ("tenant_id", ASCENDING),
    ("workspace_id", ASCENDING),
    ("code", ASCENDING),
], unique=True)
```

O escopo da unicidade deve refletir o domínio.

---

## 12. Consultas

As queries devem permanecer na camada de persistência.

Prioridade:

1. PyMongo / Motor queries;
2. consultas simples do driver;
3. Aggregation Pipeline;
4. consultas especializadas quando necessárias.

Evitar espalhar chamadas diretas ao MongoDB pela aplicação.

### Projeção

Quando apenas alguns campos forem necessários, utilizar projeção.

Evitar carregar documentos completos sem necessidade.

```python
collection.find(
    {"tenant_id": tenant_id},
    {"name": 1, "email": 1, "_id": 1}
)
```

### Aggregation

Utilizar Aggregation Pipeline para:

- agrupamentos;
- filtros complexos;
- cálculos;
- transformações;
- consultas analíticas.

Sempre aplicar `$match` o mais cedo possível quando isso reduzir o volume processado.

---

## 13. Performance de Consultas

Consultas críticas devem ser analisadas utilizando:

```python
collection.find(...).explain("executionStats")
```

Avaliar principalmente:

```text
executionTimeMillis
totalDocsExamined
totalKeysExamined
nReturned
```

Evitar situações onde muitos documentos são examinados para retornar poucos resultados.

Collection scans devem ser justificados.

---

## 14. Paginação

Nunca carregar grandes volumes sem limite.

Utilizar:

- `limit`;
- ordenação determinística;
- estratégia explícita de paginação.

Para grandes volumes, preferir **cursor pagination**.

A paginação deve utilizar campos estáveis e índices compatíveis.

Exemplo:

```python
async def find_paginated(
    self,
    tenant_id: str,
    page: int,
    page_size: int,
    cursor: str | None = None,
) -> PaginatedResult:
    query = {"tenant_id": tenant_id}

    if cursor:
        query["_id"] = {"$gt": ObjectId(cursor)}

    docs = await self._products.find(query)\
        .sort("_id", ASCENDING)\
        .limit(page_size + 1)\
        .to_list(page_size + 1)

    has_next = len(docs) > page_size
    items = docs[:page_size]

    return PaginatedResult(
        items=items,
        has_next=has_next,
        next_cursor=str(items[-1]["_id"]) if has_next else None,
    )
```

---

## 15. PyMongo vs Motor

### PyMongo

Utilizar para:

- operações síncronas em workers;
- migrations;
- scripts administrativos;
- testes.

### Motor (PyMongo Async)

Utilizar para:

- operações assíncronas em handlers FastAPI;
- consultas em paralelo;
- operações em loops de eventos asyncio.

Exemplo com Motor:

```python
import motor.motor_asyncio
from motor.motor_asyncio import AsyncIOMotorClient

class DatabaseClient:
    def __init__(self, dsn: str):
        self._client: AsyncIOMotorClient = AsyncIOMotorClient(dsn)
        self._db = self._client["main"]

    @property
    def products(self) -> AsyncIOMotorCollection:
        return self._db["PRODUCTS"]

    async def close(self) -> None:
        self._client.close()
```

---

## 16. Transações

Utilizar transações para operações multi-documento.

```python
from pymongo import MongoClient

async def transfer_items(
    self,
    from_collection: str,
    to_collection: str,
    item_id: str,
    new_owner: str,
) -> None:
    async with self._db.start_session() as session:
        async with session.start_transaction():
            await self._products.update_one(
                {"_id": item_id},
                {"$set": {"owner": new_owner}},
                session=session,
            )
            await self._inventory.update_one(
                {"_id": item_id},
                {"$set": {"owner": new_owner}},
                session=session,
            )
```

---

## 17. Tailable Cursors e Change Streams

Para eventos em tempo real, utilizar Change Streams.

```python
async def watch_changes(self):
    pipeline = [
        {"$match": {"operationType": {"$in": ["insert", "update", "delete"]}}},
    ]
    async with self._products.watch(pipeline) as stream:
        async for change in stream:
            yield change
```

---

## 18. Checklist Rápido

- [ ] Collections nomeadas consistentemente
- [ ] Índices para consultas frequentes
- [ ] Projeção para consultas de leitura
- [ ] Paginação com limite
- [ ] Multi-tenancy em todas as consultas tenant-scoped
- [ ] Transações para operações multi-documento
- [ ] Motor para operações assíncronas
- [ ] PyMongo para operações síncronas
- [ ] Schema definido na aplicação
- [ ] Sem collection scans em produção

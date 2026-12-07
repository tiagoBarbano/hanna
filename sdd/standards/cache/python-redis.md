# Cache com Redis (pyredis + redis-py)

Este documento define as **regras não-negociáveis** para todo uso de cache Redis em aplicações Python, utilizando **redis-py** (síncrono) e **pyredis** (Motor async).

O objetivo é garantir que o cache seja sempre **correto, seguro, observável e recuperável**. O cache é sempre a última opção de otimização, nunca a fonte da verdade.

Toda regra abaixo é obrigatória. A ausência de qualquer uma delas é um bloqueador para produção, independente da stack.

---

## 1. Princípio

O cache é sempre dado derivado. A fonte da verdade é a origem (banco de dados, specification, configuração aprovada, serviço upstream).

- O cache nunca é autoral.
- O cache nunca substitui uma consulta, uma decisão ou uma aprovação.
- Um cache miss deve sempre ser recuperável recalculando a partir da origem.
- Uma falha no cache nunca deve corromper ou alterar o comportamento funcional.

---

## 2. Propriedades Obrigatórias

Todo cache deve definir explicitamente:

- **Key**: estável, única, versionada, com todas as entradas que alteram o resultado.
- **TTL**: finito e justificado; sem cache sem expiração.
- **Estratégia de invalidação**: evento, versão ou gatilho manual.
- **Consistência esperada**: eventual ou forte, documentada.
- **Comportamento em falha**: em caso de miss ou erro, voltar para a origem.
- **Capacidade / eviction**: tamanho limitado e política de eviction definida.

Um cache sem qualquer uma dessas propriedades é rejeitado em review.

---

## 3. Design da Key

As keys do cache devem incluir toda dimensão que afeta o resultado:

- identidade da entidade / consulta;
- parâmetros e filtros;
- tenant, usuário, permissão ou escopo;
- versão do schema ou dos dados;
- locale, timezone, formato de serialização.

Nunca construa uma cache key a partir de input não validado do cliente. Nunca permita que dois resultados lógicos diferentes colidam na mesma key.

Preferir:

- builders explícitos de key;
- prefixes de key versionados;
- hashing do conjunto completo de entradas.

Evitar:

- keys implícitas ou parciais;
- keys derivadas de objetos mutáveis;
- keys sem dimensão de versão.

Exemplo:

```python
from hashlib import sha256

class CacheKeyBuilder:
    PREFIX = "sdd"
    VERSION = "v1"

    @classmethod
    def build(
        cls,
        resource: str,
        entity_id: str,
        tenant_id: str,
        **params: str,
    ) -> str:
        parts = [cls.PREFIX, cls.VERSION, resource, tenant_id, entity_id]
        parts.extend(f"{k}={v}" for k, v in sorted(params.items()))
        raw = ":".join(parts)
        return raw

## Result: "sdd:v1:customers:tenant_001:cust_123:status=ACTIVE"
key = CacheKeyBuilder.build(
    "customers", "cust_123", "tenant_001", status="ACTIVE"
)
```

---

## 4. Invalidação

Nunca use cache sem estratégia de invalidação.

A invalidação deve ser acionada por:

- escritas nos dados subjacentes;
- alterações de schema ou migração;
- alterações de configuração;
- alterações de permissão ou escopo;
- eventos operacionais explícitos.

Regras:

- A invalidação é parte do write path, não um pensamento posterior.
- A invalidação deve ser atômica em relação aos dados que protege.
- Caches distribuídos devem invalidar todas as réplicas, não apenas a local.
- Uma invalidação falhada deve falhar de forma fechada (tratar como miss), nunca deixar dados stale servidos como frescos.

Exemplo:

```python
class CacheInvalidator:
    def __init__(self, redis: Redis):
        self._redis = redis

    async def invalidate_customer(self, customer_id: str, tenant_id: str) -> None:
        pattern = f"sdd:v1:customers:{tenant_id}:{customer_id}:*"
        keys = list(self._redis.scan_iter(match=pattern))
        if keys:
            self._redis.delete(*keys)
```

---

## 5. Consistência e Correção

- Documentar se o cache é fortemente ou eventualmente consistente.
- Nunca servir dados stale como se fossem atuais sem marcá-los.
- Nunca fazer cache de resultados que dependem de estado não aprovado ou indeciso.
- Nunca fazer cache através de limites de permissão sem escopar a key.
- O cache não deve esconder race conditions; escritas concorrentes não devem produzir entradas corrompidas ou misturadas.

---

## 6. Segurança

- Nunca fazer cache de credenciais, tokens, segredos ou dados pessoais.
- Nunca fazer cache de input controlado pelo cliente não validado como key ou valor.
- Nunca permitir que o cliente controle operadores de cache, TTL ou eviction.
- Escopar o cache por autorização: um usuário nunca deve ler o resultado em cache de outro usuário.
- Nunca logar payloads sensíveis em cache em produção.

---

## 7. Falha e Degradação

O cache deve degradar com segurança:

- Em caso de miss: recalcular a partir da origem.
- Em falha do backend do cache: voltar para a origem, não falhar a requisição a menos que a própria origem falhe.
- Em pressão de eviction: evict por política, nunca crescer descontroladamente.
- Em cold start: tolerar misses, não assumir estado warm.

O cache nunca é um single point of failure.

Exemplo de fallback:

```python
import asyncio
import json
import logging

logger = logging.getLogger(__name__)

class CacheService:
    def __init__(self, redis: Redis, ttl: int = 300):
        self._redis = redis
        self._ttl = ttl

    async def get_or_compute(
        self,
        key: str,
        compute_fn,
        ttl: int | None = None,
    ):
        try:
            data = self._redis.get(key)
            if data is not None:
                return json.loads(data)
        except (ConnectionError, TimeoutError) as exc:
            logger.warning("cache_error", key=key, error=str(exc))
            # Fallback: compute directly, skip cache
            return await compute_fn()

        result = await compute_fn()
        try:
            self._redis.setex(
                key,
                ttl or self._ttl,
                json.dumps(result, default=str),
            )
        except (ConnectionError, TimeoutError) as exc:
            logger.warning("cache_write_error", key=key, error=str(exc))
            # Write failure: do not block the response
            pass

        return result
```

---

## 8. redis-py (Síncrono)

### Configuração

```python
import redis

class RedisSyncClient:
    def __init__(self, dsn: str, max_connections: int = 20):
        self._pool = redis.ConnectionPool.from_url(
            dsn,
            max_connections=max_connections,
            decode_responses=False,
            socket_timeout=2.0,
            socket_connect_timeout=2.0,
            retry_on_timeout=True,
        )
        self._client = redis.Redis(connection_pool=self._pool)

    @property
    def client(self) -> redis.Redis:
        return self._client

    def close(self) -> None:
        self._pool.disconnect()
```

---

## 9. pyredis / Motor Async

### Configuração

```python
import aioredis
from aioredis import Redis

class RedisAsyncClient:
    def __init__(self, dsn: str):
        self._client: Redis = Redis.from_url(
            dsn,
            decode_responses=False,
            socket_timeout=2.0,
            socket_connect_timeout=2.0,
            retry_on_timeout=True,
            max_connections=20,
        )

    async def close(self) -> None:
        await self._client.close()

    async def get(self, key: str) -> bytes | None:
        return await self._client.get(key)

    async def setex(
        self,
        key: str,
        ttl: int,
        value: bytes,
    ) -> None:
        await self._client.setex(key, ttl, value)

    async def delete(self, *keys: str) -> int:
        return await self._client.delete(*keys)
```

---

## 10. Serialização

Utilizar JSON para dados estruturados.

```python
import json

def serialize(data: object) -> bytes:
    return json.dumps(data, default=str).encode("utf-8")

def deserialize(data: bytes | None) -> object | None:
    if data is None:
        return None
    return json.loads(data.decode("utf-8"))
```

Para dados binários ou performance crítica, utilizar MessagePack ou Protocol Buffers.

---

## 11. Padrões de Uso

### Cache-Aside

```python
async def get_customer(
    self,
    customer_id: str,
    tenant_id: str,
) -> Customer | None:
    key = CacheKeyBuilder.build("customers", customer_id, tenant_id)

    cached = await self._cache.get_or_compute(
        key=key,
        compute_fn=lambda: self._repository.find_by_id(customer_id, tenant_id),
        ttl=300,
    )
    return cached
```

### Cache-Through

```python
async def update_customer(
    self,
    customer_id: str,
    tenant_id: str,
    data: CustomerUpdate,
) -> Customer:
    customer = await self._repository.update(customer_id, data)
    await self._invalidator.invalidate_customer(customer_id, tenant_id)
    return customer
```

### Write-Through

```python
async def create_customer(self, data: CustomerCreate) -> Customer:
    customer = await self._repository.create(data)
    key = CacheKeyBuilder.build("customers", customer.id, data.tenant_id)
    await self._cache.setex(
        key,
        3600,
        serialize(customer),
    )
    return customer
```

---

## 12. Observabilidade

Expor para todo cache:

- hit rate e miss rate;
- cardinalidade / quantidade de entradas;
- contagem de eviction;
- configuração de TTL;
- contribuição de latência.

Preferir:

- OpenTelemetry;
- Prometheus;
- métricas estruturadas.

Nunca logar valores completos em cache em produção.

Exemplo:

```python
import time
from prometheus_client import Histogram, Counter

CACHE_HIT = Counter("cache_hits_total", "Total cache hits")
CACHE_MISS = Counter("cache_misses_total", "Total cache misses")
CACHE_LATENCY = Histogram("cache_latency_seconds", "Cache operation latency")

@CACHE_LATENCY.time()
async def get_with_metrics(self, key: str):
    data = await self._redis.get(key)
    if data:
        CACHE_HIT.inc()
        return deserialize(data)
    CACHE_MISS.inc()
    return None
```

---

## 13. Anti-patterns

Rejeitar em review:

- cache sem TTL ou invalidação;
- cache como fonte da verdade;
- cache de input não validado ou sensível;
- crescimento descontrolado de cache;
- cache servindo dados stale silenciosamente;
- cache mascarando índices ausentes ou consultas ruins;
- cache compartilhado entre limites de permissão ou tenant;
- dependência de cache warm para correção.

---

## 14. Checklist Rápido

- [ ] Cache é derivado, nunca fonte da verdade
- [ ] Key completa, versionada, escopada por permissões
- [ ] TTL finito e justificado
- [ ] Estratégia de invalidação definida e atômica
- [ ] Modelo de consistência documentado
- [ ] Falha volta para a origem
- [ ] Sem segredos ou dados sensíveis em cache
- [ ] Capacidade limitada e política de eviction
- [ ] Métricas de hit / miss / eviction expostas
- [ ] Nenhum anti-pattern acima presente

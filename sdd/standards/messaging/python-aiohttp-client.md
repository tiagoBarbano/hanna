# Cliente HTTP Assíncrono com aiohttp

Este documento define as diretrizes obrigatórias para comunicação HTTP assíncrona em aplicações Python 3.12+ com FastAPI, utilizando **aiohttp** como cliente HTTP.

O objetivo garantir chamadas externas **confiáveis, seguras, observáveis e com tratamento adequado de falhas**.

---

## 1. Princípios

Toda comunicação HTTP externa deve:

- definir timeout explícito para conexão e leitura;
- implementar retry com backoff exponencial e jitter;
- tratar erros de forma estruturada;
- ser observável com tracing e métricas;
- isolar chamadas externas na camada de Integration.

Evitar chamadas HTTP diretas em Routers ou Services.

---

## 2. Configuração do Cliente

### Configuração de Timeout

Definir timeouts explícitos para todas as operações.

```python
import aiohttp
from aiohttp import ClientTimeout

DEFAULT_TIMEOUT = ClientTimeout(
    total=30.0,
    connect=5.0,
    sock_read=25.0,
    sock_connect=5.0,
)
```

### Connection Pool

Configurar connection pool para reutilização de conexões.

```python
import aiohttp
from aiohttp import TCPConnector, ClientSession

class HttpClient:
    def __init__(
        self,
        max_connections: int = 100,
        max_connections_per_host: int = 10,
        timeout: ClientTimeout | None = None,
    ):
        self._connector: TCPConnector = TCPConnector(
            limit=max_connections,
            limit_per_host=max_connections_per_host,
            keepalive_timeout=30,
            enable_cleanup_closed=True,
        )
        self._timeout = timeout or DEFAULT_TIMEOUT
        self._session: ClientSession | None = None

    async def start(self) -> None:
        self._session = ClientSession(
            connector=self._connector,
            timeout=self._timeout,
            headers={
                "Accept": "application/json",
                "Content-Type": "application/json",
            },
        )

    async def close(self) -> None:
        if self._session:
            await self._session.close()

    @property
    def session(self) -> ClientSession:
        if not self._session:
            raise RuntimeError("HTTP client not initialized")
        return self._session
```

---

## 3. Chamadas HTTP

### GET

```python
async def get_customer(self, customer_id: str) -> dict | None:
    url = f"{self._base_url}/customers/{customer_id}"
    async with self._client.session.get(url) as response:
        if response.status == 404:
            return None
        response.raise_for_status()
        return await response.json()
```

### POST

```python
async def create_order(self, payload: OrderCreate) -> dict:
    url = f"{self._base_url}/orders"
    async with self._client.session.post(
        url,
        json=payload.model_dump(mode="json"),
    ) as response:
        response.raise_for_status()
        return await response.json()
```

### PUT / PATCH

```python
async def update_customer(
    self,
    customer_id: str,
    payload: CustomerUpdate,
) -> dict:
    url = f"{self._base_url}/customers/{customer_id}"
    async with self._client.session.patch(
        url,
        json=payload.model_dump(mode="json"),
    ) as response:
        response.raise_for_status()
        return await response.json()
```

### DELETE

```python
async def delete_customer(self, customer_id: str) -> None:
    url = f"{self._base_url}/customers/{customer_id}"
    async with self._client.session.delete(url) as response:
        response.raise_for_status()
```

---

## 4. Retry com Backoff Exponencial

Implementar retry para falhas transitórias.

```python
import asyncio
import random
from typing import Callable, Type

from aiohttp import ClientResponseError

RETRYABLE_STATUS = {502, 503, 504, 429}
MAX_RETRIES = 3
BASE_DELAY = 1.0
MAX_DELAY = 30.0

async def retry_with_backoff(
    func: Callable,
    max_retries: int = MAX_RETRIES,
    base_delay: float = BASE_DELAY,
    max_delay: float = MAX_DELAY,
    retryable_status: set[int] | None = None,
) -> object:
    retries = 0
    while True:
        try:
            return await func()
        except (
            ClientResponseError,
            asyncio.TimeoutError,
            ConnectionError,
            OSError,
        ) as exc:
            if isinstance(exc, ClientResponseError):
                if exc.status not in (retryable_status or RETRYABLE_STATUS):
                    raise

            retries += 1
            if retries > max_retries:
                raise

            delay = min(
                base_delay * (2 ** (retries - 1)) + random.uniform(0, 1),
                max_delay,
            )
            await asyncio.sleep(delay)
```

---

## 5. Wrapper com Retry

```python
class RetryableHttpClient(HttpClient):
    async def get(
        self,
        url: str,
        **kwargs,
    ) -> aiohttp.ClientResponse:
        async def _do_get():
            return await self._client.session.get(url, **kwargs)

        return await retry_with_backoff(_do_get)

    async def post(
        self,
        url: str,
        **kwargs,
    ) -> aiohttp.ClientResponse:
        async def _do_post():
            return await self._client.session.post(url, **kwargs)

        return await retry_with_backoff(_do_post)
```

---

## 6. Tratamento de Erros

Tratar erros de forma estruturada.

```python
from http import HTTPStatus

class ExternalServiceError(Exception):
    def __init__(self, service: str, status: int, detail: str):
        self.service = service
        self.status = status
        self.detail = detail
        super().__init__(f"{service} returned {status}: {detail}")

class ExternalServiceTimeoutError(ExternalServiceError):
    def __init__(self, service: str):
        super().__init__(service, 504, "Request timed out")

async def safe_request(
    session: ClientSession,
    method: str,
    url: str,
    **kwargs,
) -> dict:
    try:
        async with session.request(method, url, **kwargs) as response:
            if response.status >= 500:
                raise ExternalServiceError(
                    service=url,
                    status=response.status,
                    detail="Internal server error",
                )
            response.raise_for_status()
            return await response.json()
    except asyncio.TimeoutError:
        raise ExternalServiceTimeoutError(url)
    except ClientResponseError as exc:
        raise ExternalServiceError(
            service=url,
            status=exc.status,
            detail=str(exc.message),
        )
```

---

## 7. Observabilidade

### Tracing com OpenTelemetry

```python
from opentelemetry import trace
from opentelemetry.trace import SpanKind

tracer = trace.get_tracer(__name__)

async def get_with_tracing(
    self,
    url: str,
    **kwargs,
) -> dict:
    with tracer.start_as_current_span(
        f"HTTP.GET.{url}",
        kind=SpanKind.CLIENT,
    ) as span:
        span.set_attribute("http.url", url)
        span.set_attribute("http.method", "GET")

        try:
            result = await self.get(url, **kwargs)
            span.set_attribute("http.status", 200)
            return result
        except Exception as exc:
            span.set_status(trace.StatusCode.ERROR)
            span.record_exception(exc)
            raise
```

### Métricas

```python
from prometheus_client import Histogram, Counter

HTTP_REQUEST_DURATION = Histogram(
    "http_request_duration_seconds",
    "HTTP request duration",
    ["method", "status", "service"],
)

HTTP_REQUEST_ERRORS = Counter(
    "http_request_errors_total",
    "HTTP request errors",
    ["method", "status", "service"],
)
```

---

## 8. Headers e Autenticação

### Bearer Token

```python
async def get_session_with_auth(
    self,
    token: str,
) -> ClientSession:
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/json",
        "Content-Type": "application/json",
    }
    return ClientSession(
        connector=self._connector,
        timeout=self._timeout,
        headers=headers,
    )
```

### API Key

```python
headers = {
    "X-API-Key": api_key,
    "Content-Type": "application/json",
}
```

---

## 9. Streaming e Large Responses

Para respostas grandes ou streaming:

```python
async def stream_response(self, url: str):
    async with self._client.session.get(url) as response:
        response.raise_for_status()
        async for line in response.content:
            yield line
```

---

## 10. Checklist Rápido

- [ ] Timeout explícito em todas as chamadas
- [ ] Retry com backoff exponencial para falhas transitórias
- [ ] Tratamento estruturado de erros
- [ ] Tracing OpenTelemetry
- [ ] Métricas de latência e erros
- [ ] Conexões reutilizadas via connection pool
- [ ] Sem chamadas HTTP em Routers ou Services
- [ ] Headers de autenticação seguros
- [ ] Streaming para respostas grandes

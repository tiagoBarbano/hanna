# Implementation Plan — HANNA Sites Permitidos para Acesso Externo

> **Domínio:** `hanna` • **Feature:** `sites-permitidos`
>
> **Specification:** `docs/domains/hanna/sites-permitidos/specification.md`
> (status: aprovada — gate `specification` do run, aprovador Tiago Ventura,
> 2026-12-07; QO-008/009/010 respondidas pelo PO: URL completa, CoinGecko
> permanece provedor separado, formato JSON reutilizando o gateway atual)
>
> **Analysis:** `docs/domains/hanna/sites-permitidos/analysis.md` (status:
> aprovada — gate do run, aprovador Tiago Ventura, 2026-12-07; mapa de impactos
> §2, riscos §5, alternativas §6 com recomendação A, questões técnicas §7,
> estratégia de testes §8)
>
> **Run SDD:** `docs/plan/sdd-runs/sites-permitidos.json`
>
> **Decisões humanas consideradas como fato:**
>
> - Product Owner (Tiago Ventura), 2026-12-07, na aprovação da análise:
>   **Alternativa A adotada** — feature própria `external_sites` (tabela + CRUD
>   + UI) + provider `site` no gateway resolvendo por
>   `external_config={"site_id"}`; CoinGecko permanece no registro fechado.
> - QO-008/009/010 respondidas pelo PO (2026-12-07): URL completa (não apenas
>   host), CoinGecko separado, JSON via gateway vigente.
>
> O plano deriva da Specification aprovada e usa a Analysis como mapa de
> impactos; não copia nem cria requisitos. **Não restam questões funcionais
> em aberto** (todas respondidas na specification); as questões técnicas
> Q-T01..Q-T08 da Analysis são resolvidas na seção 2.2 deste plano. A
> implementação só começa quando `implementationPlan` e `planValidation`
> estiverem `approved` no run.

---

## 0. Convenções deste plano

- A base funcional existe e foi entregue: gateway `ExternalDataGateway`
  (`integrations/external.py`), opt-in duplo, divulgação auditada, feature
  `schedules` completa e painel `/schedules`. O núcleo desta feature é novo
  (tabela, feature `external_sites`, guarda SSRF, provider `site`, seção de
  UI); os pontos de integração (`external.py`, `schedules`, composição em
  `main.py`/`worker/__main__.py`) são pontualmente alterados.
- Cada decisão técnica está ancorada em uma restrição aprovada da
  Specification (REQ-022..027, RN-015..019, RNF-005, AC-035..040) ou em
  questão técnica da Analysis (seção 7) que este plano resolve.
- Nenhuma métrica é inventada; nenhum novo parâmetro de configuração é criado
  (reaproveitam-se integralmente os limites vigentes — seção 4.5).
- Marcadores `SDD: REQ-###/RN-###/AC-###` seguem os standards de rastreabilidade
  do lifecycle em todo código e testes novos/alterados.
- Baseline de testes verificada nesta etapa: **234 testes pytest coletados**
  (`app/back`); a feature não pode regredir nenhum deles (seção 9, passo 8).

---

## 1. Arquitetura Proposta

A topologia de processos não muda: a API recebe e valida a allowlist e os
agendamentos; o worker continua o único executor de egress via
`ExternalDataGateway`. A allowlist passa a ser uma entidade administrável
(`external_sites`), e o gateway ganha um segundo caminho de resolução de
destino (`provider="site"`), mantendo CoinGecko no registro fechado.

```text
┌──────────────────────────── app/front (Next.js) ────────────────────────────┐
│  NOVO: (shell)/external-sites + features/external-sites (api + view)        │
│  ALTERADO: (shell)/schedules — "Acesso externo" ganha "Site permitido"      │
│            (select do site) + enum TS ganha "site"                          │
│  existente: dashboard, chat, activities, notifications, tasks, ...          │
└──────────────────────────────────┬──────────────────────────────────────────┘
                                    │ HTTPS (REST /api/v1)
┌──────────────────────────────────▼──────────────────────────────────────────┐
│ app/back — API FastAPI (processo `api`)                                     │
│  NOVO: features/external_sites (router → service → repository → dto)        │
│  NOVO: integrations/ssrf.py (guarda SSRF — parse/normalização + DNS/IP)     │
│  ALTERADO: features/schedules (enum "site" + validação de site_id)          │
│  existente: auth/sessões · activities · audit_logs                          │
└──────────┬───────────────────────────────────────────────────────────────────┘
            │ PostgreSQL — NOVA tabela external_sites + CHECK de schedules
            │ estendido para ('coingecko', 'site') — migration V012
┌──────────▼───────────────────────────────────────────────────────────────────┐
│ app/back — Worker (processo `worker`)                                       │
│  ScheduleRunRunner: sem mudança funcional (já chama fetch_json(provider,    │
│  config)); handler e varredura inalterados                                   │
│  ExternalDataGateway (ALTERADO): provider "site" resolve site_id → registro │
│  ativo; bloqueio auditado (site_not_found/site_disabled/ssrf_blocked) sem   │
│  rede; revalidação SSRF do IP resolvido imediatamente antes do GET (RNF-005)│
│  CoinGecko: caminho vigente inalterado (ProviderSpec + registro fechado)    │
└──────────┬───────────────────────────────────────────────────────────────────┘
            │ HTTP GET (somente se opt-in global E site permitido ativo)
┌──────────▼─────────────┐
│ Sites permitidos pelo  │
│ usuário (allowlist)    │  + CoinGecko (provedor registrado — inalterado)
└────────────────────────┘
```

### 1.1 Componentes e fronteiras

- **`features/external_sites` (novo)** — CRUD autenticado da allowlist
  (`/api/v1/external-sites`): cadastro/listagem/edição/desativação/remoção
  (REQ-022/023, AC-035/036/040). Regras de negócio no service; SSRF no
  cadastro/edição resulta em 422 com mensagem clara (REQ-024).
- **`integrations/ssrf.py` (novo)** — módulo compartilhado de proteção SSRF
  (REQ-024, RNF-005): parse/normalização estrita de URL (`https://`
  obrigatório), resolução de host e verificação de IP contra ranges
  proibidos. Consumido pelo service (cadastro/edição, resposta 422) e pelo
  gateway (revalidação pré-GET). Resolução DNS atrás de um seam injetável
  (protocolo), permitindo teste sem rede real.
- **`integrations/external.py` (alterado)** — `fetch_json` ganha o caminho
  `provider="site"`: resolve `site_id` via `site_resolver` injetado
  (protocolo), valida opt-in, resolve/valida SSRF imediatamente antes do GET
  e inclui `site_id`/host nos payloads de divulgação — sempre **sem corpo de
  resposta** (RN-017). Bloqueios auditados sem rede: `site_not_found`,
  `site_disabled`, `ssrf_blocked` (REQ-026, AC-039). O caminho CoinGecko e
  a política de limites não mudam.
- **`features/schedules` (alterado)** — enum `ExternalProviderName` ganha
  `"site"`; `EXTERNAL_PROVIDERS` ganha `"site"`; `_validate_external_config`
  passa a validar `site_id` (UUID existente) na criação/edição, evitando
  configuração inválida tardia (mesmo padrão de `_validate_external_config`
  vigente). Runner: **sem mudança** — já chama
  `gateway.fetch_json(provider, config)` (`runner.py:119-128`).
- **PostgreSQL** — nova tabela `external_sites` (com `user_id` FK — RN-014/
  RN-018) e extensão do CHECK `schedules.external_provider` para incluir
  `'site'` (migration `V012`, aditiva/forward-only).
- **Frontend** — nova seção "Sites permitidos" (rota
  `(shell)/external-sites` + item de nav) e alteração pontual no painel
  `/schedules` (seletor de site permitido) — REQ-025/027, AC-035.

### 1.2 Fluxo principal (mapeado do fluxo 9.1 da Specification)

1. Usuário acessa "Sites permitidos" e cadastra `nome + URL`
   (`POST /api/v1/external-sites`, autenticado — RN-015). O service valida
   `https://`, normaliza a URL, resolve o host e recusa alvos proibidos com
   422 (REQ-022/024).
2. Usuário cria/edita agendamento e habilita acesso externo apontando para um
   site permitido: `external_provider="site"` +
   `external_config={"site_id": "<uuid>"}` (REQ-025). A criação/edição valida
   a existência do `site_id`.
3. Na execução do agendamento (worker), o runner chama o gateway; com
   `HANNA_EXTERNAL_ENABLED=true` **e** site ativo (RN-016), o gateway
   divulga o acesso em auditoria (fase `request`), revalida SSRF do IP
   resolvido no momento da requisição (RNF-005), executa GET com os limites
   vigentes (timeout, teto de bytes, rate limit, retry 429/5xx, somente GET)
   e registra o resultado (fase `response`) — RN-017, AC-037/038.
4. Falhas de rede/DNS/timeout na execução marcam a execução `FALHOU` com erro
   auditável, sem desativar o agendamento (premissas P3/P6 vigentes da base).

### 1.3 Fluxos alternativos e de erro

- **Site desativado/removido antes da execução** (REQ-026, AC-039): o gateway
  resolve o `site_id`, constata inexistência (`site_not_found`) ou
  `enabled=false` (`site_disabled`) e bloqueia **sem rede**, com bloqueio
  auditado (`ExternalDataBlocked`). Agendamentos existentes permanecem
  intactos; histórico de execuções não é afetado (RN-019 — não há FK de
  `schedules`/`schedule_runs` para `external_sites`; o vínculo é por `site_id`
  em JSONB).
- **`HANNA_EXTERNAL_ENABLED=false`**: bloqueio auditado sem rede com motivo
  `no_explicit_opt_in` (comportamento vigente mantido — a verificação de
  política precede o lookup do site, para não depender do banco quando o
  opt-in está desligado).
- **SSRF detectado na execução** (host passou a resolver para IP proibido —
  rebinding): bloqueio auditado sem rede (`ssrf_blocked`) e execução `FALHOU`
  conforme P3.
- **Cadastro/edição com URL não-`https` ou host proibido**: 422 com mensagem
  clara (REQ-024, AC-036; spec §9.3). Falha de resolução DNS no cadastro:
  também 422 (não é possível validar o alvo; a execução revalida de todo
  modo) — premissa P3 deste plano.
- **Sem autenticação**: todas as rotas de `external-sites` retornam 401
  (AC-040, padrão `test_session_required.py`).

### 1.4 Integrações afetadas

- **Sites do usuário (allowlist)**: GET somente, JSON, dentro de
  `https://`, com todos os controles vigentes (spec §3.1/§13 — QO-010
  respondida).
- **CoinGecko**: permanece como único provedor do registro fechado
  (`ProviderSpec` + `V-03`); nenhum caminho existente é alterado (QO-009
  respondida).
- **Inferência local, sandbox, `CommandService`, notificações**:
  inalterados.

---

## 2. Alternativas Técnicas Consideradas e Decisões

### 2.1 Alternativa de arquitetura (Analysis §6) — **Alternativa A adotada**

| Alternativa | Trade-offs | Decisão |
|-------------|------------|---------|
| **A — Feature própria `external_sites`** (tabela + CRUD + UI) + provider `site` no gateway resolvendo por `external_config={"site_id"}`; CoinGecko no registro fechado | Alinha-se literalmente à spec (§10 campos, §13 integração, §15 dados); reutiliza integralmente os controles vigentes sem tocar na política; preserva CoinGecko (QO-009); isolamento claro (feature nova, migration V012 aditiva); auditabilidade natural (motivos de bloqueio no mesmo `ExternalDataBlocked`). Custo: superfície nova (feature + rota + UI) e lookup no banco a cada fetch (desprezível em single-user) | **Escolhida** — recomendada na análise (seção 6.5) e **aprovada pelo PO no gate `analysis`** |
| B — URLs direto em `external_config` do agendamento (sem tabela) | Viola a spec: REQ-022/023/027 exigem allowlist como entidade própria com UI própria; revogação (REQ-026) ficaria dispersa | **Descartada** (conflito com specification normativa) |
| C — Middleware/proxy de egress dedicado (transporte próprio com allowlist central) | Ponto único de controle e pin de IP no connect, porém complexidade injustificada para single-user (spec §3.2), duplica validação e não entrega o CRUD de allowlist de qualquer forma | **Descartada** no MVP; registrada como evolução futura (ver seção 8) |

**Decisão de remoção (Q-T03, delegada pela spec §11/§16):** suportar **ambas**
as operações de REQ-023 — desativar/reativar (`enabled` via `PATCH`) e remover
(remoção física via `DELETE`) — garantindo que a remoção não apague histórico
(RN-019): não há FK de `schedules`/`schedule_runs` para `external_sites`;
agendamentos que referenciem site removido ficam intactos e o fetch futuro é
bloqueado auditado (`site_not_found` — REQ-026/AC-039). Racional: é o mínimo
que atende REQ-023 + RN-019 + REQ-026 sem colunas extras; "só soft" deixaria
"remover" sem efeito visível na listagem.

### 2.2 Questões técnicas Q-T01..Q-T08 (Analysis §7) — resolvidas neste plano

| Questão | Decisão | Justificativa |
|---------|---------|---------------|
| **Q-T01** — Como satisfazer RNF-005 ("IP resolvido no momento da requisição" + "revalidação no connect quando viável")? | **Opção (a): resolução + validação SSRF imediatamente antes de cada GET** (função dedicada no módulo `ssrf.py`, com seam injetável de resolução para testes). O httpx do projeto cria cliente por requisição e o default `follow_redirects=False` (verificado na análise) elimina a classe "redirect para privado"; **não** há pin de IP nativo no cliente adotado sem transporte customizado — "quando viável" é satisfeito por esta revalidação pré-GET. Opção (b) (transporte customizado que fixa o IP e preserva SNI/Host) fica registrada como **evolução futura**, a acionar somente se a revisão independente exigir (janela residual de rebinding documentada no risk R-01) | Recomendação do analista validada pelo PO na análise; atende o texto da spec sem complexidade injustificada ao MVP; testável sem rede real |
| **Q-T02** — Seguir redirects? | **Manter `follow_redirects=False`**, agora explícito no código (`httpx.AsyncClient(..., follow_redirects=False)` em `external.py`) para tornar a decisão auditável e imune a mudança silenciosa de default. Se futuramente for necessário seguir redirects, reverificação SSRF por hop é pré-condição obrigatória + teste (risk R-07) | Default httpx verificado na análise; 3xx não é JSON e hoje falharia; manter `False` elimina a classe de risco sem código novo |
| **Q-T03** — Remoção soft vs. física | **Ambas as operações** (desativar/reativar via `PATCH` + remoção física via `DELETE`), sem FK que impeça remoção; remoção não afeta histórico (RN-019) | Seção 2.1 acima; delegação da spec §11/§16 exercida no plano |
| **Q-T04** — Unicidade de URL na allowlist | **Sem unicidade de URL** (spec não impõe; permitir dois nomes para a mesma URL é legítimo), **com normalização estrita de URL** para mitigar confusão: `https://` obrigatório; host em minúsculas; rejeição de credenciais (`user:pass@`) e de fragmentos; porta default (`443`) removida na forma normalizada; path/query preservados como informados (QO-008: URL completa). Normalização única no módulo `ssrf.py`, usada no cadastro e na resolução no fetch | Opção (a) da análise; normalização estrita dá semântica previsível sem restrição não pedida pelo PO |
| **Q-T05** — Rate limit por host persistir? | **Manter em memória** (`_last_request_at` vigente), com a limitação registrada (risk R-04): estado por processo (api e worker instanciam gateways separados), zera no reinício. Persistência/Redis é ampliação de escopo não solicitada pela spec | Comportamento vigente aceito no MVP; single-worker; ampliar seria escopo novo |
| **Q-T06** — Teto de bytes para sites arbitrários | **Manter 1 MiB** (`HANNA_EXTERNAL_MAX_RESPONSE_BYTES` vigente; streaming + abort). Sem configuração por site (não pedido). Site que retorna JSON maior falha com erro auditável e execução `FALHOU` (P3) | Opção (a) da análise; reuso integral do controle vigente |
| **Q-T07** — Formato do payload de divulgação com `site_id` | Payloads `ExternalDataUsed`/`ExternalDataBlocked` do caminho `site` incluem `site_id` + host/URL normalizada + fase/resultado/bytes, **nunca corpo de resposta** (RN-017). Motivos de bloqueio: `site_not_found`, `site_disabled`, `ssrf_blocked` (além dos vigentes `no_explicit_opt_in`/`unknown_provider`). `target` = URL normalizada do site | RN-017 + padronização com os payloads vigentes; identificação suficiente para auditoria sem vazar conteúdo |
| **Q-T08** — Cabeçalho da specification desatualizado ("em elaboração") vs. run aprovado | **Correção mecânica do cabeçalho adotada** e aplicada nesta etapa: linha de status sincronizada com a aprovação já registrada no run/histórico (nenhum requisito alterado), com entrada no histórico da specification. Registro formal desta decisão no run via artefato deste plano | Divergência registrada como R-08 na análise; a correção é de status documental, não de conteúdo; aprovação funcional permanece a registrada no run |

### 2.3 Modelagem do vínculo com agendamento

`external_provider="site"` + `external_config={"site_id": "<uuid>"}`, com o
CHECK da coluna estendido para `('coingecko', 'site')`. A alternativa de FK
direta `schedules.external_site_id` foi descartada na análise (§4.1): exigiria
migração de dados e mudaria contratos já entregues; a extensão via CHECK +
JSONB preserva o caminho vigente e mantém CoinGecko intocado (QO-009).
A validação de existência/ownership do `site_id` recai no service de
schedules (padrão do `_validate_external_config` vigente), pois `external_config`
é JSONB livre.

---

## 3. Modelo de Dados

### 3.1 Migration `V012__external_sites.sql` (+ wrapper `v012_V012.py`)

Segue o padrão vigente (SQL explícito em `migrations/versions/sql/` + wrapper
Alembic forward-only via `sqlsplit.py`; `down_revision = "v011"`; teste
`test_migrations.py` cobre a sequência):

```sql
-- V012: sites permitidos para acesso externo (REQ-022..027, RN-015..019).
-- Allowlist administrada pelo usuário (QO-008: URL completa); o vínculo com
-- agendamentos usa external_provider='site' + external_config {"site_id"}.
-- Sem FK de schedules/schedule_runs para external_sites: remoção física não
-- pode apagar histórico (RN-019/REQ-026).

CREATE TABLE external_sites (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    name TEXT NOT NULL
        CHECK (char_length(name) BETWEEN 1 AND 100),
    url TEXT NOT NULL
        CHECK (url LIKE 'https://%'),
    enabled BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ
);

CREATE INDEX idx_external_sites_user ON external_sites (user_id);

-- Schedules: extensão do registro fechado de provedores para incluir o
-- caminho "site" (REQ-025); CoinGecko permanece (QO-009).
ALTER TABLE schedules
    DROP CONSTRAINT schedules_external_provider_check;
ALTER TABLE schedules
    ADD CONSTRAINT schedules_external_provider_check
    CHECK (external_provider IN ('coingecko', 'site'));
```

### 3.2 Decisões de modelagem

- **`user_id` NOT NULL FK `users`** (`ON DELETE CASCADE`, mesmo padrão de
  `schedules.user_id` na V011) — RN-014/RN-018 (single-user; allowlist não é
  compartilhada).
- **`url` como texto normalizado** (QO-008: URL completa); `CHECK (url LIKE
  'https://%')` é defesa em profundidade — a validação normativa (normalização
  estrita + SSRF) é da aplicação via `integrations/ssrf.py`, e o banco não
  resolve DNS.
- **`enabled BOOLEAN DEFAULT TRUE`** — estados `ativo`/`inativo` da spec §11;
  desativação preserva nome/URL para auditoria (RN-019); remoção física via
  `DELETE` (Q-T03).
- **`updated_at TIMESTAMPTZ` sem default** (padrão V011: definido na escrita
  pelo repositório).
- **Sem unicidade de URL** (Q-T04); normalização estrita na aplicação.
- **Vínculo por JSONB** (`external_config={"site_id"}`) + CHECK estendido;
  nenhuma FK nova entre `schedules` e `external_sites` — remoção não pode
  quebrar histórico (RN-019) nem agendamentos existentes (REQ-026 exige
  bloqueio auditado, não apagamento).
- **Nenhuma coluna nova em `schedules`/`schedule_runs`** — `schedule_runs`
  continua refletindo o resultado do fetch sem FK para a allowlist.

---

## 4. Backend

### 4.1 Nova feature `features/external_sites` (router → service → repository → dto)

Espelha a estrutura e os padrões de `features/schedules/`:

- **`dto/models.py`** (Pydantic v2; entidades de banco nunca expostas):
  - `ExternalSiteCreateRequest`: `name` (1–100), `url` (string; validação
    completa no service).
  - `ExternalSiteUpdateRequest`: `name`?, `url`?, `enabled`? (edição de URL
    exige revalidação completa — REQ-024 cobre "cadastro/edição").
  - `ExternalSiteResponse`: `id`, `name`, `url`, `enabled`, `created_at`,
    `updated_at` (sem `user_id` na superfície pública).
  - `ExternalSiteListResponse`: `items`, `total`.
- **`router.py`** — sob `/api/v1`, montagem em `main.py`; router apenas
  valida contratos e chama o service:

  | Método e caminho | Responsabilidade | Requisitos/AC |
  |------------------|------------------|---------------|
  | `GET /external-sites` | Lista paginada | REQ-023, AC-035 |
  | `POST /external-sites` | Cadastro; 201; 422 para URL não-`https`/host proibido | REQ-022, REQ-024, AC-035/036 |
  | `PATCH /external-sites/{id}` | Renomear, editar URL (revalida), desativar/reativar | REQ-023, REQ-024, AC-036 |
  | `DELETE /external-sites/{id}` | Remoção física (Q-T03); 204; 404 se ausente | REQ-023, RN-019 |

- **`service.py`** — `ExternalSiteService`: `create` (normalização + SSRF →
  `422` com mensagem clara; `ExternalSiteValidationError(DomainError,
  status_code=422)` com codes distintos: `invalid_url`, `forbidden_host`,
  `unresolvable_host`), `list_page`, `update` (revalida URL quando alterada),
  `set_enabled`, `delete`. Erros de domínio `NotFoundError` (404).
- **`repository.py`** — `ExternalSiteRepository` (asyncpg, SQL parametrizado,
  sem ORM; todas as consultas escopadas por `user_id`; dataclass
  `ExternalSite`).
- **`dependencies.py`** — `get_external_site_service` +
  `get_current_user_id` (mesmo padrão de `schedules/dependencies.py`, com
  sessão do `AuthMiddleware`).

### 4.2 Guarda SSRF compartilhada — `integrations/ssrf.py` (novo)

- `NormalizedUrl` (dataclass frozen): `url` normalizada, `host`, `port`.
- `normalize_url(raw) -> NormalizedUrl`: exige `https://`; rejeita
  credenciais (`user:pass@`), fragmento e porta não default na forma
  normalizada; host em minúsculas (Q-T04). Erros → `SsrfValidationError`.
- `HostResolver` (protocol) + `system_host_resolver` (default via
  `socket.getaddrinfo` em thread — `asyncio.to_thread`); o seam é
  injetável, permitindo testes com IPs determinísticos **sem rede real**
  (standard `testing/python-pytest.md`).
- `assert_public_addresses(resolver, host) -> list[IPAddress]`: resolve o
  host e **recusa qualquer endereço não `is_global`** do módulo `ipaddress`
  (cobre `is_private`, `is_loopback`, `is_link_local`, `is_reserved`,
  `is_multicast`, unic-local IPv6 e o metadado de nuvem `169.254.169.254`,
  que é link-local), além de recusar resolução vazia. Erros →
  `SsrfValidationError` com code (`forbidden_host`/`unresolvable_host`).
- Consumo duplo: (1) cadastro/edição no service (422 síncrono com resposta
  clara — REQ-024); (2) gateway imediatamente antes do GET (RNF-005 — Q-T01
  opção (a)).

### 4.3 Alteração do `ExternalDataGateway` (`integrations/external.py`)

- Novo parâmetro opcional `site_resolver: SiteResolver | None` no
  construtor, onde `SiteResolver` é um protocolo com
  `async get(site_id: UUID) -> SiteRecord | None` (`SiteRecord` frozen:
  `id`, `name`, `url`, `enabled`). O protocolo fica em
  `integrations/external.py` (sem import de features — evita ciclo); o
  repositório concreto é adaptado na composição (`main.py`,
  `worker/__main__.py`).
- `fetch_json(provider, params)` — novo caminho para `provider == "site"`
  (procedimento na ordem abaixo):
  1. Política: se não `policy.enabled` → bloqueio auditado
     `no_explicit_opt_in` sem rede e sem lookup no banco (comportamento
     vigente de AC-029 mantido; RN-016).
  2. `site_id` ausente/inválido em `params` → bloqueio auditado
     `site_not_found` sem rede.
  3. Lookup via `site_resolver`: inexistente → bloqueio auditado
     `site_not_found`; `enabled=false` → `site_disabled` (REQ-026/AC-039 —
     bloqueio **sem rede** em ambos os casos).
  4. `normalize_url(site.url)` (defensivo; falha → bloqueio `ssrf_blocked`)
     e **revalidação SSRF do IP resolvido imediatamente antes do GET**
     (RNF-005/Q-T01; falha → bloqueio auditado `ssrf_blocked` sem rede).
  5. Divulgação `ExternalDataUsed` fase `request` **antes** da requisição e
     fase `response` **depois**, com `site_id` + host/URL normalizada e
     **sem corpo de resposta** (RN-017/Q-T07); evento
     `EXTERNAL_USED_EVENT` mantido.
  6. GET executado por `_fetch_with_limits` sem alteração de limites
     (timeout, teto 1 MiB com streaming + abort, rate limit por host, retry
     restrito a `{429, 5xx}`, somente JSON). `follow_redirects=False` passa
     a ser explícito (Q-T02).
- Provider fora do registro fechado que **não** seja `site` mantém o
  comportamento vigente (`unknown_provider`, registro fechado — V-03).
- `ExternalTransmissionBlockedError` reutilizado para os bloqueios, com
  `details["reason"]`/payload distinguindo os motivos acima.

### 4.4 Alterações pontuais em `features/schedules`

- `dto/models.py`: `ExternalProviderName = Literal["coingecko", "site"]`
  (R-06: mudança coordenada com zod + CHECK na mesma entrega).
- `repository.py`: `EXTERNAL_PROVIDERS = frozenset({"coingecko", "site"})`
  (espelha o CHECK da V012).
- `service.py`: `_validate_external_config` ganha o caso `"site"` — exige
  `site_id` presente e UUID válido e valida a **existência** do site na
  allowlist (lookup assíncrono via repositório injetado); inexistente →
  `ScheduleValidationError("invalid_external_config", 422)`. Criação e edição
  compartilham o validador (padrão vigente). Ownership: o lookup é por
  `site_id`; em single-user o escopo por usuário se dá na criação do
  agendamento (premissa P2).
- `runner.py`, `worker/scheduler.py`, handler `schedule_run`: **sem
  mudança** — o runner já chama `fetch_json(provider, config)`
  (`runner.py:125-128`).

### 4.5 Configuração

**Nenhuma variável nova** (decisão deste plano; a Analysis §4.2 previa
"sem novas variáveis obrigatórias"). Reaproveitam-se integralmente:
`HANNA_EXTERNAL_ENABLED` (opt-in global, default `False`),
`HANNA_EXTERNAL_TIMEOUT_SECONDS`, `HANNA_EXTERNAL_CONNECT_TIMEOUT_SECONDS`,
`HANNA_EXTERNAL_MAX_RETRIES`, `HANNA_EXTERNAL_MAX_RESPONSE_BYTES` (1 MiB —
Q-T06), `HANNA_EXTERNAL_MIN_REQUEST_INTERVAL_SECONDS` (Q-T05). A guarda SSRF
não exige configuração (ranges proibidos são política de segurança fixa, não
parâmetro ajustável).

---

## 5. Frontend

### 5.1 Novos arquivos

- `app/front/src/app/(shell)/external-sites/page.tsx` — página da seção
  "Sites permitidos" (renderiza a view; sem regra de negócio — padrão das
  páginas do grupo `(shell)`).
- `app/front/src/features/external-sites/external-sites.api.ts` — contratos
  Zod espelhando `features/external_sites/dto/models.py`
  (`externalSiteResponseSchema`, `externalSiteCreateRequestSchema`,
  `externalSiteUpdateRequestSchema`, `externalSiteListResponseSchema`) +
  funções de cliente sobre `@/lib/http/client` (`listExternalSites`,
  `createExternalSite`, `updateExternalSite`, `deleteExternalSite`).
- `app/front/src/features/external-sites/external-sites-view.tsx` — view
  client (`"use client"`, padrão Aurora Ink já usado em
  `schedules-view.tsx`/`tasks-view.tsx`): listagem com badge ativo/inativo e
  URL; formulário de cadastro (nome + URL) com exibição dos erros 422 da API
  (REQ-027); ações desativar/reativar; **remover com confirmação** (diálogo
  de confirmação, padrão de ações destrutivas já existentes); feedback de
  sucesso/erro inline.
- `app/front/tests/e2e/external-sites/sites-manage.spec.ts` — e2e Playwright
  (cadastrar → ver na listagem → desativar → remover com confirmação;
  cenário de erro 422 exibindo mensagem — AC-035/036/039).

### 5.2 Alterados

- `app/front/src/features/schedules/schedules.api.ts` —
  `externalProviderSchema = z.enum(["coingecko", "site"])` (R-06: coordenado
  com dto Python + CHECK V012).
- `app/front/src/features/schedules/schedules-view.tsx` — select "Acesso
  externo" (linhas ~332-341) ganha a opção "Site permitido"; selecionada, um
  segundo select lista os sites cadastrados (carregados de
  `external-sites.api.ts`); badge da listagem continua "externo: {provider}"
  (pode incluir o nome do site). Limpeza do campo ao desativar permanece o
  padrão vigente (linhas ~174-194).
- `app/front/src/components/shell/nav-items.ts` — item
  `{ href: "/external-sites", label: "Sites permitidos", icon: Globe }`
  (ícone `Globe` de `lucide-react`, posicionado após "Agendamentos").
- `app/front/tests/e2e/schedules/schedule-manage.spec.ts` — cenário de
  agendamento com acesso externo via site permitido (seleção do site no
  formulário).

### 5.3 Restrições de projeto

- `app/front/AGENTS.md` define consulta obrigatória à documentação instalada
  em `node_modules/next/dist/docs/` antes de escrever código de rota/client
  components (limitação de adaptação registrada na Analysis §4.3).
- Padrões visuais: componentes Aurora Ink existentes (`Button`, `Input`,
  `Select`, `Badge`, `Card`); nenhum novo design system.

---

## 6. Arquivos e Classes Afetados

### 6.1 Novos — backend (`app/back`)

- `src/hanna/migrations/versions/sql/V012__external_sites.sql` +
  `src/hanna/migrations/versions/v012_V012.py` — DDL da seção 3.1.
- `src/hanna/features/external_sites/` — `router.py`, `service.py`,
  `repository.py`, `dependencies.py`, `dto/models.py`.
- `src/hanna/integrations/ssrf.py` — guarda SSRF (seção 4.2).
- `tests/unit/test_external_sites_service.py` (validações, normalização,
  transições de `enabled`).
- `tests/unit/test_ssrf_guard.py` (URLs proibidas; ranges com resolução
  mockada).
- `tests/integration/test_external_sites_api.py` (CRUD + 401/404/422).
- `tests/integration/test_schedule_external_site_flow.py` (agendamento com
  site permitido: opt-in, divulgação, bloqueios — AC-037/038/039).

### 6.2 Alterados — backend

- `src/hanna/integrations/external.py` — caminho `provider="site"`,
  `site_resolver`, `follow_redirects=False` explícito, payloads com
  `site_id` (seção 4.3).
- `src/hanna/features/schedules/dto/models.py` — enum `"site"`.
- `src/hanna/features/schedules/repository.py` — `EXTERNAL_PROVIDERS`.
- `src/hanna/features/schedules/service.py` — validação de `site_id`
  (existência) na criação/edição.
- `src/hanna/main.py` — montagem do router `external-sites`; serviço +
  adaptador de `site_resolver` no gateway da API.
- `src/hanna/worker/__main__.py` — adaptador de `site_resolver` (lookup via
  `ExternalSiteRepository`) no gateway de fetch do worker.
- `tests/integration/test_migrations.py` — `EXPECTED_TABLES` + cobertura
  V012.
- `tests/unit/test_external_gateway_fetch.py` — casos `site` (opt-in,
  ordem das divulgações, bloqueios, SSRF pré-GET) sem regressão dos casos
  CoinGecko.

### 6.3 Novos/alterados — frontend (`app/front`)

Conforme a seção 5 (novos: página, api, view, e2e; alterados:
`schedules.api.ts`, `schedules-view.tsx`, `nav-items.ts`,
`schedule-manage.spec.ts`).

### 6.4 Events e contratos

- Nenhum evento novo no barramento in-process: `EXTERNAL_USED_EVENT` é
  reutilizado com `site_id` no payload (RN-017).
- Nenhum endpoint novo fora de `/api/v1/external-sites` (REST kebab-case,
  padrão `backend/python-api-guidelines.md`).
- Nenhuma dependência nova de backend (httpx, asyncpg, pydantic já existem).

---

## 7. Testes Previstos

### 7.1 Estratégia

Mesma base do projeto (`testing/python-pytest.md`,
`testing/playwright-e2e.md`): pytest + pytest-asyncio + testcontainers para
integração; transporte httpx **mockado** (padrão de
`test_external_gateway_fetch.py`) — **nunca rede real**; SSRF testável com
resolução DNS mockada via seam do `HostResolver` (IPs determinísticos:
`127.0.0.1`, `10.x`, `192.168.x`, `169.254.169.254`, `::1`, `fc00::/7`);
UI via Playwright com `storageState` autenticado; marcadores
`SDD: AC-###/REQ-###` em código e testes.

### 7.2 Cobertura dos critérios de aceite (AC-035..040) — mapeamento Analysis §8

| Critério | Teste | Tipo |
|----------|-------|------|
| AC-035 — cadastro `https://` válido persiste e aparece na listagem (UI e API); REQ-022/027 | `test_external_sites_service.py` (create/list, nome 1–100, normalização de URL); `test_external_sites_api.py` (`POST/GET /api/v1/external-sites` com testcontainer, 201 + item na listagem); `test_migrations.py` (V012 em `EXPECTED_TABLES`); e2e `sites-manage.spec.ts` (cadastra e vê na listagem) | unit + integração + e2e |
| AC-036 — `http://` ou host que resolva para IP privado/loopback → 422 com mensagem clara; REQ-024 | `test_ssrf_guard.py`: `http://` recusado; `127.0.0.1`, `10.0.0.1`, `192.168.1.1`, `169.254.169.254`, `::1`, `fc00::/1` recusados com resolução mockada; `test_external_sites_api.py`: 422 + mensagem nos casos acima (cadastro **e** edição); e2e: erro de validação exibido | unit + integração + e2e |
| AC-037 — egress apenas com `HANNA_EXTERNAL_ENABLED=true` e site ativo; opt-in desligado → bloqueio auditado sem rede; REQ-025/RN-016 | `test_external_gateway_fetch.py` (casos `site`): opt-in ligado → fetch via transporte mockado; desligado → `ExternalTransmissionBlockedError` **sem nenhuma chamada de rede** + `ExternalDataBlocked` auditado; `test_schedule_external_site_flow.py`: fluxo agendamento→execução com flag ligada/desligada (padrão `test_schedule_runs_flow.py`) | unit + integração |
| AC-038 — divulgação antes/depois e histórico reflete o resultado; RN-017 | `test_external_gateway_fetch.py`: ordem das fases `request`/`response` (padrão linhas 112-147 do teste vigente), payload com `site_id` + host e **sem corpo**; `test_schedule_external_site_flow.py`: execução conclui com `result` refletindo o fetch e auditoria persistida | unit + integração |
| AC-039 — site desativado/removido impede acesso futuro (bloqueio auditado) sem afetar histórico; REQ-026/RN-019 | `test_external_gateway_fetch.py`: `site_disabled`/`site_not_found` → bloqueio auditado **sem rede**; `test_schedule_external_site_flow.py`: desativar/remover site com agendamento existente → execução bloqueada (`FALHOU` conforme P3) e `schedule_runs`/histórico intactos; e2e: site removido sume da lista e agendamento existente continua visível | unit + integração + e2e |
| AC-040 — sem autenticação (401) o gerenciamento não é acessível; RN-015 | `test_external_sites_api.py` + extensão de `test_session_required.py`: todas as rotas de `external-sites` sem sessão → 401 | integração |

Testes de regressão a manter verdes: `test_external_gateway_fetch.py` (casos
CoinGecko), `test_schedules_api.py`, `test_schedule_runs_flow.py`,
`test_schedule_no_autonomous_creation.py` (RN-012 não pode regredir).
Confirmação: **6/6 AC cobertos**, cada um com ao menos um teste; nenhum teste
valida funcionalidade fora do escopo da Specification.

---

## 8. Riscos, Modos de Falha e Limites

| Risco / modo de falha | Mitigação/Controle | Responsável |
|-----------------------|--------------------|-------------|
| R-01 DNS rebinding: host allow resolve para IP privado entre cadastro e conexão (janela residual da opção (a) de Q-T01) | RNF-005: revalidação do IP resolvido imediatamente antes de cada GET; ranges não-`is_global` bloqueados; `follow_redirects=False` explícito (Q-T02) elimina redirect-to-private; pin por transporte customizado registrado como evolução futura | Implementation Plan + revisão independente |
| R-02 Allowlist como vetor de exfiltração (dados sensíveis em URLs/query) | Divulgação auditada antes/depois (RN-017); sem busca na web nem query livre gerada da execução (fora de escopo); limites vigentes | Product Owner (escopo) |
| R-03 Site removido/desativado entre cadastro e execução ainda referenciado por agendamento | Bloqueio auditado sem rede (`site_not_found`/`site_disabled`) no fetch (REQ-026/AC-039); motivo específico em `ExternalDataBlocked` | Implementação |
| R-04 Rate limit em memória não persiste entre processos/reinícios | Limitação documentada (Q-T05); um worker; não ampliar escopo aqui | Implementation Plan (documentado) |
| R-05 Respostas grandes de sites arbitrários consomem memória antes do abort | Teto de 1 MiB com streaming + abort vigente (Q-T06); teste com transporte mockado acima do teto | Implementação + testes |
| R-06 Quebra de contrato TS/py ao introduzir `"site"` sem atualização coordenada | Enum Python + `EXTERNAL_PROVIDERS` + zod + CHECK V012 alterados na **mesma entrega** (passos 2 e 6 da seção 9); testes de contrato (dto/zod/migrations) | Implementação |
| R-07 Redirecionamento para alvo privado se `follow_redirects` for ativado no futuro | `False` explícito no código (Q-T02); mudança futura exige reverificação por hop + teste | Code review |
| R-08 Divergência do cabeçalho da specification | **Resolvida**: correção mecânica aplicada nesta etapa com registro no histórico da spec e no run (Q-T08) | Implementation Plan (registrado) |
| Lookup no banco a cada fetch com provider `site` | Custo desprezível em single-user (lookup por PK); falha do lookup vira erro auditável, nunca egress | Implementação |
| Cadastro dependente de DNS disponível (rede do processo api) | Falha de resolução → 422 com mensagem clara (`unresolvable_host`); execução revalida de todo modo, então indisponibilidade temporária de DNS não corrompe a allowlist | Implementação + premissa P3 |

**Limites conhecidos:** (1) janela residual de DNS rebinding entre a
revalidação pré-GET e o connect (mitigação registrada; pin por transporte é
evolução futura); (2) rate limit por processo (R-04); (3) teto único de 1 MiB
para todos os sites (Q-T06); (4) formato de acesso JSON-only (QO-010 —
decisão do PO); (5) sem autenticação em sites, sem navegação autônoma, sem
busca na web (spec §3.2).

---

## 9. Ordem de Implementação

Cada passo declara seu critério de conclusão. Nada entra em execução real
sem os gates do run (`implementationPlan` e `planValidation`) aprovados.

1. **Migration V012** — `V012__external_sites.sql` + wrapper `v012_V012.py`
   (`down_revision="v011"`), tabela `external_sites` + CHECK estendido de
   `schedules` (seção 3.1) — conclui quando `test_migrations.py` cobre V012
   (`EXPECTED_TABLES`) e a suíte existente permanece verde.
2. **Enum `"site"` coordenado (base R-06)** — `ExternalProviderName`,
   `EXTERNAL_PROVIDERS`, `externalProviderSchema` (zod) — conclui quando os
   testes de dto/contrato e migrations passam e nenhum caso CoinGecko
   regrediu.
3. **Guarda SSRF (`integrations/ssrf.py`)** — normalização estrita +
   `HostResolver` injetável + verificação de IP — conclui quando
   `test_ssrf_guard.py` cobre: `http://` recusado; todos os ranges de
   `test_ssrf_guard.py` (loopback, privados, link-local, metadado, IPv6
   equivalente) recusados com resolução mockada; URL válida normalizada
   corretamente (Q-T04).
4. **Feature `external_sites` (service + repository + dto)** — CRUD com
   validações de negócio (422 `invalid_url`/`forbidden_host`/
   `unresolvable_host`; 404) — conclui quando `test_external_sites_service.py`
   passa (AC-035/036 unitário).
5. **API + sessão** — `router.py` + montagem em `main.py` +
   `dependencies.py` — conclui quando `test_external_sites_api.py` cobre
   CRUD autenticado (201/422/404) e 401 sem sessão nas quatro rotas
   (AC-035/036/040 integração; padrão `test_session_required.py`).
6. **Gateway: provider `site` + bloqueios + SSRF pré-GET** — `site_resolver`,
   motivos `site_not_found`/`site_disabled`/`ssrf_blocked`, divulgação com
   `site_id` sem corpo, `follow_redirects=False` explícito — conclui quando
   `test_external_gateway_fetch.py` (casos `site`: ordem de divulgações,
   bloqueios sem rede, opt-in, teto de bytes) e
   `test_schedule_external_site_flow.py` (AC-037/038/039 integração)
   passam; os casos CoinGecko existentes seguem verdes.
7. **Validação de `site_id` em schedules** — `_validate_external_config`
   valida existência do site na criação/edição — conclui quando
   `test_schedules_api.py` cobre 422 para `site_id` inexistente e o fluxo de
   criação com site válido persiste `external_config={"site_id"}`.
8. **Frontend** — seção "Sites permitidos" (página + api + view + nav) e
   painel `/schedules` com seleção de site permitido (seção 5; consultar
   `node_modules/next/dist/docs/` conforme `app/front/AGENTS.md`) — conclui
   quando os e2e `sites-manage.spec.ts` e o cenário de `schedule-manage.spec.ts`
   passam e o fluxo manual cadastrar → usar em agendamento funciona no stack
   local (AC-035/036/039 e2e).
9. **Fechamento** — suíte pytest completa **sem regressão (baseline 234 +
   novos testes, todos verdes)**; `ruff check`/`ruff format --check` e
   `mypy` limpos no backend; `eslint`, `tsc --noEmit` e `next build` limpos
   no frontend; e2e Playwright verdes; marcadores `SDD:` conferidos com
   `check_traceability.py --allow-missing`; `.env.example`/README revisados
   (nenhuma variável nova — confirmar ausência) — conclui quando o DoD
   (`sdd/standards/quality/definition-of-done.md`) e o checklist de code
   review (`sdd/standards/quality/code-review.md`) estão atendidos.

---

## 10. Questões Pendentes e Premissas

**Nenhuma questão funcional em aberto**: QO-008, QO-009 e QO-010 foram
respondidas pelo Product Owner em 2026-12-07 (specification, seção 18) e a
Alternativa A foi aprovada pelo PO no gate `analysis`. Este plano não
responde nem cria questões de produto.

Premissas deste plano (decisões técnicas submetidas à aprovação dos gates;
nenhuma exige decisão adicional do PO para avançar):

| # | Premissa | Efeito se revista |
|---|----------|-------------------|
| P1 | Nenhuma variável de ambiente nova; todos os limites vigentes (`HANNA_EXTERNAL_*`) são reaproveitados integralmente (Q-T05/Q-T06) | Se o PO pedir limite por site, é incremento isolado em `ExternalFetchLimits`/settings |
| P2 | Sistema single-user (RN-018): o gateway resolve o site por `site_id` sem revalidar ownership no fetch; a ownership é garantida na criação/edição do agendamento e do cadastro | Se multiusuário virar requisito, o `site_resolver` passa a receber `user_id` (mudança localizada) |
| P3 | Falha de resolução DNS no cadastro/edição resulta em 422 (`unresolvable_host`): não é possível validar o alvo; a execução revalida SSRF de todo modo | Se o PO preferir cadastrar sem resolver, é ajuste no service (não recomendado: enfraquece REQ-024) |
| P4 | Edição de URL é suportada (REQ-024 cita "cadastro/edição"), com revalidação SSRF completa | — |
| P5 | Correção mecânica do cabeçalho da specification (Q-T08/R-08) adotada e aplicada nesta etapa, sem alteração de requisitos | — |
| P6 | Premissas P3/P6 da feature base permanecem: falha de fetch marca execução `FALHOU` sem desativar o agendamento; bloqueios não desativam nada | — |
| P7 | `follow_redirects=False` é decisão deste plano (Q-T02); qualquer mudança futura exige reverificação SSRF por hop + teste | — |

Decisões técnicas deste plano submetidas à aprovação dos gates (sem
responsável externo): Alternativa A com decisão de remoção dupla (Q-T03),
resoluções Q-T01..Q-T08 (seção 2.2), modelagem V012 sem FK de
`schedules → external_sites`, guarda SSRF com política fixa de ranges,
ausência de novas variáveis de configuração e rotas/nomeclatura
`external-sites`.

---

## 11. Referências e Histórico

### 11.1 Artefatos vinculados

- Specification: `docs/domains/hanna/sites-permitidos/specification.md`
  (aprovada; gate registrado no run, aprovador Tiago Ventura, 2026-12-07).
- Analysis: `docs/domains/hanna/sites-permitidos/analysis.md` (aprovada;
  mapa de impactos §2, riscos §5, alternativas §6, questões técnicas §7,
  estratégia de testes §8).
- Fonte bruta: `docs/domains/hanna/sites-permitidos/sources/
  requisito-bruto.md`.
- Feature base: `docs/domains/hanna/agendamentos-tarefas/` (specification,
  analysis, implementation-plan, independent-review — gateway, opt-in duplo,
  divulgação auditada, V-03).
- MVP (stack e padrões): `docs/domains/hanna/mvp/implementation-plan.md`.
- Run SDD: `docs/plan/sdd-runs/sites-permitidos.json`.
- Standards aplicados: `backend/python-api-guidelines.md`,
  `backend/python-coding-standards.md`, `database/python-sql-asyncpg.md`,
  `frontend/nextjs-typescript.md`, `testing/python-pytest.md`,
  `testing/playwright-e2e.md`, `quality/definition-of-done.md`,
  `quality/code-review.md`, `ai/interaction-protocol.md`.

### 11.2 Histórico

| Data | Alteração | Autor |
|------|-----------|-------|
| 2026-12-07 | Criação do Implementation Plan: Alternativa A adotada (aprovação do PO na análise); questões técnicas Q-T01..Q-T08 resolvidas (seção 2.2, incluindo correção mecânica do cabeçalho da specification — Q-T08/R-08); modelo de dados (V012 completo); backend (feature `external_sites`, guarda SSRF, provider `site` no gateway com bloqueios auditados `site_not_found`/`site_disabled`/`ssrf_blocked`, validação de `site_id` em schedules); frontend (seção "Sites permitidos" + painel `/schedules`); configuração sem variáveis novas; testes AC-035..040 (6/6); riscos com mitigações; ordem de implementação em 9 passos com critérios de conclusão; premissas P1..P7 | SDD Implementation Agent (Etapa 3) |
| 2026-12-07 | Aprovação do gate `implementationPlan` pelo Product Owner (Tiago Ventura), com aprovação explícita na conversa ("aprovo o plano") | Tiago Ventura |

*Este plano não duplica, não altera e não cria requisitos da Specification;
não responde questões de produto (nenhuma restava); não implementa código nem
altera testes. A submissão ao gate `implementationPlan`
(awaiting_approval) e a subsequente validação são responsabilidade do
orquestrador/humano.*

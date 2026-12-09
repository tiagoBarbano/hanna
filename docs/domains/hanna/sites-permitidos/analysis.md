# Analysis — HANNA Sites Permitidos para Acesso Externo

> **Domínio:** `hanna` • **Feature:** `sites-permitidos`
> **Specification:** `docs/domains/hanna/sites-permitidos/specification.md`
> **Run SDD:** `docs/plan/sdd-runs/sites-permitidos.json` (etapa `analysis`:
> `in_progress`)
>
> A Analysis mapeia a specification aprovada contra o sistema existente.
> Não duplica, não altera e não cria requisitos: a specification é normativa.
> Fatos observados em código estão na seção 3 (com evidências file:line);
> interpretações e recomendações estão reunidas e marcadas nas seções 6 a 9.
> Nenhuma decisão de gate é registrada aqui — aprovação é humana.

---

## 1. Referência à Specification e Fontes Consultadas

### 1.1 Specification de referência

`docs/domains/hanna/sites-permitidos/specification.md` — gate `specification`
**aprovado** pelo Product Owner (Tiago Ventura) em 2026-12-07, registrado no
histórico da specification (seção 18) e no run `sites-permitidos.json`.
Observação de consistência: o cabeçalho da specification ainda traz o texto
"em elaboração (gate pendente)", desatualizado em relação ao histórico e ao
run; a aprovação válida é a registrada no run (aplicação de gates é humana,
nenhuma ação foi tomada aqui sobre o cabeçalho). IDs analisados:

- **Requisitos funcionais:** REQ-022 a REQ-027.
- **Requisito não funcional novo:** RNF-005 (SSRF considera o IP resolvido
  no momento da requisição, com revalidação no connect quando viável).
  Herdam-se RNF-003 (TLS), RNF-004 (sandbox/limites) e a auditabilidade do
  MVP/`agendamentos-tarefas`.
- **Regras de negócio:** RN-015 a RN-019 (referenciando RN-006/RN-009/RN-011
  a RN-014 existentes).
- **Critérios de aceite:** AC-035 a AC-040.
- **Questões em aberto QO-008/009/010:** todas **respondidas** pelo Product
  Owner em 2026-12-07 (seção 18 da specification): URL completa; CoinGecko
  permanece provedor separado; JSON reutilizando o gateway atual. Nenhuma
  questão funcional resta para esta análise.

### 1.2 Fontes consultadas

- `docs/domains/hanna/sites-permitidos/sources/requisito-bruto.md` —
  citações literais do Product Owner (allowlist gerenciada + acesso nos
  agendamentos).
- `docs/domains/hanna/agendamentos-tarefas/` — specification, analysis,
  implementation-plan e independent-review da feature base (gateway,
  opt-in duplo, divulgação auditada, V-03 de registro fechado).
- Código do backend `app/back/src/hanna/` (gateway, providers, schedules,
  settings, migrations, worker, main), frontend `app/front/src/` (painel
  `/schedules`, nav), testes (`app/back/tests/`, `app/front/tests/e2e/`).
- `docs/workspace/workspace-context.md` — stack local (api/worker/front/
  postgres) e convenções do workspace.
- Standards aplicáveis: `sdd/standards/backend/`,
  `sdd/standards/database/python-sql-asyncpg.md`,
  `sdd/standards/frontend/nextjs-typescript.md`,
  `sdd/standards/testing/python-pytest.md`,
  `sdd/standards/ai/interaction-protocol.md`.

---

## 2. Mapa de Impactos

> Critério aprovado -> áreas, componentes e contratos afetados. Tipos:
> `novo` (inexistente hoje), `alterado` (existe e muda), `herdado` (existe e
> é reutilizado sem mudança).

| Critério / Req | Área/Componente afetado | Tipo de impacto |
|----------------|-------------------------|-----------------|
| REQ-022/023/027, AC-035/036/040 | Backend: nova feature `features/external_sites/` (router, service, repository, dto) | novo |
| REQ-022..024 | Migration V012 — tabela `external_sites` (campos da spec §10) | novo |
| REQ-024, RNF-005 | Segurança: guarda SSRF (validação de IP resolvido; ranges privados/loopback/link-local/metadado) | novo |
| REQ-024 | `external.py`: verificação SSRF no caminho de fetch por site | alterado |
| REQ-025, AC-037 | `integrations/external.py` + registro de provedores: resolução de `site` via `site_id` | alterado |
| REQ-025 | `features/schedules/`: dto (`ExternalProviderName`), service (validação de config), repository (CHECK em `external_provider`) | alterado |
| REQ-025 | Migration V012: extensão do CHECK `external_provider IN ('coingecko')` para incluir `'site'` | alterado |
| REQ-026, AC-039, RN-019 | `external.py`: bloqueio auditado (`ExternalDataBlocked`) para site desativado/removido/inexistente na execução | alterado |
| RN-016, AC-037 | Opt-in duplo (`HANNA_EXTERNAL_ENABLED` + site ativo): sem mudança de política, apenas novo motivo de bloqueio | herdado |
| RN-017, AC-038 | Auditoria: payload de `ExternalDataUsed` ganha identificação do site (host/resultado/bytes; sem corpo) | alterado |
| REQ-027, AC-035 | Frontend: nova seção "Sites permitidos" (rota + nav item) | novo |
| REQ-025 | Frontend: painel `/schedules` — seletor de acesso externo ganha opção "site permitido" + escolha do site | alterado |
| REQ-025 | Worker: composição do gateway já existe (`worker/__main__.py`); lookup do site no fetch | alterado (menor) |
| AC-035..040 | Testes: unit (gateway/validação), integration (API + flows), e2e (UI) | novo/alterado |
| — | Settings: sem novas variáveis obrigatórias previstas; limites vigentes reutilizados | herdado |

---

## 3. Comportamento Atual (com evidências verificáveis)

> Fatos observados em código/testes. Caminhos relativos à raiz do workspace.

### 3.1 Gateway de dados externos (`integrations/external.py`)

- **Resolução de provedor por registro fechado:** `fetch_json(provider, params)`
  busca o `ProviderSpec` em um `Mapping[str, ProviderSpec]` fechado; se o
  provedor não está registrado, o acesso é bloqueado **antes de qualquer
  rede** com `ExternalTransmissionBlockedError` e auditoria
  `ExternalDataBlocked` com `reason="unknown_provider"` — evidência:
  `app/back/src/hanna/integrations/external.py:170-192` (linha 180 escolhe
  o motivo; linha 192 levanta o erro).
- **Opt-in explícito:** com `HANNA_EXTERNAL_ENABLED=false` (ou política
  desligada), o gateway bloqueia antes da rede com
  `reason="no_explicit_opt_in"` — evidência: `external.py:132-143` (caminho
  único) e `external.py:180` (fetch_json); política montada com
  `settings.external_enabled` em `app/back/src/hanna/main.py:233` e
  `app/back/src/hanna/worker/__main__.py:184`. Default `False` —
  `app/back/src/hanna/config/settings.py:231-237`.
- **Divulgação auditada antes/depois:** a ação de auditoria
  `ExternalDataUsed` é registrada na fase `request` antes da requisição e na
  fase `response` depois, além de evento in-process
  `EXTERNAL_USED_EVENT` — evidência: `external.py:38-42` (constantes),
  `external.py:194-231` (registro/ordem; confirmado também pela revisão
  independente `docs/domains/hanna/agendamentos-tarefas/independent-review.md`
  §6, citando `external.py:194-231` e teste
  `app/back/tests/unit/test_external_gateway_fetch.py:112-147`).
- **Limites de rede:** rate limit por host **em memória**
  (`_last_request_at: dict[str, float]` + lock) — `external.py:119` e
  `external.py:245-251`; teto de bytes com streaming + abort
  (`max_response_bytes`, default 1 MiB = 1_048_576) — `external.py:55`,
  `external.py:269`, `settings.py:253-257`; timeouts separados de leitura/
  conexão — `settings.py:241-246`; retry restrito a
  `{429, 500, 502, 503, 504}` — `external.py:45`; somente GET, resposta
  deve ser JSON — `external.py:234-283` (`_fetch_with_limits`).
- **Transporte injetável:** o cliente é construído por requisição com
  `transport=self._transport` — `external.py:254` — seam natural para testes
  com transporte mockado e para futuras intervenções de rede.
- **Redirects não seguidos hoje:** o `httpx.AsyncClient` é criado sem
  `follow_redirects`, cujo default é `False` — evidência:
  `app/back/.venv/lib/python3.13/site-packages/httpx/_client.py:197`
  (`follow_redirects: bool = False`) verificado no ambiente instalado;
  nenhum call-site do projeto passa `follow_redirects` (grep em
  `app/back/src` sem ocorrências). Ou seja: um 3xx hoje **não** é seguido;
  como a resposta 3xx não é JSON, falharia em `_fetch_with_limits`.

### 3.2 Registro fechado de provedores (`integrations/providers/`)

- `ProviderSpec` é `@dataclass(frozen=True)` com `name`, `base_url` e
  `build_url`; `__post_init__` exige `https://` no registro (V-03) —
  `app/back/src/hanna/integrations/providers/__init__.py:18-30`.
- Único provedor registrado: CoinGecko; parâmetros livres nunca viram URL
  (regex `^[a-z0-9][a-z0-9-]*$` e `^[a-z]{3}$`) —
  `app/back/src/hanna/integrations/providers/coingecko.py:18-27`.
- **Não existe hoje qualquer guarda SSRF:** grep por
  `getaddrinfo|ipaddress|ssrf` em `app/back/src` não retorna ocorrências.
  A proteção contra alvos internos deriva exclusivamente do registro fechado
  + exigência de `https://` na construção do provedor (confirmado pela
  revisão independente §6: "SSRF/exfiltração ... Conforme" para o modelo
  atual).

### 3.3 Agendamentos (`features/schedules/`)

- Coluna `external_provider` com CHECK fixo `IN ('coingecko')` e
  `external_config JSONB` —
  `app/back/src/hanna/migrations/versions/sql/V011__schedules.sql:15-17`;
  migration forward-only via `sqlsplit` —
  `app/back/src/hanna/migrations/versions/v011_V011.py:17-24`.
- DTO fecha o enum no contrato: `ExternalProviderName = Literal["coingecko"]`
  — `app/back/src/hanna/features/schedules/dto/models.py:16`; request de
  criação/edição expõe `external_provider`/`external_config` —
  `dto/models.py:19-31+`.
- Service valida a combinação na criação e na edição
  (`validate_schedule_values` + `_validate_external_config`) —
  `app/back/src/hanna/features/schedules/service.py:228-229`, `282-288`,
  `334+`.
- Runner: sem `external_provider` configurado, **nenhum egress** ocorre;
  com provedor, chama `gateway.fetch_json(provider, config)` antes da
  inferência — `app/back/src/hanna/features/schedules/runner.py:119-128`
  (linha 125: short-circuit; linha 128: chamada). Falhas de fetch marcam a
  execução `FALHOU` sem desativar o agendamento (premissas P3/P6) —
  `runner.py:9-10` (docstring).
- Router expõe `/schedules` sob prefixo `/api/v1` —
  `app/back/src/hanna/main.py:368`; criação é o único ponto de entrada de
  `create_schedule` (RN-012) — `app/back/src/hanna/features/schedules/router.py:6-8`.
- Auditoria genérica disponível: `AuditLogRepository.record(actor, action,
  target, payload, conn)` — `app/back/src/hanna/features/activities/repository.py:207-219`.

### 3.4 Frontend

- Contrato TS fecha o enum: `externalProviderSchema = z.enum(["coingecko"])`
  — `app/front/src/features/schedules/schedules.api.ts:23` (usada nas
  respostas/requests nas linhas 32, 56, 68).
- Painel `/schedules`: select "Acesso externo" com opções fixas
  "Nenhum (padrão)" e "CoinGecko" —
  `app/front/src/features/schedules/schedules-view.tsx:332-341`; listagem
  mostra "externo: {provider}" — `schedules-view.tsx:414-416`.
- Navegação: item "Agendamentos" —
  `app/front/src/components/shell/nav-items.ts:23`.
- E2E existente: `app/front/tests/e2e/schedules/schedule-manage.spec.ts`
  (sem cobertura de acesso externo hoje — grep por `external` sem
  ocorrências no diretório e2e de schedules).

### 3.5 Testes existentes relevantes

- Unit do gateway (transporte mockado, auditoria em memória):
  `app/back/tests/unit/test_external_gateway_fetch.py` (219 linhas; opt-in
  duplo, ordem das divulgações, registro fechado, injeção de parâmetro,
  limites).
- Integration de schedules: `app/back/tests/integration/test_schedules_api.py`
  (opt-in por agendamento nas linhas 136-159); flows de execução
  `test_schedule_runs_flow.py`; fronteira estática de criação autônoma
  `test_schedule_no_autonomous_creation.py`.
- Migrations: `app/back/tests/integration/test_migrations.py` declara
  `EXPECTED_TABLES` (linhas 12 e 46) e cobre V001–V011 — será estendida para
  V012.
- Sessão obrigatória (401): `app/back/tests/integration/test_session_required.py`
  (padrão para AC-040).

### 3.6 O que muda com URLs definidas pelo usuário (fatos)

- Hoje a única proteção estrutural contra egress indevido é o registro
  fechado de provedores (`providers/__init__.py:26-30`) — não há resolução
  DNS, verificação de IP nem allowlist administrável em código
  (seção 3.2).
- Com allowlist do usuário, o gateway passa a consultar uma fonte dinâmica
  (banco) para resolver o destino; as proteções existentes (opt-in duplo,
  divulgação, rate limit, teto de bytes, retry, GET, JSON) permanecem
  reutilizáveis sem alteração de política (spec §3.1).
- RNF-005 introduz obrigação nova: validar o IP **resolvido** no momento da
  requisição (hoje inexistente — seção 3.2).

---
## 4. Impactos Técnicos, Dependências e Restrições

### 4.1 Dados — nova tabela `external_sites` + migration V012

- Campos conforme spec §10: `id` (UUID PK), `user_id` (UUID FK → `users`,
  padrão RN-014/RN-018 — mesmo padrão de `schedules.user_id` com
  `ON DELETE CASCADE` em `V011__schedules.sql:8`), `name` (1–100),
  `url` (`https://` obrigatório, normalizada), `enabled` (bool, default
  `true`), `created_at`/`updated_at` (`V011__schedules.sql:22-23` como
  padrão de timestamps).
- Migration forward-only no padrão V011 (arquivo SQL em `versions/sql/` +
  wrapper Alembic `sqlsplit`) — `v011_V011.py:14-24`; próxima revisão
  `v012` com `down_revision = "v011"`.
- **Extensão do vínculo com agendamento (spec §10):** a coluna
  `external_provider` de `schedules` hoje tem CHECK `IN ('coingecko')`
  (`V011__schedules.sql:15-16`); V012 precisa estender o CHECK para incluir
  `'site'` (exemplo: `external_provider='site'` +
  `external_config={"site_id": "<uuid>"}`), mantendo CoinGecko como opção
  (QO-009 respondida). Alternativa de modelagem (FK direta
  `schedules.external_site_id`) foi descartada por exigir migração de dados
  e mudar contratos já entregues; a extensão via CHECK + JSONB preserva o
  caminho vigente (ver seção 6).
- **Restrição:** `external_config` é JSONB livre hoje
  (`V011__schedules.sql:17`); a validação de `site_id` (UUID existente e do
  usuário) recai na aplicação (service), como já ocorre com a validação
  por provedor em `service.py:334+` (`_validate_external_config`).
- Unicidade de URL: a spec não impõe unicidade; decisão registrada na
  seção 7 (Q-T04).

### 4.2 Backend — nova feature `external_sites`

- Nova feature espelhando a estrutura de `features/schedules/`
  (router/service/repository/dto, padrão REST sob `/api/v1`, verificação de
  sessão existente em `features/schedules/dependencies.py`):
  - `POST /external-sites` (cadastro com validação https + SSRF — REQ-022/024),
  - `GET /external-sites` (listagem — REQ-023/AC-035),
  - `PATCH /external-sites/{id}` (desativar/reativar/renomear — REQ-023),
  - `DELETE /external-sites/{id}` (remoção — REQ-023; ver decisão soft/hard
    na seção 6.4).
- Guardas SSRF (novas, módulo compartilhado, ex.
  `integrations/ssrf.py`): parse da URL (`https://` obrigatório),
  resolução DNS do host, rejeição de resolução para ranges privados/
  loopback/link-local/IPv6 equivalente/metadado de nuvem (REQ-024, RNF-005).
  Reutilizada no cadastro (síncrona, resposta 422) e no caminho de fetch do
  gateway (RNF-005).
- `ExternalDataGateway.fetch_json` (alterado): quando
  `provider == "site"`, resolve `site_id` → registro em `external_sites`
  (existente? ativo? do usuário?) antes da rede; estados ausentes/desativados
  geram bloqueio auditado `ExternalDataBlocked` sem rede (REQ-026), com
  motivo novo (ex. `site_disabled`/`site_not_found`); o destino passa a ser
  a `url` normalizada do cadastro em vez de `base_url` de `ProviderSpec`.
  CoinGecko segue pelo caminho de `ProviderSpec` (QO-009).
- Runner de schedules: sem mudança funcional — já chama
  `fetch_json(schedule.external_provider, schedule.external_config)`
  (`runner.py:125-128`); o novo provider flui pelo mesmo ponto.
- Settings: nenhuma variável nova obrigatória prevista — opt-in duplo,
  timeouts, retry e teto de bytes vigentes são reutilizados
  (`settings.py:231-265`). Possível ajuste apenas se o plano exigir
  configuração do guard SSRF (decisão do plano).

### 4.3 Frontend

- Nova seção "Sites permitidos": página em `app/front/src/app/(shell)/`
  (padrão de rota existente para `/schedules`) + item em
  `components/shell/nav-items.ts` (padrão da linha 23).
- Novo contrato TS em `features/external-sites/` (espelhando
  `schedules.api.ts` com zod), com feedback dos erros 422 da API (REQ-027).
- Painel `/schedules` (alterado): o select "Acesso externo"
  (`schedules-view.tsx:332-341`) ganha a opção "site permitido" e,
  selecionada, um seletor do site cadastrado; o enum
  `externalProviderSchema` (`schedules.api.ts:23`) passa a incluir `"site"`.
  Ao desativar um agendamento o campo é limpo (padrão já existente nas
  linhas 174-194).
- Restrição de projeto: `app/front` possui instruções próprias
  (`app/front/AGENTS.md`) sobre a versão instalada de Next.js — a
  implementação deve consultar `node_modules/next/dist/docs/` antes de
  escrever código (limitação de adaptação, não requisito).

### 4.4 Segurança — SSRF (RNF-005) e superfície ampliada

- Verificação no cadastro (REQ-024): resolve o host e recusa 422 para
  alvos proibidos; mensagem clara (spec §9.3).
- Verificação na execução (RNF-005): o IP resolvido **no momento da
  requisição** deve ser validado; "revalidação no connect quando viável no
  cliente HTTP adotado" — o httpx instalado não expõe pin de IP nativo sem
  transporte customizado (ver Q-T01 na seção 7).
- Redirects: hoje não são seguidos (default `False`, seção 3.1); a decisão
  de mantê-los bloqueados ou seguir com reverificação por hop está na
  Q-T02.
- Exfiltração via allowlist (spec §17): divulgada em auditoria (RN-017);
  dados do prompt nunca entram em URLs de busca sem decisão específica
  (fora de escopo).

### 4.5 Auditoria (RN-017)

- Payloads `ExternalDataUsed`/`ExternalDataBlocked` existentes ganham
  identificação do site (ex. `site_id` + host/resultado/bytes; **sem corpo
  de resposta** — RN-017). Mecanismo `AuditLogRepository.record` inalterado
  (`activities/repository.py:207-219`).
- Histórico de execuções (`schedule_runs.result`) já reflete o resultado do
  fetch (`runner.py:105`); remoção/desativação de site não apaga histórico
  (RN-019) — não há FK de `schedule_runs` para `external_sites` (vínculo é
  por `site_id` em JSONB), logo a remoção não pode violar histórico.

### 4.6 Dependências e restrições transversais

- Depende da feature `agendamentos-tarefas` entregue (gateway, opt-in,
  auditoria) — pré-condição da spec §5.
- Não altera `HANNA_SCHEDULES_COMMANDS_ENABLED` nem os gates F-01/F-02
  (spec §3.2); não cria requirements novas; premissas P3/P6 vigentes
  (falha de fetch não desativa agendamento).
- Single-user mantido (RN-014/RN-018): toda entidade com `user_id`.

---

## 5. Riscos

| # | Risco | Severidade | Mitigação | Responsável |
|---|-------|------------|-----------|-------------|
| R-01 | DNS rebinding: host allowed resolve para IP privado entre cadastro e conexão | Alta | RNF-005: revalidar IP resolvido no momento da requisição; opção de pin por transporte customizado (Q-T01); bloqueio de ranges privados/loopback/link-local/metadado | Implementation Plan + code review |
| R-02 | Allowlist como vetor de exfiltração (dados sensíveis em URLs/query) | Média | Divulgação auditada antes/depois (RN-017, já existente); revisão de escopo: sem busca na web nem query livre sem decisão específica | Product Owner (escopo) |
| R-03 | Site removido/desativado entre cadastro e execução ainda tentado por agendamento | Média | Bloqueio auditado sem rede no fetch (REQ-026/AC-039); motivo de bloqueio específico em `ExternalDataBlocked` | Implementação |
| R-04 | Rate limit em memória não persiste entre processos/reinícios (limites por processo de gateway) | Baixa | Comportamento vigente aceito no MVP (um worker); registrar limitação; não ampliar escopo aqui | Implementation Plan (documentar) |
| R-05 | Respostas grandes de sites arbitrários consomem memória antes do abort | Baixa | Teto de bytes com streaming + abort já existe (1 MiB — `external.py:269`); testes com transporte mockado acima do teto | Implementação + testes |
| R-06 | Quebra do contrato TS/py (enum fechado) ao introduzir `"site"` sem atualizar front e dto em conjunto | Média | Mudança coordenada dto + schema zod + CHECK da migration na mesma entrega; testes de contrato | Implementação |
| R-07 | Redirecionamento para alvo privado se `follow_redirects` for ativado no futuro | Média | Manter `False` (default verificado); se mudar, reverificação por hop obrigatória (Q-T02) | Code review |
| R-08 | Cabeçalho da specification desatualizado ("gate pendente") pode induzir erro de leitura | Baixa | Registrar no gate da análise; correção do cabeçalho é decisão do orquestrador/PO (não alterar spec nesta etapa) | Orquestrador/PO |

---
## 6. Alternativas Técnicas Relevantes (para o Implementation Plan)

> As recomendações abaixo são **sugestões do analista** — não são decisões;
> a escolha pertence ao Implementation Plan e aos gates humanos.

### 6.1 Alternativa A — Feature própria `external_sites` + gateway resolvendo por `site_id` (recomendada — sugestão do analista)

Nova feature de backend (tabela + CRUD + guard SSRF) e extensão do gateway
para `provider="site"` com `external_config={"site_id": ...}`; CoinGecko
permanece no registro fechado de `ProviderSpec`.

- **Vantagens:** alinha-se literalmente à spec (§10 campos, §13 integração,
  §15 dados); reutiliza integralmente os controles existentes (opt-in
  duplo, divulgação, limites) sem tocar na política; preserva o caminho
  CoinGecko vigente (QO-009); isolamento claro (feature nueva, migration
  V012 aditiva); auditabilidade natural (motivos de bloqueio no mesmo
  `ExternalDataBlocked`).
- **Desvantagens:** mais superfície nova (feature + rota + UI); lookup no
  banco a cada fetch (custo desprezível em escala single-user); exige
  estender o CHECK da coluna `external_provider`.
- **Esforço:** médio.

### 6.2 Alternativa B — URLs direto em `external_config` do agendamento (sem tabela nova)

`external_provider="url"` com `external_config={"url": "..."}`; validação
SSRF apenas no cadastro do agendamento e no fetch.

- **Vantagens:** sem tabela/rota/UI nova de allowlist; mudança mínima.
- **Desvantagens:** **viola a spec** — REQ-022/023/027 exigem cadastro e
  gerenciamento de allowlist como entidade própria (seção de UI própria);
  URLs duplicadas por agendamento sem gestão central; remoção/revogação
  (REQ-026) fica dispersa por agendamentos. Descartada por conflito com a
  specification (normativa).
- **Esforço:** baixo, mas fora de conformidade.

### 6.3 Alternativa C — Middleware/proxy de egress dedicado

Todo egress passa por um proxy/transport próprio na camada de rede (ex.
transporte httpx com allowlist central + verificação de IP no connect).

- **Vantagens:** ponto único de controle de rede; pin de IP no connect
 Resolve RNF-005 de forma mais forte; futuro fluxo de egress herda os
  controles.
- **Desvantagens:** complexidade injustificada para single-user (spec
  §3.2 exclui arquitetura extra); duplica a camada de validação que já
  existe no gateway; dificulta testes de fronteira (gateway mockado hoje);
  não entrega de qualquer forma o CRUD de allowlist (REQ-022/023) — seria
  complemento, não substituto.
- **Esforço:** alto. Avaliar como evolução futura, não no MVP.

### 6.4 Decisão delegada pela spec: remoção soft vs. física

A spec §11/§16 delega esta decisão técnica à análise/plano. **Decisão
sugerida (analista):** suportar **ambas** as operações exigidas por
REQ-023 — desativar/reativar (`enabled=false/true`) e remover (DELETE
físico) — com as seguintes garantias:

- A remoção física não apaga histórico (RN-019): não há FK de
  `schedule_runs`/`schedules` para `external_sites` (vínculo por `site_id`
  em JSONB); agendamentos que referenciem site removido ficam intactos e o
  fetch futuro é bloqueado auditado (`site_not_found`, REQ-026/AC-039).
- Desativação preserva rastreabilidade de nome/URL para auditoria; remoção
  atende ao verbos literal de REQ-023 ("remoção/desativação").
- Racional: é o mínimo que atende REQ-023 + RN-019 + REQ-026 sem colunas
  extras; a alternativa "só soft" deixaria REQ-023 ("remover") sem efeito
  visível na listagem.

### 6.5 Recomendação consolidada

**Alternativa A**, com a decisão de remoção da seção 6.4 e as questões
técnicas da seção 7 respondidas no Implementation Plan (especialmente Q-T01
e Q-T02). Justificativa: conformidade integral com a spec aprovada, mínimo
desgaste nos controles vigentes e menor risco de regressão na feature já
entregue.

---

## 7. Questões Técnicas (dedicadas)

| # | Questão | Contexto/fato verificado | Opções | Dono da decisão |
|---|---------|--------------------------|--------|-----------------|
| Q-T01 | Como satisfazer RNF-005 ("IP resolvido no momento da requisição" + "revalidação no connect quando viável")? | httpx instalado cria cliente por requisição com `transport=self._transport` (`external.py:254`); não há pin de IP nativo sem transporte customizado; hoje não há código de resolução (`getaddrinfo`/`ipaddress` ausentes). | (a) resolver + validar imediatamente antes do GET (janela residual de rebinding mínima); (b) transporte customizado que fixa o IP resolvido e preserva SNI/Host (mais forte, mais complexo); (c) híbrido: (a) no MVP + (b) futuro. **Sugestão do analista: (a) no MVP, documentando a janela residual; (b) só se review exigir.** | Implementation Plan + revisão independente |
| Q-T02 | Seguir redirects? | Default httpx é `follow_redirects=False` (verificado: `httpx/_client.py:197`); projeto não sobrescreve; 3xx hoje falharia por não ser JSON. | (a) manter `False` (alvo: redirect para privado impossível hoje); (b) seguir com reverificação SSRF por hop. **Sugestão: (a)**; qualquer mudança exige reverificação por hop + teste. | Implementation Plan |
| Q-T03 | Remoção soft vs. física | Decisão delegada pela spec §11/§16. | Decisão sugerida na seção 6.4 (ambas as operações). | Implementation Plan (ratifica) |
| Q-T04 | Unicidade de URL na allowlist | Spec não impõe; duplicatas permitiriam dois nomes para a mesma URL. | (a) sem unicidade (simples); (b) unique por `(user_id, url)` normalizada. **Sugestão: (a)**, com normalização estrita de URL para mitigar confusão. | Implementation Plan |
| Q-T05 | Rate limit por host persistir? | Hoje em memória por processo (`external.py:119`, `245-251`); api e worker instanciam seu próprio gateway (`main.py:233`, `worker/__main__.py:184`); reinício zera o estado. | (a) manter em memória (MVP, limitação documentada — R-04); (b) persistir/Redis (fora de escopo da spec). **Sugestão: (a)**. | Implementation Plan |
| Q-T06 | Teto de bytes para sites arbitrários | 1 MiB vigente (`settings.py:253-257`, `external.py:269`); sites podem retornar JSON maior → abort + erro auditável. | (a) manter 1 MiB; (b) tornar configurável por site (não pedido). **Sugestão: (a)** — fora do escopo criar configuração por site. | Implementation Plan |
| Q-T07 | Formato do payload de divulgação com `site_id` | RN-017 exige host/resultado/bytes sem corpo; payload atual já tem provider/destination/fase. | Incluir `site_id` + host normalizado; manter sem corpo. | Implementation Plan |
| Q-T08 | Cabeçalho da specification desatualizado ("gate pendente") vs. run aprovado | Spec linha 6 vs. histórico (linha 227) e run `sites-permitidos.json` (aprovado). | Registrar no gate; correção do cabeçalho cabe a quem mantém a spec (não é papel desta análise alterar spec). | Orquestrador/PO |

---
## 8. Estratégia de Testes por Critério (AC-035..040)

> Princípios: transporte HTTP **mockado** (padrão `MockTransport`/transporte
> custom de `test_external_gateway_fetch.py`) — **nunca rede real**; SSRF
> testável com hosts falsos + resolução mockada (monkeypatch do resolver ou
> transporte que mapeia host → IP); banco via testcontainer nas integrações
> (padrão `test_migrations.py`/`test_schedules_api.py`); UI via e2e
> (padrão `app/front/tests/e2e/`).

| Critério | Unit | Integration | E2E |
|----------|------|-------------|-----|
| AC-035 (cadastro persiste e lista; UI e API) | Service `external_sites`: create/list/name 1–100/url normalizada | API `POST/GET /api/v1/external-sites` (testcontainer); migration V012 em `test_migrations.py` (`EXPECTED_TABLES`) | Nova seção: cadastrar site e vê-lo na listagem |
| AC-036 (`http://` ou host privado → 422) | Guard SSRF: `http://` recusado; `127.0.0.1`, `10.x`, `192.168.x`, `169.254.x`, `::1`, metadado `169.254.169.254` recusados com resolução mockada | API: 422 com mensagem clara nos casos acima | UI exibe erro de validação |
| AC-037 (egress só com `HANNA_EXTERNAL_ENABLED=true`; site ativo) | Gateway: provider `site` com opt-in ligado → fetch (transporte mockado); desligado → `ExternalTransmissionBlockedError` sem rede + auditoria | Flow agendamento→execução com flag ligada/desligada (padrão `test_schedule_runs_flow.py`) | Opcional (comportamento de backend) |
| AC-038 (divulgação antes/depois; histórico reflete) | Ordem das fases `request`/`response` em `ExternalDataUsed` (padrão `test_external_gateway_fetch.py:112-147`); payload sem corpo | Execução conclui com `result` refletindo o fetch; auditoria persistida | — |
| AC-039 (site desativado/removido bloqueia acesso futuro sem afetar histórico) | Gateway: `site_disabled`/`site_not_found` → bloqueio auditado **sem rede** | Desativar/remover site com agendamento existente → execução bloqueada; `schedule_runs`/histórico intactos | UI: site removido sume da lista; agendamento existente continua visível |
| AC-040 (sem autenticação → 401) | — | Todas as rotas de `external-sites` sem sessão → 401 (padrão `test_session_required.py`) | — |

Testes de regressão a manter verdes: suíte atual do gateway
(`test_external_gateway_fetch.py`), `test_schedules_api.py`,
`test_schedule_no_autonomous_creation.py` (RN-012 não pode regredir com a
nova feature).

---

## 9. Interpretações (separadas dos fatos)

Itens abaixo são **interpretações/recomendações do analista**, não fatos
verificados nem requisitos:

1. A Alternativa A (seção 6.1) é a que melhor alinha implementação e
   specification; B conflita com a spec e C é desproporcional ao MVP.
2. A decisão de remoção (seção 6.4: suportar desativação **e** remoção
   física, sem FK que impeça remoção) é a leitura mais fiel de REQ-023 +
   RN-019 + REQ-026 combinados.
3. Para RNF-005, a opção (a) da Q-T01 (revalidar imediatamente antes do GET)
   atende ao texto da spec ("quando viável no cliente HTTP adotado"); o
   pin por transporte customizado é esforço adicional não exigido
   explicitamente.
4. Manter `follow_redirects=False` (Q-T02) elimina hoje a classe de risco
   "redirect para alvo privado" sem código novo.
5. Rate limit em memória (Q-T05) é aceitável no MVP single-workspace;
   persistência seria ampliação de escopo não solicitada.
6. A divergência do cabeçalho da specification (R-08/Q-T08) é registrada
   para decisão humana; nenhuma alteração em spec foi feita nesta etapa.

---

## Próximo Passo Recomendado

- **Etapa 3 — Implementation Plan** (`implementationPlan`), resolvendo as
  questões Q-T01 a Q-T07 da seção 7 e ratificando as decisões sugeridas
  (seções 6.4/6.5), antes de qualquer implementação.
- Este artefato não registra gate: a aprovação da análise é exclusivamente
  humana (ver `sdd/core/governance.md`).

---

## Histórico

| Data | Alteração | Autor |
|------|-----------|-------|
| 2026-12-07 | Criação da análise (Etapa 2) mapeando a specification aprovada contra o código das features base (`agendamentos-tarefas`) e a stack vigente; evidências file:line verificadas em `app/back`, `app/front` e testes. | SDD Impact/Analysis Agent |
| 2026-12-07 | Gate `analysis` aprovado pelo Product Owner (Tiago Ventura) com aprovação explícita na conversa ("Aprovo"), incluindo a recomendação da Alternativa A (feature própria `external_sites` + provider `site` no gateway; CoinGecko permanece separado). Questões técnicas Q-T01..Q-T08 ficam para resolução no Implementation Plan. | Tiago Ventura |

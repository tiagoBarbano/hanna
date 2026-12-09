# Independent Review — `hanna-sites-permitidos`

> **Domínio:** `hanna` • **Feature:** `sites-permitidos`
>
> **Etapa:** Etapa 7 — Revisão independente (`sdd/core/lifecycle.md`;
> papel `sdd/agents/sdd-review.agent.md`)
>
> **Escopo da revisão:** implementação da feature (backend `app/back`,
> frontend `app/front`), testes e evidências das Etapas 4–6 do run
> `sites-permitidos`, contra a Specification aprovada, o plano validado e
> os standards do workspace.
>
> **Run SDD:** `docs/plan/sdd-runs/sites-permitidos.json`
>
> **Data:** 2026-12-08

---

## 0. Limitações do Contexto

- Revisão **somente-leitura**: nenhum código de produção ou teste foi
  alterado; suítes foram apenas executadas. Achados abaixo viram
  recomendações para decisão humana no gate `codeReview` — esta revisão
  não aprova gate nem registra transição de etapa.
- Caminho deste artefato: a tarefa exige
  `docs/domains/hanna/sites-permitidos/independent-review.md`
  (precedente do run `agendamentos-tarefas`), enquanto
  `sdd/core/governance.md` e `sdd/agents/sdd-review.agent.md` citam
  `docs/domains/<dominio>/<feature>/reviews/<run-id>-independent-review.md`.
  A limitação é registrada aqui para decisão do orquestrador (mesmo
  registro feito no relatório anterior).
- Decisões registradas nas etapas anteriores não foram reavaliadas:
  V-01 (porta não-default rejeitada — leitura estrita do plano §4.2, mais
  restritiva que a Specification, que só impõe `https://`), Q-T01 opção
  (a) (revalidação pré-GET com seam injetável), QO-008/009/010 respondidas
  pelo PO. A revisão considera apenas que a implementação as seguiu
  fielmente (verificado no código, seções 1 e 4).
- O achado encaminhado pela Etapa 6 (dependência de ordem em
  `test_schedule_runs_uniqueness_constraint`, pré-existente) foi
  **reproduzido** nesta revisão e classificado em S-03.
- Ambiente de verificação: pilha docker compose local ativa (API :8001,
  front :3000, postgres :5433, worker, llama-server) para os e2e; testes
  de backend usam testcontainers (Postgres efêmero por sessão).

## 1. Diagnóstico Geral

A implementação cobre os requisitos REQ-022..REQ-027 com as regras
RN-015..RN-019, o RNF-005 e os critérios de aceite AC-035..AC-040, na
arquitetura aprovada (plano, Alternativa A):

- **Backend:** feature `features/external_sites` (router → service →
  repository, CRUD escopado por usuário), guarda SSRF compartilhada
  (`integrations/ssrf.py`: normalização estrita + resolução atrás de seam
  `HostResolver` + recusa de todo endereço não-`is_global`), caminho
  `provider="site"` no gateway único (`integrations/external.py`:
  bloqueios ordenados `site_not_found`/`site_disabled`/`ssrf_blocked`
  auditados **sem rede**, revalidação SSRF pré-GET, divulgação antes/depois
  sem corpo, `follow_redirects=False`), validação de `site_id` na
  criação/edição de agendamentos (`features/schedules/service.py`,
  `_validate_site_config` → 422 `invalid_external_config`), migration
  V012 (`external_sites` + CHECK de provedores estendido para
  `('coingecko', 'site')`), composição no `main.py` e no worker.
- **Frontend:** seção `/external-sites` (página + view com feedback de
  erros do backend), contratos zod espelhando o backend, item de navegação
  "Sites permitidos", seletor de site permitido no formulário de
  agendamento com bloqueio de envio sem seleção.
- **Testes:** unit (`test_ssrf_guard.py`, `test_external_sites_service.py`,
  `test_external_gateway_fetch.py`), integração (`test_external_sites_api.py`,
  `test_schedule_external_site_flow.py`, `test_session_required.py`,
  `test_migrations.py`) e e2e (`sites-manage.spec.ts`,
  `schedule-manage.spec.ts`).

**Verificações independentes executadas nesta revisão (2026-12-08):**

| Verificação | Resultado |
|------------|-----------|
| `pytest` completo (`app/back`) | **314/314 passou** (34,40 s) |
| `ruff check src tests` | limpo ("All checks passed!") |
| `mypy` (`app/back`) | limpo (149 arquivos) |
| `eslint` / `tsc --noEmit` (`app/front`) | limpo / limpo |
| Reprodução do achado de ordem (Etapa 6): `pytest tests/integration/test_migrations.py` isolado | **1 falha** em `test_schedule_runs_uniqueness_constraint` (achado S-03; mecanismo na seção 3) |
| E2E `tests/e2e/external-sites` + `tests/e2e/schedules/schedule-manage.spec.ts` (pilha ativa) | **8/8 passou** (3,9 s, inclui setup de autenticação) |

O código foi lido integralmente nos pontos críticos: `ssrf.py`
(normalização, ranges, multicast, seam de resolução), `external.py`
(caminho `site`: ordem defensiva de bloqueios, divulgação, limites,
redirects), `external_sites/` (router/service/repository/dto/dependencies
completos), `schedules/service.py` (`_validate_external_config`/
`_validate_site_config` na criação e na edição), `V012__external_sites.sql`
+ wrapper Alembic, composição em `main.py`/`worker/__main__.py`,
middleware de autenticação (allowlist de caminhos públicos) e o frontend
(view, api, página, seletor de agendamento, e2e).

## 2. Problemas Críticos

Nenhum problema crítico (bloqueador) identificado. Os achados abaixo são
de severidade baixa/informativa e não impedem o comportamento em produção.

## 3. Melhorias Recomendadas

### S-01 — Janela residual de DNS rebinding entre revalidação e connect (severidade: **baixa**; encaminhado como V-03 na Etapa 5)

**Fato (evidência):** a revalidação SSRF ocorre imediatamente antes do GET
(`external.py:380-398`, via `assert_public_addresses` sobre o host
normalizado), mas o httpx resolve o hostname **novamente** no connect
(`external.py:474-485`). Entre a resolução validada e o connect efetivo
existe uma janela de milissegundos em que um servidor de DNS controlado
pelo atacante poderia responder com um endereço privado (TTL curto),
direcionando a conexão a um serviço interno. A limitação está explícita
no plano (R-01 e "Limites conhecidos" §8) e o pin por transporte ficou
registrado como evolução futura **condicionada a esta revisão** (Q-T01
opção (a)/(b); `plan-validation.md` §1.11 e V-03).

**Avaliação desta revisão:** a mitigação em camadas existente é real e
verificada — `follow_redirects=False` com 3xx nunca seguido nem repetido
(`external.py:477-494`, eliminando a classe "redirect para alvo privado"),
recusa de todo endereço não-`is_global` (incluindo metadado de nuvem
`169.254.169.254` e multicast — `ssrf.py:143-167`), revalidação por
execução (a URL cadastrada é tratada como não confiável —
`external.py:380-381`) e divulgação sem corpo (RN-017). O impacto
residual exige: (i) site permitido controlado pelo atacante, (ii) DNS
controlado com TTL menor que a janela, (iii) sucesso do rebind dentro de
milissegundos. Em contexto local-first single-user (o próprio operador
cadastra os sites), o risco é limitado; a Specification admite
"revalidação no connect **quando viável**" e a validação do plano
confirmou que o httpx não expõe pin nativo sem transporte customizado.

**Recomendação (não bloqueia, mas exige decisão explícita no gate):**
registrar **aceite explícito** do risco residual na decisão do gate
`codeReview` (a janela está documentada no plano e neste relatório) e
priorizar o pin por transporte (opção (b)) como primeira evolução de
segurança da feature — alternativa: implementar pin via transporte
customizado que connecta no IP validado preservando `Host`/SNI. Decisão
de implementação é humana.

> **Status (2026-12-09): RISCO ACEITO** — decisão do Product Owner
> (Tiago Ventura): aceitar a janela residual de rebinding documentada;
> pin por transporte (opção (b)) registrado como primeira evolução de
> segurança da feature.

### S-02 — RN-017 pede "host, resultado e bytes"; o bytes não é registrado no audit log (severidade: **baixa**)

**Fato (evidência):** a RN-017 exige registro "com host, resultado e
bytes — sem corpo de resposta em log". O payload da fase `response`
registra host (`target`), provider/site_id/url e `status: "ok"`, mas não
o tamanho da resposta: caminho `site` (`external.py:431-442`) e caminho
de provedores fechados (`external.py:291-300`). `_fetch_with_limits`
retorna apenas o JSON decodificado, sem expor o comprimento do corpo
(`external.py:495-505`).

**Impacto:** desvio menor do texto normativo (auditoria de volume de
egresso fica incompleta); nenhuma exposição de corpo ocorre (o que a RN
também exige). Não há segredo envolvido.

**Recomendação:** registrar o comprimento da resposta (bytes lidos) no
payload da fase `response` — mudança pequena e segura, sem corpo. Ou,
alternativamente, aceitar conscientemente o desvio no gate.

> **Status (2026-12-09): CORRIGIDO** — decisão do PO: corrigir agora.
> `ExternalDataGateway._fetch_with_limits` devolve `(payload,
> response_bytes)` e as divulgações de fase `response` (caminhos
> provedor e `site`) registram `response_bytes` no payload auditado e no
> evento (RN-017); asserção adicionada em
> `test_external_gateway_fetch.py`.

### S-03 — Dependência de ordem em `test_schedule_runs_uniqueness_constraint` (pré-existente; reproduzida) (severidade: **baixa**)

**Fato reproduzido nesta revisão:** executando o arquivo isolado
(`pytest tests/integration/test_migrations.py`), o teste
`test_schedule_runs_uniqueness_constraint` falha
(`1 failed, 6 passed`): `TypeError: 'NoneType' object is not subscriptable`
em `test_migrations.py:78`.

**Mecanismo (evidência):** o teste insere em `schedules` copiando o
`user_id` de `users` (`SELECT ... FROM users LIMIT 1` —
`test_migrations.py:73-76`); em banco limpo não há usuário, o `fetchrow`
retorna `None` e a linha 78 quebra. Na suíte completa o teste passa
apenas porque testes de autenticação/fluxos anteriores criam usuário no
banco da sessão — ou seja, a verde depende da ordem de execução, não de
isolamento real. Já registrado sem ação na Etapa 6
(`traceability.md`, linha 275); **pré-existente** à feature (testagem da
V011), não introduzido por esta entrega — a V012 ampliou o arquivo
(tabelas `external_sites`) mas não tocou este teste.

**Impacto:** falsas falhas em execução seletiva/paralela de testes; risco
de masking de regressões na unicidade de `schedule_runs`.

**Recomendação:** tornar o teste autossuficiente (criar o próprio usuário
na transação do teste, ou fixture que garanta um usuário) — padrão já
usado em outras suítes. Decisão de implementação é humana; pré-existente,
pode ser tratada junto do gate ou em entrega dedicada.

> **Status (2026-12-09): CORRIGIDO** — decisão do PO: corrigir agora.
> `test_schedule_runs_uniqueness_constraint` agora garante um usuário no
> banco (seed `'seed-test-user'` com hash válido quando ausente) e insere
> o agendamento com `RETURNING id`, eliminando a dependência de ordem
> (passa com `test_migrations.py` isolado).

### S-04 — Colisão de ID `RNF-005` entre specifications (severidade: **informativa**)

O ID `RNF-005` é usado com dois significados: observabilidade/auditoria
(MVP — marcadores em `features/activities/*`) e SSRF (esta specification —
`ssrf.py`, `external.py`, `test_ssrf_guard.py`). Registrado sem ação na
matriz da Etapa 6 (`traceability.md` linhas 86-93 e 207-209): o validador
processa uma specification contra o código e reporta erros apenas por IDs
de outras features. Confirmação desta revisão: as referências nos dois
sentidos estão corretamente contextualizadas por comentário no código.
Sugestão futura: renomear um dos IDs na próxima revisão documental de
qualquer das duas specifications (decisão de processo, não de código).

### S-05 — `get_by_id` sem escopo de usuário no caminho do gateway (severidade: **informativa**)

`ExternalSiteRepository.get_by_id` não filtra por `user_id`
(`repository.py`, usado pelo adaptador do gateway e pela validação de
`site_id` em schedules). É **consistente** com a premissa P2 do plano
(single-user; ownership garantida na criação/edição do agendamento e no
CRUD escopado) e com o precedente R-03 do run `agendamentos-tarefas`
(divida consciente registrada). Registro como dívida: quando multiusuário
virar fluxo de produto, faltará escopo por usuário nesses lookups.

## 4. Verificação contra os Standards

- **Python coding / SQL asyncpg:** SQL parametrizado concentrado no
  repository (`repository.py`), transações explícitas no service, enum de
  provedores espelhado em três camadas (DTO Python `Literal["coingecko",
  "site"]` — `dto/models.py:17`; `frozenset` no repository —
  `repository.py:37`; CHECK da migration — `V012__external_sites.sql` —
  mitigando o risco R-06 do plano); ruff/mypy limpos (verificados).
- **API guidelines:** router fino (contrato + service —
  `router.py`), DTOs Pydantic v2 com limites (`name` 1–100 —
  `dto/models.py:15-19`), códigos consistentes (401/404/409/422 com codes
  estáveis `invalid_url`/`forbidden_host`/`unresolvable_host` —
  `ssrf.py:38-50`; `invalid_external_config` —
  `schedules/service.py:368-397`).
- **Next.js/TypeScript:** schemas zod espelhando o backend
  (`external-sites.api.ts:13-36`), erros mapeados por code com mensagem
  própria (`external-sites-view.tsx`, `ERROR_MESSAGES`), confirmação
  explícita antes de remoção física com explicação do efeito no histórico
  (`external-sites-view.tsx:152-158`); lint/tsc limpos (verificados).
- **pytest/playwright:** testes com marcadores SDD por AC; testes de SSRF
  com seam de DNS determinístico e transporte mockado ("nunca rede real" —
  `test_ssrf_guard.py:6`, `test_external_gateway_fetch.py:7-8`); e2e com
  IP literal global para cadastros determinísticos
  (`sites-manage.spec.ts:18`).
- **Qualidade/DoD:** gates anteriores do run completos (verificados no run
  JSON: specification/analysis/implementationPlan/planValidation
  aprovadas; implementation/testing/traceability concluídos); esta revisão
  não substitui a validação de rastreabilidade da Etapa 6.

## 5. Testes

**Cobertura dos critérios de aceite (verificada contra o código e as
suítes):**

| AC | Cobertura | Evidência |
|----|-----------|-----------|
| AC-035 | cadastro `https://` persiste e lista (API e UI) | `test_external_sites_api.py::test_create_persists_and_lists`; e2e `sites-manage.spec.ts:19` |
| AC-036 | `http://` e host privado/loopback → 422 com mensagem clara | `test_external_sites_api.py::test_create_rejects_http_url`/`test_create_rejects_forbidden_hosts`; `test_external_sites_service.py` (parametrizado: loopback, privado, link-local/metadado, multicast, unic-local); e2e `sites-manage.spec.ts:53` |
| AC-037 | egress só com opt-in duplo; bloqueio auditado sem rede | `test_external_gateway_fetch.py` (opt-in, ordem defensiva, transporte que estoura com rede); `test_schedule_external_site_flow.py` |
| AC-038 | divulgação antes/depois; histórico reflete resultado | `test_external_gateway_fetch.py` (fases request/response, sem corpo); `test_schedule_external_site_flow.py` (`external_used=True`) |
| AC-039 | site desativado/removido bloqueia sem afetar histórico | `test_schedule_external_site_flow.py` (`site_disabled`, `site_not_found` — RN-019 sem FK); e2e `schedule-manage.spec.ts:110` (remove site, agendamento permanece) |
| AC-040 | 401 sem sessão no gerenciamento | `test_session_required.py` (`/api/v1/external-sites` na lista de caminhos protegidos — linha 27); `test_external_sites_api.py::test_routes_require_session` |

**Execuções desta revisão:** 314/314 backend; ruff/mypy limpos; eslint/tsc
limpos; e2e da feature 8/8 contra pilha ativa.

**Lacuna identificada:** isolamento do teste `test_schedule_runs_uniqueness_constraint`
(S-03, pré-existente) — a verde da suíte completa não constitui evidência
de estabilidade sob execução seletiva.

## 6. Segurança e Operação

Verificações independentes dos pontos críticos de segurança:

- **Normalização estrita (REQ-024/V-01/Q-T04):** `https://` literal
  obrigatório (`ssrf.py:76-77`); credenciais (`user:pass@`) rejeitadas
  (`ssrf.py:86-87`); fragmento rejeitado (`ssrf.py:78-79`); porta default
  443 removida na forma normalizada e porta não-default rejeitada
  (`ssrf.py:92-95` — decisão V-01, mais restritiva que a spec, que só
  impõe `https://`); host canonizado em minúsculas (`ssrf.py:99`); path/query
  preservados como informados (URL completa — QO-008, `ssrf.py:104-106`).
  Coberto por `test_ssrf_guard.py` e `test_external_sites_service.py`
  (credenciais/fragmento — `test_external_sites_service.py:96`; porta —
  `:72`). **Conforme.**
- **Ranges SSRF (RNF-005/REQ-024):** qualquer endereço não-`is_global` é
  recusado, com recusa explícita de multicast (lacuna do `is_global` no
  `ipaddress` do Python) e resolução vazia recusada
  (`ssrf.py:143-167`). Cobre loopback, privados, link-local/metadado de
  nuvem, reservados e unic-local IPv6. Testes parametrizados sem rede
  (`test_ssrf_guard.py`). **Conforme.**
- **Revalidação por execução:** a URL cadastrada é tratada como não
  confiável no gateway — normalização + `assert_public_addresses`
  imediatamente antes do GET (`external.py:380-398`); URL alterada na
  edição exige revalidação completa (`external_sites/service.py`,
  P4; teste `test_update_scoped_by_user`/`test_url_change_to_forbidden_host_rejected`).
  Limitação residual de rebinding: S-01. **Conforme com ressalva.**
- **Redirects:** `follow_redirects=False` no httpx
  (`external.py:474-480`, Q-T02) e 3xx nunca seguido nem repetido
  (`external.py:490-494`, `_NonRetryableFetchError`) — elimina a classe
  "redirect para alvo privado"; mudança futura exige reverificação por
  hop (comentário no código, risco R-07). **Conforme.**
- **Bloqueios auditados sem rede (REQ-026):** `site_not_found`,
  `site_disabled` e `ssrf_blocked` registrados em `audit_logs`
  (`ExternalDataTransmissionBlocked`) e levantados **antes** de qualquer
  egress (`external.py:346-398`, `_block` em `external.py:308-327`);
  divulgação de sucesso com fase `request` **antes** do GET e `response`
  depois, ambas sem corpo de resposta (RN-017; `external.py:400-453`).
  Bytes ausente do registro: S-02. **Conforme com ressalva menor.**
- **Opt-in duplo (RN-016):** gateway exige `HANNA_EXTERNAL_ENABLED=true`
  (default `false`, `settings.py`) **e** site ativo (`external.py:368-378`);
  herda o bloqueio `no_explicit_opt_in` pré-existente. Testes dedicados.
  **Conforme.**
- **Sessão obrigatória (RN-015/AC-040):** middleware protege todos os
  caminhos `/api/v1` exceto allowlist pública (`health`, `auth/login`,
  docs — `middleware.py:14-25`); `/api/v1/external-sites` coberto por
  `test_session_required.py:27` (401 `session_required`). PATCH/DELETE
  herdam a proteção do middleware. **Conforme.**
- **RN-018 (allowlist single-user):** `user_id UUID NOT NULL REFERENCES
  users(id) ON DELETE CASCADE` + índice (`V012__external_sites.sql:10,21`);
  CRUD escopado por usuário (`repository.py`); testes
  `test_update_scoped_by_user`/`test_delete_scoped_by_user`/
  `test_list_returns_user_sites_with_total`. **Conforme.**
- **RN-019 (remoção física sem apagar histórico):** sem FK de
  `schedules`/`schedule_runs` para `external_sites` (comentário normativo
  em `V012__external_sites.sql:4-5`); remoção física no service
  (`Q-T03`); execução posterior falha com `site_not_found` auditado sem
  egress (`test_schedule_external_site_flow.py`); UI avisa o efeito antes
  de remover (`external-sites-view.tsx:152-158`). **Conforme.**
- **Defesa em profundidade no banco:** `CHECK (url LIKE 'https://%')` e
  `CHECK (char_length(name) BETWEEN 1 AND 100)` (`V012__external_sites.sql:11-14`);
  CHECK de provedores estendido de forma coordenada (R-06). **Conforme.**
- **Limites de rede herdados:** rate limit por host com lock, teto de
  resposta 1 MiB com streaming+abort, timeout connect/read, retry limitado
  a 429/5xx (`external.py:455-510`) — caminhos compartilhados entre
  provedores fechados e sites permitidos. **Conforme.**
- **Configuração:** nenhuma variável nova de configuração nesta entrega
  (verificado: `settings.py` sem entradas de sites-permitidos; reuso de
  `HANNA_EXTERNAL_ENABLED` e limites existentes). **Conforme** com o
  plano.

## 7. Conclusão

**Resultado da revisão independente: APROVADO COM RESSALVAS.**

A implementação entrega REQ-022..REQ-027, RN-015..RN-019, RNF-005 e
AC-035..AC-040 conforme a Specification aprovada e o plano validado, com
os controles de segurança verificados independentemente nesta revisão
(normalização estrita, ranges não-`is_global`, redirects nunca seguidos,
bloqueios auditados sem rede, divulgação antes/depois sem corpo, opt-in
duplo, sessão obrigatória, RN-018/RN-019). As ressalvas concentram-se em
uma limitação residual de segurança já documentada no plano (S-01), um
desvio menor de texto normativo (S-02) e higiene de testes pré-existente
(S-03). Nenhuma evidência foi contestada: 314/314 backend, ruff/mypy/eslint/tsc
limpos e e2e da feature 8/8 foram reproduzidos nesta revisão.

**Condições (para decisão humana no gate `codeReview`):**

1. **S-01** — registrar aceite explícito da janela residual de DNS
   rebinding (limitação documentada no plano R-01/§8 e neste relatório) e
   priorizar o pin por transporte (opção (b) de Q-T01) como primeira
   evolução de segurança da feature; **ou** decidir implementar o pin
   antes do gate.
2. **S-02** — registrar o comprimento da resposta (bytes) no payload da
   fase `response` do audit log, ou aceitar conscientemente o desvio do
   texto da RN-017 no gate.
3. **S-03** — corrigir o isolamento de
   `test_schedule_runs_uniqueness_constraint` (teste pré-existente) ou
   registrar aceite explícito da intermitência sob execução seletiva.
4. S-04/S-05 são informativos: sem condição; S-04 é decisão de processo
   documental e S-05 é dívida consciente single-user (precedente R-03 do
   run `agendamentos-tarefas`).

**Itens verificados sem achado:** normalização de URL e recusa de porta
não-default (§6, V-01 fiel ao plano); ranges SSRF incluindo multicast e
metadado de nuvem; redirects nunca seguidos nem repetidos; divulgação
antes/depois sem corpo; bloqueios auditados sem rede; opt-in duplo;
sessão obrigatória em todas as rotas (middleware + teste dedicado);
RN-018 (`user_id NOT NULL` + FK + índice + CRUD escopado + testes);
RN-019 (sem FK, remoção física preserva histórico, UI avisa o efeito);
validação de `site_id` na criação e na edição de agendamentos (422
`invalid_external_config`); enum de provedores coordenado em três camadas
(Python/zod/CHECK); frontend com zod, mensagens por code de erro e
confirmação de remoção; composição no `main.py` e no worker; nenhuma
variável de configuração nova; 314/314 backend, lint/type-check limpos e
e2e da feature reproduzidos nesta revisão.

### Histórico

| Data | Alteração | Autor |
|------|-----------|-------|
| 2026-12-08 | Revisão independente da implementação (Etapa 7): veredito APROVADO COM RESSALVAS; achados S-01..S-05; reproduzidas 314/314 backend, ruff/mypy/eslint/tsc limpos, e2e da feature 8/8 e o achado de ordem encaminhado pela Etapa 6 | SDD Review Agent (revisão independente) |
| 2026-12-09 | Decisões do Product Owner (Tiago Ventura) sobre os achados: **S-01 aceito** (risco residual de rebinding documentado; pin por transporte como primeira evolução de segurança); **S-02 corrigido** (`response_bytes` registrado na fase `response` das divulgações — RN-017); **S-03 corrigido** (teste de unicidade autossuficiente quanto a ordem). S-04/S-05 permanecem informativos | Product Owner (decisão) + agente SDD (correções) |

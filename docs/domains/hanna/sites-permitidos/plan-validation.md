# Plan Validation — HANNA Sites Permitidos para Acesso Externo

> **Domínio:** `hanna` • **Feature:** `sites-permitidos`
>
> **Etapa:** Etapa 3 — Validação do plano (`sdd/core/lifecycle.md`, seção "Etapa 3 — Validação")
>
> **Artefatos comparados:**
>
> - Specification: `docs/domains/hanna/sites-permitidos/specification.md` (aprovada — gate do run, aprovador Tiago Ventura, 2026-12-07; QO-008/009/010 respondidas: URL completa, CoinGecko separado, JSON)
> - Analysis: `docs/domains/hanna/sites-permitidos/analysis.md` (aprovada — mapa de impactos §2, riscos §5, alternativas §6 com recomendação A, questões técnicas §7, estratégia de testes §8)
> - Implementation Plan: `docs/domains/hanna/sites-permitidos/implementation-plan.md` (aprovado — gate `implementationPlan`, aprovador Tiago Ventura, 2026-12-07)
> - Fonte bruta: `docs/domains/hanna/sites-permitidos/sources/requisito-bruto.md`
> - Referências de formato/contexto: `docs/domains/hanna/mvp/specification.md`, `docs/domains/hanna/agendamentos-tarefas/` (spec/analysis/plano/plan-validation/independent-review); código em `app/back` e `app/front` (fatos verificados na seção 3 deste relatório)
>
> **Run SDD:** `docs/plan/sdd-runs/sites-permitidos.json`

---

## Veredito

**APROVADO.**

O plano cobre todos os requisitos (REQ-022 a REQ-027), regras de negócio (RN-015 a RN-019) e o RNF-005 da specification; não implementa funcionalidade extra além do escopo aprovado (premissas P1–P7 corretamente marcadas como premissas técnicas, nenhuma promovida a requisito); não omite regras — inclusive as invariantes do MVP referenciadas (RN-006, RN-007, RN-008, RN-012, RNF-003/RNF-004); considera as alternativas técnicas 6.A–6.C da análise com trade-offs e adota de forma coerente a Alternativa A (recomendada na análise e aprovada pelo PO no gate `analysis`); resolve todas as questões técnicas Q-T01..Q-T08 na seção 2.2; registra riscos, limites e mitigações com responsáveis; é coerente com o estado atual do código (todos os fatos citados foram verificados por inspeção direta nesta etapa — seção 3); e apresenta rastreabilidade crível e completa dos 6 ACs (AC-035..040) para testes. A estratégia SSRF (revalidação pré-GET + `follow_redirects=False` + ranges não-`is_global`) atende RNF-005 de forma realista, com a limitação residual (janela de DNS rebinding) explícita no plano (seção 8, "Limites conhecidos" e R-01).

Achados V-01 a V-04 (severidade baixa/informativa) não impedem a aprovação; nenhum exige bloqueio. A única ambiguidade interna relevante (V-01, normalização de porta) deve ser resolvida na implementação (passo 3 da seção 9 do plano), sem alteração de escopo.

Nenhuma inconsistência crítica foi localizada; não há recomendação de bloqueio.

---

## 1. Checklist dos critérios de validação

### 1.1 Cobertura de todos os requisitos (REQ-022 a REQ-027) — ATENDIDO

| Requisito | Cobertura no plano (evidência) |
|-----------|-------------------------------|
| REQ-022 (cadastro com nome de exibição + URL, `https://` obrigatório) | Plano §4.1 (`POST /external-sites`; `ExternalSiteCreateRequest` com `name` 1–100 e `url`), §3.1 (DDL: `name` CHECK 1–100, `url` CHECK `https://%`), §4.2 (`normalize_url` exige `https://`), §1.2 passo 1. |
| REQ-023 (listar, desativar/reativar e remover) | Plano §4.1 (`GET /external-sites` listagem paginada; `PATCH` com `set_enabled`; `DELETE` físico — Q-T03), §2.1 (decisão de remoção dupla ratificada), §5.1 (view com ações desativar/reativar e remover com confirmação). |
| REQ-024 (recusar 422 cadastro/edição com host privado/loopback/link-local/metadado ou URL não-`https`) | Plano §4.2 (guarda SSRF: `normalize_url` + `assert_public_addresses`; códigos `invalid_url`/`forbidden_host`/`unresolvable_host`), §4.1 (422 no POST e no PATCH; edição de URL revalida — P4), §1.3 (fluxo de erro com mensagem clara), §7.2 (AC-036 cobre cadastro **e** edição). |
| REQ-025 (agendamento configura acesso externo a site permitido; opt-in duplo + divulgação antes/depois) | Plano §4.3 (caminho `provider="site"`; divulgação fases `request`/`response`), §4.4 (enum `"site"` + validação de `site_id` na criação/edição), §1.2 passos 2–3, §2.3 (vínculo `external_config={"site_id"}`). |
| REQ-026 (bloquear auditado, sem rede, acesso a site não permitido/desativado/removido) | Plano §4.3 passos 2–3 (`site_not_found`/`site_disabled` — bloqueio **sem rede**), §1.3, §3.2 (sem FK que impeça remoção; remoção não apaga nada), §7.2 (AC-039). |
| REQ-027 (seção própria na UI com feedback dos erros de validação) | Plano §5.1 (`(shell)/external-sites` + view com exibição dos erros 422 da API), §5.2 (nav item "Sites permitidos"), §7.2 (e2e `sites-manage.spec.ts` inclui cenário de erro 422 exibido). |

### 1.2 Cobertura das regras de negócio (RN-015 a RN-019) — ATENDIDO

| Regra | Cobertura no plano (evidência) |
|-------|-------------------------------|
| RN-015 (somente usuário autenticado gerencia a allowlist) | Plano §4.1 (`dependencies.py` com `get_current_user_id` via `AuthMiddleware`; todas as rotas sob sessão), §1.3 (401 sem autenticação), §7.2 (AC-040 — extensão de `test_session_required.py`). |
| RN-016 (egress só com `HANNA_EXTERNAL_ENABLED=true` **e** site ativo na execução) | Plano §4.3 passo 1 (política antes do lookup; `no_explicit_opt_in`) + passo 3 (`site_disabled` sem rede), §1.2 passo 3, §1.3 (`HANNA_EXTERNAL_ENABLED=false` mantém comportamento vigente). |
| RN-017 (todo acesso em `audit_logs` com host/resultado/bytes, sem corpo) | Plano §4.3 passo 5 (divulgação `site_id` + host/URL normalizada; **sem corpo de resposta**), §2.2 Q-T07 (payload e motivos de bloqueio), §1.1 (`integrations/external.py` alterado). |
| RN-018 (allowlist single-user; entidades com `user_id`) | Plano §3.1/§3.2 (`external_sites.user_id UUID NOT NULL REFERENCES users (id) ON DELETE CASCADE` — padrão V011), §1.1 (RN-014/RN-018 explícitos). |
| RN-019 (remoção/desativação não apaga histórico; execuções futuras deixam de usar) | Plano §2.1 e §3.2 (nenhuma FK `schedules`/`schedule_runs` → `external_sites`; vínculo por `site_id` em JSONB; bloqueio futuro `site_not_found`), §7.2 (AC-039 integra: histórico intacto). |

### 1.3 Invariantes do MVP referenciadas (RN-006, RN-007, RN-008, RN-012, RNF-003/RNF-004) — ATENDIDO

- **RN-006 (single-user; modelo preparado para multiusuário):** plano §3.2 (`user_id` NOT NULL FK desde o início, mesmo padrão de `schedules.user_id` na V011) e premissa P2 (§10, com plano de evolução para multiusuário via `site_resolver` recebendo `user_id`).
- **RN-007 (notificações exclusivamente in-app):** plano §1.4 declara "notificações: inalterados"; nenhuma alteração de canal externo é proposta (nenhum adaptador novo; §6.4 — nenhum evento/endpoint novo além de `/api/v1/external-sites`). Ver nota V-02 (a citação explícita do ID não consta do plano; o comportamento está coberto pela declaração de inalteridade).
- **RN-008 (comando local = operação protegida):** plano §1.4 declara `CommandService` inalterado; a feature não toca o fluxo `comando_local` (nenhum item em §6 altera `CommandService`/approvals).
- **RN-012 (agendamentos criados explicitamente pelo usuário):** plano §7.2 inclui `test_schedule_no_autonomous_creation.py` entre os testes de regressão a manter verdes ("RN-012 não pode regredir com a nova feature"); as alterações em `features/schedules` (§4.4) são apenas enum + validador de config, sem novo ponto de criação.
- **RNF-003 (TLS em trânsito):** plano §4.2 (guarda exige `https://` — `normalize_url` rejeita outros schemes) e §3.1 (`CHECK (url LIKE 'https://%')` como defesa em profundidade); transporte via `https://` (httpx). Cobertura mais explícita que na feature base (onde o achado V-03 do `plan-validation` anterior recomendava exatamente isso).
- **RNF-004 (controle/divulgação de envio externo):** plano mantém integralmente o mecanismo de divulgação `ExternalDataUsed`/`ExternalDataBlocked` (código verificado — seção 3, fato 1) e o estende com `site_id`/host sem corpo (§4.3 passo 5, Q-T07); bloqueios auditados sem rede (§4.3 passos 1–4).

### 1.4 Ausência de funcionalidade extra — ATENDIDO

- Nenhuma questão funcional foi respondida ou criada pelo plano: §10 declara QO-008/009/010 respondidas pelo PO (spec §18) e afirma que o plano "não responde nem cria questões de produto". As decisões do plano são técnicas e estão submetidas aos gates (§10, parágrafo final).
- **Premissas P1..P7 (plano §10):** todas corretamente marcadas como premissas técnicas, nenhuma promovida a requisito (`REQ-###` novo não existe fora da specification):
  - P1 (nenhuma variável nova; limites vigentes reaproveitados) — coerente com analysis §4.2 ("sem novas variáveis obrigatórias previstas") e §4.5 do plano;
  - P2 (ownership garantida na criação do agendamento/cadastro; gateway resolve por `site_id` sem revalidar ownership) — coerente com RN-014/RN-018 single-user, com plano de evolução documentado;
  - P3 (falha de DNS no cadastro → 422 `unresolvable_host`) — decisão técnica registrada com efeito se revista; enfraqueceria REQ-024 se invertida, o plano sinaliza;
  - P4 (edição de URL suportada) — **dentro do escopo aprovado**: REQ-024 cita explicitamente "cadastro/edição"; não é escopo extra;
  - P5 (correção mecânica do cabeçalho da specification — Q-T08) — ver fato 12 da seção 3 e V-04;
  - P6 (premissas P3/P6 da feature base vigentes: falha de fetch não desativa agendamento) — verificadas em `docs/domains/hanna/agendamentos-tarefas/implementation-plan.md` (linhas 630/706) e no docstring de `runner.py`;
  - P7 (`follow_redirects=False` como decisão do plano, mudança futura exige reverificação por hop + teste) — coerente com Q-T02/R-07.
- Itens de UI além do texto literal da spec ("remover com confirmação" — plano §5.1; badge ativo/inativo) são detalhe de UX alinhado a padrões existentes do front, sem nova regra de produto; não configuram promoção a requisito.
- Estados `ativo/inativo` e remoção dupla seguem a delegação explícita da spec (§11 e §16: "decisão técnica na análise/plano"); nada além do exigido por REQ-023/RN-019/REQ-026.

### 1.5 Omissão de regras de negócio — ATENDIDO (nenhuma omissão)

Todas as regras da feature (1.2) e as invariantes do MVP referenciadas (1.3) estão mapeadas. Nenhuma regra da specification ficou sem contrapartida no plano; o único ponto de atenção (menção explícita de RN-007/RN-008) está registrado como achado informativo V-02 — o comportamento (inalteração desses fluxos) está garantido pelas declarações de escopo do plano (§1.4) e pela ausência de arquivos afetados nessas áreas (§6).

### 1.6 Alternativas técnicas e trade-offs (6.A–6.C da Analysis) — ATENDIDO

| Alternativa (Analysis §6) | Avaliação no plano |
|---------------------------|--------------------|
| 6.A Feature própria `external_sites` + gateway resolvendo por `site_id` | Plano §2.1 (tabela): escolhida, com trade-offs (superfície nova, lookup por fetch) e justificativa de conformidade com a spec (§10/§13/§15); recomendação da análise (§6.5) **aprovada pelo PO no gate `analysis`** (histórico da analysis, linha 506) — decisão humana registrada como fato no cabeçalho do plano (linhas 19–22). |
| 6.B URLs direto em `external_config` (sem tabela) | Plano §2.1: descartada com motivo explícito (viola REQ-022/023/027 — spec normativa). Coerente. |
| 6.C Middleware/proxy de egress dedicado | Plano §2.1: descartada no MVP (complexidade injustificada para single-user; spec §3.2) e registrada como evolução futura (§8, R-01). Coerente. |
| 6.4 Remoção soft vs. física (delegação da spec) | Plano §2.1/Q-T03: ambas as operações, sem FK que impeça remoção; racional registrado. Coerente com a sugestão da análise (§6.4). |

A recomendação adotada (A) é coerente com a recomendação consolidada da análise (§6.5) e com as decisões QO-009 (CoinGecko separado) e QO-008 (URL completa) do PO.

### 1.7 Riscos, limites e mitigações com lacunas e responsáveis — ATENDIDO

- Plano §8 cobre os 8 riscos da Analysis §5 (R-01 a R-08) um a um, cada um com mitigação e responsável (Implementation Plan, Product Owner, Implementação, Code review), mais dois riscos adicionais (lookup no banco por fetch; dependência de DNS no cadastro) com responsáveis.
- R-08 (divergência do cabeçalho da specification) marcado como **resolvido** com registro no histórico da spec e no run — verificação na seção 3, fato 12.
- "Limites conhecidos" explícitos (plano §8, parágrafo final): janela residual de DNS rebinding; rate limit por processo (R-04); teto único de 1 MiB (Q-T06); formato JSON-only (QO-010 — decisão do PO); sem autenticação em sites/navegação autônoma/busca na web (spec §3.2). Lacunas alinhadas com a spec e com a análise.
- RNF-005 e segurança: R-01 (rebinding) com mitigação em camadas (revalidação pré-GET, ranges não-`is_global`, `follow_redirects=False` explícito, pin por transporte como evolução futura).

### 1.8 Coerência com o estado atual do código — ATENDIDO (fatos verificados)

Verificação independente por inspeção direta do código nesta etapa (detalhes na seção 3): gateway com registro fechado/opt-in duplo/divulgação antes-depois/rate limit em memória/teto de bytes/retry 429-5xx/somente GET/JSON; ausência de guarda SSRF hoje; `follow_redirects` default `False` no httpx instalado; padrão de migration V0xx + `sqlsplit` com CHECK `IN ('coingecko')`; enums fechados Python/TS; runner já chama `fetch_json(provider, config)`; painel `/schedules` e nav conforme citados; baseline de 234 testes pytest confirmada. Nenhuma divergência entre plano e código.

### 1.9 Questões técnicas Q-T01..Q-T08 resolvidas ou justificadas — ATENDIDO

Plano §2.2 resolve as 8 questões com decisão + justificativa:

| Questão | Resolução no plano | Avaliação |
|---------|--------------------|-----------|
| Q-T01 (RNF-005) | Opção (a): resolução + validação imediatamente antes de cada GET; seam injetável; opção (b) (pin por transporte) como evolução futura condicionada à revisão independente; janela residual registrada em R-01. | Adequada — ver 1.11. |
| Q-T02 (redirects) | Manter `follow_redirects=False`, tornado **explícito** no código; mudança futura exige reverificação por hop + teste (R-07). | Adequada; melhora a baseline (hoje depende do default da lib — verificado). |
| Q-T03 (remoção) | Ambas as operações; sem FK impeditiva; histórico intacto (RN-019). | Adequada; delegação da spec exercida. |
| Q-T04 (unicidade) | Sem unicidade; normalização estrita (host minúsculas; rejeita credenciais/fragmento; porta default removida; path/query preservados). | Adequada, com ambiguidade menor sobre portas não-default — ver V-01. |
| Q-T05 (rate limit) | Manter em memória com limitação registrada (R-04); persistência seria escopo não solicitado. | Adequada. |
| Q-T06 (teto de bytes) | Manter 1 MiB; sem configuração por site; JSON maior → erro auditável + `FALHOU` (P3). | Adequada. |
| Q-T07 (payload de divulgação) | `site_id` + host/URL normalizada + fase/resultado/bytes; nunca corpo; motivos `site_not_found`/`site_disabled`/`ssrf_blocked`. | Adequada; atende RN-017. |
| Q-T08 (cabeçalho da spec) | Correção mecânica adotada e aplicada, com registro no histórico da spec; aprovação funcional permanece a do run. | Adequada; verificada na seção 3, fato 12 (nota V-04 sobre atribuição no histórico). |

### 1.10 Rastreabilidade AC-035..040 → testes (6/6) — ATENDIDO

Plano §7.2 mapeia cada AC a testes nomeados com tipo (unit/integração/e2e), espelhando a estratégia da Analysis §8:

- **AC-035** (cadastro persiste e lista; UI e API): `test_external_sites_service.py` + `test_external_sites_api.py` (testcontainer) + `test_migrations.py` (V012) + e2e `sites-manage.spec.ts`. Crível: cada teste valida exatamente o comportamento do AC.
- **AC-036** (`http://`/IP privado → 422): `test_ssrf_guard.py` (ranges com resolução mockada: `127.0.0.1`, `10.x`, `192.168.x`, `169.254.169.254`, `::1`, `fc00::/1`) + API (cadastro e edição) + e2e de erro exibido.
- **AC-037** (egress só com opt-in + site ativo): casos `site` em `test_external_gateway_fetch.py` (bloqueio **sem nenhuma chamada de rede**) + `test_schedule_external_site_flow.py`.
- **AC-038** (divulgação antes/depois; histórico reflete): ordem das fases (padrão do teste vigente `test_external_gateway_fetch.py:112-147`) + payload sem corpo + execução com `result` refletindo o fetch.
- **AC-039** (site desativado/removido bloqueia sem afetar histórico): bloqueios `site_disabled`/`site_not_found` sem rede + fluxo com histórico intacto + e2e.
- **AC-040** (401 sem autenticação): todas as quatro rotas via extensão de `test_session_required.py`.

A declaração "6/6 AC cobertos, nenhum teste fora do escopo" (§7.2) é crível. Regressões declaradas: `test_external_gateway_fetch.py` (casos CoinGecko), `test_schedules_api.py`, `test_schedule_runs_flow.py`, `test_schedule_no_autonomous_creation.py`. Baseline verificada nesta etapa: **234 testes coletados** (seção 3, fato 11), compatível com a afirmação do plano §0.

### 1.11 Avaliação específica: estratégia SSRF vs. RNF-005 — ATENDE, COM LIMITAÇÃO JÁ EXPLÍCITA

RNF-005 (spec §7) exige: bloqueio considerar o IP **resolvido no momento da requisição** e "revalidação no connect **quando viável** no cliente HTTP adotado". Avaliação:

1. **Revalidação no momento da requisição:** o plano §4.3 passo 4 impõe `normalize_url` + revalidação SSRF do IP resolvido imediatamente antes de cada GET, com bloqueio auditado `ssrf_blocked` sem rede. Isso satisfaz o primeiro mandamento.
2. **"Quando viável":** verificado que o httpx instalado não expõe pin de IP nativo sem transporte customizado (fato da Analysis §3.1/§4.4; sem código de resolução hoje — grep sem ocorrências). A opção escolhida (revalidação pré-GET) é a leitura mais fiel de "quando viável"; o pin por transporte fica registrado como evolução futura condicionada à revisão independente (Q-T01). Adequado.
3. **Ranges:** `assert_public_addresses` recusa qualquer endereço não `is_global` (`ipaddress`), o que cobre de forma mais estrita e simples que enumerar `is_private`/`is_loopback`/`is_link_local`/`is_reserved`/`is_multicast` — inclui o metadado de nuvem `169.254.169.254` (link-local), IPv6 unic-local e resolução vazia. Cobertura adequada.
4. **Redirects:** `follow_redirects=False` (agora explícito) elimina a classe "redirect para alvo privado" sem código novo — coerente com Q-T02/R-07.
5. **Limitação que precisa (e já está) explícita:** existe uma **janela residual de DNS rebinding** entre a resolução validada na revalidação pré-GET e o connect efetivo (o httpx resolve o hostname novamente no connect; o seam de resolução do guarda e o resolvedor do httpx podem divergir). O plano registra essa limitação de forma explícita em dois pontos: R-01 (mitigação em camadas + evolução futura de pin) e "Limites conhecidos" item (1) da seção 8. **A limitação está explícita; nenhuma nova explicitação é necessária.** Recomendação não bloqueante (V-03): manter essa nota visível para a revisão independente (Etapa 7), que é a instância indicada na própria Q-T01 para exigir o pin se achar necessário.

Conclusão: a estratégia atende RNF-005 de forma realista dentro das restrições do cliente HTTP adotado, e a limitação residual está corretamente declarada.

---

## 2. Achados

| ID | Severidade | Achado | Recomendação |
|----|-----------|--------|--------------|
| V-01 | Baixa | **Ambiguidade na normalização de porta (Q-T04 vs. §4.2).** O Q-T04 (plano §2.2) define "porta default (`443`) removida na forma normalizada; path/query preservados como informados", mas §4.2 diz que `normalize_url` "rejeita credenciais (`user:pass@`), fragmento **e porta não default** na forma normalizada". As duas leituras divergem: rejeitar toda porta não-default (ex. `https://exemplo.com:8443`) é mais restritivo do que a specification exige (a spec impõe apenas `https://` — REQ-022/REQ-024; QO-008 fixou "URL completa", sem política de portas). | Resolver no passo 3 da seção 9 (guarda SSRF): recomenda-se **preservar** portas não-default na URL normalizada (a spec não as veda) e rejeitar apenas credenciais/fragmento/scheme não-`https`; se a leitura estrita for preferida, registrá-la explicitamente como decisão do plano no gate/implementação, com teste correspondente. Não bloqueia a aprovação: nenhuma das leituras viola requisito aprovado, mas a implementação não deve decidir por omissão. |
| V-02 | Informativa | **RN-007/RN-008 não citados por ID no plano.** O plano declara "notificações" e "`CommandService`" inalterados (§1.4) e não propõe nenhum arquivo nessas áreas (§6), o que garante as invariantes, mas os IDs RN-007 (notificações in-app) e RN-008 (comando protegido) não aparecem explicitamente. | Não exige alteração do plano; na implementação, os marcadores `SDD:` devem cobrir os IDs que o código toca, e a Etapa 6 (rastreabilidade) deve registrar RN-007/RN-008 como "não aplicáveis/inalterados" com justificativa. |
| V-03 | Informativa | **Janela residual de DNS rebinding.** A revalidação pré-GET não elimina a janela entre a resolução validada e o connect (httpx resolve novamente). O plano já declara a limitação (R-01; "Limites conhecidos" item 1) e registra o pin por transporte como evolução futura condicionada à revisão independente. | Manter a limitação visível para a Etapa 7 (revisão independente), que é a instância marcada na Q-T01 para exigir a opção (b) se julgar necessária. Nenhuma ação adicional na implementação. |
| V-04 | Informativa | **Atribuição no histórico da specification (Q-T08).** A correção mecânica do cabeçalho foi aplicada (verificado — fato 12) e o histórico da spec (linha 228) atribui a entrada a "SDD Implementation Agent", embora a implementação (`implementation`) ainda esteja `not_started` e o próprio plano afirme que a correção foi "aplicada nesta etapa" (planejamento). Substantivamente correto (nenhum requisito alterado; aprovação permanece a do run), mas a autoria documental está imprecisa. | Registrar no gate `planValidation` (ou no histórico do run) a correção da atribuição se o aprovador assim desejar; não afeta conteúdo nem gate. |

---

## 3. Verificação independente dos fatos do estado atual (usada pelo plano)

Fatos conferidos por inspeção direta do código nesta etapa de validação:

1. **Gateway com registro fechado + bloqueio antes da rede:** `app/back/src/hanna/integrations/external.py:177-192` — `fetch_json` busca o `ProviderSpec` no registro fechado; se ausente **ou** política desligada, audita `ExternalDataBlocked` (`unknown_provider`/`no_explicit_opt_in`, linha 180) e levanta `ExternalTransmissionBlockedError` (linha 192) sem rede. Confirma Analysis §3.1 e a base do caminho `site` proposto (plano §4.3).
2. **Divulgação antes/depois + evento:** `external.py:194-210` (fase `request` antes do GET) e `external.py:217-231` (fase `response` depois); `EXTERNAL_USED_EVENT` (linha 38) e ações de auditoria (linhas 41-42). Confirma RN-017/AC-038 e o plano §4.3 passo 5.
3. **Limites vigentes:** rate limit por host em memória (`external.py:119` + `244-251`); teto de bytes com streaming + abort (`external.py:55` = 1 MiB e `266-272`); timeouts (`settings.py` — `external_timeout_seconds`/`external_connect_timeout_seconds`); retry restrito a `{429, 500, 502, 503, 504}` (`external.py:45`); somente GET + JSON obrigatório (`_fetch_with_limits`, `external.py:234-283`). Confirma plano §4.3 passo 6 e Q-T05/Q-T06.
4. **Transporte injetável:** `httpx.AsyncClient(timeout=timeout, transport=self._transport)` — `external.py:253-254`. Confirma a seam citada na Q-T01.
5. **`follow_redirects` default `False`:** `app/back/.venv/lib/python3.13/site-packages/httpx/_client.py:197` (`follow_redirects: bool = False`); nenhum call-site do projeto passa `follow_redirects` (grep em `app/back/src` e `app/front/src` sem ocorrências). Confirma Analysis §3.1 e a decisão Q-T02 (tornar explícito é melhoria, não mudança de comportamento).
6. **Ausência de guarda SSRF hoje:** não há código de resolução/verificação de IP em `app/back/src` (confirmado pela análise; inspeção de `integrations/` não localiza `getaddrinfo`/`ipaddress`). Confirma que RNF-005 é obrigação nova (plano §4.2 cria `integrations/ssrf.py`).
7. **Registro fechado de provedores + `https://` (V-03):** `app/back/src/hanna/integrations/providers/__init__.py` — `ProviderSpec.__post_init__` exige `scheme == "https"` (mensagem cita V-03). CoinGecko é o único provedor registrado. Confirma QO-009 (caminho vigente preservado).
8. **Migrations V0xx + `sqlsplit` + CHECK atual:** `app/back/src/hanna/migrations/versions/sql/V011__schedules.sql:15-17` — `external_provider CHECK (external_provider IN ('coingecko'))` + `external_config JSONB`; wrapper `v011_V011.py:15-24` executa statement a statement via `split_sql_statements` e `downgrade` levanta `NotImplementedError` (forward-only). Padrões citados no plano §3.1 confirmados; a extensão do CHECK para `('coingecko', 'site')` é aditiva e compatível.
9. **Schedules (backend/front):** `dto/models.py:16` — `ExternalProviderName = Literal["coingecko"]`; `repository.py:36` — `EXTERNAL_PROVIDERS = frozenset({"coingecko"})` (validado na linha 392); `service.py:229/288/334` — `_validate_external_config` na criação e edição; `runner.py` — `_fetch_external` com short-circuit sem `external_provider` e chamada `gateway.fetch_json(provider, config)`. Front: `schedules.api.ts` — `externalProviderSchema = z.enum(["coingecko"])`; `schedules-view.tsx` — select "Acesso externo" com opções fixas "Nenhum (padrão)"/"CoinGecko"; `nav-items.ts` — item "Agendamentos" presente. Confirma o mapa de impactos §2 e as alterações coordenadas propostas (plano §4.4/§5.2, R-06).
10. **Composição:** `main.py` (gateway da API com `ExternalDataPolicy(enabled=settings.external_enabled)` e providers) e `worker/__main__.py` (gateway de fetch do worker) instanciam gateways separados — confirma Q-T05 (estado por processo) e o ponto de adaptação do `site_resolver` (plano §4.3/§6.2).
11. **Baseline de testes:** `pytest --collect-only -q` em `app/back` coleta **exatamente 234 testes** — confirma a afirmação do plano §0/§9 passo 9. Testes de referência citados existem: `tests/unit/test_external_gateway_fetch.py`, `tests/integration/test_session_required.py`, `tests/integration/test_migrations.py` (`EXPECTED_TABLES` nas linhas 12/46).
12. **Q-T08/R-08 (cabeçalho da spec):** a specification agora declara "Status: aprovada (gate `specification` do run, aprovador Tiago Ventura, 2026-12-07)" (linha 6) e o histórico (linha 228) registra a correção mecânica como sincronizada com a aprovação já existente no run, sem alteração de requisitos. Coerente com o run (`specification.approved`, evidência e aprovador registrados). Nota de atribuição no achado V-04.

Nenhuma divergência entre plano/analysis e código foi localizada.

---

## 4. Conclusões

1. O plano é aderente à specification aprovada: REQ-022..027, RN-015..019, RNF-005 e AC-035..040 estão cobertos (1.1, 1.2, 1.10), sem funcionalidade extra (1.4) e sem regra omitida (1.5).
2. As decisões humanas prévias (Alternativa A no gate `analysis`; QO-008/009/010; gate `implementationPlan` aprovado por Tiago Ventura em 2026-12-07) são respeitadas e corretamente referenciadas; as questões técnicas Q-T01..Q-T08 estão resolvidas com justificativas verificáveis (1.6, 1.9).
3. A estratégia SSRF atende RNF-005 de forma realista; a única limitação material (janela de rebinding pré-connect) está explícita no plano e encaminha a evolução (pin por transporte) para a revisão independente (1.11, V-03).
4. Todos os fatos do estado atual citados pela análise e pelo plano foram verificados por inspeção direta (seção 3), incluindo a baseline de 234 testes.
5. Achados: 1 baixa (V-01, ambiguidade de porta na normalização — resolver na implementação sem mudança de escopo) e 3 informativos (V-02/V-03/V-04). Nenhum implica bloqueio.

**Veredito final: APROVADO.** A implementação só inicia após `planValidation.approved` no run (confirmação humana; este relatório não a registra).

---

## Histórico

| Data | Alteração | Autor |
|------|-----------|-------|
| 2026-12-07 | Validação do Implementation Plan (Etapa 3) contra a specification e o mapa de impactos da análise; verificação independente de fatos em código (gateway, migrations, schedules, front, baseline de testes); veredito APROVADO com achados V-01 (baixa) a V-04 (informativa). | SDD Plan Validation Agent |
| 2026-12-07 | Gate `planValidation` aprovado pelo Product Owner (Tiago Ventura) com aprovação explícita na conversa ("aprovo o plano" — referente à validação pendente na conversa); achados V-01..V-04 encaminhados às etapas seguintes sem bloqueio. | Tiago Ventura |

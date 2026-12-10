# Plan Validation — Sites permitidos com conteúdo livre (interpretação pelo agente local)

> **Domínio:** `hanna` • **Feature:** `sites-conteudo-livre`
>
> **Etapa:** Etapa 3 — Validação do plano (`sdd/core/lifecycle.md`, seção "Etapa 3 — Validação")
>
> **Artefatos comparados:**
>
> - Specification: `docs/domains/hanna/sites-conteudo-livre/specification.md` (aprovada — gate `specification` do run, aprovador Tiago Ventura, 2026-12-09; REQ-036..039, RN-020/021, AC-052..055; QO-015/QO-016 com propostas adotadas como default)
> - Analysis: `docs/domains/hanna/sites-conteudo-livre/analysis.md` (aprovada — estado atual verificado §1, Alternativa A recomendada §2, segurança §3, riscos §4)
> - Implementation Plan: `docs/domains/hanna/sites-conteudo-livre/implementation-plan.md` (aprovado — gate `implementationPlan`, aprovador Tiago Ventura, 2026-12-09; 4 passos)
> - Origem da demanda: `docs/domains/hanna/sites-conteudo-livre/background.md` (teste manual 2026-12-09; decisão do PO registrada)
> - Feature base: `docs/domains/hanna/sites-permitidos/` (REQ-022..027, RN-015..019; `independent-review.md` S-02 corrigido — `response_bytes`)
> - Código: `app/back/src/hanna/integrations/external.py`, `app/back/src/hanna/features/schedules/runner.py`, `app/back/src/hanna/features/external_sites/`, `app/back/src/hanna/inference/client.py`; testes em `app/back/tests/`
>
> **Run SDD:** `docs/plan/sdd-runs/sites-conteudo-livre.json`

---

## Veredito

**APROVADO COM RESSALVAS.**

O plano (Alternativa A) cobre integralmente a specification aprovada: REQ-036..039, RN-020/021 e AC-052..055 têm contrapartida concreta nos 4 passos; não há funcionalidade extra além do escopo (o §3 do plano espelha o §6 da spec); as premissas de código foram todas verificadas por inspeção direta nesta etapa e estão corretas (seção 3); os controles vigentes de RN-020 permanecem fora da área alterada (seção 4.3); os riscos de regressão JSON estão mapeados e endereçados por teste (seção 4.4); e a mitigação de prompt injection é proporcional à arquitetura, com o risco residual registrado na própria spec (seção 4.5).

Ressalvas (não bloqueiam o gate, mas devem ser resolvidas na implementação, sem mudança de escopo):

1. **V-01** — a leitura combinada AC-053 × REQ-038 precisa ficar explícita na matriz de testes: AC-053 (truncamento com flag) aplica-se ao **modo texto**; no modo JSON o teto acima permanece erro, conforme o último parágrafo de REQ-038.
2. **V-06** — a estratégia de testes do passo 4 não enumera explicitamente três casos da spec: `text/plain` (REQ-037), sufixo `+json` (REQ-036) e content-type ausente/vazio (deve cair em modo texto). Devem ser adicionados aos testes do passo 2.

Os demais achados (V-02..V-05) são orientações de implementação/informativos. Nenhuma inconsistência crítica foi localizada; não há recomendação de bloqueio. A implementação só inicia após `planValidation.approved` no run (confirmação humana; este relatório não a registra).

---

## 1. Cobertura de requisitos, regras e critérios de aceitação (item 1 da solicitação)

### 1.1 REQ-036..039 — ATENDIDO

| Requisito | Cobertura no plano (evidência) |
|-----------|-------------------------------|
| REQ-036 (conteúdo livre no caminho `site`; modo detectado por content-type; `+json` permanece JSON; registro fechado mantêm JSON; sem migração) | Passo 2: `_fetch_with_limits(..., expect: "json" \| "auto")` com "content-type decide; JSON → parse atual; caso contrário, modo texto"; call site do registro fechado mantém `expect="json"` (AC-054). A detecção por content-type com sufixo `+json` está no passo 2 e na análise §2A. Sem migração: nenhuma mudança de API/config é proposta (nenhum item em §1 além do backend interno; §3 confirma fora de escopo). |
| REQ-037 (extração de texto: `text/plain` normalizado; `text/html` texto visível sem dependência nova; injeção com delimitadores) | Passo 1: `extract_visible_text` (comentários, `script`/`style`, tags, `html.unescape`, normalização de espaços/linhas; sem dependência nova — QO-016); Passo 3: injeção entre delimitadores. |
| REQ-038 (teto 1 MiB mantido; truncamento auditado no modo texto; 24k chars no prompt; flags aditivos `mode`/`truncated`; JSON mantém erro de teto) | Passo 2: corpo acima do teto truncado no teto com flag; `MAX_PROMPT_CONTENT_CHARS = 24_000` com flag; divulgação da fase `response` ganha `mode`/`truncated` aditivos sem corpo; `"json"` mantém o comportamento atual. |
| REQ-039 (conteúdo externo é dado, nunca instrução; nenhuma ação adicional; risco residual registrado) | Passo 3: delimitadores + system message de dados-somente; o runner continua apenas inferência local + resumo (nenhum caminho de execução/ação novo — verificado: `runner._execute` só chama `InferenceClient`; `comando_local` permanece default-deny, código verificado); risco residual já registrado na spec (REQ-039, último parágrafo) e na análise §3. |

### 1.2 RN-020/RN-021 — ATENDIDO

- **RN-020:** ver seção 4.3 abaixo — os controles estão fora da área alterada e o plano não propõe qualquer mudança neles.
- **RN-021 (interpretação exclusivamente local):** verificada a base de código — `InferenceClient` exige `base_url` loopback (`validate_loopback_url`, `inference/client.py:66-89`) e o runner usa apenas esse cliente; o plano não introduz nenhum outro destino. O plano marca RN-020/021 nos marcadores `SDD:` do passo 2. O audit continua sem corpo (passo 2, "sem corpo (RN-017/S-02)").

### 1.3 AC-052..055 → testes (4/4) — ATENDIDO, COM RESSALVA V-06

| AC | Teste proposto no plano (passo 4 / §2) | Avaliação |
|----|----------------------------------------|-----------|
| AC-052 (site `text/html` → modo `text`, resumo do texto extraído, execução `CONCLUIDA`) | Integration gateway: site `text/html` → modo `text` com extração; integration runner: fluxo com conteúdo extraído | Crível; a execução `CONCLUIDA` de ponta a ponta fica coberta pela integração com o runner e pelo teste manual (§2 do plano) |
| AC-053 (corpo > 1 MiB ou > limite de chars → truncado com `truncated: true`, execução não falha por tamanho) | Integration gateway: corpo > 1 MiB → truncado com `truncated: true` e execução sem falha; corte de 24k chars com flag | Crível, com a ressalva V-01 (escopo do AC quanto ao caminho JSON) |
| AC-054 (provedor JSON do registro fechado ou site `application/json` → comportamento idêntico) | Integration gateway: site JSON → regressão idêntica; "registro fechado JSON-only preservado" | Crível |
| AC-055 (conteúdo adverso não altera instrução; teste com prompt delimitado + instrução de sistema) | Integration runner: prompt delimitado + system de dados-somente; conteúdo adverso não altera mensagem de sistema | Crível quanto à estrutura do prompt; ver 4.5 (limite do teste com inferência stub) |

Lacunas de enumeração (V-06): `text/plain` (REQ-037), `+json` (REQ-036) e content-type ausente não aparecem como casos nomeados no passo 4. São pequenos e devem ser incluídos na matriz de testes do passo 2 (mesmo arquivo/suite, sem mudança de escopo).

### 1.4 Ausência de funcionalidade extra — ATENDIDO

- O §3 do plano ("Fora do escopo") espelha o §6 da spec um a um (registro fechado JSON-only, front, navegação multipágina, opt-in, novos providers).
- Nenhum requisito novo foi promovido a decisão de produto: QO-015 (24k chars) e QO-016 (sem dependência nova) são propostas da spec aprovada adotadas como default pela análise §5 — decisões documentadas, não novas regras.
- Nenhuma mudança de API, banco, entidade, endpoint ou DTO é proposta (apenas `web_text.py` novo + alterações internas em `external.py`/`runner.py`) — coerente com "sem migração" de REQ-036.

---

## 2. Premissas de código (item 2 da solicitação) — TODAS CORRETAS

Verificação por inspeção direta nesta etapa (detalhes na seção 3): a estrutura de `_fetch_with_limits` (teto estrito via streaming + `json.loads` obrigatório com erro "resposta não é JSON"), os dois call sites (registro fechado em `external.py:288`; caminho `site` em `external.py:435`), a divulgação `_fetch_site` com fases `request`/`response` sem corpo, e o runner (injeção `json.dumps` no prompt com prefixo fixo; system message atual sem instrução anti-injeção). Nenhuma divergência entre premissas da análise/plano e o código.

---

## 3. Verificação independente dos fatos do estado atual

Fatos conferidos por inspeção direta do código nesta etapa:

1. **`_fetch_with_limits` (`external.py:467-530`):** stream do corpo em chunks de 64 KiB; `len(body) > limits.max_response_bytes` levanta `_NonRetryableFetchError("resposta acima do teto configurado")` (não recuperável, sem retry — linha 516-519); `json.loads` obrigatório com `ExternalFetchError("resposta não é JSON")` (linhas 520-523); retorna `(payload, response_bytes)` (linha 521). Rate limit por host em memória com lock (linhas 483-490), `follow_redirects=False` explícito (linha 498), retry apenas em `{429, 500, 502, 503, 504}` (linhas 505-507, 62), 3xx nunca seguido (linhas 508-512), timeout configurável (linhas 480-482). Confirma Analysis §1 e a base do passo 2.
2. **Call site do registro fechado (`external.py:288-290`):** `payload, response_bytes = await self._fetch_with_limits(url, query, provider=provider)` após divulgação `phase=request` (linhas 269-284) e antes da divulgação `phase=response` com `response_bytes` (linhas 294-315). Confirma que a alteração do retorno (para 4-tupla) exige ajuste deste call site — o plano prevê (`expect="json"`, ignora campos novos).
3. **`_fetch_site` (`external.py:339-465`):** ordem defensiva completa — `site_id` inválido/ausente → `site_not_found`; lookup → `site_not_found`; desativado → `site_disabled`; revalidação SSRF (`normalize_url` + `assert_public_addresses` com resolver injetável) imediatamente antes do GET → `ssrf_blocked`; divulgação `request` antes e `response` (`response_bytes`) depois, sempre sem corpo. Confirma RN-020 e o plano (passo 2 altera apenas a linha 435 e a divulgação de resposta).
4. **Runner (`runner.py:119-160`):** `_fetch_external` curto-circuita sem `external_provider`; `_fetch_json` chamado com `(provider, config)` (linhas 127-129); `_execute` injeta `json.dumps(external_data, ensure_ascii=False)` com prefixo fixo "Dados externos consultados (somente-leitura)" (linhas 145-149); system message atual genérica ("Você é a HANNA executando uma rotina agendada…", linhas 150-157) sem instrução anti-injeção; `comando_local` permanece default-deny (linhas 134-142). Confirma Analysis §1 e os passos 3.
5. **Inferência local (RN-021):** `InferenceClient.validate_loopback_url` (linhas 66-89) rejeita qualquer `base_url` fora de loopback; o runner só usa `InferenceClient`. Confirma que "interpretação exclusivamente local" tem base de código.
6. **Controles de opt-in/default-deny:** política `HANNA_EXTERNAL_ENABLED` verificada antes de qualquer lookup (`external.py:242-247`); provedor desconhecido bloqueado sem rede (`external.py:255-264`); apenas GET (`client.stream("GET", ...)`). Confirma RN-020.
7. **S-02 (referência da spec/plano):** `response_bytes` já registrado na fase `response` das duas divulgações (`external.py:302`, `451`) — decisão S-02 do `sites-permitidos/independent-review.md` registrada como corrigida em 2026-12-09. Confirma a premissa do plano de que `mode`/`truncated` são aditivos sobre o shape atual.
8. **Testes existentes:** `tests/unit/test_external_gateway_fetch.py` (469 linhas; casos de opt-in, limites, teto de bytes, allowlist com divulgação sem corpo e redirect não seguido) e `tests/integration/test_schedule_external_site_flow.py` (447 linhas; validação de `site_id` na API + fluxo de execução com gateway real e transporte/DNS mockados) existem e cobrem a baseline que não pode regredir. Baseline atual: **316 testes coletados** (`pytest --collect-only -q`).
9. **Consumidores do retorno do gateway:** o único consumidor de `fetch_json` no fluxo de execução é o runner (`runner.py:127`); o corpo da resposta não é persistido em banco (o `result` da execução guarda apenas `summary`/`external_used`; o audit guarda `response_bytes`) — a mudança para "payload pode ser texto" não exige migração nem altera a postura RN-017.

---

## 4. Avaliação por dimensão

### 4.1 Cobertura da specification — ATENDIDO (seção 1)

### 4.2 Premissas de código — ATENDIDO (seção 3)

### 4.3 RN-020 — controles vigentes preservados — ATENDIDO

Cada controle verificado no código permanece fora da área que o plano altera:

| Controle | Onde vive | O plano toca? |
|----------|-----------|---------------|
| Opt-in duplo (política + provider do agendamento) | `fetch_json` passos 1-3 (`external.py:242-264`) | Não |
| GET-only + `https://` obrigatório | `client.stream("GET", ...)`, `ProviderSpec`/`normalize_url` | Não |
| SSRF guard com revalidação pré-GET | `_fetch_site` (`external.py:389-407`) | Não |
| Rate limit por host | `_fetch_with_limits` (linhas 483-490) | Não (altera apenas parse/truncamento após o download) |
| `follow_redirects=False` | linha 498 | Não |
| Default-deny (sem opt-in/provedor fora do registro) | `_block` sem rede | Não |
| Teto de bytes de rede | linhas 513-519 | Sim, **somente no caminho `site` em modo texto** (truncar em vez de erro) — exatamente o que REQ-038 exige; o teto em si (1 MiB) permanece |
| Divulgação sem corpo (RN-017) | fases request/response | Não — flags `mode`/`truncated` são aditivos; corpo nunca entra |

Conclusão: "o conteúdo livre só amplia o que é aceito após todas as travas existentes" (RN-020) é satisfeito pelo desenho.

### 4.4 Risco de regressão JSON — ATENDIDO

- Registro fechado: call site mantém `expect="json"` — teto estrito + `json.loads` + erro "resposta não é JSON" inalterados (plano passo 2; AC-054 com teste dedicado no passo 4).
- Site `application/json`: no modo `"auto"`, JSON mantém o parse atual — idêntico (REQ-036); teste dedicado (AC-054).
- Runner: JSON continua via `json.dumps` no prompt (passo 3, "regressão").
- Risco residual identificado: a assinatura de `_fetch_with_limits` muda (2 call sites + retorno 2-tupla → 4-tupla). Mitigação suficiente: ambos os call sites são do mesmo arquivo e o plano os cobre explicitamente. Ver V-03 (como o runner distingue texto de JSON — detalhe de implementação, baixo risco).
- Risco adicional: um site JSON que retorna um escalar string (`"..."`) ficaria ambíguo na detecção por tipo no runner — coberto por V-03; comportamento inofensivo de qualquer forma.

### 4.5 Segurança — prompt injection (REQ-039/AC-055) — ATENDE, COM RISCO RESIDUAL JÁ REGISTRADO

Avaliação da mitigação na arquitetura:

1. **Superfície de impacto:** o caminho de execução com conteúdo externo não tem ferramentas nem execução de código — o runner faz apenas GET único + inferência local + resumo; `comando_local` permanece default-deny (código verificado, fato 4). Não há canal pelo qual uma instrução maliciosa no conteúdo dispare ação; o pior caso é um resumo enganoso.
2. **Delimitadores + system instruction:** mitigação padrão e proporcional para essa superfície; reforçada pelo limite de 24k chars (acota a superfície de ataque, análise §3).
3. **Risco residual:** não-determinismo de LLM induzido a resumo enganoso — já registrado na spec (REQ-039, último parágrafo: "sem garantia absoluta") e na análise §3, com evolução futura (filtro de resumo) fora de escopo. Aceite do risco residual registrado conforme a spec.
4. **Limite do teste AC-055 (informativo):** com `InferenceClient` stub, o teste valida a **estrutura** do prompt (delimitadores + system de dados-somente + conteúdo adverso isolado), não o comportamento do modelo. A spec já prevê "validação pelo teste e revisão" — a revisão independente (Etapa 7) é a instância adequada para revisar a formulação do prompt; o teste manual (dólar) cobre o caminho real. Sem ação bloqueante.

Nota de implementação (V-02): o conteúdo adverso pode conter a própria string do delimitador; o plano deve fixar a formulação (por exemplo, delimitador único por execução ou nota de risco residual cobrindo colisão) — o risco já está coberto pelo registro da spec, mas a escolha não deve ser omissa.

### 4.6 Truncamento — coerência rede/prompt — ATENDE, COM PONTOS A FIXAR (V-01, V-02)

- Arquitetura coerente: teto de bytes na rede (1 MiB, mantido) + corte de 24k chars **no gateway após a extração** (análise §2A) — decisão correta, pois mantém o flag `truncated` da divulgação cobrindo **ambos** os pontos de truncamento (exigência de AC-053) sem vazar informação para o runner.
- Flags `mode`/`truncated` aditivos na divulgação, sem corpo: coerente com RN-017/S-02 e com o shape atual verificado (fato 7).
- Pontos a fixar na implementação (não bloqueiam):
  - **Semântica de `response_bytes` com truncamento:** plano não diz se registra o comprimento recebido antes do abort ou o truncado. Recomendação: bytes efetivamente recebidos até o abort (o que evidencia o excesso), com `truncated: true`.
  - **Fronteira UTF-8:** truncar no teto pode cortar multibyte/entidade pela metade; o decode deve usar tratamento de erro explícito (`errors="replace"`/`"ignore"`) — comportamento deve ter teste.
  - **Escopo do AC-053 vs. REQ-038:** ver V-01.

### 4.7 Qualidade/abrangência dos testes propostos (item 7) — ATENDE, COM LACUNAS MENORES (V-06)

Forças: unit isolado do extrator (script/style/tags/entidades/espaços); integração de gateway com transporte mockado cobrindo os 4 ACs e a divulgação; integração de runner para a estrutura anti-injeção; regressão do registro fechado; validação completa (pytest + ruff + mypy) + teste manual de ponta a ponta.

Lacunas a preencher no passo 2 (mesma suíte, baixo custo):

1. `text/plain` com normalização de quebras (REQ-037) — hoje só o extrator HTML é testado unitariamente;
2. content-type `application/vnd.api+json` (sufixo `+json`) → modo JSON (REQ-036);
3. content-type ausente/vazio/`text/*` genérico → modo texto (decisão natural da spec: "qualquer outro entra em modo texto");
4. truncamento exatamente no teto (fronteira `==` vs `>` do limite atual, linha 516) — garante que o gatilho de `truncated` não regride o comportamento estrito do caminho JSON.

Regressões a manter verdes (já existem, fatos 8): `test_external_gateway_fetch.py`, `test_schedule_external_site_flow.py`, `test_external_sites_api.py`, suíte completa.

### 4.8 Suficiência da validação proposta (item 8) — ATENDE

Suíte completa pytest + ruff + mypy + sanidade de front (sem mudança de UI) + rebuild Docker + teste manual do cenário real (dólar/página HTML com resumo local, evidência na testing-evidence). Cobre unit, integração, regressão e o critério de qualidade de extração que a análise §4 aponta como limitação do parsing padrão. Suficiente para o plano; o teste manual é a evidência correta para QO-016 (qualidade de extração em página real).

---

## 5. Achados

| ID | Severidade | Achado | Recomendação |
|----|-----------|--------|--------------|
| V-01 | Baixa | **Escopo de AC-053 vs. REQ-038 no caminho JSON.** AC-053 diz "corpo maior que 1 MiB → truncado com `truncated: true`, execução não falha por tamanho"; REQ-038 (último parágrafo) diz que no modo JSON exceder o teto permanece erro explícito. A leitura combinada correta é: AC-053 vale para o modo texto; JSON acima do teto continua erro (sem regressão). O passo 4 do plano não explicita o content-type do teste de AC-053. | Fixar na matriz de testes do passo 2: teste de truncamento com content-type de texto; e manter/criar teste de que site JSON acima do teto **falha** (regressão do comportamento vigente). Não exige mudança de escopo. |
| V-02 | Baixa | **Semânticas de truncamento a fixar na implementação:** (a) `response_bytes` com truncamento (recebido antes do abort vs. truncado); (b) fronteira UTF-8/entidade no corte no teto (decode com `errors=` explícito); (c) colisão de delimitador (conteúdo hostil contendo a string do delimitador). | Na implementação: `response_bytes` = bytes recebidos até o abort; decode tolerante com teste na fronteira; formulação do delimitador decisão explícita (risco de colisão coberto pelo registro de risco residual da spec). |
| V-03 | Informativa | **Como o runner distingue texto de JSON.** O plano injeta "JSON via `json.dumps` (regressão) e texto direto", mas `fetch_json` retorna o payload parseado — a distinção fica implícita (tipagem: `str` = texto). Edge: payload JSON que é escalar string. | Decidir na implementação: `isinstance(payload, str)` (suficiente no caminho atual) ou propagação explícita do `mode`; comportamento inofensivo em qualquer leitura. |
| V-04 | Informativa | **Cabeçalho da specification desatualizado.** O arquivo declara "Status: rascunho para aprovação do Product Owner", mas o run registra o gate `specification` como `approved` (Tiago Ventura, 2026-12-09). Mesmo padrão do achado V-04 do `sites-permitidos/plan-validation.md`. | Correção mecânica do cabeçalho ("aprovada") com registro no histórico da spec, sincronizada com a aprovação já existente no run (nenhum requisito alterado). Pode ocorrer na implementação ou na rastreabilidade. |
| V-05 | Informativa | **Superação da decisão QO-010 não registrada na feature base.** `sites-permitidos/specification.md` §18 registrou QO-010 como "JSON, reutilizando o gateway atual" (decisão do PO, 2026-12-07); a nova spec reverte esse comportamento por demanda registrada do PO (`background.md`) e foi aprovada no gate. Aprovados prevalecem e a origem está documentada, mas a supersação não está anotada na feature base. | Registrar a supersação (nota na rastreabilidade deste run ou entrada no histórico do run); não altera a spec base nem bloqueia. |
| V-06 | Baixa | **Lacunas de enumeração na estratégia de testes (passo 4):** `text/plain` (REQ-037), sufixo `+json` (REQ-036) e content-type ausente/vazio não são casos nomeados. | Adicionar os três casos à suíte do passo 2 (ver 4.7, itens 1-3). |

---

## 6. Conclusões

1. O plano é aderente à specification aprovada: REQ-036..039, RN-020/021 e AC-052..055 cobertos (seção 1); sem funcionalidade extra; alternativas B e C da análise corretamente rejeitadas com justificativa.
2. Todas as premissas de código da análise/plano foram verificadas por inspeção direta e estão corretas (seção 3), incluindo os dois call sites de `_fetch_with_limits`, a divulgação sem corpo e o runner.
3. RN-020 satisfeito: os controles vigentes (opt-in duplo, GET-only, `https://`, SSRF pré-GET, rate limit, `follow_redirects=False`, default-deny, teto, divulgação sem corpo) permanecem fora da área alterada; a única mudança de comportamento é a exigida por REQ-038 (truncamento no modo texto).
4. Risco de regressão JSON mapeado e mitigado (`expect="json"` + testes AC-054); risco residual de prompt injection registrado na spec, proporcional à arquitetura sem ferramentas no caminho.
5. Achados: 3 baixos (V-01, V-02, V-06 — resolver na implementação, sem mudança de escopo) e 3 informativos (V-03..V-05). Nenhum implica bloqueio.

**Veredito final: APROVADO COM RESSALVAS** — ressalvas V-01 e V-06 devem ser resolvidas na implementação (matriz de testes do passo 2); V-02..V-05 são orientações. Este relatório não registra gate; a transição `planValidation.approved` exige confirmação humana.

---

## Histórico

| Data | Alteração | Autor |
|------|-----------|-------|
| 2026-12-09 | Validação do Implementation Plan (Etapa 3) contra a specification e a análise; verificação independente de fatos em código (gateway, runner, inference, testes, baseline de 316 testes); veredito APROVADO COM RESSALVAS com achados V-01 a V-06. | SDD Plan Validation Agent |
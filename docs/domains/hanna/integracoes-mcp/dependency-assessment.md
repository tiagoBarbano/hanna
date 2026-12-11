# Avaliação de Dependências — `integracoes-mcp` (passo 1 do plano)

> Evidência da exigência do plano §3 ("avaliação do conjunto completo com
> `sdd-vulnerability` + `sdd-license-compliance` **antes do uso** — security-
> process §2, etapa 4). Executada em 2026-12-11 por dois agentes standalone
> (read-only), com fontes consultadas e datas registradas. Relatórios
> transcritos na íntegra; nenhuma alteração foi feita no repositório pelos
> agentes.

| Avaliação | Veredito | Bloqueantes |
|-----------|----------|------------|
| `sdd-vulnerability` | **APROVADO COM RESSALVAS** (envelope WARNING) | nenhum |
| `sdd-license-compliance` | **APROVADO COM RESSALVAS** | nenhum |

## Pins adotados no `app/back/pyproject.toml` (consequência das ressalvas)

| Pacote | Pin do plano | Pin adotado | Motivo (ressalva) |
|--------|--------------|-------------|-------------------|
| `mcp` | `>=2,<3` | **`>=2.3,<3`** | CVEs das linhas 2.0/2.1 corrigidos em 2.2.0 (VULN §3); 2.3.0 = latest com OSV limpo (confirmado no PyPI em 2026-12-11: sem 2.3.1+) |
| `httpx2` | `>=2.5.0` | **`>=2.12,<3`** | CVE-2026-84382 (decompression bomb) corrigido só em 2.12.0 — piso antigo incluía versões com CVE (VULN-002; LIC-005 converge para ≥2.10) |
| `cryptography` | `>=44` | **`>=51`** | 7 advisories 2026 afetam 44–50 (VULN-004); 51.0.1 limpo; Fernet não toca os caminhos afetados, mas elevar o piso é de custo zero |
| `mcp-types` | pin exato à versão do SDK | **não declarar** (transitivo) | O `mcp` pina `mcp-types==<versão do SDK>`; declarar no pyproject criaria conflito garantido em todo upgrade (VULN-005; LIC ação 1) |
| `opentelemetry-api` | `>=1.28` | **não declarar** (transitivo) | Transitivo via `mcp` (≥1.28); o `fastapi` já o exige na árvore resolvida; 0 no OSV |

Ressalvas aceitas/registradas (nenhuma impeditiva):

- **VULN-001 (MÉDIA)** — `app/back` sem lockfile/hash pinning: recomendação de
  introduzir lockfile (`uv lock`/pip-tools) e reexecutar a avaliação a cada
  mudança de pacotes. Registrado em §8 do plano como pendência (decisão de
  processo — muda o fluxo de build).
- **VULN-003 (MÉDIA)** — maturidade da linha `mcp` 2.x (5 CVEs corrigidos em
  ~3 meses): monitorar GHSA de `modelcontextprotocol/python-sdk`; aplicar
  patches sem esperar janela.
- **VULN-006 (INFO)** — coexistência `httpx` 0.x (inferência) + `httpx2`
  (conectores MCP): namespaces de import distintos, sem colisão verificada em
  código; migração futura do stack de inferência registrada como higiene.
- **LIC-001 (BAIXA)** — repositório sem arquivo LICENSE (decisão do PO antes
  de qualquer exposição pública; para PoC interno sem distribuição, sem
  obrigações decorrentes). Registrado em §8 do plano.
- **LIC-006/LIC-007 (INFO)** — coexistência httpx/httpx2; piso efetivo de
  `pydantic` sobe para `>=2.12` via `mcp` (sem conflito de licença).

## Confirmações do passo 1 exigidas pelo plano (V-01/V-09)

Verificadas no SDK instalado (`mcp` 2.3.0, `.venv` de `app/back`,
2026-12-11) — fecham as pendências do §5.2 e da recomendação #6 do
`sdd-vulnerability`:

1. **Timeouts efetivos do cliente v2 (V-01).** `streamable_http_client()`
   cria o cliente via `mcp.shared._httpx_utils.create_mcp_http_client()`,
   que usa `httpx2.Timeout(MCP_DEFAULT_TIMEOUT=30.0, read=MCP_DEFAULT_SSE_READ_TIMEOUT=300.0)`
   — 30 s para connect/write/pool e 300 s de read (streams SSE de longa
   duração). O conector pode passar um `httpx2.AsyncClient` próprio em
   `streamable_http_client(http_client=...)` para afinar timeouts; a
   mitigação do decompression bomb (CVE-2026-84382, corrigido em httpx2
   2.12.0 — piso já adotado) permanece com o read timeout de 300 s como
   limite superior de retenção de resposta.
2. **Utility de teste in-memory (V-09).** Nome exato:
   `mcp.client._memory.InMemoryTransport` (transporte em memória que sobe o
   servidor em task de fundo; usado pelo `mcp.client.Client` no modo
   `legacy` quando recebe um `Server` in-process). Alternativas de baixo
   nível: `mcp.shared.memory.create_client_server_memory_streams` (pares de
   streams) e o caminho direto moderno `DirectDispatcher`
   (`Client(server=...)` sem streams/framing JSON-RPC). Para os testes de
   integração do passo 3, o caminho recomendado é montar o app real com
   `httpx2.ASGITransport`/cliente contra `/mcp` (cobertura de mount +
   middleware bearer), usando `InMemoryTransport` apenas para testes
   unitários do servidor isolado.

---

## Relatório 1 — `sdd-vulnerability` (transcrito)

**Agente:** `sdd-vulnerability` (standalone, read-only) • **Data da consulta:**
2026-12-11 • **Escopo:** pins propostos em
`docs/domains/hanna/integracoes-mcp/implementation-plan.md` (decisão 4, §3)
contra `app/back/pyproject.toml` atual.

### 1. Cobertura e método

**Ferramentas executadas:** nenhum scanner local disponível no ambiente
(`trivy`, `osv-scanner`, `grype`, `pip-audit` não instalados; `uv` existe, mas
resolução/lock foi vetado pela restrição read-only). O que foi feito: revisão
estática dos manifests (`app/back/pyproject.toml`, `app/back/Dockerfile`,
imports no código) + **consulta direta ao OSV API**
(`api.osv.dev/v1/query` e `/v1/vulns/<id>`, validada com teste de controle que
detecta advisories históricos) + **PyPI JSON API** (metadados, histórico de
releases, artefatos) + pesquisa web (páginas PyPI, deps.dev, GitHub releases).

**"Não encontrado" ≠ "não escaneado":** os zeros do OSV significam "nenhum
advisory aberto em GHSA/PYSEC/OSV para a versão avaliada **na data de
2026-12-11**" — não é garantia. **Não existe lockfile em `app/back`** (só
`app/front/package-lock.json`), então as versões avaliadas são "latest na data
da consulta", não necessariamente as que o build resolveria.

**Limitações:** sem scan de imagem Docker (a imagem seria construída após a
mudança); sem verificação de digests/attestations por ferramenta local
(attestations citadas abaixo vêm de deps.dev/PyPI); não avaliei licenças
(escopo do `sdd-license-compliance`, que o plano já prevê na mesma etapa).

### 2. Vereditos

**Conjunto: APROVADO COM RESSALVAS** — nenhum achado bloqueante; há 3 ressalvas
que devem ser incorporadas antes do passo 1 da implementação (pisos de versão,
pin de `mcp-types`, disciplina de lockfile).

| Pacote | Veredito |
|---|---|
| `mcp>=2,<3` | APROVADO COM RESSALVAS (ressalvas: maturidade da linha 2.x + monitoramento) |
| `httpx2>=2.5.0` | APROVADO COM RESSALVAS (piso abaixo de versões com CVE corrigido → elevar) |
| `opentelemetry-api>=1.28` | APROVADO |
| `mcp-types` | APROVADO COM RESSALVAS (não declarar explicitamente — risco de conflito) |
| Pisos transitivos (`anyio`/`pydantic`/`typing-extensions`/`sse-starlette`) | APROVADO (sem conflito; ver §5) |
| `cryptography>=44` | APROVADO COM RESSALVAS (piso inclui versões com CVE 2026 → elevar) |

### 3. Tabela por pacote

| Pacote | Versão avaliada (latest 2026-12-11) | CVEs/advisories (fonte + data) | Risco supply chain | Observações |
|---|---|---|---|---|
| `mcp` | 2.3.0 (2026-10-02) | **5 CVEs na linha 2.x, todos corrigidos em 2.2.0** (OSV/GHSA, publicados 2026-10-15…11-19): CVE-2026-59951 (GHSA-84m7-p3x7-pcfv, DoS por acúmulo de sessões StreamableHTTP, CVSSv3 A:H/AC:L); CVE-2026-116685 (GHSA-5h93-6whr-6q8j, redirects cross-origin carregando headers/body); CVE-2026-116684 (GHSA-w4fh-qvv9-3v23, bearer aceito de outro resource server); CVE-2026-116686 (GHSA-rwrf-2pqf-9j8j, client busca `$ref` escolhido pelo servidor); CVE-2026-115563 (GHSA-qx49-fqc8-xw99, credenciais OAuth enviadas a AS escolhido pelo servidor). Advisories v1-only (CVE-2025-53366/53365, CVE-2025-66416 DNS-rebinding, CVE-2026-52869/52870, CVE-2026-59950) foram corrigidos em 1.9.4–1.28.1, **antes** do branch 2.0. **OSV em 2.3.0: 0 abertos** | **Baixo-médio.** SDK oficial, governança LF Projects ("Model Context Protocol, a Series of LF Projects"), mantenedores Anthropic (D. Soria Parra, M. Trylesinski, M. Isbey, F. Weinberger); MIT; 73 releases; wheel pure-Python + sdist; attestation Sigstore/PyPI **VERIFIED** (deps.dev, 2026-12-11). Linha 2.x estável desde 2026-07-28 (~4,5 meses); 2.2.0 concentrou 5 correções de segurança → cadência de fixes comprovada, mas linha jovem | Pin `>=2,<3` correto. **Relevância direta para o projeto:** CVE-2026-116684 e CVE-2026-59951 tocam exatamente o mount `/mcp` (decisões 1/2/5); CVE-2025-66416 (DNS rebinding) é o contexto do `transport_security` (V-03). Todas corrigidas ≤2.2.0 < 2.3.0. Sem release 2.x desde 2026-10-02 (~10 semanas) — checar 2.3.1+/2.4 antes de implementar |
| `httpx2` | 2.18.1 (2026-12-07) | **5 CVEs, todos corrigidos ≤2.12.0** (OSV/GHSA+PYSEC, publicados 2026-09-08/10): CVE-2026-84378 (GHSA-f2fp-rgf2-35cp, DoS CPU por buffering SSE quadrático — **afeta >=2.5.0**, fixed 2.10.0); CVE-2026-84381 (GHSA-7mj9-2mp8-4m2p, WSS sem TLS via SOCKS — fixed 2.10.0); CVE-2026-84379 (GHSA-h4x7-gw46-3wm6, injeção de header em multipart — fixed 2.11.0); CVE-2026-84380 (GHSA-pf96-p4fj-6566, conflito Content-Length/Transfer-Encoding — fixed 2.11.0); CVE-2026-84382 (GHSA-8xx6-hgc6-gc2m, decompression bomb, A:H — fixed 2.12.0). **OSV em 2.18.1: 0 abertos** | **Médio.** Fork do httpx 0.28.1 mantido pela **Pydantic** (1º release 2.0.0 em 2026-05-12 — ~7 meses); BSD-3-Clause; attestation Sigstore **VERIFIED** (deps.dev); cadência muito rápida (29 releases; 6 nos últimos 30 dias); wheel pure-Python + sdist; `httpcore2` com pin exato por release (bom para reprodutibilidade). Pacote jovem + nome novo = superfície de typosquat mitigada apenas por o nome vir exato do `mcp` | **O piso proposto `>=2.5.0` é perigoso como literal**: inclui versões com CVE (84378 afeta a partir de 2.5.0; o próprio `mcp` 2.3.0 exige `>=2.10.0`, ainda abaixo do fix 2.12.0). O resolver escolherá 2.18.1, mas **elevar o piso para `>=2.12.0`**. Relevância: conectores falam com servidores MCP arbitrários (possivelmente maliciosos) → 84382/84378 são alcançáveis por design do recurso |
| `opentelemetry-api` | 1.46.1 (2026-12-04) | **0 no OSV** (2026-12-11). Histórico: sem CVEs conhecidos no pacote API | **Baixo.** Apache-2.0, projeto CNCF/OpenTelemetry, 90 releases, ativo; dependência única `typing-extensions`; wheel pure-Python | Nota: o `fastapi` 0.167.0 (core) **já exige `opentelemetry-api>=1.44.0`** — na prática a API não é adição nova da árvore resolvida; o piso do `mcp` (>=1.28) é subsumido. Risco desprezível |
| `mcp-types` | 2.3.0 (2026-10-02) | **0 no OSV** (2026-12-11; consulta sem versão também 0) | **Baixo.** MIT, mesmo ecossistema/governança do SDK; 12 releases; wheel pure-Python; deps: `pydantic>=2.12`, `typing-extensions>=4.13` | **Resposta à pergunta do plano:** o `mcp` pina `mcp-types` **exatamente na própria versão do SDK** (2.3.0→`==2.3.0`; 2.0.0→`==2.0.0`). Declaramos no pyproject apenas para criar risco de conflito a cada upgrade do `mcp` → **não declarar explicitamente**; deixa o `mcp` trazer transitivamente (se algum dia precisar declarar, deve ser `==` à versão do `mcp` instalada) |
| `anyio` (piso elevado) | 4.16.0 (2026-11-01) | **0 no OSV** | **Baixo.** MIT (Agregators Trio/Python core), 73 releases, ativo | Pisos combinados: `mcp` >=4.9 (>=4.10 em py3.14), `httpx2` >=4.10, `starlette` 1.10 exige >=4,<5 → resolver fica em 4.16.0. Sem impacto no stack atual (o projeto não pina anyio diretamente) |
| `pydantic` (piso elevado) | 2.14.4 (2026-11-19) | **0 no OSV** (inclui `pydantic-core` 2.50.5: 0) | **Baixo.** MIT (Pydantic, mesma organização do httpx2), 212 releases, ativo | Projeto pina `>=2.7`; `mcp` exige `>=2.12`; `fastapi` exige `>=2.9` → resolver 2.14.4, compatível com código já em pydantic v2 |
| `typing-extensions` | 4.16.0 (2026-07-02) | **0 no OSV** | **Muito baixo.** PSF-2.0, zero dependências | Piso `mcp` >=4.13; pydantic 2.14.4 exige >=4.16 → 4.16.0 |
| `sse-starlette` | 3.7.1 (2026-11-22) | **0 no OSV** | **Baixo.** BSD-3-Clause (encode/ecossistema), 85 releases, ativo; exige `starlette>=0.49.1` | **Correção de premissa:** o projeto **não tem** sse-starlette hoje (nada no pyproject nem no código — verificado por grep); não é upgrade 1.x→3.x, é **entrada nova** via `mcp`. Compatível com a árvore (fastapi 0.167 → starlette >=1.6.0) |
| `cryptography` | 51.0.1 (2026-12-04) | **0 abertos em 51.0.1** (OSV, 2026-12-11). Porém **7 advisories 2026 afetam versões dentro do piso `>=44`**: CVE-2026-26007 (subgrupo SECT, fixed 46.0.5); CVE-2026-34073 (restrições de nome DNS, fixed 46.0.6); CVE-2026-39892 (buffer overflow, 45.0.0→46.0.7); CVE-2026-69247 (oracle Bleichenbacher PKCS#7, 44.0.0→50.0.0); CVE-2026-69248 (wildcard em permittedSubtrees, 45.0.0→49.0.0); CVE-2026-69249 (path-building exponencial, 42.0.0→49.0.0); GHSA-537c-gmf6-5ccf (OpenSSL vulnerável em wheels, fixed 48.0.1) | **Baixo.** PyA, maduro (162 releases), Apache-2.0 OR BSD-3; wheels binários abi3/manylinux (não exige Rust na imagem `python:3.12-slim`) + sdist | **Piso `>=44` é frouxo demais**: permite instalar versões com CVE conhecido se a resolução estiver stale. **Elevar para `>=51`** (51.0.1 limpo; se preferir linha mais madura, 50.2/2026-09-30 também está limpo no OSV). **Reachability baixo para o uso previsto:** Fernet (AES-CBC+HMAC) não toca os caminhos X.509/PKCS#7/certificados da maioria dos CVEs; ainda assim elevar o piso é de custo zero |

Transitivos novos adicionais trazidos pelo `mcp` 2.3.0 (verificados no OSV em
suas versões latest, **todos 0 abertos**): `jsonschema` 4.26.0
(+`attrs` 26.1.0, `referencing` 0.37.0, `rpds-py` 2026.9.1,
`jsonschema-specifications`), `pyjwt[crypto]` 2.15.1, `python-multipart`
0.0.34, `typing-inspection` 0.4.5, `cffi` 2.1.1, `h11` 0.16.0,
`annotated-types` 0.8.0, `truststore` 0.10.5. Profundidade máxima relevante:
`mcp → httpx2 → httpcore2 (pin exato) → h11/truststore` — gerenciável.

### 4. Riscos priorizados e recomendações

**ALTA:** nenhum achado bloqueante (nenhuma vulnerabilidade aberta nas versões
que seriam instaladas).

**MÉDIA:**

1. **Ausência de lockfile/hash pinning em `app/back`.** O projeto instala via
   `pip install ".[embeddings]"` a partir de pins flutuantes `>=` (Dockerfile
   linhas 39-40), sem lockfile nem `--require-hashes`. Com um conjunto novo e
   jovem (`mcp` 2.x ~4,5 meses; `httpx2` ~7 meses), a versão resolvida passa a
   variar por data de build — o "0 abertos" vale para as latests de
   2026-12-11, não para um build futuro. **Recomendação:** introduzir lockfile
   (`uv lock` ou pip-tools) e/ou `pip install --require-hashes`; reexecutar
   `sdd-vulnerability` a cada mudança de pacotes (cadência já exigida por
   `sdd/docs/security-process.md` §6).
2. **Pisos propostos abaixo de versões corrigidas:** `httpx2>=2.5.0` → elevar
   para **`>=2.12.0`** (maior versão fix entre os 5 CVEs; `mcp` 2.3.0 exige no
   mínimo `>=2.10.0`, que ainda é insuficiente); `cryptography>=44` → elevar
   para **`>=51`**. Manter `mcp>=2,<3` (limite superior correto — a linha 1.x
   está em maintenance mode por decisão do SDK).
3. **Maturidade da linha `mcp` 2.x.** 5 CVEs corrigidos em ~3 meses desde o
   2.0.0 (2.2.0, 2026-09-07), com advisory publicado até 2026-11-19
   (CVE-2026-115563) — ou seja, o fluxo de disclosure ainda está maduro e mais
   podem vir. **Recomendação:** monitorar GHSA de
   `modelcontextprotocol/python-sdk` + feed de releases; aplicar patches de
   segurança sem esperar janela; antes do passo 1 da implementação, conferir
   se saiu 2.3.1+ (não havia release 2.x entre 2026-10-02 e a data da
   consulta).

**BAIXA:**

4. **`httpx2` é fork jovem (7 meses).** Mitigado por stewardship Pydantic,
   attestation verificada e cadência rápida; risco residual de divergência do
   upstream httpx. Observação de médio prazo (fora do escopo): `httpx` 0.29.0
   e `httpx2` convivem sem colisão — avaliar um dia migrar
   `inference/client.py` e `integrations/external.py` para `httpx2` e
   eliminar uma das duas superfícies.
5. **`mcp-types` com pin exato declarado no pyproject** criaria conflito
   garantido em todo upgrade do `mcp` (o SDK muda o pin junto). **Recomendação:
   não declarar; deixar transitivo.**
6. **DoS do lado cliente (`httpx2` CVE-2026-84382/84378) é alcançável por
   design** (conectores → servidores externos arbitrários). Corrigido em
   ≤2.12.0; manter o piso elevado (risco #2) e, na implementação, confirmar os
   timeouts efetivos do cliente v2 (V-01 do plano) — decompression bomb sem
   timeout é DDoS local.
7. **Saltos de major na árvore resolvida** (`starlette` 0.x→1.x via
   `fastapi>=0.115`→0.167.0; `sse-starlette` novo em 3.x) são consequência dos
   pins flutuantes existentes, não do `mcp` — a suíte completa de regressão
   prevista no plano (baseline 466 + novos) cobre; recomendo rodá-la no passo
   1, imediatamente após a mudança de dependências, antes de qualquer código
   novo.

### 5. Compatibilidade `httpx` × `httpx2` e pisos elevados

- **Coexistência segura:** `httpx2` é distribuição e namespace de import
  **distintos** (`import httpx2` vs `import httpx`); dependências transitivas
  também separadas (`httpcore2==2.18.1` pin exato vs `httpcore==1.*`).
  Verificado no código: o projeto só usa `import httpx` (`inference/client.py`,
  `integrations/external.py`, ~25 arquivos de teste) — **nenhuma colisão de
  import**. `httpx` 0.29.0 (2026-11-26) continua resolvido normalmente para o
  fluxo de inferência.
- **Pisos elevados:** nenhum conflito — o resolver escolhe `anyio` 4.16.0,
  `pydantic` 2.14.4, `typing-extensions` 4.16.0, `sse-starlette` 3.7.1 sobre o
  stack atual (`fastapi>=0.115`, `pydantic>=2.7`, `uvicorn[standard]>=0.30` →
  todos compatíveis com as latests). Python: pisos >=3.11 (`httpx2`,
  `sse-starlette` 3.x, `starlette` 1.x) vs projeto 3.12 ✓.

### 6. Fontes consultadas (todas em 2026-12-11)

- OSV API (consulta direta, com teste de controle):
  `https://api.osv.dev/v1/query` e `https://api.osv.dev/v1/vulns/<ID>` para:
  GHSA-84m7-p3x7-pcfv, GHSA-5h93-6whr-6q8j, GHSA-w4fh-qvv9-3v23,
  GHSA-rwrf-2pqf-9j8j, GHSA-qx49-fqc8-xw99, GHSA-9h52-p55h-vw2f,
  GHSA-jpw9-pfvf-9f58, GHSA-hvrp-rf83-w775, GHSA-vj7q-gjh5-988w,
  GHSA-3qhf-m339-9g5v, GHSA-j975-95f5-7wqh (mcp); GHSA-f2fp-rgf2-35cp,
  GHSA-7mj9-2mp8-4m2p, GHSA-h4x7-gw46-3wm6, GHSA-pf96-p4fj-6566,
  GHSA-8xx6-hgc6-gc2m (httpx2/httpcore2); GHSA-g6cj-pr64-35w5,
  GHSA-jwv3-5hgf-82ww, GHSA-m2h6-j472-rp4c, GHSA-m959-cc7f-wv43,
  GHSA-p423-j2cm-9vmq, GHSA-r6ph-v2qm-q3c2, GHSA-537c-gmf6-5ccf
  (cryptography); consultas por versão para mcp-types, opentelemetry-api,
  sse-starlette, anyio, pydantic(-core), typing-extensions, starlette,
  fastapi, pyjwt, jsonschema(+deps), python-multipart, typing-inspection,
  uvicorn, httpx, truststore, cffi, attrs, referencing, rpds-py, h11,
  annotated-types.
- PyPI JSON API: `https://pypi.org/pypi/<pacote>/json` (latest,
  `requires_dist`, histórico/yanked de releases, artefatos wheel/sdist) para
  todos os pacotes da tabela.
- `https://pypi.org/project/mcp/2.0.0/`,
  `https://github.com/modelcontextprotocol/python-sdk/releases` (v2.0.0
  estável 2026-07-28; v2.3.0 2026-10-02; v1.x em maintenance mode),
  `https://py.sdk.modelcontextprotocol.io/migration/`.
- `https://deps.dev/pypi/mcp/2.0.0` e `https://deps.dev/pypi/httpx2/2.0.0`
  (attestations Sigstore "VERIFIED").
- `https://pypi.org/project/httpx2/`, `https://github.com/pydantic/httpx2`
  (fork de httpx 0.28.1; stewardship Pydantic; CHANGELOG 2.0.0b1/2.0.0 de
  2026-05-11/12).
- Repositório: `app/back/pyproject.toml`, `app/back/Dockerfile`,
  `docs/domains/hanna/integracoes-mcp/implementation-plan.md`, grep de
  `httpx`/`sse_starlette` em `app/back`.

**Envelope (resumo para o orquestrador):** `status: WARNING` (ressalvas sem
condição bloqueante) • findings: VULN-001 (MÉDIA, lockfile/hash ausente),
VULN-002 (MÉDIA, piso `httpx2` abaixo do fix 2.12.0), VULN-003 (MÉDIA,
maturidade `mcp` 2.x/monitoramento), VULN-004 (MÉDIA→BAIXA, piso
`cryptography>=44` inclui versões com CVE 2026 → elevar p/ >=51), VULN-005
(BAIXA, não declarar `mcp-types`), VULN-006 (INFO, coexistência
httpx/httpx2 OK) — todas `blocking: false`, `category: dependency|supply_chain`.
Recomendação: registrar este relatório como evidência e acionar
`sdd-license-compliance` na mesma etapa (o plano já o prevê). Nenhuma
alteração foi feita no repositório.

---

## Relatório 2 — `sdd-license-compliance` (transcrito)

**Agente:** `sdd-license-compliance` (standalone, read-only) • **Data da
avaliação:** 2026-12-11 • **Escopo:** novo conjunto de dependências do
Implementation Plan aprovado (`mcp`, `httpx2`, `opentelemetry-api`,
`mcp-types`, pisos transitivos `anyio`/`pydantic`/`typing-extensions`/
`sse-starlette`, `cryptography`) + verificação da licença do projeto.
**Evidências:** metadados PyPI (JSON API `pypi.org/pypi/<pkg>/json`,
consultados em 2026-12-11), arquivos LICENSE de
`modelcontextprotocol/python-sdk` e `sysid/sse-starlette`
(raw.githubusercontent.com, 2026-12-11), README de `pydantic/httpx2`
(GitHub, 2026-12-11), `app/back/pyproject.toml`, ausência de LICENSE no repo
(busca `find` em todo o workspace, 2026-12-11). Nenhuma ferramenta de scan
foi executada.

### Veredito geral: **APROVADO COM RESSALVAS** (nenhuma bloqueante)

Status do envelope: **PASS** para o escopo avaliado (novo conjunto de
dependências, uso interno/PoC sem distribuição). Não há GPL/AGPL/LGPL no grafo
direto+transitivo imediato, não há risco de typosquatting nos pacotes menos
conhecidos, e não identifiquei re-licenciamento adverso. As ressalvas são
administrativas/higiene (ver Achados e Ações), não impedem o passo 1 do plano.

### Tabela — pacotes avaliados

| Pacote | Versão (última) | Licença (fonte) | Compatibilidade | Observações |
|---|---|---|---|---|
| `mcp` | 2.3.0 | **MIT** (PyPI metadata; LICENSE do repo `modelcontextprotocol/python-sdk` — "Copyright (c) 2024 Anthropic, PBC") | ✅ OK | SDK oficial; autor "Model Context Protocol a Series of LF Projects, LLC."; `requires-python >=3.10` (plano dizia ≥3.11; projeto usa 3.12 — sem impacto). Deps: `httpx2>=2.10.0` (na 2.3.0; a 2.0.0 exigia `>=2.5.0`), `mcp-types==<versão exata>`, `opentelemetry-api>=1.28.0`, `sse-starlette>=3.0.0`, `pydantic>=2.12.0`, `jsonschema`, `pyjwt[crypto]`, `python-multipart`, `uvicorn`, `starlette`, `anyio`, `typing-extensions>=4.13` |
| `httpx2` | 2.18.1 | **BSD-3-Clause** (PyPI `license_expression`; LICENSE.md do repo) | ✅ OK | **Oficial — sucessor do HTTPX sob a org Pydantic** (ver seção de procedência). Deps: `httpcore2==2.18.1` (BSD-3, org Pydantic), `h11` (MIT), `anyio` (MIT), `truststore` (MIT), `idna` (BSD-3). Usa `truststore` em vez de `certifi` → **não introduz MPL-2.0 no grafo novo** |
| `mcp-types` | 2.3.0 | **MIT** (PyPI metadata) | ✅ OK | **Oficial — mesmo repo/org do `mcp`** (`modelcontextprotocol/python-sdk`); pin exato `mcp-types==2.3.0` imposto pelo `mcp` 2.3.0 (verificado: bate). Deps: `pydantic>=2.12`, `typing-extensions>=4.13` |
| `opentelemetry-api` | 1.46.1 | **Apache-2.0** (PyPI `license_expression`) | ✅ OK | Oficial OpenTelemetry (CNCF; "OpenTelemetry Authors"). Dep: só `typing-extensions`. Apache-2.0 → exige NOTICE/atribuição **se distribuído** |
| `sse-starlette` | 3.7.1 | **BSD-3-Clause** (PyPI 3.x; LICENSE do repo `sysid/sse-starlette`, "Copyright © 2020 sysid") | ✅ OK | **Sem mudança de licença observada 1.x→3.x**: 1.0.0 (2022) e 1.5.0/1.6.5 classifier "BSD License"; 2.2.1 `BSD-3-Clause`; 3.0.0 `BSD-3-Clause` (evidência PyPI, 2026-12-11). `mcp` exige `>=3.0.0` |
| `cryptography` | 51.0.1 | **Apache-2.0 OR BSD-3-Clause** (dual, PyPI) | ✅ OK | PyCA oficial; Fernet incluso; pin `>=44` do plano é satisfatório (resolver pega 51.x). Deps: `cffi` (MIT-0), `pycparser` (BSD-3). Dual license estável desde a 3.4 (2021) |
| `anyio` | 4.16.0 | MIT (PyPI) | ✅ OK | Piso elevador do plano confirmado (`>=4.9/4.10`) |
| `pydantic` | 2.14.4 | MIT (PyPI) | ✅ OK | `mcp` exige `>=2.12` → piso efetivo sobe de `>=2.7` (pin atual do projeto); sem conflito de licença. `pydantic-core` 2.50.5 MIT |
| `typing-extensions` | 4.16.0 | PSF-2.0 (PyPI) | ✅ OK | Permissiva; `mcp` exige `>=4.13` |
| `httpcore2` | 2.18.1 | BSD-3-Clause (PyPI) | ✅ OK | Companion do `httpx2`, org Pydantic; deps `h11`, `truststore`, `anyio` |
| `jsonschema` | 4.26.0 | MIT (PyPI) | ✅ OK | Via `mcp`; deps `attrs` (MIT), `referencing` (MIT), `rpds-py` (MIT) |
| `pyjwt` | 2.15.1 | MIT (PyPI) | ✅ OK | Via `mcp` extra `[crypto]` → `cryptography` (coerente com o pin do plano) |
| `python-multipart` | 0.0.34 | Apache-2.0 (PyPI) | ✅ OK | Via `mcp` |
| `uvicorn` / `starlette` | 0.56.0 / 1.10.0 | BSD-3-Clause (PyPI) | ✅ OK | Já presentes no projeto; `starlette` 1.10 já referencia `httpx2` em seu extra `full` (ecossistema coerente) |
| `idna` / `truststore` / `typing-inspection` / `annotated-types` / `h11` | 3.22 / 0.10.5 / 0.4.5 / 0.8.0 / 0.16.0 | BSD-3 / MIT / MIT / MIT / MIT | ✅ OK | Via `httpx2`/`mcp`/`pydantic` |
| `certifi` | 2026.11.20 | **MPL-2.0** (PyPI) | ✅ OK (já existia) | **Pré-existente** via `httpx` 0.x do projeto — **não** entra pelo grafo novo (`httpx2` usa `truststore`). MPL-2.0 é copyleft fraco por arquivo; o pacote é o bundle de certificados CA da Mozilla (dados). Sem problema para uso interno; se um dia distribuir, manter o notice MPL dos arquivos cobertos |

**Copyleft forte:** nenhum GPL/AGPL/LGPL no grafo direto+transitivo imediato
do novo conjunto. Único não-permissivo no grafo mais amplo: `certifi`
(MPL-2.0, pré-existente, fraco/por arquivo).

### Procedência de `httpx2` e `mcp-types` (prioridade máxima)

**`httpx2` — ✅ OFICIAL (sucessor do HTTPX, org Pydantic)**

- **PyPI** (consultado 2026-12-11): `httpx2` 2.18.1, `license_expression:
  BSD-3-Clause`, author_email `Tom Christie <tom@tomchristie.com>` (mesmo
  autor do `httpx`), resumo "The next generation HTTP client.", repos
  declarados: `github.com/pydantic/httpx2` (Homepage/Source/Changelog). 29
  releases, de `2.0.0b1` até `2.18.1` (junho→dez 2026, releases recentes em
  2026-07), nenhuma yanked.
- **Repo GitHub** `pydantic/httpx2` (verificado 2026-12-11): 1,7k stars, 117
  forks, 2.373 commits, LICENSE.md BSD-3-Clause, README explícito: *"HTTPX2 is
  a continuation of the wonderful work started by @lovelydinosaur [Tom
  Christie]… With HTTPX itself seeing limited activity recently, **Pydantic is
  picking up stewardship under the HTTPX2 name**… including timely security
  updates"*.
- **Resposta à pergunta "encode/httpx2?"**: **não está sob `encode`** — o
  `encode/httpx` (0.29.0, BSD-3, PyPI) continua existindo como o HTTPX legado;
  a stewardship migrou para a org **Pydantic** (a mesma que já sediou `httpx`
  após a transferência encode→pydantic). A nomenclatura de dependências é
  consistente (`httpcore2` companion na mesma org; `starlette` 1.10 já lista
  `httpx2` no extra `full`).
- **Vínculo com o projeto-mãe do consumo**: `mcp` 2.0.0+ declara `httpx2` como
  dependência obrigatória (verificado no metadado PyPI do `mcp` 2.0.0),
  confirmando que o SDK oficial depende deste pacote.
- **Conclusão:** sem indício de typosquatting. Risco de supply chain residual
  baixo (pacote jovem, mas mantido pela org Pydantic com histórico de commits
  ativo).

**`mcp-types` — ✅ OFICIAL (mesmo repo/org do SDK `mcp`)**

- **PyPI** (consultado 2026-12-11): `mcp-types` 2.3.0, MIT, author "Model
  Context Protocol a Series of LF Projects, LLC." (mesma entidade do `mcp`),
  repositório/issue tracker apontando para
  `github.com/modelcontextprotocol/python-sdk` (o mesmo repo do SDK). 12
  releases, alinhadas às releases do SDK.
- **Vínculo de versão:** `mcp` 2.3.0 declara `mcp-types==2.3.0` (pin exato) —
  bate com a versão disponível; upload de ambas no mesmo timestamp
  (2026-10-02), indicando publicação conjunta no monorepo.
- **Conclusão:** pacote oficial do projeto MCP, não é nome parecido/não
  oficial. Sem typosquatting aparente.

### Mudanças de licença recentes (verificadas)

- **`sse-starlette` 1.x→3.x:** sem re-licenciamento na evidência coletada —
  BSD-3-Clause consistente de 1.0.0 (2022) a 3.7.1 (PyPI + LICENSE do repo). A
  menção "1.x→3.x" do plano reflete mudança de API/piso, não de licença.
- **`cryptography`:** dual Apache-2.0 OR BSD-3-Clause estável (desde a 3.4,
  2021); nada recente.
- **`httpx2`:** nasce BSD-3-Clause (herdado do HTTPX); não é re-licenciamento
  de `httpx`.
- **`mcp`/`mcp-types`:** MIT estável; autoria LF Projects/Anthropic confirmada
  no LICENSE do repo.

### Licença do projeto HANNA

- **Não existe arquivo LICENSE** no repositório (verificado por busca em toda
  a árvore, 2026-12-11), nem política de licenças em `sdd/standards/`. O
  workspace-context descreve HANNA como app local-first, single-user, dev local
  + auto-hospedagem em minipc — **sem plano de distribuição pública**.
- Avaliação feita sob a ótica solicitada (**uso interno/PoC sem distribuição**):
  sem distribuição, as condições de atribuição/notices das licenças permissivas
  e o copyleft por arquivo (MPL) não são acionados; não há AGPL no grafo (que
  seria o caso de risco em serviço de rede). **Registro feito conforme
  instruído.** Ressalva administrativa: se o repo um dia se tornar público sem
  licença, vigora copyright padrão "all rights reserved" (terceiros não podem
  reutilizar) — decisão de escolher a licença do projeto pertence ao PO.

### Obrigações de atribuição se um dia houver distribuição (lista)

Gerar `NOTICE`/`THIRD-PARTY` a partir do lockfile (não necessário agora):

- **MIT** (preservar copyright + permissão): `mcp`, `mcp-types`, `anyio`,
  `pydantic`, `pydantic-core`, `annotated-types`, `typing-inspection`,
  `jsonschema`, `pyjwt`, `rpds-py`, `referencing`, `attrs`, `truststore`,
  `h11`, `cffi` (MIT-0), `sniffio`.
- **BSD-3-Clause** (preservar notice + condições + disclaimer; em binário,
  reproduzir em doc): `httpx2`, `httpcore2`, `sse-starlette`, `uvicorn`,
  `starlette`, `idna`, `pycparser`, `httpx` (se mantido).
- **Apache-2.0** (NOTICE + indicação de modificações): `opentelemetry-api`,
  `python-multipart`, `cryptography` (se Apache escolhido na dual).
- **PSF-2.0**: `typing-extensions`.
- **MPL-2.0** (por arquivo): `certifi` — manter notice MPL dos arquivos
  cobertos.

### Achados

| ID | Título | Severidade | Blocking | Componentes |
|---|---|---|---|---|
| LIC-001 | Repositório sem arquivo LICENSE (licença do projeto não definida) | LOW | false | hanna (repo) |
| LIC-002 | Novo conjunto de dependências 100% permissive/fracos — sem GPL/AGPL/LGPL; sem conflito com uso interno sem distribuição | INFO | false | mcp, httpx2, mcp-types, opentelemetry-api, sse-starlette, cryptography, transitivas |
| LIC-003 | Procedência confirmada: `httpx2` (org Pydantic/Tom Christie, sucessor oficial do HTTPX) e `mcp-types` (monorepo do SDK oficial) — sem typosquatting | INFO | false | httpx2, mcp-types |
| LIC-004 | `certifi` MPL-2.0 pré-existente no grafo (via `httpx` 0.x); não entra pelo grafo novo (`httpx2` usa `truststore`) | INFO | false | certifi, httpx |
| LIC-005 | Desalinhamento de piso: plano pina `httpx2>=2.5.0` (piso do `mcp` 2.0.0), mas `mcp` 2.3.0 exige `>=2.10.0`; resolver resolve, porém o pin explícito do pyproject deve acompanhar o `mcp` escolhido | LOW | false | httpx2, mcp |
| LIC-006 | Coexistência de dois stacks HTTP (`httpx` 0.x atual + `httpx2` novo) — não é problema de licença, mas duplica superfície de vulnerabilidades/imagens | INFO | false | httpx, httpx2 |
| LIC-007 | `pydantic` sobe de `>=2.7` para efetivo `>=2.12` via `mcp` — sem conflito de licença (MIT), apenas piso efetivo | INFO | false | pydantic |

### Ações recomendadas (priorizadas)

1. **[MÉDIA — antes do passo 1] Alinhar pins no `pyproject.toml`** ao `mcp`
   escolhido: `httpx2>=2.10,<3` (ou manter `>=2.5.0` apenas se fixar
   `mcp==2.0.x`; com `mcp>=2,<3` o resolver exigirá ≥2.10 na prática). Não há
   necessidade de listar `mcp-types`/`opentelemetry-api` manualmente — o `mcp`
   já os pina (`mcp-types==<versão>`); se listados, espelhar o pin exato do
   SDK.
2. **[BAIXA — decisão do PO] Definir a licença do repositório** (ex.: MIT ou
   Apache-2.0) antes de qualquer exposição pública; para o PoC interno sem
   distribuição, não há obrigação decorrente das dependências. Registrar a
   decisão no run SDD.
3. **[BAIXA] Gerar lockfile e revisar o grafo completo** (`uv lock`/
   `pip-compile` + `pip-licenses` ou similar) no passo 1 — fecha a cadeia
   transitiva além do imediato (ex.: `jsonschema-specifications`,
   `cffi`/`pycparser`, extras de `uvicorn[standard]`) e produz a base do
   NOTICE futuro. Isso também alimenta `sdd-vulnerability` (avaliação já
   exigida pelo plano §3).
4. **[BAIXA] Observar a coexistência `httpx` 0.x + `httpx2`** (LIC-006):
   manter `httpx` somente enquanto `inference/client.py` o usar; planejar
   migração futura para unificar o stack (higiene de supply chain, não
   licença).
5. **[INFO] Monitorar re-licenciamento** em atualizações maiores de
   `sse-starlette`, `starlette` e do `mcp` SDK (todos currently
   permissive/fracos); reavaliar se o projeto começar a distribuir (aí
   acionar a lista de NOTICE acima e rodar scan formal).
6. **[ESCALAÇÃO] Nenhuma questão jurídica pendente** para revisão legal neste
   escopo. A escolha da licença do projeto (item 2) é decisão de negócio do
   PO.

### Limitações e premissas

- Premissa confirmada nos documentos: uso interno/PoC, single-user, sem
  distribuição pública planejada (workspace-context §2.1; plano §0).
- Cobri o grafo **direto + transitivo imediato** do novo conjunto (metadados
  PyPI de 2026-12-11); o grafo profundo (ex.: `sentence-transformers`/torch no
  extra `embeddings`, já existente) ficou **fora do escopo** desta avaliação e
  deve ser coberto pelo passo de lockfile completo (ação 3) e por
  `sdd-vulnerability`.
- Uploaders dos artefatos PyPI não vieram nos metadados públicos
  (`uploader: null`); a procedência de `httpx2`/`mcp-types` foi confirmada por
  metadados (autor/org/repositório), repo GitHub oficial do mantenedor e
  vínculo declarado com o `mcp` SDK — evidência forte, mas não substitui
  verificação de assinaturas/attestations (não configuradas no projeto).
- Este relatório não é aconselhamento jurídico.

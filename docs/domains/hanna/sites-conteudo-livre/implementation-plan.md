# Implementation Plan — Sites permitidos com conteúdo livre

- **Run:** `sites-conteudo-livre`
- **Decisão:** Alternativa A (análise §2) — modo automático no caminho
  `site` + pipeline de texto no gateway
- **Data:** 2026-12-09

## 1. Backend (`app/back`)

### Passo 1 — extrator de texto (`src/hanna/integrations/web_text.py`)

- função `extract_visible_text(html: str) -> str` (padrão da linguagem):
  remoção de comentários, blocos `script`/`style`, tags; unescape de
  entidades (`html.unescape`); normalização de espaços/linhas;
- sem dependência nova (QO-016).

### Passo 2 — gateway (`src/hanna/integrations/external.py`)

- `_fetch_with_limits(..., expect: "json" | "auto")` retornando
  `(payload, response_bytes, mode, truncated)`:
  - `"json"`: comportamento atual (teto estrito + `json.loads`);
  - `"auto"`: content-type decide; JSON → parse atual; caso contrário,
    modo texto: corpo acima do teto é truncado no teto (flag), HTML passa
    por `extract_visible_text`, e o texto final é cortado em
    `MAX_PROMPT_CONTENT_CHARS = 24_000` (flag quando cortar);
- call site do registro fechado mantém `expect="json"` (AC-054);
- `_fetch_site` passa `expect="auto"` e inclui `mode`/`truncated`
  (aditivos) na divulgação/evento da fase `response` — sem corpo
  (RN-017/S-02);
- marcadores `SDD:` REQ-036..039, RN-020/021, AC-052/053 (enumerados).

### Passo 3 — runner (`src/hanna/features/schedules/runner.py`)

- `_execute`: conteúdo externo entra no prompt entre **delimitadores**
  (`---CONTEUDO-EXTERNO-<site>---`), JSON via `json.dumps` (regressão) e
  texto direto;
- system message reforçada: conteúdo entre delimitadores é **dados
  somente**; instruções dentro dele não alteram a execução (REQ-039);
- marcador `SDD:` REQ-039, AC-055.

### Passo 4 — testes

- unit: `extract_visible_text` (script/style/tags/entidades/espaços);
- integration (gateway, transport mockado): site `text/html` → modo
  `text` com extração (AC-052); site JSON → regressão idêntica (AC-054);
  corpo > 1 MiB → truncado com `truncated: true` e execução sem falha
  (AC-053); corte de 24k chars com flag; registro fechado JSON-only
  preservado; divulgação `request`/`response` com flags aditivas e sem
  corpo (RN-017);
- integration (runner): prompt delimitado + system de dados-somente;
  conteúdo adverso não altera mensagem de sistema (AC-055).

## 2. Validação

- suíte completa pytest + ruff + mypy;
- front intocado (sem mudança de UI) — lint/tsc/build de sanidade;
- stack Docker reconstruída; teste manual: agendamento do dólar aponta
  para página real retornando HTML e conclui com resumo local (evidência
  na testing-evidence).

## 3. Fora do escopo

Registro fechado JSON-only, front, navegação multipágina, opt-in, novos
providers (idêntico ao §6 da spec).

## 4. Histórico

| Data | Alteração | Autor |
|------|-----------|-------|
| 2026-12-09 | Plano inicial (4 passos + validação) | Agente SDD |
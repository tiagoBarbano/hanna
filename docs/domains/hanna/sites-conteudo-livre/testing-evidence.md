# Evidências de teste — Sites permitidos com conteúdo livre

- **Run:** `sites-conteudo-livre`
- **Data:** 2026-12-09
- **Spec:** `docs/domains/hanna/sites-conteudo-livre/specification.md`
- **Plano:** `docs/domains/hanna/sites-conteudo-livre/implementation-plan.md`

## 1. Suítes automatizadas

| Validação | Resultado |
|-----------|-----------|
| `pytest` (completa) | **336/336** (baseline 316 + 20 novos) |
| `ruff check src tests` | limpo |
| `mypy` | limpo (150 arquivos) |
| Front (lint/tsc/build) | limpos (front sem alterações — sanidade) |

### Novos testes

| Arquivo | Cobertura | AC |
|---------|-----------|-----|
| `tests/unit/test_web_text.py` (7) | script/style/tags/comentários/entidades/espaços | REQ-037 |
| `tests/unit/test_external_gateway_content.py` (12) | roteamento por content-type (HTML/plain/JSON/`+json`/ausente/registro fechado) e truncamento: rede com flag, corpo exato no teto sem flag, fronteira multibyte UTF-8 (R-02), site JSON acima do teto permanece erro (V-01), corte de 24k chars, divulgação sem corpo | REQ-036/037/038, RN-017, AC-052/053/054 |
| `tests/integration/test_schedule_runs_flow.py` (+1) | prompt com delimitadores, system de dados-somente, colisão dos delimitadores de abertura e fechamento suprimida (V-02/R-03) | REQ-039, AC-055 |

## 2. Validação na stack (Docker, 2026-12-09/10)

Stack reconstruída (`api` + `worker` — observação: o worker roda em
container próprio e precisa ser reconstruído junto com a API).

### 2.1 Regressão JSON (AC-054)

Agendamento "Pesquisar dólar e avaliar tendência" (site
`economia.awesomeapi.com.br`, JSON) executado com código novo:
**CONCLUIDA**, resumo local com cotação Bid/Ask e variação — comportamento
idêntico ao anterior.

### 2.2 Conteúdo livre HTML (AC-052)

Agendamento de teste apontando para `https://example.com` (HTML 200):

- status da execução: **CONCLUIDA**;
- resumo local: "A página é um exemplo de domínio usado em documentações
  sem necessidade de permissão…" — extração de texto visível funcionou;
- divulgação auditada (fase `response`): `mode=text`,
  `truncated=false`, `response_bytes=577`, **sem corpo** (RN-017);
- artefatos de teste (agendamento, site, execuções) removidos após a
  verificação.

### 2.3 Observação: 3xx segue como falha

Primeiro teste com `https://www.google.com.br` produziu FALHOU
"status 301" — esperado por desenho (`follow_redirects=False`, Q-T02):
o pipeline executou normalmente e o redirecionamento é tratado como
falha, não como conteúdo. Não é regressão deste run.

## 3. Questões em aberto

QO-015 (24k chars) e QO-016 (sem dependência nova) adotadas como default
da spec aprovada; sem objeção registrada até agora.

## 4. Histórico

| Data | Alteração | Autor |
|------|-----------|-------|
| 2026-12-09 | Evidências iniciais (suítes + stack) | Agente SDD |
| 2026-12-09 | Pós-revisão: R-02 (testes de fronteira: corpo == teto e multibyte UTF-8 no corte), R-03 (delimitador de abertura neutralizado + constantes nomeadas), R-04 (contagens corrigidas); 336/336 pytest, ruff/mypy limpos | Agente SDD |

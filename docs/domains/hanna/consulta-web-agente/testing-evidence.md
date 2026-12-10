# Evidências de teste — Consulta à internet pelo agente com aprovação por domínio

- **Run:** `consulta-web-agente`
- **Data:** 2026-12-10
- **Spec:** `docs/domains/hanna/consulta-web-agente/specification.md`
- **Plano:** `docs/domains/hanna/consulta-web-agente/implementation-plan.md`
- **Validação do plano:** `docs/domains/hanna/consulta-web-agente/plan-validation.md`
  (ressalvas V-01..V-07 incorporadas)

## 1. Suítes automatizadas

| Validação | Resultado |
|-----------|-----------|
| `pytest` (completa) | **406/406** (baseline 372 do run anterior + 34 novos) |
| `ruff check src tests` | limpo |
| `ruff format` (arquivos do run) | formatados |
| `mypy src` | limpo (155 arquivos) |
| Front (lint/tsc/build) | limpos |

### Novos testes

| Arquivo | Cobertura | AC/RN |
|---------|-----------|-----|
| `tests/unit/test_chat_proposals.py` (14) | validação superficial de `consultar_site`: `urls` obrigatório/lista/1–3/https, `remember` bool (QO-020/021); tipo na lista fechada | REQ-045, QO-020/021 |
| `tests/unit/test_external_gateway_fetch.py` (6) | `fetch_approved_url`: opt-in, SSRF pré-GET, divulgação sem corpo, redireção não seguida, truncamento | REQ-047, RN-017 |
| `tests/integration/test_chat_consult_flow.py` (6) | job `chat_consult`: resposta citando origem; auditoria sem corpo; falha parcial continua; falha total = mensagem + FALHOU; SSRF bloqueado sem conteúdo; alvo `site_id` via allowlist | AC-060, AC-062 |
| `tests/unit/test_approval_service.py` (4) | merge atômico V-01 sob `decision_options`; ignorado em outras operações; `deny` ignora | REQ-046 (D-3) |
| `tests/integration/test_chat_proposals_flow.py` (5) | despacho `consultar_site` (sem lembrar → URL; com lembrar → allowlist + `site_id`); fast path (habilitado dispensa cartão; desabilitado/desconhecido → cartão com `question` — V-04) | AC-060, AC-061, QO-020 |

## 2. Validação ao vivo (stack Docker: api + worker + front + llama-server)

<!-- TODO: preencher após execução de /tmp/opencode/live_consult.py -->

## 3. Observações

- O prompt de detecção precisou de reforço explícito para `consultar_site`:
  o modelo local (Qwen2.5-7B-Instruct) não identificava a intenção com o
  prompt herdado de `chat-que-age`. Correção commitada (`4739312`):
  instrução explícita + exemplo de `consultar_site`. Caso real passou a
  propor a ação; pergunta geral continua sem falso positivo (testado
  diretamente no modelo).
- Na primeira execução de AC-061 ao vivo, o "lembrar" não surtiu efeito:
  a solicitação foi aprovada pelo container `api` construído **antes** do
  refino `payload_patch` (merge flat `remember` em vez de
  `decision_options.remember`), e o executor novo (worker) leu o caminho
  novo. Não é defeito de código — ambos os containers foram
  reconstruídos com o código commitado e a execução foi repetida.

## 4. Histórico

| Data | Alteração | Autor |
|------|-----------|-------|
| 2026-12-10 | Evidências iniciais: suítes 406/406; reforço do prompt de detecção | Agente SDD |

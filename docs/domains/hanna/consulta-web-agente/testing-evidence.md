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
| `pytest` (completa) | **408/408** (baseline 372 do run anterior + 36 novos) |
| `ruff check src tests` | limpo |
| `ruff format` (arquivos do run) | formatados |
| `mypy src` | limpo (155 arquivos) |
| Front (lint/tsc/build) | limpos |

### Novos testes

| Arquivo | Cobertura | AC/RN |
|---------|-----------|-----|
| `tests/unit/test_chat_proposals.py` (14) | validação superficial de `consultar_site`: `urls` obrigatório/lista/1–3/https, `remember` bool (QO-020/021); tipo na lista fechada | REQ-045, QO-020/021 |
| `tests/unit/test_external_gateway_fetch.py` (6) | `fetch_approved_url`: opt-in, SSRF pré-GET, divulgação sem corpo, redireção não seguida, truncamento | REQ-047, RN-017 |
| `tests/integration/test_chat_consult_flow.py` (8) | job `chat_consult`: resposta citando origem; auditoria sem corpo; falha parcial continua; falha total = mensagem + FALHOU; SSRF bloqueado sem conteúdo; alvo `site_id` via allowlist; regressões R-01/R-02 da revisão independente | AC-060, AC-062 |
| `tests/unit/test_approval_service.py` (4) | merge atômico V-01 sob `decision_options`; ignorado em outras operações; `deny` ignora | REQ-046 (D-3) |
| `tests/integration/test_chat_proposals_flow.py` (5) | despacho `consultar_site` (sem lembrar → URL; com lembrar → allowlist + `site_id`); fast path (habilitado dispensa cartão; desabilitado/desconhecido → cartão com `question` — V-04) | AC-060, AC-061, QO-020 |

## 2. Validação ao vivo (stack Docker: api + worker + front + llama-server)

Executada via API real (login single-user → conversa → turnos → detecção
por job → aprovação → varredura → fetch → inferência local), com estado
verificado no banco. Modelo: Qwen2.5-7B-Instruct (local, porta 8080).

| AC | Resultado | Evidência |
|----|-----------|-----------|
| AC-063 | ✅ | Turno geral ("O que você pode fazer por mim?") → detecção `chat_proposal_detect_none`; zero propostas `consultar_site` (3 execuções independentes) |
| AC-060 | ✅ | "consulte https://example.com…" → cartão `consultar_site` com `urls=['https://example.com']` → aprovar **sem** lembrar → job `chat_consult` CONCLUIDA ("1 fonte(s)") → resposta citando a origem; `example.com` **não** entrou na allowlist (4 execuções) |
| AC-061 | ✅ | "consulte https://example.net…" → cartão → aprovar **com lembrar** → site na allowlist (`example.net`, `enabled=t`) → 2ª pergunta do mesmo domínio **sem novo cartão**: atividade `chat_consult_fastpath` registrada (hosts/site_ids), `cartões de consulta total=1` (run `sh_260589788001`) |
| AC-062 | ✅ | "consulte https://localhost/admin…" → aprovar → atividade `chat_consult` **FALHOU** com `bloqueado (ssrf_blocked)`; mensagem no chat "Não foi possível consultar a internet: …"; nenhum site criado para o alvo; corpo nunca registrado |

Defesas adicionais observadas ao vivo (além do escopo do AC):
- URL com porta não-default (`localhost:8443`) rejeitada na validação de
  URL com erro claro no chat, antes de qualquer egress;
- fast path também observado em execuções anteriores com `example.org`
  (domínio já na allowlist): turno direto sem cartão.

Nota de ambiente: a detecção de intenção por modelo local 7B é
não-determinística em alguns turnos (o parser e o fluxo estão corretos —
repetições do mesmo turno geraram proposta nas demais execuções). O
reforço do prompt de detecção (commit `4739312`) tornou o gatilho
robusto para o caso principal.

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

## 4. Revisão independente (2026-12-10)

Veredito: **APROVADO COM RESSALVAS** — sem bloqueadores de código
(`independent-review.md`). Todas as ressalvas V-01..V-07 verificadas como
resolvidas. Achados acionáveis corrigidos (commit pós-revisão):

- **R-01 (sugestão→corrigido):** payload malformado do `chat_consult`
  agora é registrado e encerrado sem atividade pendurada.
- **R-02 (sugestão→corrigido):** falha da inferência local falha a
  atividade e avisa no chat (sem `EM_ANDAMENTO` permanente).
- **R-03 (sugestão→corrigido):** atividade `chat_consult_fastpath`
  registrada antes do enfileiramento do job.
- **R-04 (sugestão→corrigido):** decisão documentada no código — o alvo
  é o URL do site da allowlist (o que o usuário autorizou).
- **R-05 (obrigatório→corrigido):** nomes de testes em
  `traceability.md`/`testing-evidence.md` conferidos contra a suíte;
  marcador AC-063 adicionado ao teste sem-falso-positivo; §2 preenchida
  com a validação ao vivo.
- R-06 atendido pela §2 (validação ao vivo do gatilho de detecção).
- R-07 informativo — sem ação.

Suíte reexecutada após as correções: **408/408**, ruff e mypy limpos.

## 5. Histórico

| Data | Alteração | Autor |
|------|-----------|-------|
| 2026-12-10 | Evidências iniciais: suítes 406/406; reforço do prompt de detecção | Agente SDD |
| 2026-12-10 | Pós-revisão independente: R-01..R-05 corrigidos; suíte 408/408 | Agente SDD |

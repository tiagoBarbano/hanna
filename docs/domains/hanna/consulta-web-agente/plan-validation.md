# Plan Validation — Consulta à internet pelo agente com aprovação por domínio

- **Run:** `consulta-web-agente`
- **Data:** 2026-12-10
- **Plano:** `docs/domains/hanna/consulta-web-agente/implementation-plan.md`
- **Especificações:** `specification.md` (REQ-045..048) + `analysis.md`
  (Alternativa A)

## Veredito

**APROVADO COM RESSALVAS.** O plano cobre os requisitos da spec, as
ressalvas da análise e a decisão do PO (Opção B). As premissas de código
foram verificadas diretamente (abaixo). As ressalvas V-01..V-03 devem ser
resolvidas **durante** a implementação (mecanismo, não escopo); V-04..V-07
são observações/informativas.

## 1. Cobertura requisito → passo do plano

| Requisito | Passo(s) | Avaliação |
|-----------|----------|-----------|
| REQ-045 (proposta `consultar_site` no chat) | 1, 4, 6 | PASS |
| REQ-046 (aprovação por domínio + "lembrar") | 4, 5, 6 | PASS — ver V-01 (atomicidade do merge) |
| REQ-047 (fetch seguro + resposta com citação) | 2, 3 | PASS |
| REQ-048 (local-first, sem egress não intencional) | 2, 3, 4 | PASS (fast path restrito a allowlist; D-2) |
| RN-024 (inferência local) | 3 | PASS |
| RN-025 (TTFT/UX assíncrona) | 1, 3, 4 | PASS (job pós-turno + `chat_consult` assíncrono) |
| AC-060..063 | 7 | PASS (plano de validação cobre os quatro) |
| QO-020 (default sim) | D-2 | PASS — fast path com auditoria |
| QO-021 (3 URLs) | Passo 1 | PASS |
| QO-022 (buscador v2) | §4 | PASS (fora de escopo) |
| QO-023 (rate limit) | D-5 | PASS — infra vigente (`min_request_interval_seconds=2.0`/host, verificado em `integrations/external.py:117`) |

## 2. Verificação das premissas de código

Verificadas diretamente no código-fonte (2026-12-10):

- `ApprovalDecisionRequest` existe com campo apenas `reason`
  (`features/approvals/dto/models.py:37`) — extensão aditiva viável;
- `ApprovalService.approve` → `_decide` (`service.py:86,163`) usa
  `repository.decide(request_id, new_status, now)` — **um único
  UPDATE**; o merge do payload de D-3 exige decisão de mecanismo (V-01);
- `ProposalDetector` (`proposals.py:299`) injeta repositórios/serviços —
  injeção adicional do repositório de sites para o fast path é aditiva;
- `JobService.enqueue` aceita `idempotency_key` (`jobs/service.py:43-48`)
  — idempotência do `chat_consult` viável;
- delimitadores anti-injeção são **privados** em
  `features/schedules/runner.py:42-43` — reuso exige extração (V-03);
- gateway: `_fetch_site` exige allowlist (`external.py:373-400`);
  `_fetch_with_limits` (`:510`) concentra rate limit/retry/anti-redirect/
  truncamento — `fetch_approved_url` reaproveitando-o herda todos os
  guards (premissa da análise confirmada).

## 3. Ressalvas

### V-01 — Atomicidade do merge "lembrar" (mecanismo, alta)

D-3 propõe gravar `decision_options.remember` no payload na aprovação.
O `_decide` vigente faz **um** UPDATE de status; um segundo UPDATE
criaria janela em que a solicitação já está `APROVADA` (a varredura de
30 s pode executar) mas o `remember` ainda não está no payload — o
executor leria `remember=false` por corrida. **Exigência:** estender
`ApprovalRequestRepository.decide` (ou `_decide`) para aceitar merge de
payload **na mesma instrução** (`payload = payload || $x::jsonb`), ou
equivalente atômico. Teste: aprovação com `remember=true` leaves payload
mergeado na mesma transição.

### V-02 — Fast path: host normalizado e sites habilitados (mecanismo, média)

O fast path (D-2) compara o host do URL proposto com a allowlist.
**Exigências:** (a) normalização do host com o mesmo padrão de
`normalize_url` (evita ambiguidade subdomínio/case); (b) somente sites
`enabled=true` contam como autorizados (site pausado/desabilitado não
pula aprovação); (c) a atividade `chat_consult_fastpath` deve registrar
o `site_id` e o host para auditoria. Testes para os três pontos.

### V-03 — Delimitadores compartilhados (observação obrigatória na implementação)

Os delimitadores de conteúdo externo são privados em
`schedules/runner.py`. **Exigência:** extrair os constantes + a rotina de
supressão/inserção para módulo compartilhado (ex.:
`integrations/content_guard.py`) e usar em ambos os runners — evita
divergência silenciosa entre agendamentos e chat. O Passo 3 já prevê a
extração "se houver duplicação"; aqui passa a ser **obrigatório**.

### V-04 — `question` no payload do `chat_consult` (informativa)

A pergunta original pode ser longa; o prompt final já é bounded pelo
truncamento de conteúdo, mas recomendo truncar a pergunta no enqueue
(ex.: 2.000 chars) para boundar o prompt. Decisão na implementação.

### V-05 — Estado do checkbox no refetch SSE (informativa)

O front recarrega cartões a cada evento `activity` (padrão
`chat-que-age`); o refetch substitui o estado local. **Recomendação:**
preservar a seleção "lembrar" por proposta durante o refetch (mapa por
id) ou documentar o reset. Sem impacto de segurança.

### V-06 — Guard RN-012 (informativa)

`consult_runner.py` não cria agendamentos; o conjunto autorizado do
guard não muda. Confirmar na implementação que o scan estático continua
verde sem alteração.

### V-07 — QO-023 encerrável (informativa)

O rate limit por domínio já existe no gateway; a QO-023 pode ser marcada
como "coberta pela infra vigente" na spec quando o PO confirmar.

## 4. Segurança

Plano aderente: SSRF antes de todo GET (V-02 reforça), anti-redirect
vigente, corpo nunca persistido (RN-017), delimitadores anti-injeção
(V-03 garante compartilhamento), inferência local, fast path restrito a
allowlist com auditoria. Nenhuma superfície nova de rede além do
`fetch_approved_url` (chamado apenas pelo executor a partir de aprovação
`APROVADA` com `validate_use` na borda).

## 5. Histórico

| Data | Alteração | Autor |
|------|-----------|-------|
| 2026-12-10 | Validação do plano: veredito APROVADO COM RESSALVAS (V-01..V-07) | Agente SDD |

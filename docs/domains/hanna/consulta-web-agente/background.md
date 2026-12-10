# Background — Consulta à internet pelo agente com aprovação por domínio

- **Run:** `consulta-web-agente`
- **Domínio:** hanna / chat
- **Origem:** decisão do PO (Tiago Ventura) na conversa de 2026-12-10,
  registrada no backlog (`docs/domains/hanna/backlog.md`).

## 1. Motivação

O modelo local (Qwen2.5-7B-Instruct) tem conhecimento limitado e
desatualizado. Quando o usuário pergunta algo que exigiria informação
externa (notícias, cotações, conteúdo de uma página), a HANNA hoje só
pode responder com o que o modelo "decore" — ou dizer que não sabe.
O PO avaliaram que o modelo "fica meio limitado" sem poder consultar a
internet, mesmo para sites confiáveis, e pediu uma forma mais
permissiva de acesso.

## 2. Direção escolhida pelo PO (Opção B)

Das três opções apresentadas (A: ampliar allowlist; B: aprovação por
domínio sob demanda; C: modo busca ampla), o PO escolheu a **Opção B**:

- o agente **propõe** a consulta a um site externo quando a pergunta
  exigir informação externa;
- o usuário **aprova o domínio/URL pontualmente**, com opção de
  "lembrar" o domínio para consultas futuras;
- os guards de segurança vigentes são reaproveitados (SSRF, limites de
  tamanho, mitigação de prompt injection);
- a **inferência permanece 100 % local** (RN-022): o modelo só lê o
  conteúdo trazido, nenhum conteúdo sai da máquina para inference.

## 3. Infraestrutura existente a reutilizar (nenhuma recriada)

| Componente | Onde | Uso pretendido |
|------------|------|----------------|
| Propostas de ação + aprovação | `features/chat/proposals.py`, `features/approvals` (carrier `chat_proposal`, TTL 24 h) | Novo tipo de ação `consultar_site` na lista fechada; aprovação humana antes de todo egress novo |
| Varredura de propostas | `features/chat/proposal_executor.py` (30 s, batch, idempotência) | Execução assíncrona da consulta aprovada |
| Gateway de fetch externo | `integrations/external.py` (`ExternalDataGateway`) | Fetch com limites, content-type e política de dados |
| Guard SSRF | `integrations/ssrf.py` (`normalize_url`, `assert_public_addresses`) | Bloqueio de alvos privados/locais |
| Extração de texto | `integrations/web_text.py` | Texto visível a partir do markup |
| Allowlist de sites | `features/external_sites` (RN-020) | "Lembrar domínio" cadastra o site; consultas a sites já cadastrados podem dispensar aprovação por consulta (QO-020) |
| Mitigação de prompt injection | `features/schedules/runner.py` (REQ-039/AC-055: conteúdo externo como DADOS entre delimitadores, supressão de delimitador) | Mesmo padrão aplicado à resposta do chat |
| Jobs assíncronos + SSE | `features/jobs`, tailer de atividades | Fetch não bloqueia o turno; resultado chega no chat |

## 4. Restrições de contexto

- Inferência exclusivamente local (RN-022); nada de provedores de busca
  na v1 (QO-022 — evolução futura).
- `comando_local`/sandbox fora de escopo (F-01/F-02).
- O conteúdo externo nunca entra em propostas, logs de decisão ou
  auditoria com corpo — apenas metadados (URL, tamanho, status).

## 5. Histórico

| Data | Alteração | Autor |
|------|-----------|-------|
| 2026-12-10 | Background inicial a partir da decisão do PO (Opção B) | Agente SDD |

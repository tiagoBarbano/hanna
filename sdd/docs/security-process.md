# Processo de Segurança no SDD

Este documento descreve como a segurança de software é tratada ao longo do
processo SDD. É uma visão de consulta: o processo normativo continua em
[`sdd/core/lifecycle.md`](../core/lifecycle.md) e o registro de execução em
[`sdd/core/governance.md`](../core/governance.md). A segurança não é uma etapa
extra do lifecycle: é um conjunto de atividades que atravessa as etapas
existentes, com as mesmas aprovações humanas.

## 1. Princípios

- **Evidência acima de alegação**: nenhuma conclusão de segurança sem evidência
  concreta; o que não foi verificado é marcado como tal.
- **Requisitos antes de controles**: exigências de segurança entram na
  specification como `REQ-###`/`RNF-###` e depois no código com marcadores
  `SDD:`; controles não documentados não são rastreáveis.
- **Somente-leitura por padrão**: os agentes de avaliação não alteram código,
  configuração ou infraestrutura; testes ativos exigem autorização explícita.
- **Autorização explícita para testes dinâmicos**: sem alvo em execução
  autorizado, DAST reporta `NOT_APPLICABLE` ou `INCOMPLETE` em vez de simular.
- **Bloqueio é decisão humana**: severidade descreve risco; `blocking` e
  aprovação de gate seguem política explícita e confirmação humana.
- **Sem substituição de papéis**: este processo apoia, mas não substitui,
  testes manuais de penetração nem pareceres jurídicos.

## 2. Atividades de segurança por etapa

| Etapa (lifecycle) | Atividade de segurança | Agente de apoio |
|---|---|---|
| 0 — Specification | Requisitos de segurança como `REQ`/`RNF` (autenticação, autorização, proteção de dados, auditoria); casos de abuso quando o fluxo for sensível | `sdd-security` |
| 1 — Análise | Modelagem de ameaças (STRIDE como apoio); fronteiras de confiança e integrações; tratamento de dados pessoais | `sdd-security`, `sdd-integration-contract`, `sdd-lgpd` |
| 2 — Planejamento | Mitigações, controles e riscos de segurança registrados no plano com responsáveis | `sdd-security` |
| 3 — Validação | Confirmar que o plano cobre os requisitos e mitigações de segurança da specification | — |
| 4 — Implementação | Revisão de código com foco em segurança; novas dependências avaliadas antes de uso | `sdd-security`, `sdd-vulnerability` |
| 5 — Testes | Testes de autorização e validação de entrada; revisão passiva de artefatos (OpenAPI, HAR) | `sdd-dast` (passivo) |
| 6 — Rastreabilidade | Marcadores `SDD: REQ-###/RNF-###` ligando código a requisitos de segurança | — |
| 7 — Revisão | Revisão independente da implementação; revisão dos relatórios dos especialistas | `sdd-security`, `sdd-quality-audit` |
| 8 — Checklist e PR | Evidências de segurança vinculadas ao PR; achados não validados declarados como tal | `sdd-quality-audit` |
| 9 — Implantação | Janela DAST aprovada em staging; licenças e procedência das dependências entregues | `sdd-dast`, `sdd-license-compliance` |

A coluna "Agente de apoio" é orientativa: os agentes standalone podem ser
invocados a qualquer momento e não dependem dessas etapas (ver
[`sdd/agents/README.md`](../agents/README.md), seção 5).

## 3. Agentes de segurança e o que respondem

- [`sdd-security`](../agents/sdd-security.agent.md): o desenho e o código têm
  fraquezas de segurança? (ameaças, controles ausentes, mitigações)
- [`sdd-vulnerability`](../agents/sdd-vulnerability.agent.md): dependências,
  imagens e cadeia de suprimentos trazem risco conhecido?
- [`sdd-dast`](../agents/sdd-dast.agent.md): a aplicação **em execução**
  se comporta de forma segura sob requisições reais (com autorização)?
- [`sdd-lgpd`](../agents/sdd-lgpd.agent.md): o tratamento de dados pessoais
  observa os princípios da LGPD? (apoio de engenharia, não parecer jurídico)
- [`sdd-integration-contract`](../agents/sdd-integration-contract.agent.md):
  as fronteiras de integração mantêm contratos seguros e compatíveis?
- [`sdd-license-compliance`](../agents/sdd-license-compliance.agent.md): as
  licenças e a procedência dos componentes permitem entrega e distribuição?
- [`sdd-quality-audit`](../agents/sdd-quality-audit.agent.md): revisão meta —
  os relatórios dos especialistas acima são consistentes e as evidências
  sustentam as conclusões?

## 4. Achados, severidade e bloqueio

- Cada agente reporta achados com prefixo próprio: `SEC-`, `VULN-`, `DAST-`,
  `LGPD-`, `INT-`, `LIC-`, `QA-`, no envelope comum de
  [`sdd/schemas/agent-result.schema.json`](../schemas/agent-result.schema.json).
- Severidade (`CRITICAL` a `INFO`) descreve o risco do achado; `blocking` é
  decisão de política separada e nunca é presumida pelo agente.
- Alertas de scanner automatizado são candidatos até validação contextual.
- Um achado que exige bloqueio não muda gate sozinho: o registro permanece
  `awaiting_approval` e a decisão de aprovar ou bloquear é humana, via
  `python3 sdd/scripts/control.py gate <run> <etapa> --approver <responsavel>
  --evidence <referencia>` após confirmação explícita na conversa.

## 5. Evidência e rastreabilidade

- Relatórios dos agentes são artefatos do run: vincule-os com
  `control.py artifact` e referencie a evidência nos gates de segurança.
- Requisitos de segurança no código levam marcadores
  `SDD: REQ-###/RNF-###` (ver `sdd/core/lifecycle.md`, seção "Marcadores de
  Rastreabilidade"); `REQ`/`AC` sem marcador reprovam a validação.
- Aprovações registram aprovador, data e evidência; nunca são inferidas.

## 6. Cadência e fluxo contínuo

- Acione os agentes de apoio sempre que o run tocar superfície sensível:
  autenticação, autorização, dados pessoais, pagamentos, uploads, integrações
  ou exposição pública.
- Reavalie dependências (`sdd-vulnerability`) a cada mudança de pacotes e
  imagens; reavalie contracts (`sdd-integration-contract`) a cada mudança de
  API/eventos.
- Antes de releases relevantes, execute a revisão combinada: `sdd-security`
  (desenho/implementação), `sdd-dast` (com staging e janela autorizados) e
  `sdd-license-compliance` (procedência).
- Incidentes de segurança entram no processo como nova demanda: specification
  com requisitos de correção, run próprio e reteste com os critérios do achado
  original.

## 7. Limitações conhecidas

- DAST não é teste de penetração completo: cobre superfícies observáveis em
  tempo de execução dentro do escopo autorizado.
- O kit não instala ferramentas de segurança; a disponibilidade de ZAP,
  Nuclei, Trivy etc. depende do ambiente, e a ausência é reportada como
  limitação, não como cobertura.
- Testes em produção exigem autorização explícita, janela aprovada e plano de
  reversão; por padrão, produção não é testada.
- LGPD e licenças são apoio de engenharia e governança; questões jurídicas são
  escaladas para revisão humana.

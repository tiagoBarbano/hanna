# Instruções de entrada para assistentes

Este arquivo e o ponto de entrada para as instruções canônicas do SDD.

1. Siga as [instruções compartilhadas do workspace](../../../AGENTS.md).
2. Leia os [quality gates](../../core/quality-gates.md) e o
   [ciclo de vida SDD](../../core/lifecycle.md).
3. Consulte os [standards](../../standards/) e os documentos de [contexto do
   workspace](../../../docs/workspace/) e
   [specifications](../../../docs/domains/) aplicáveis.
4. Leia o papel em `../../agents/` ou workflow em `../../workflows/`
   correspondente a atividade.

Antes de operar registros, siga `AGENTS.md` e o contrato em
`sdd/core/governance.md`; valide o run com `sdd/schemas/validate_run.py`.

Para o tratamento de segurança ao longo das etapas, consulte
[sdd/docs/security-process.md](../security-process.md).

## Agentes standalone de avaliação

Além dos agentes integrados ao ciclo de vida, o kit possui agentes avulsos
(`type: standalone` no frontmatter) que podem ser invocados a qualquer momento,
não dependem do orquestrador nem do lifecycle e operam em modo somente-leitura
por padrão. Seus relatórios seguem o envelope comum em
`sdd/schemas/agent-result.schema.json`:

- `sdd/agents/sdd-security.agent.md`: avaliação de segurança (ameaças,
  controles ausentes, mitigações).
- `sdd/agents/sdd-vulnerability.agent.md`: vulnerabilidades e cadeia de
  suprimentos (dependências, imagens, SBOM).
- `sdd/agents/sdd-dast.agent.md`: Dynamic Application Security Testing —
  segurança de aplicações e APIs em execução (testes dinâmicos autorizados,
  escopo verificável, evidências reproduzíveis).
- `sdd/agents/sdd-lgpd.agent.md`: privacidade e tratamento de dados pessoais
  (apoio de engenharia, não parecer jurídico).
- `sdd/agents/sdd-integration-contract.agent.md`: fronteiras de integração e
  compatibilidade de contratos entre serviços e sistemas.
- `sdd/agents/sdd-quality-audit.agent.md`: auditoria de qualidade,
  rastreabilidade e coerência arquitetural dos artefatos.
- `sdd/agents/sdd-reliability-resilience.agent.md`: confiabilidade e
  resiliência (disponibilidade, tolerância a falhas, backup, failover,
  RTO/RPO).
- `sdd/agents/sdd-observability-operations.agent.md`: observabilidade e
  operações (logs, métricas, tracing, alertas, dashboards, health checks,
  runbooks).
- `sdd/agents/sdd-performance-scalability.agent.md`: performance e
  escalabilidade (gargalos, banco de dados, concorrência, latência,
  capacidade).
- `sdd/agents/sdd-data-governance.agent.md`: governança de dados
  (ownership, classificação, qualidade, linhagem, retenção, ciclo de vida).
- `sdd/agents/sdd-license-compliance.agent.md`: licenças e procedência de
  software (open source, atribuições, notices, compatibilidade, provenance).

Use-os sob demanda, quando o contexto da tarefa pedir (ex.: antes de gates de
implementação para segurança; com aplicação em execução e autorização para
DAST; quando o fluxo tratar de dados pessoais para
LGPD; após mudanças de API ou contratos para integração; antes de produção
para resiliência, observabilidade e performance; ao adicionar dependências
para licenças e procedência).


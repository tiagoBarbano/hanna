# Documentação do kit SDD

Esta pasta contém documentação de entrada e consulta para os assistentes que
utilizam o kit. O processo normativo fica em `sdd/core/`, os papéis em
`sdd/agents/`, os workflows em `sdd/workflows/` e os padrões em
`sdd/standards/`.

## Conteúdo

- `ai/`: instruções de entrada e índice de consulta do processo SDD.
- `security-process.md`: processo de segurança de software atravessando as
  etapas do lifecycle, com agentes de apoio, política de bloqueio e cadência.
- `specification-writing-guide.md`: guia de redação seção a seção da
  specification funcional, usado pelo papel PRD Writer em
  [`sdd/agents/sdd-prd-writer.md`](../agents/sdd-prd-writer.md).

Não crie subpastas por ferramenta ou por agente: Copilot, Claude, Cline e
Continue devem compartilhar as instruções do kit e usar seus adaptadores
específicos quando necessário.

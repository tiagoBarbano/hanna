# Princípios do SDD

- A specification funcional aprovada e a fonte de verdade dos requisitos.
- Código, testes e baselines `as-is` evidenciam o comportamento atual; não
  aprovam comportamento futuro.
- Nenhuma aprovação humana pode ser presumida.
- Resolva decisões de escopo e conflitos antes de avançar para a etapa seguinte.
- Siga os standards aplicáveis em todas as etapas e perfis, inclusive quando o
  registro de execução não puder ser persistido.

## Precedência

Em caso de conflito, use esta ordem e reporte divergências antes de implementar:

1. Specification funcional aprovada.
2. Arquitetura aprovada.
3. Standards técnicos aplicáveis.
4. Código e testes como evidências do estado atual.

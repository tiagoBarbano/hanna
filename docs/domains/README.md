# Artefatos de negócio por domínio e feature

Organize os documentos de negócio por domínio e, dentro dele, por feature:

```text
docs/domains/<dominio>/<feature>/
├── specification.md
├── analysis.md
├── implementation-plan.md
├── traceability.md
├── sources/
└── reviews/
```

Use nomes de domínio e feature estáveis e legíveis, em `kebab-case`; não use
equipe ou chave externa como domínio. Para uma mudança que atravesse domínios,
escolha o domínio principal e referencie os demais sem duplicar a specification.

Antes de criar uma feature, procure documentos relacionados e atualize os
artefatos existentes quando cobrirem o mesmo escopo. Registre na specification
seu estado e a evidência de aprovação funcional. Somente uma specification
aprovada define o comportamento esperado para implementação.

Baselines `as-is` documentam o comportamento observado e podem ser aprovadas
somente quanto à fidelidade; não autorizam mudanças de comportamento. Para
mudar o produto, obtenha uma specification `to-be` aprovada.

Receba fontes ainda não triadas em `docs/input/inbox/` ou em
`docs/input/<dominio>/<feature>/` quando já classificadas. Após a triagem,
preserve em `sources/` os originais usados pela specification e referencie-os
nela. Arquivos de entrada, inclusive imagens e PDFs, não são specifications
aprovadas nem autorizam implementação.

Os registros de execução permanecem em `docs/plan/sdd-runs/`, mantidos
diretamente pelos agentes conforme `sdd/core/governance.md`.

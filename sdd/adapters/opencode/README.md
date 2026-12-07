# OpenCode

O OpenCode descobre agentes do projeto em `.opencode/agents/` e skills em
`.opencode/skills/<nome>/SKILL.md`. Os agentes e skills locais funcionam como
adaptadores leves: encaminham para as definições canônicas em `sdd/agents/` e
`sdd/workflows/`, sem duplicar o processo.

Os agentes podem ser selecionados pelo nome do arquivo, por exemplo
`@sdd-analysis`. As skills são carregadas sob demanda, pelo nome da pasta, como
`sdd-spec` ou `sdd-plan`.

Abra o OpenCode na raiz do worktree deste template para que ele descubra
`.opencode/`. Consulte a [documentação de agents](https://opencode.ai/docs/agents/)
e [skills](https://opencode.ai/docs/skills/) do OpenCode para detalhes.

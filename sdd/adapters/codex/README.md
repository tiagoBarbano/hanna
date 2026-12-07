# Codex

O Codex chega ao conteúdo canônico do kit por duas camadas:

1. **`AGENTS.md`** (raiz do repositório): instruções sempre ativas e ponto de
   entrada comum do workspace; encaminha para as definições em `sdd/`. É
   instalado sempre, independentemente da seleção de assistente.
2. **`.agents/skills/`**: skills no padrão aberto de agent skills (mesmo
   formato `SKILL.md` dos skills do OpenCode em `.opencode/skills/`), uma por
   workflow: `sdd-clarify`, `sdd-develop-backend`, `sdd-develop-next-app`,
   `sdd-impact`, `sdd-plan`, `sdd-publish-confluence`, `sdd-spec`,
   `sdd-spec-reverse` e `sdd-start`. Instaladas pela seleção `codex` no CLI.

Cada skill encaminha para o prompt canônico em `sdd/workflows/`, para as
instruções em `sdd/docs/ai/instructions.md` e para o contrato do run em
`sdd/core/governance.md`; o processo vive em `sdd/workflows/` e não deve ser
duplicado nos encaminhadores.

## Como o Codex descobre as skills

O Codex lê `.agents/skills` da pasta atual e de cada pasta pai até a raiz do
repositório (escopo `REPO`), além de `$HOME/.agents/skills` (pessoal). A
invocação explícita usa `$nome-do-skill` (por exemplo, `$sdd-start`); a
seleção implícita depende da `description` do `SKILL.md`. Detalhes na
documentação oficial:
[Build skills](https://developers.openai.com/codex/build-skills).

## Manutenção

Os skills do Codex espelham os do OpenCode. Ao alterar um workflow, atualize
apenas o canônico em `sdd/workflows/`; os `SKILL.md` são encaminhadores
curtos e normalmente não mudam.

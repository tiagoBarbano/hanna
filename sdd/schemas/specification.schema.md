# Schema Estrutural da Specification

Este documento define o contrato mínimo que uma `specification.md` deve
atender para ser aceita pelos gates do SDD. O contrato e normativo; o
validador operacional e
[`validate_specification.py`](./validate_specification.py).

O schema do registro de execução está em
[sdd-run.schema.json](./sdd-run.schema.json), com o validador
[validate_run.py](./validate_run.py), conforme `sdd/schemas/README.md`.

## Local e identificação

```text
docs/domains/<dominio>/<feature>/specification.md
```

Um arquivo por feature. A specification e a fonte normativa de comportamento
esperado, regras de negócio e critérios de aceite; nada além deste contrato
é obrigatório no arquivo.

## Cabecalho obrigatório

O arquivo deve iniciar com um H1 (título da funcionalidade) seguido de um
bloco de metadados em blockquote com os campos:

| Campo | Valores | Obrigatório |
|-------|---------|-------------|
| `Domínio` / `Feature` | texto livre | sim |
| `Status` | `rascunho`, `em_revisao`, `aguardando_aprovacao`, `aprovada` | sim |
| `Perfil de uso` | `to-be`, `as-is` | sim |
| `Run SDD` | caminho para `docs/plan/sdd-runs/<run-id>.json` | sim |
| `Fontes` | lista de origem do requisito | sim |

O status definitivo e a aprovação vivem no run SDD; o cabecalho e espelho
legível para humanos.

## Seções obrigatórias

As seções abaixo devem existir (numeração do template, tolerante a
variação de título):

1. **Objetivo** — resultado esperado, sem detalhes de implementação.
2. **Escopo** — com subsecoes `Incluído` e `Não incluído`.
3. **Requisitos Funcionais** — ao menos um `REQ-###`.
4. **Critérios de Aceite** — ao menos um `AC-###`.
5. **Questões em Aberto** — obrigatoriamente presente; se vazia, deve
   declarar "Nenhuma" explicitamente.
6. **Rastreabilidade** — matriz critério -> requisito -> teste.

As demais seções do template (Contexto, Atores, Pré-condições, RNF, Regras
de Negócio, Fluxos, Dados, Estados, Permissões, Integrações, Impactos,
Alternativas, Riscos, Histórico) são opcionais; quando importantes e
não aplicáveis, devem registrar a justificativa em vez de sumir.

## Identificadores

- `REQ-###`, `RNF-###`, `RN-###` e `AC-###` com três digitos.
- Únicos dentro do arquivo; não renumerar requisitos existentes (marcar
  obsoleto com justificativa).
- Todo `AC-###` deve referenciar ao menos um `REQ-###` ou `RNF-###`.
- Todo `REQ-###` referenciado em `Requisitos Funcionais` deve aparecer na
  matriz de `Rastreabilidade`.

## Regras de qualidade

- Placeholders `<...>` do template devem ser substituidos antes da
  submissao; um status `aprovada` com placeholders remanescentes e inválido.
- Baseline `as-is` (perfil de uso) documenta comportamento existente; sua
  aprovação confirma fidelidade e não define comportamento futuro.
- Factos e interpretações devem ser separaveis; questões ambíguas vão para
  "Questões em Aberto" com responsável.

## Validação

```bash
python3 sdd/schemas/validate_specification.py docs/domains/<dominio>/<feature>/specification.md
```

O validador sai com código `0` quando o contrato e atendido e `1` caso
contrário, listando cada violação. Use-o no gate de submissao
(`awaiting_approval`) e no gate de aprovação. Ele não substitui a aprovação
humana nem registra nada no run.

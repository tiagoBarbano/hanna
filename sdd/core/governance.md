# Governança do Registro de Execução SDD

## Objetivo

Definir como o processo SDD registra o andamento de uma entrega, da specification
a implantação. Este contrato pertence ao processo SDD e e independente de editor,
extensão, Jira, provedor Git, CI/CD ou ambiente de deploy.

Os agentes SDD sao os responsaveis por criar e atualizar o registro, que e um
arquivo JSON versionado no proprio repositorio. O contrato deste documento e
implementado pelo schema `sdd/schemas/sdd-run.schema.json` e validado pelo
verificador `sdd/schemas/validate_run.py`; nenhuma extensao ou plugin e
necessario. Ferramentas externas podem ler o arquivo, mas nao definem o contrato
nem inferem aprovacao, estado ou evidencia.

Operacionalmente, as transicoes podem ser registradas por
`sdd/scripts/control.py`, que aplica este contrato em codigo (criacao de run,
transicoes validadas, gates de aprovacao, historico append-only e consulta de
estado) e valida o resultado com `sdd/schemas/validate_run.py` antes de gravar.
O script nao aprova nada por conta propria e nao infere estados; este documento
permanece como fonte normativa.

O registro e obrigatorio em todas as entregas delimitadas do processo SDD.
Nao ha chave de ligacao/desligacao: o arquivo de run e criado no inicio do
trabalho e comitado junto com os artefatos da entrega.

## Local e identificador

Cada entrega delimitada tem um arquivo versionado em:

```text
docs/plan/sdd-runs/<run-id>.json
```

`run-id` e estável, único no repositório, composto por slug lowercase com
segmentos alfanumericos separados por hifens, e igual ao nome do arquivo sem
`.json`. Gere-o a partir de projeto/entrega/data; não use Jira key ou ID externo.

Com o registro obrigatorio, crie-o ao iniciar o trabalho de specification, antes
de executar uma etapa, e comite-o com os artefatos da entrega. Ao retomar uma
demanda, reutilize o mesmo run somente se projeto, escopo e fontes forem os
mesmos; caso contrário, crie nova execução.

## Contrato JSON

Este documento e a fonte normativa do contrato, incluindo semantica e
transicoes. O schema JSON operacional fica em `sdd/schemas/sdd-run.schema.json`
e a validacao estrutural e de transicoes fica no verificador
`sdd/schemas/validate_run.py`. Este documento define a semântica que essas
implementações devem respeitar.

Campos obrigatórios na raiz:

- `schemaVersion`: inteiro `1`;
- `workflow`: opcional; `full` quando omitido por compatibilidade ou `lightweight`;
- `runId`: identificador que corresponde ao nome do arquivo;
- `title`: nome curto e legível da entrega;
- `project`: nome do diretório de projeto no workspace, nunca uma key Jira;
- `createdAt` e `updatedAt`: datas RFC 3339;
- `artifacts`: referências locais/PR da execução, sem payload externo;
- `stages`: estado atual de cada etapa definida abaixo;
- `history`: eventos append-only de cada transição.

`artifacts` aceita opcionalmente `specification`, `independentReview`, `analysis`,
`implementationPlan`, `traceability`, `checklist` e `pullRequest`. Os seis
primeiros são caminhos Markdown relativos e confinados ao workspace;
`pullRequest` e somente uma URL `http`/`https` informada manualmente, sem
consulta remota.

Cada etapa exige `status`; quando diferente de `not_started`, exige também
`updatedAt`. Conforme o estado, pode registrar `approver`, `reason`,
`environment`, `version` e `evidence`.

## Etapas

Na ordem do processo:

1. `specification`
2. `analysis`
3. `implementationPlan`
4. `planValidation`
5. `implementation`
6. `testing`
7. `traceability`
8. `codeReview`
9. `deployment`

Estados permitidos:

| Etapas | Estados |
|---|---|
| `specification`, `analysis`, `implementationPlan`, `planValidation` | `not_started`, `in_progress`, `awaiting_approval`, `approved`, `changes_requested`, `blocked` |
| `implementation`, `testing`, `traceability` | `not_started`, `in_progress`, `completed`, `blocked` |
| `codeReview` | `not_started`, `in_progress`, `approved`, `changes_requested`, `blocked` |
| `deployment` | `not_started`, `ready`, `in_progress`, `deployed`, `failed`, `blocked`, `not_applicable` |

Runs sem `workflow` são interpretados como `full`. No perfil `full`, somente
`deployment` aceita `not_applicable`. No perfil `lightweight`, esse estado pode
ser usado também em `analysis`, `implementationPlan`, `planValidation` e
`traceability`; cada dispensa exige `updatedAt`, motivo, evidência não vazia e
um evento correspondente no histórico. `specification` deve estar `approved`
antes de iniciar um run leve. `implementation`, `testing` e `codeReview` nunca
podem ser dispensados.

## Gates de aprovação

- `specification`: specification nova/alterada aguarda aprovação humana funcional.
  Uma specification preexistente pode ser registrada como aprovada somente com
  evidência verificável da aprovação.
- `analysis`: validar que fontes, requisitos, evidências, incertezas e impactos
  estão completos antes do planejamento.
- `implementationPlan`: registrar o plano e submetê-lo ao responsável técnico.
- `planValidation`: conferir cobertura da specification, ausência de escopo extra
  e nenhuma regra omitida. Implementação só pode iniciar quando
  `implementationPlan` e `planValidation` estiverem `approved`.
- `implementation`: `completed` exige evidência de código dentro do escopo
  aprovado.
- `testing`: `completed` exige resultados/evidências dos testes requeridos.
- `traceability`: `completed` exige matriz atualizada e checklist preenchido, ou
  justificativas para itens não aplicáveis.
- `codeReview`: a execução registra o resultado humano observado no PR e a
  referência como evidência. Não inferir review por existir link ou merge.
- `deployment`: `deployed` exige ambiente, versão, data e evidência confirmados
  pela pessoa responsável. Merge de PR não comprova implantação.

Nenhum agente pode atribuir aprovador, data ou aprovação sem confirmação humana.
Uma aprovação registra `approver`, `updatedAt` e evidência. `changes_requested`,
`blocked` e `failed` exigem `reason`.

O perfil leve só e elegivel conforme os critérios do Manual SDD: correção local
que restaura uma specification aprovada ou mudança mecanica sem alteração de
comportamento; sem mudança de regra, contrato, dados persistidos, autorização,
segurança, integração ou arquitetura. Ao sair desses limites, interrompa e
retome o perfil `full`. O perfil reduz documentos e gates, mas não dispensa
standards aplicáveis, implementação, testes, revisão independente ou PR.

A revisão independente pré-PR deve ocorrer em contexto novo, recebendo a
specification, o diff, os testes e os standards relevantes, sem o histórico ou
as conclusoes do implementador. Salve o relatório em
`docs/domains/<dominio>/<feature>/reviews/<run-id>-independent-review.md` e
vincule o caminho relativo ao workspace em `artifacts.independentReview`. Se o
harness não oferecer contexto novo, declare
a limitação e não apresente a revisão como independente. O relatório não aprova
o PR. `codeReview` continua representando somente a revisão humana observada no
PR.

## Specification, PRD Writer e reversa

Antes de Analysis, escolha a rota apropriada:

- **Specification funcional aprovada e suficiente:** vincule-a ao run e prossiga
  para Analysis. Não reescreva nem invoque PRD Writer sem necessidade.
- **Requisito bruto, specification ausente/desatualizada ou mudança de produto:**
  use o papel PRD Writer de `sdd/agents/sdd-prd-writer.md`. Marque
  `specification.in_progress` durante a elaboração e `awaiting_approval` ao
  submeter. Pare até aprovação funcional humana.
- **Pedido para descobrir o que o sistema faz hoje:** use SDD Reverse Agent para
  produzir baseline `as-is`, com classificações e evidências. A revisão humana
  valida fidelidade, não comportamento desejado. Não use PRD Writer para inferir
  regra `to-be` a partir de código/testes. Para uma mudança futura, obtenha fonte
  ou decisão funcional e produza/aprove uma specification `to-be` antes da
  implementação.

Uma baseline reversa pode encerrar a atividade de documentação quando sua
fidelidade for aprovada, registrando `reason` como aprovação `as-is`. Isso não
libera implementação de mudança funcional.

## Transições e histórico

- Todas as etapas iniciam em `not_started`; a primeira transição e
  `specification -> in_progress`, a menos que uma specification aprovada
  preexistente seja importada com evidência e transição auditada.
- Cada mudança de estado atualiza o objeto da etapa, `updatedAt` raiz e adiciona
  exatamente um evento ao final de `history`.
- Cada evento contém `at`, `stage`, `from`, `to`, `actor` e `evidence`; `reason`
  e obrigatório em mudanças solicitadas, bloqueios, falhas e invalidacoes.
- O evento inicial da etapa `specification` registra `workflow` como `full` ou
  `lightweight`; nenhum evento posterior pode alterar esse perfil. Registros
  legados sem esse campo são interpretados como `full`.
- Eventos usam RFC 3339 e ordem estritamente crescente. `from` deve coincidir com
  o estado anterior; o último evento da etapa deve coincidir com seu estado atual;
  o último evento global deve coincidir com `updatedAt` raiz.
- A etapa seguinte não pode sair de `not_started` antes de o gate anterior ser
  terminal: Analysis após Specification; Implementation Plan após Analysis;
  Plan Validation após Implementation Plan; Implementation após ambos os gates
  do plano; Testing após Implementation; Traceability após Testing; Code Review
  após Traceability; Deployment após Code Review. No perfil leve, cada etapa
  dispensada deve transicionar para `not_applicable`, na ordem normal, antes da
  etapa seguinte.
- Ao invalidar evidência por retrabalho, reabra etapas downstream em ordem
  reversa, registrando `not_started`, motivo e eventos antes de reabrir a etapa
  upstream. Deploy `deployed`/`not_applicable` e terminal; nova entrega exige
  novo run.

Transições permitidas por grupo:

| Grupo | Transições |
|---|---|
| Documentais (`specification`, `analysis`, `implementationPlan`, `planValidation`) | `not_started -> in_progress/blocked`; somente `specification` aceita `not_started -> approved` com evidência preexistente; no perfil leve, `analysis`, `implementationPlan` e `planValidation` aceitam `not_started -> not_applicable` com motivo/evidência; demais transições documentais existentes |
| Trabalho (`implementation`, `testing`, `traceability`) | `not_started -> in_progress/blocked`; `in_progress -> completed/blocked`; no perfil leve, somente `traceability` aceita `not_started -> not_applicable` com motivo/evidência; transições de retomada/invalidation permanecem como definidas acima |
| Revisão (`codeReview`) | `not_started -> in_progress/blocked`; `in_progress -> approved/changes_requested/blocked`; `changes_requested/blocked -> in_progress`; `approved -> changes_requested/blocked` com motivo; pode ir a `not_started` por invalidação com motivo |
| Implantação (`deployment`) | `not_started -> ready/blocked/not_applicable`; `ready -> in_progress/blocked/not_applicable`; `in_progress -> deployed/failed/blocked`; `failed/blocked -> in_progress`; `deployed/not_applicable` são terminais |

## Derivacoes

- `currentStage`: primeira etapa não terminal; `null` quando todas forem
  terminais. Valor derivado, não armazenado.
- `overallStatus`, por prioridade: `blocked`; `changes_requested`;
  `awaiting_approval`; `failed`; `completed` se deploy for `deployed` ou
  `not_applicable` aprovado; `not_started` se todas as etapas estiverem nesse
  estado; caso contrário `in_progress`. Valor derivado, não armazenado.
- progresso: etapas terminais sobre nove, arredondado para percentual inteiro.
  Terminais: `approved`, `completed`, `deployed` e `not_applicable` com motivo e
  evidência; em `deployment`, `not_applicable` também exige aprovador.

## Limites

O run não recebe Jira IDs/histórias/status nem dados sincronizados. Links de PR,
testes e deploy são evidências manuais; sem integração remota. Registros não
devem conter secrets, credenciais, dados pessoais ou cópias de requisitos
externos. Estados não devem ser inferidos por Git, arquivos, PR, CI/CD ou
ambientes: cada transição é uma ação explícita do agente ou da pessoa
responsável, registrada no histórico e validada pelo contrato.

# Manual SDD

Este manual explica como conduzir uma demanda usando o processo Specification
Driven Development (SDD) deste repositório, desde a definição do requisito até a
abertura do Pull Request.

O SDD evita que uma implementação dependa de suposições: primeiro se confirma o
comportamento esperado, depois se planeja a solução, implementa, testa e registra
a rastreabilidade.

## Quando usar

Use o perfil `full` para funcionalidades novas, mudanças de requisitos ou
comportamento, alterações de contrato e mudanças que cruzem componentes ou
sistemas. O perfil `lightweight` pode ser usado somente para uma correção
localizada de baixo risco que restaure comportamento definido por specification
aprovada ou para uma alteração puramente mecanica sem mudança de comportamento.

Para ser elegivel ao perfil `lightweight`, a mudança deve ficar em um componente
e não alterar regra de negócio, API/contrato, esquema ou dados persistidos,
autorização, segurança, integração ou arquitetura. Deve haver teste relevante que
verifique a correção. Se algum critério falhar ou surgir escopo novo, pare e
retome o perfil `full` antes de ampliar a implementação.

No perfil leve, vincule a specification aprovada existente. Mantenha obrigatórios
implementação, testes, revisão independente e revisão humana do PR. Analysis,
Implementation Plan, Plan Validation e Traceability podem ser dispensados com
`not_applicable`, motivo e evidência. Standards e Definition of Done continuam
aplicáveis ao escopo; o perfil reduz artefatos e gates, não requisitos de
qualidade. Não use essa rota para criar/alterar requisitos nem contornar
aprovações pendentes.

## Antes de começar

1. Identifique o sistema e a demanda: história, card, documento, defeito ou
   comportamento a alterar.
2. Leia `sdd/docs/ai/instructions.md` e
   `sdd/core/lifecycle.md`.
3. Leia `docs/workspace/workspace-context.md` para entender os projetos e suas
   responsabilidades. Se o arquivo ainda não existir, inicialize-o a partir de
   `sdd/templates/workspace-context.md`. Use-o como contexto,
   nunca como substituto de requisitos funcionais aprovados.
4. Abra `docs/domains/<dominio>/<feature>/specification.md` e leia os
   documentos relacionados no mesmo diretório. Para mudança existente, leia
   também a rastreabilidade, as fontes preservadas em `sources/` e os
   riscos/lacunas.
5. Leia os padrões técnicos aplicáveis em `sdd/standards/`, em especial
   arquitetura, código, testes, Definition of Done e Code Review.
6. Localize o código e os testes que controlam o comportamento. A documentação
   orienta o trabalho; código e testes ajudam a entender o estado atual, mas não
   substituem requisito aprovado.

### Confirme a autoridade da especificação

Antes de planejar, confira o estado declarado no documento:

- **Validado/aprovado:** pode orientar implementação dentro do escopo aprovado.
- **Baseline técnica:** descreve comportamento encontrado em código e testes;
  não e aceite de negócio nem autorização para mudar comportamento.
- **Pendente/inferido:** exige confirmação do owner indicado antes de ser tratado
  como regra.

Se não houver especificação, se o estado não autorizar a mudança ou se houver
conflito entre requisito, arquitetura, padrões e código, registre a divergência
 e pare antes de implementar. Peca a decisão ao responsável apropriado. Não
converta silenciosamente um comportamento observado em requisito.

## Fluxo passo a passo

### Controle da execução

Ao iniciar uma entrega, crie `docs/plan/sdd-runs/<run-id>.json` conforme o
contrato em [Registro de Execução SDD](governance.md), mantido diretamente
pelos agentes e validado por `sdd/schemas/validate_run.py`. O arquivo
versionado e a fonte SDD para etapa, status e evidências. Não inclua Jira keys,
cópias de histórias ou status do Jira. Para PR e deploy, registre links/dados
confirmados manualmente; não consulte APIs externas.

Sempre que uma etapa mudar de estado, atualize a etapa correspondente, o
`updatedAt` do registro e acrescente a transição em `history`. Registre
`approver`, data e evidência somente depois da aprovação humana explícita. Se
pedirem ajustes ou houver bloqueio/falha, registre o motivo e não avance a
próxima etapa. Use um `run-id` slug único derivado de projeto/demanda/data,
nunca uma Jira key. Inicialize nove etapas como `not_started`; no primeiro
commit de trabalho, registre a transição inicial em `history`. O registro e
commitado com os artefatos da demanda.

Depois de alterar um run, execute
`python3 sdd/schemas/validate_run.py docs/plan/sdd-runs/<run-id>.json`. Se o
arquivo já estiver inválido, pare e solicite um checkpoint válido; não reordene
nem reescreva o histórico append-only. Em caso de conflito com outra alteração,
releia o arquivo e reavalie antes de editar. O validador não corrige dados nem
infere aprovações, evidências ou timestamps.

### 1. Especificar o resultado esperado

Descreva o que a pessoa usuaria ou sistema precisa obter, os cenários de sucesso
e erro, as regras, restrições e critérios de aceite observáveis. Mantenha a
especificação funcional independente de decisões técnicas, a menos que sejam
restrições existentes que precisem ser preservadas.

Primeiro escolha a rota:

- Se a solicitação pedir para descobrir/documentar o que o sistema faz hoje,
   acione **SDD Reverse Agent**. Ele produz baseline `as-is` com evidências e
   submete-a a revisão de fidelidade; isso não define comportamento futuro nem
   autoriza implementação. Se depois for pedida mudança, obtenha fonte/decisão
   funcional e só então acione PRD Writer para produzir a specification `to-be`.
- Se a entrada for uma solicitação bruta, ou não houver specification funcional
   aprovada/atual, acione o papel **PRD Writer** conforme
   `sdd/agents/sdd-prd-writer.md`. Ele transforma as fontes em rascunho de specification;
   não aprova nem implementa. Atualize uma specification existente quando a
   funcionalidade já estiver documentada, sem criar fonte duplicada.
- Se existir specification aprovada e suficiente, reutilize-a e não rode o PRD
   Writer de novo. Se for uma mudança só técnica, registre por que a specification
   funcional continua cobrindo a demanda.

Depois, solicite aprovação ao responsável funcional. No run, use
`specification.in_progress` durante a elaboração, `awaiting_approval` ao submeter
e `approved` somente após decisão humana explícita. O papel PRD Writer não pode
atribuir aprovador ou aprovação por conta própria.

**Gate:** os critérios de aceite estão claros e foram confirmados por quem pode
decidir o comportamento? Se não, registre as perguntas e aguarde a resposta.
Registre a specification vinculada e mantenha o gate `awaiting_approval` até a
confirmação; não atribua aprovador ou data por inferência.

### 2. Produzir a análise

Crie o documento de análise antes de alterar código em
`docs/domains/<dominio>/<feature>/analysis.md`, junto da specification da
feature.
Referencie a specification funcional aprovada e os IDs dos critérios
pertinentes. A specification e a fonte normativa única para comportamento,
regras de negócio e critérios de aceite; não copie esses conteúdos para a
análise.

A análise descreve como os requisitos aprovados se relacionam com o sistema
existente. Registre, conforme aplicável:

- áreas, componentes, contratos e integrações afetados por cada critério;
- comportamento atual relevante, com referências verificáveis a código, testes
   ou documentação;
- impactos técnicos, dependências, restrições e riscos;
- lacunas, conflitos ou decisões pendentes, indicando quem deve resolve-los.

Use uma matriz de impacto para manter a ligacao sem duplicar requisitos:

| Critério da specification | Área afetada | Estado atual e evidência | Impacto ou risco |
|---|---|---|---|
| [ID do critério] | [componente/contrato] | [fato e referência] | [impacto técnico] |

Separe fatos observados de interpretações. Se a análise revelar comportamento
esperado ausente, contraditorio ou ambíguo, registre a questão e pare a etapa
dependente. Atualize a specification somente após decisão do responsável
funcional e nova aprovação; não resolva a lacuna introduzindo requisito na
análise. Nesta etapa não se implementa código.

**Gate:** os critérios aprovados estão mapeados para as áreas afetadas? Os fatos
do estado atual tem evidência? Riscos, conflitos e decisões pendentes estão
explícitos, sem requisito funcional novo ou duplicado? Vincule a análise ao run
e registre sua aprovação somente após a confirmação humana exigida pelo owner da
demanda.

### 3. Planejar a implementação

Crie o plano técnico em
`docs/domains/<dominio>/<feature>/implementation-plan.md`, pareado
com a análise. Use a specification para os requisitos
e a análise para os impactos e evidências do estado atual. Indique componentes
e fronteiras afetados, alterações previstas, contratos, dados, integrações e
estratégia de testes. Explique decisões arquiteturais relevantes e liste o que
fica fora do escopo.

**Gate de validação:** compare plano e especificação. Confirme que todos os
critérios estão cobertos e que não foram adicionadas funcionalidades nem regras
não aprovadas. Se houver lacuna ou conflito, ajuste os documentos e valide de
novo antes de codificar.
Mantenha specification, análise e plano com estados/gates independentes; a
implementação só inicia quando os gates obrigatórios estiverem `approved`.
Registre `implementationPlan.awaiting_approval` e aguarde aprovação humana do
plano. Mantenha `planValidation.not_started` até `implementationPlan.approved`.
Depois inicie `planValidation.in_progress`, conclua a comparacao e submeta
`planValidation.awaiting_approval`. Somente a confirmação humana permite
`planValidation.approved`, com aprovador, data e evidência. Uma lacuna bloqueia
a validação; a aprovação do plano sozinha não autoriza implementar.

### 4. Implementar dentro do escopo

Implemente somente o comportamento aprovado e descrito pela especificação e
plano validados. Siga arquitetura e padrões do sistema, reutilize componentes
adequados e evite refatorações sem relação com a demanda. Se durante o trabalho
surgir uma decisão nova, pare nesse ponto: atualize análise/plano e obtenha a
validação necessária antes de ampliar o escopo.
Atualize `implementation.status` para `in_progress` ao iniciar e `completed`
quando o código previsto estiver pronto para validação. Persista cada transição
no run; se houver bloqueio, registre o motivo.

### 5. Testar cada critério

Associe cada critério de aceite a um ou mais testes. Cubra sucesso, erros e
casos limite relevantes; escolha testes unitários, slice, integração ou E2E de
acordo com a fronteira exercitada e `sdd/standards/testing/java-test-strategy.md`.
Execute os testes focados primeiro e depois os gates de qualidade aplicáveis ao
módulo. Registre o que foi executado e qualquer verificação bloqueada.
Atualize `testing` no run; marque `completed` somente com os resultados/evidências
exigidos. Falhas impeditivas ficam `blocked` com motivo e não avancam para review.

Um teste que apenas confirma o comportamento atual não aprova por si só uma
regra funcional. Testes com dependências externas simuladas também não
comprovam, isoladamente, compatibilidade com o contrato ou ambiente real.

### 6. Atualizar rastreabilidade e checklist

Atualize a matriz em
`docs/domains/<dominio>/<feature>/traceability.md` para relacionar
requisito/critério, implementação e teste. Se algum item não se aplicar ou
permanecer sem cobertura, explique o motivo e registre a lacuna; não marque como
concluído sem evidência.

Preencha o checklist da entrega, incluindo Definition of Done e verificações
específicas do sistema. A rastreabilidade e o checklist complementam os testes,
não os substituem. Atualize `traceability` no run para `in_progress` e depois
`completed`, anexando matriz/checklist ou justificando itens não aplicáveis.

### 7. Revisão pré-PR

Delegue primeiro uma revisão independente ao SDD Review Agent em uma sessão
nova. Passe somente a specification, o diff, os testes e os standards
relevantes; não compartilhe o histórico, raciocinio ou conclusoes do
implementador. Salve o relatório em
`docs/domains/<dominio>/<feature>/reviews/<run-id>-independent-review.md` e
vincule-o em `artifacts.independentReview`. Se o harness não oferecer contexto novo, declare
a limitação; não apresente uma revisão no mesmo contexto como independente. O
agente não altera código nem aprova o PR.

Revise a mudança com `sdd/standards/quality/definition-of-done.md` e
`sdd/standards/quality/code-review.md`. Confirme escopo, segurança, arquitetura,
observabilidade, testes e documentação. Esta revisão local/pré-PR não equivale a
aprovação humana do Pull Request; ainda não marque `codeReview.approved`.

### 8. Checklist, PR e code review

Preencha o checklist da entrega, incluindo DoD e verificações específicas do
sistema. Abra o PR com links para specification, análise, plano, run, testes e
pendências. Ao abrir/submeter o PR para revisão, marque `codeReview` como
`in_progress`. Registre `approved` ou `changes_requested` somente conforme a
revisão humana observada; `changes_requested` exige motivo e evidência. O
processo não consulta nem altera o PR automaticamente.

### 9. Implantar e encerrar

Registre `deployment` como `ready` quando os gates anteriores estiverem
aprovados e `in_progress` durante a implantação. Só use `deployed` depois de
confirmar ambiente, versão e evidência com a pessoa responsável. Falha/bloqueio
fica registrado com motivo. Merge do PR não e evidência suficiente de deploy.
Se implantação estiver fora do escopo, use `not_applicable` somente com
aprovador, motivo e evidência; nunca declare `deployed` nesse caso.

## Artefatos e localização

| Artefato | Para que serve | Localização usual |
|---|---|---|
| Especificação/PRD | Comportamento esperado e critérios aprovados | `docs/domains/<dominio>/<feature>/specification.md` |
| Análise | Requisitos, cenários, impactos, riscos e perguntas | `docs/domains/<dominio>/<feature>/analysis.md` |
| Plano técnico | Componentes e estratégia de implementação e testes | `docs/domains/<dominio>/<feature>/implementation-plan.md` |
| Código e testes | Realizacao e evidência dos critérios | Módulo do sistema em `src/` |
| Rastreabilidade | Liga requisito, código e teste | `docs/domains/<dominio>/<feature>/traceability.md` |
| Checklist e PR | Evidência de DoD, revisão e entrega | Checklist da demanda e Pull Request |
| Registro da execução | Status por etapa, aprovação, datas, histórico e evidências | `docs/plan/sdd-runs/<run-id>.json` |

Os nomes qualificados evitam colisao entre sistemas. Preserve convenções
existentes no sistema e adicione links entre artefatos para manter a navegação.

## Usando os agentes SDD no VS Code

Quando os agentes especializados estiverem disponíveis, selecione o **SDD
Orchestrator** como ponto de entrada para uma demanda completa. Informe o
sistema, a fonte do requisito, o estado/aprovação da especificação e a mudança
esperada. O orquestrador pode encaminhar partes delimitadas aos agentes de
análise, contexto, impacto, especificação, implementação, revisão e validação.

Mantenha as etapas separadas e aprove os gates antes de avançar. Em particular,
não solicite implementação enquanto requisito e plano não estiverem validados.
Agentes especialistas não substituem aprovação de Produto, owners técnicos ou
execução dos testes.

### Qual agente usar em cada etapa

O **SDD Orchestrator** coordena uma demanda completa. Também e possível chamar
um especialista diretamente quando a tarefa estiver delimitada. Use a matriz
abaixo como roteamento; os gates de aprovação continuam valendo mesmo quando o
Orchestrator coordena o fluxo.

| Etapa do SDD | Agente recomendado | Como usar |
|---|---|---|
| Definir/entender o requisito | **SDD Context Agent**; **SDD Analysis Agent** quando a entrada for story, Jira, PDF ou documento | Consolidar requisito, fonte, contexto e dúvidas; não presumir regra ausente. |
| Recuperar comportamento atual | **SDD Reverse Agent** | Registrar baseline `as-is` com evidências no run; aprovar apenas fidelidade, nunca inferir requisito `to-be` ou liberar implementação. |
| Analisar impactos | **SDD Impact Agent** | Identificar impactos funcionais, técnicos e de especificação, riscos e lacunas. |
| Criar specification a partir de requisito bruto | Papel **PRD Writer** de `sdd/agents/sdd-prd-writer.md` | Preparar specification funcional; não aprova nem implementa; aguardar confirmação do owner. |
| Atualizar specification técnica existente | **SDD Specification Agent** | Atualizar documento SDD dentro dos requisitos aprovados; não redefinir regra de negócio. |
| Produzir o plano técnico | **SDD Orchestrator**, com apoio do **SDD Impact Agent** | Não há agente dedicado a plano no catálogo atual. Pedir ao Orchestrator para gerar o plano com base na análise e nos impactos e revisar com a equipe antes do gate. |
| Validar especificação e plano antes do código | **SDD Validation Agent** | Conferir rastreabilidade e cobertura requisito-specification-plano-evidência; resolver lacunas antes de liberar implementação. A aprovação funcional continua sendo do owner. |
| Implementar e cobrir com testes | **SDD Implementation Agent** | Implementar somente a especificação e o plano aprovados; executar os testes focados e reportar verificações que não puder executar. |
| Revisar a implementação | **SDD Review Agent** | Revisar aderência a specification, padrões, arquitetura e testes; corrigir ou encaminhar achados antes do PR. |
| Validar rastreabilidade final | **SDD Validation Agent** | Confirmar ligacao entre requisito, especificação, código, testes e evidências finais. |

Casos condicionais: use **SDD Reverse Agent** para recuperar uma baseline `as-is`
a partir de código/testes quando ela estiver ausente ou desatualizada; ela requer
revisão de fidelidade. Para mudar comportamento, produza depois uma specification
`to-be` aprovada a partir de fonte funcional. Para implementação
React/Next.js/TypeScript, use **SDD Frontend Developer Agent** depois da
aprovação da especificação e do plano. Use **SDD Jira Workflow Agent** somente
quando a demanda pedir explicitamente uma inspecao ou mudança de status no Jira,
e **SDD Confluence Publisher** quando pedir publicação no Confluence. Esses
agentes não substituem etapas do fluxo.

### Prompts de partida
Informe somente a demanda ou o objetivo da etapa. Identifique os artefatos e o
run existentes, consulte as instruções aplicáveis e registre o trabalho no run
`docs/plan/sdd-runs/<run-id>.json`. Pergunte apenas quando faltar uma decisão
ou informação que não possa ser obtida nos documentos do projeto.

**Etapa 0 — Confirmar, criar ou atualizar uma specification funcional:**

> SDD Orchestrator: prepare ou atualize a Specification funcional para
> [sistema/feature]. Reutilize uma Specification aprovada e suficiente, se
> existir; caso contrário, assuma o papel PRD Writer e submeta o rascunho para
> aprovação funcional. Não implemente.

**Etapa 1 — Analisar uma demanda, sem implementar:**

> Análise [demanda] conforme a Etapa 1 do processo e produza o mapa de impactos
> e evidências. Não implemente nem crie requisitos.

**Etapa 2 — Produzir o plano, depois das aprovações necessárias:**

> Produza o plano de implementação conforme a Etapa 2 do processo e submeta-o
> para aprovação. Não implemente.

**Etapa 3 — Validar o plano antes da implementação:**

> Valide o plano conforme a Etapa 3 do processo e registre o resultado. Não
> implemente nem aprove sem decisão humana.

**Etapa 4 — Implementar uma demanda pelo perfil `full`:**

> Implemente a demanda conforme a Specification aprovada, o plano validado e os
> standards do projeto. Se surgir divergência ou escopo novo, pare e consulte o
> responsável.

**Etapa 5 — Executar testes e registrar resultados:**

> Execute os testes previstos para a demanda e registre comandos, resultados e
> bloqueios conforme a Etapa 5. Não declare cobertura sem evidência.

**Etapa 6 — Atualizar rastreabilidade e checklist:**

> Atualize a rastreabilidade e o checklist da entrega conforme a Etapa 6,
> vinculando as evidências e justificando lacunas ou itens não aplicáveis.

**Rota condicional — Fazer uma pequena correção pelo perfil `lightweight`:**

> Avalie se a correção e elegivel ao perfil `lightweight` e siga os critérios e
> gates definidos no processo. Se não for elegivel ou surgir escopo novo, use o
> perfil `full`.

**Etapa 7 — Revisar a implementação:**

> Revise a implementação conforme a Etapa 7 do processo e registre os achados.
> Faca a revisão independente em uma sessão nova; não aprove o PR.

**Etapa 8 — Completar o checklist e abrir o PR:**

> Complete o checklist e prepare o PR conforme a Etapa 8 do processo. Registre
> somente resultados de revisão humana que estejam confirmados.

**Etapa 9 — Registrar o deployment:**

> Registre o deployment confirmado conforme a Etapa 9 do processo. Não infira
> deploy por merge ou CI.

**Rota condicional — Reversa, para documentar o comportamento existente:**

> Documente o comportamento atual de [funcionalidade] conforme a rota Reverse.
> Vincule evidências e submeta a baseline para revisão humana de fidelidade;
> não implemente nem infira comportamento futuro.

## Registro de execução

O andamento da entrega fica registrado em
`docs/plan/sdd-runs/<run-id>.json`, um JSON versionado mantido diretamente
pelos agentes: o contrato e os gates estão em
[governance.md](governance.md), o schema em
`sdd/schemas/sdd-run.schema.json` e a validação em
`sdd/schemas/validate_run.py`. Não há extensão, plugin nem chave de
configuração: registre no run apenas transições e fatos observados, e
valide o arquivo após cada alteração.

Para as operações do dia a dia existe `sdd/scripts/control.py` (`new`,
`start`, `set`, `request`, `gate`, `artifact`, `status`), que aplica a
máquina de estados, os gates e o histórico append-only em código e valida o
resultado com o contrato antes de gravar; o fluxo de aprovação é mediado por
`request` (pedido ao humano) e `gate` (registro após confirmação explícita).
No perfil `lightweight`, `new --workflow lightweight` exige a specification
pré-aprovada (`--approver` + `--evidence`), `artifact` vincula os artefatos
ao run e as etapas dispensáveis saem por
`set <etapa> not_applicable --reason ... --evidence ...`.

## Exemplo deste repositório
Use o [índice de domínios e features](../../docs/domains/README.md) para localizar
documentos. Verifique o estado e a evidência de aprovação antes de tratar uma
specification como fonte de comportamento esperado.

## Referências

- [Processo SDD](lifecycle.md)
- [PRD Writer](../agents/sdd-prd-writer.md)
- [Índice de domínios e features](../../docs/domains/README.md)
- [Definition of Done](../standards/quality/definition-of-done.md)
- [Code Review](../standards/quality/code-review.md)

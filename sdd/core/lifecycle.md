# Specification Driven Development (SDD)

## Objetivo

Toda funcionalidade deve ser desenvolvida seguindo um processo orientado por especificação.

A especificação funcional é a única fonte de verdade para os requisitos de negócio.

Nunca implemente uma funcionalidade diretamente a partir de um pedido do usuário sem antes analisar sua especificação.

O perfil padrão e `full`. Use `workflow: "lightweight"` somente para correcoes
localizadas elegiveis segundo o Manual SDD, vinculadas a uma specification
aprovada existente. Analysis, Implementation Plan, Plan Validation e
Traceability podem ser dispensadas explicitamente; implementação, testes,
revisão independente, revisão humana do PR e registro de deploy continuam
obrigatórios conforme aplicável.

## Registro da Execução

Cada demanda deve possuir um registro SDD versionado em
`docs/plan/sdd-runs/<run-id>.json`, conforme o contrato da
[execução SDD](governance.md). O registro é mantido diretamente pelos
agentes: eles atualizam etapas, estados, aprovadores, datas e evidências
durante o fluxo, validando o arquivo com `sdd/schemas/validate_run.py`.
Nenhuma ferramenta externa define o processo nem infere aprovações.

Crie-o ao iniciar a análise e atualize-o em cada transição. Nunca marque uma
aprovação sem confirmação explícita do aprovador, nem declare `deployed` sem
ambiente, versão e evidência. Se não puder persistir a transição, reporte a
falha e não declare o estado como registrado.

---

## Documentos de Entrada

Antes de iniciar qualquer implementação, leia obrigatoriamente:

- `sdd/docs/ai/instructions.md`
- `sdd/standards/*`
- `docs/domains/<dominio>/<feature>/specification.md`
- `docs/domains/<dominio>/<feature>/sources/*` quando houver fontes anexas

Caso exista conflito entre documentação e código existente, informe antes de prosseguir.

---

## Fluxo de Desenvolvimento

### Início e controle da execução

Antes de iniciar uma demanda, crie
`docs/plan/sdd-runs/<run-id>.json` conforme a
[documentação canônica do registro SDD](governance.md). O registro
versionado e a fonte SDD dos status e evidências; o agente responsável
atualiza o registro a cada transição e o valida com
`sdd/schemas/validate_run.py`. Nenhuma ferramenta externa define o processo nem
infere aprovações, evidências ou timestamps.

Não inclua Jira IDs, histórias, status ou dados sincronizados. Nenhuma aprovação
pode ser inferida: registre aprovador, data e evidência somente após confirmação
humana. Se uma transição não puder ser salva, informe a falha e não declare o
estado como persistido.

### Etapa 0 — Specification

Antes da análise, localize a specification funcional da demanda e verifique se
está aprovada e atual. Siga uma das duas rotas:

1. **Specification aprovada e suficiente:** vincule-a ao run. Registre como
	`approved` somente se houver evidência de aprovação; não deduza pelo nome,
	conteúdo ou existência do arquivo. Não acione o PRD Writer sem necessidade.
2. **Requisito bruto, specification ausente ou desatualizada:** acione o papel
	**PRD Writer** definido em `sdd/agents/sdd-prd-writer.md` para criar ou atualizar a
	specification funcional. O PRD Writer produz um rascunho, não aprova nem
	implementa. Registre `specification.in_progress` durante a elaboração,
	`awaiting_approval` ao submeter e `approved` somente após confirmação humana.

Se a solicitação for explicitamente reconstruir/documentar o comportamento
implementado, acione **SDD Reverse Agent** antes dessas rotas. Ele produz uma
baseline `as-is`, classificada por evidências, e submete-a a revisão de
fidelidade (`awaiting_approval`). Essa revisão não define comportamento futuro.
Não acione PRD Writer a partir de código/testes isolados e não avance para uma
implementação desejada enquanto não houver fonte funcional/decisão de Produto e
specification `to-be` aprovada. O PRD Writer entra somente quando essa fonte de
produto estiver disponível.

Se a fidelidade da baseline for confirmada, registre `specification.approved`
com `reason` deixando claro que e aprovação de fidelidade `as-is`, não aprovação
funcional `to-be`. Isso encerra apenas a recuperação documental. Implementação
continua bloqueada até existir uma specification funcional `to-be` aprovada.

Se a alteração for somente técnica, mas a specification funcional aprovada
continuar suficiente, não reescreva a specification; registre a justificativa
no run/análise e prossiga para análise após confirmar o gate. O **SDD
Specification Agent** pode estruturar/atualizar documentos SDD técnicos, mas não
substitui o PRD Writer quando falta definir o que o produto deve fazer.

### Etapa 1 — Análise

Objetivo:

Mapear como os critérios da specification funcional aprovada se relacionam com
o sistema existente. A specification e a fonte normativa única para
comportamento esperado, regras de negócio e critérios de aceite; a análise não
os duplica nem acrescenta requisitos.

Gerar:

```

docs/domains/<dominio>/<feature>/analysis.md

```

O documento deve conter, conforme aplicável:

- referência a specification aprovada e IDs dos critérios pertinentes;
- mapa de critérios para áreas, componentes, contratos e integrações afetados;
- comportamento atual relevante, com evidências verificáveis em código, testes
	ou documentação;
- impactos técnicos, dependências, restrições e riscos com evidência;
- alternativas técnicas relevantes que precisam de avaliação no plano, sem
	escolher arquitetura nesta etapa;
- lacunas, conflitos ou decisões pendentes, indicando quem deve resolve-los.

Separe fatos observados de interpretações. Se a análise revelar comportamento
esperado ausente, contraditorio ou ambíguo, registre a questão e interrompa a
etapa dependente. Atualize a specification somente após decisão do responsável
funcional e nova aprovação; não resolva a lacuna introduzindo um requisito na
análise.

Não implemente código nesta etapa.

Gate: os critérios aprovados estão mapeados para as áreas afetadas? Os fatos do
estado atual tem evidência? Riscos, conflitos e decisões pendentes estão
explícitos, sem requisito funcional novo ou duplicado?

Após Specification estar aprovada e vinculada, marque `analysis` como
`in_progress`. Ao concluir a análise, vincule o documento e atualize a etapa
para `awaiting_approval`; somente uma confirmação humana permite marcar
`approved`.

---

### Etapa 2 — Planejamento

Objetivo:

Transformar a análise em um plano técnico.

Gerar:

```

docs/domains/<dominio>/<feature>/implementation-plan.md

```

O plano deve conter:

- arquitetura proposta em nível suficiente para explicar componentes, fronteiras,
	fluxos de dados e integrações afetados;
- alternativas técnicas viáveis consideradas e justificativa da opção escolhida,
	incluindo trade-offs relevantes de complexidade, custo, desempenho,
	escalabilidade e operação;
- riscos técnicos, modos de falha e limites conhecidos, com mitigações, controles
	ou decisões pendentes e seus responsáveis, incluindo segurança e escalabilidade
	quando aplicáveis;
- componentes envolvidos;
- classes novas;
- classes alteradas;
- endpoints;
- DTOs;
- entidades;
- serviços;
- repositórios;
- integrações;
- eventos;
- alterações de banco;
- estratégia de testes.

Justifique decisões arquiteturais relevantes.
Avalie as alternativas quando houver mais de uma opção técnica viável. Se uma
restrição aprovada determinar a solução ou não houver alternativa real, registre
essa justificativa. Não invente métricas, riscos ou mitigações; registre
incertezas e bloqueie a aprovação do plano quando uma lacuna crítica impedir a
avaliação. Mantenha requisitos funcionais e decisões aprovadas na Specification;
não promova uma preferencia técnica a requisito de produto.

Registre a specification e a análise como artefatos vinculados. Marque
`implementationPlan` como `awaiting_approval` ao submeter o plano e aguarde a
aprovação humana do responsável técnico. Somente depois de
`implementationPlan.approved`, inicie `planValidation.in_progress`.
Aprovação do plano não substitui a aprovação da validação nem autoriza implementar.

---

### Etapa 3 — Validação

Pré-condição: `implementationPlan.approved`. Mantenha `planValidation` como
`not_started` enquanto o plano aguarda aprovação. Ao iniciar a comparacao,
registre `planValidation.in_progress`.

Compare o plano com a especificação e com o mapa de impactos da análise. Use a
especificação para validar o comportamento e os critérios; use a análise para
confirmar que as áreas afetadas e os fatos do estado atual foram considerados.

Confirme que:

- todos os requisitos estão cobertos;
- nenhuma funcionalidade extra será implementada;
- nenhuma regra de negócio foi omitida;
- alternativas técnicas e trade-offs relevantes foram considerados, ou sua
	não aplicabilidade foi justificada;
- riscos, limites e mitigações técnicas relevantes estão registrados, com
	lacunas e responsáveis explicitados.

Caso exista qualquer inconsistência, interrompa a implementação.

Ao concluir a comparacao, vincule a evidência e marque
`planValidation.awaiting_approval`; somente a confirmação humana autoriza
`planValidation.approved`.

---

### Etapa 4 — Implementação

Implemente apenas o que está previsto em:

- `docs/domains/<dominio>/<feature>/specification.md`
- `docs/domains/<dominio>/<feature>/implementation-plan.md`

A specification define o comportamento esperado. A análise fornece contexto
dos impactos e evidências do estado atual; não é uma fonte adicional de
requisitos. Se o plano ou a análise divergirem da specification, interrompa e
resolva a divergência antes de implementar.

Sempre seguir os padrões definidos em `sdd/standards/`.

Reutilize componentes existentes sempre que possível.

Evite alterações fora do escopo.

Marque o código implementado com os marcadores de rastreabilidade definidos na
seção `Marcadores de Rastreabilidade` no fim deste arquivo: cada requisito
funcional, regra de negócio e requisito não funcional implementado deve ter ao
menos um comentário `SDD:` apontando para o(s) ID(s) coberto(s).

Marque `implementation` como `in_progress` somente depois dos gates documentais
necessários estarem `approved`; marque `completed` quando o escopo aprovado
estiver implementado e a evidência de código estiver vinculada.

---

### Etapa 5 — Testes

Implemente os testes necessários para validar a funcionalidade.

Sempre considerar:

- testes unitários;
- testes de integração;
- cenários de erro;
- edge cases.

Todo requisito funcional deve possuir pelo menos um teste correspondente.

Cada teste deve marcar com `SDD:` os `AC-###` que valida e o `REQ-###`
relacionado, conforme a seção `Marcadores de Rastreabilidade`.

Registre `testing` como `in_progress` durante a execução e `completed` somente
quando os testes requeridos tiverem resultado documentado. Falha, bloqueio ou
verificação indisponível devem permanecer explícitos no registro e na evidência.

---

### Etapa 6 — Rastreabilidade

Atualize:

```

docs/domains/<dominio>/<feature>/traceability.md

```

Armazene fontes originais utilizadas em
`docs/domains/<dominio>/<feature>/sources/`; a caixa de entrada
`docs/input/inbox/` é apenas para triagem.

Relacionando:

- requisito;
- implementação;
- testes.

Exemplo:

| Requisito | Código | Testes |
|-----------|--------|---------|
| REQ-001 | CustomerService | CustomerServiceTest |

Cruze os marcadores `SDD:` do código com a specification e gere a semente da
matriz:

```bash
python3 sdd/scripts/check_traceability.py docs/domains/<dominio>/<feature>/specification.md <codigo> <testes>
```

Atualize `traceability` no run para `in_progress`; marque `completed` quando a
matriz estiver atualizada e o checklist preenchido, com referências/evidências
ou justificativas para itens não aplicáveis.

---

### Etapa 7 — Revisão

Antes da revisão local, delegue revisão independente ao SDD Review Agent em uma
sessão nova, sem histórico ou conclusoes do implementador. Forneca somente a
specification, o diff, os testes e os standards relevantes. Registre o relatório
como evidência; ele não substitui a aprovação humana do PR nem define
`codeReview.approved`.

Execute uma revisão utilizando:

- Definition of Done
- Code Review

Verifique:

- arquitetura;
- performance;
- segurança;
- observabilidade;
- testes;
- aderência aos padrões.

Esta revisão local/pré-PR não equivale a aprovação humana do Pull Request; ainda
não marque `codeReview.approved`.

### Etapa 8 — Checklist e Pull Request

Preencha o checklist da entrega com os critérios de Definition of Done e as
verificações específicas do sistema. Abra o Pull Request somente depois de
conferir a especificação, o plano, os testes e a rastreabilidade. No PR, informe
os documentos relacionados, os testes executados e as pendências ou riscos
conhecidos.

Registre o estado de `codeReview` e a referência do PR no run somente após
observar a revisão humana. Não consulte o provedor do PR nem trate merge como
implantação.

Ao abrir/submeter o PR para revisão, marque `codeReview` como `in_progress` e
vincule o PR. Registre `approved` ou `changes_requested` somente conforme a
revisão humana observada; `changes_requested` exige motivo e evidência.

### Etapa 9 — Implantação

Após a revisão e os gates de entrega, a pessoa responsável registra `deployment`
como `ready`, `in_progress`, `deployed`, `failed` ou `blocked`, conforme a
execução real. Marque `deployed` somente com ambiente, versão, data e evidência
de implantação confirmada. O merge do PR, isoladamente, não comprova deploy.

Ao alterar qualquer estado, atualize `updatedAt` e acrescente um evento
cronologico ao `history` do registro. A lista de estados permitidos, regras por
etapa, aprovadores e campos obrigatórios está definida em
`sdd/core/governance.md`.

Se implantação estiver fora do escopo, use `not_applicable` somente com
aprovador, motivo e evidência; nunca declare `deployed` nesse caso.

---

### Critérios para Finalização

Uma funcionalidade somente pode ser considerada concluída quando:

- todos os requisitos foram implementados;
- nenhum requisito extra foi adicionado;
- todos os testes passaram;
- a arquitetura foi respeitada;
- o Definition of Done foi atendido;
- a revisão foi concluída;
- o checklist da entrega foi preenchido;
- o Pull Request registra evidências e pendências;
- a implantação foi registrada como `deployed` com ambiente, versão e evidência
	ou como `not_applicable` com aprovador, motivo e evidência.

Caso qualquer um desses critérios não seja atendido, informe explicitamente antes de finalizar.

Para instruções operacionais, exemplos e prompts, consulte o
[Manual de Uso do SDD](manual.md).

---

## Marcadores de Rastreabilidade

Marcadores ligam o código aos IDs da specification aprovada, tornando a
matriz da Etapa 6 derivável e verificável. Um marcador é um comentário na
sintaxe da linguagem contendo a tag `SDD:` seguida de um ou mais IDs
(`REQ-###`, `RNF-###`, `RN-###`, `AC-###`), separados por vírgulas e/ou
espaços:

```python
# SDD: REQ-001, AC-001
```

```ts
// SDD: REQ-002
```

Regras:

- o código de implementação marca os `REQ-###`/`RNF-###`/`RN-###` que cobre;
- os testes marcam os `AC-###` que validam e o `REQ-###` relacionado;
- antes do gate de rastreabilidade (`traceability`), todo `REQ-###` e todo
  `AC-###` da specification deve ter ao menos um marcador em código ou teste;
- marcadores não substituem a matriz em `traceability.md`; eles a alimentam;
- IDs que não existem na specification são inválidos;
- o validador `sdd/scripts/check_traceability.py` cruza os marcadores com a
  specification, reprova IDs desconhecidos e cobertura faltante e imprime a
  semente da matriz; durante a implementação, `--allow-missing` apenas reporta.

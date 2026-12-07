---
description: Recupera a especificação de uma funcionalidade a partir da implementação existente.
---

# Recuperar Especificação a partir do Código

Siga o [papel canônico do SDD Specification Reverse Agent](../agents/sdd-spec-reverse.agent.md)
e as [instruções gerais e gates compartilhados](../docs/ai/instructions.md),
incluindo standards, evidências e validação de candidatos do run.

Execute somente a atividade de reversa documental solicitada. Não inicie
etapas posteriores.

## Objetivo

Recupere a especificação da funcionalidade selecionada a partir da implementação
existente. A especificação deve descrever **o comportamento atualmente
implementado**.

Não altere o código e não proponha uma nova solução.

O tratamento do registro SDD (run, transições e evidências) e as
classificações de descoberta (`OBSERVADO`, `INFERIDO`, `DESCONHECIDO`,
`CONFLITO`, `POTENCIAL_DEFEITO`) seguem as regras canônicas do agente e de
`sdd/core/governance.md`; não as repita nem substitua aqui.

---

## 1. Consultar o SDD

Antes de analisar o código:

1. consulte `sdd/docs/ai/instructions.md`, `sdd/core/lifecycle.md` e
   `sdd/core/governance.md`;
2. leia `docs/workspace/workspace-context.md` como contexto transversal;
3. confirme ou crie
   `docs/plan/sdd-runs/<run-id>.json` conforme o agente canônico;
4. identifique o padrão de especificação utilizado pelo projeto;
5. consulte os padrões de arquitetura, código e qualidade aplicáveis;
6. consulte `sdd/agents/sdd-prd-writer.md` somente se Produto também forneceu
   requisitos de comportamento desejado; não use PRD Writer para inferir
   intenção a partir do código.

Siga os padrões existentes. Não crie um novo padrão de documentação.

---

## 2. Identificar a funcionalidade

Determine:

* qual funcionalidade está sendo analisada;
* quais são seus pontos de entrada;
* quais componentes participam da execução;
* quais arquivos são relevantes.

Identifique inicialmente o ponto de entrada e depois siga o fluxo de execução.

---

## 3. Rastrear o comportamento

Análise o fluxo completo:

```text
Entrada
   ↓
Validação
   ↓
Processamento
   ↓
Regras
   ↓
Decisões
   ↓
Persistência / Integrações
   ↓
Saída
```

Identifique todas as decisões relevantes.

---

## 4. Recuperar as entradas

Identifique:

* campos;
* tipos;
* obrigatoriedade;
* valores padrão;
* validações;
* restrições;
* transformações.

Não invente informações que não estejam evidenciadas.

---

## 5. Recuperar as saídas

Identifique:

* retorno;
* estrutura;
* campos;
* valores calculados;
* transformações;
* códigos HTTP;
* mensagens;
* eventos gerados.

---

## 6. Recuperar as regras

Procure na implementação por comportamentos como:

* condições;
* validações;
* comparações;
* limites;
* cálculos;
* filtros;
* elegibilidade;
* status;
* transições;
* valores padrão;
* exceções.

Transforme os comportamentos relevantes em regras de negócio identificáveis.

Exemplo:

```text
BR-001
Quando o cliente estiver bloqueado,
a operação será rejeitada.
```

Para cada regra, informe sua evidência.

---

## 7. Analisar persistência

Identifique:

* consultas;
* inclusões;
* alterações;
* exclusões;
* transações;
* filtros;
* atualizações condicionais;
* comportamento quando os dados não existem.

---

## 8. Analisar integrações

Identifique chamadas para:

* APIs;
* serviços;
* bancos;
* filas;
* eventos;
* caches;
* sistemas externos.

Determine como essas integrações influenciam o comportamento da funcionalidade.

---

## 9. Analisar erros

Identifique:

* validações;
* exceções;
* códigos de erro;
* mensagens;
* timeout;
* retry;
* fallback;
* rollback;
* tratamento de indisponibilidade.

---

## 10. Analisar efeitos colaterais

Identifique ações realizadas além do retorno principal.

Exemplos:

* gravações;
* alterações de estado;
* eventos;
* mensagens;
* cache;
* auditoria;
* chamadas externas.

---

## 11. Analisar testes

Análise os testes existentes.

Compare o comportamento dos testes com a implementação.

Se houver divergência, registre:

```text
CONFLITO
```

Não assuma automaticamente que o teste representa o comportamento correto.

---

## 12. Comparar com a documentação

Compare o comportamento encontrado com:

* especificações existentes;
* PRDs;
* documentação técnica;
* ADRs;
* OpenAPI;
* README;
* demais documentos de negócio relevantes em `/docs`.

Quando houver divergência:

```text
CONFLITO
```

Não altere silenciosamente a especificação para eliminar a divergência.

---

## 13. Classificar as descobertas

Para cada descoberta relevante, utilize uma das classificações definidas na
seção "Análise baseada em evidências" do
[SDD Specification Reverse Agent](../agents/sdd-spec-reverse.agent.md).

---

## 14. Produzir a especificação

Produza a specification recuperada em
`docs/domains/<dominio>/<feature>/specification.md`, utilizando **o processo e
os standards definidos em `/sdd`**. Preserve e referencie as fontes originais
em `docs/domains/<dominio>/<feature>/sources/`.

Não crie uma estrutura alternativa se o projeto já possuir um template.

A especificação deve conter, conforme aplicável:

* objetivo;
* escopo;
* consumidores;
* entradas;
* saídas;
* regras;
* fluxo;
* decisões;
* persistência;
* integrações;
* erros;
* efeitos colaterais;
* segurança;
* configuração;
* comportamento não funcional;
* exemplos;
* evidências.

---

## 15. Mapa de evidências

Para cada regra relevante, indique sua origem.

Exemplo:

```text
BR-001
    ├── CustomerService.java:120-134
    └── CustomerServiceTest.java:55-72
```

Sempre que possível, utilize arquivo, classe, método e linha.

---

## 16. Incertezas

Liste separadamente tudo que não pôde ser determinado a partir das evidências.

Exemplo:

```text
DESCONHECIDO

Não foi possível determinar se a validação possui finalidade
de negócio ou apenas uma restrição técnica.
```

---

## 17. Conflitos

Liste separadamente divergências entre:

* código;
* testes;
* especificações;
* PRDs;
* documentação;
* contratos;
* configuração.

---

## 18. Potenciais defeitos

Liste comportamentos que parecem inconsistentes.

Não corrija o comportamento.

Exemplo:

```text
POTENCIAL_DEFEITO

A documentação informa que o status aceito é ACTIVE,
porém a implementação verifica ENABLED.
```

---

## 19. Validação final

Antes de finalizar, confirme:

* [ ] O processo e os standards SDD em `/sdd` foram consultados.
* [ ] O padrão de especificação existente foi utilizado.
* [ ] A implementação relevante foi identificada.
* [ ] O fluxo foi rastreado.
* [ ] As entradas foram identificadas.
* [ ] As saídas foram identificadas.
* [ ] As regras foram identificadas.
* [ ] As decisões foram identificadas.
* [ ] A persistência foi analisada.
* [ ] As integrações foram analisadas.
* [ ] Os erros foram analisados.
* [ ] Os efeitos colaterais foram identificados.
* [ ] Os testes foram analisados.
* [ ] A documentação foi comparada.
* [ ] As evidências foram registradas.
* [ ] As incertezas foram registradas.
* [ ] Os conflitos foram registrados.
* [ ] Os potenciais defeitos foram separados da especificação.
* [ ] Nenhuma regra foi inventada.
* [ ] A especificação representa o comportamento atual.

---

## Resultado final

Entregue:

1. **Especificação recuperada**
2. **Mapa de evidências**
3. **Incertezas**
4. **Conflitos**
5. **Potenciais defeitos**

A especificação deve responder:

> **O que esta implementação faz hoje?**

Run ID (se existente):

${input:runId:Informe o run-id ou deixe vazio para criar um}

# Guia de Redação da Specification

Guia de redação seção a seção da specification funcional do SDD, usado pelo
papel [PRD Writer](../agents/sdd-prd-writer.md) durante a elaboração da
especificação.

A estrutura canônica com as 20 seções e os placeholders está no template
[specification.md](../templates/specification.md). O contrato normativo —
identificadores `REQ-###`, `RNF-###`, `RN-###` e `AC-###`, seções
obrigatórias e regras de rastreabilidade — está em
[specification.schema.md](../schemas/specification.schema.md) e é validado
por `sdd/schemas/validate_specification.py`. Os exemplos deste guia usam os
identificadores do contrato do kit.

---

Use as seções conforme aplicabilidade; quando uma seção importante não se
aplicar, registre a justificativa em vez de omiti-la silenciosamente. As
alternativas desta especificação tratam de comportamento, escopo e resultado do
produto. Arquitetura e alternativas técnicas pertencem a Analysis e ao
Implementation Plan.

---

## Objetivo

Descrever o resultado esperado da funcionalidade.

Exemplo:

```markdown
## 1. Objetivo

Permitir que usuários autorizados cadastrem e mantenham ofertas
disponíveis para comercialização.
```

O objetivo não deve conter detalhes de implementação.

---

## Contexto

Explicar:

- problema;
- necessidade;
- contexto do produto;
- relação com funcionalidades existentes.

Não transformar contexto em requisito sem evidência.

---

## Escopo

Definir explicitamente o limite da funcionalidade.

```markdown
## 3. Escopo

### 3.1 Incluído

- Cadastro da oferta.
- Alteração da oferta.
- Consulta da oferta.

### 3.2 Não incluído

- Comercialização.
- Emissão.
- Cancelamento.
```

O escopo deve impedir que o desenvolvimento extrapole a solicitação original.

---

## Atores

Identificar os participantes da funcionalidade.

Exemplo:

```markdown
## 4. Atores

- Administrador
- Gestor de Produto
- Sistema externo
```

Não criar papéis que não existam nas fontes.

---

## Pré-condições

Registrar condições necessárias antes da execução.

Exemplo:

```markdown
## 5. Pré-condições

- Usuário autenticado.
- Usuário possui permissão para manutenção da funcionalidade.
```

---

## Requisitos Funcionais

Cada requisito funcional deve possuir identificador único.

Formato:

```text
REQ-001
REQ-002
REQ-003
```

Exemplo:

```markdown
### REQ-001 — Criar Oferta

O sistema deve permitir que um usuário autorizado crie uma oferta.

**Origem:** STORY-123

**Classificação:** EXPLICIT
```

Todo requisito deve possuir origem sempre que possível.

---

## Requisitos Não Funcionais

Documentar somente requisitos não funcionais presentes nas fontes.

Podem incluir:

- performance;
- disponibilidade;
- segurança;
- auditoria;
- volume;
- retenção;
- tempo de resposta.

Não inventar métricas.

Exemplo:

```markdown
### RNF-001 — Tempo de Resposta

A consulta deve responder em até 2 segundos.

**Origem:** Documento funcional, seção 7.

**Classificação:** EXPLICIT
```

---

## Regras de Negócio

Cada regra deve possuir identificador.

Formato:

```text
RN-001
RN-002
RN-003
```

Exemplo:

```markdown
### RN-001 — Produto Ativo

O produto associado à oferta deve estar ativo.

**Origem:** Manual, seção 4.2

**Classificação:** EXPLICIT
```

Regras de negócio devem representar comportamento do produto.

---

## Fluxos

Documentar os fluxos funcionais.

Exemplo:

```markdown
### FL-001 — Criar Oferta

1. Usuário acessa o cadastro.
2. Usuário informa os dados.
3. Sistema valida os dados.
4. Sistema apresenta erros, quando aplicável.
5. Sistema cria a oferta.
6. Sistema apresenta o resultado.
```

Quando aplicável, separar:

- fluxo principal;
- fluxo alternativo;
- fluxo de erro.

---

## Dados

Descrever os dados necessários para o comportamento funcional.

Exemplo:

```markdown
## 10. Dados

### Oferta

- Identificador
- Nome
- Produto
- Status
- Data inicial
- Data final
```

A seção deve representar o **modelo conceitual do produto**.

Não definir aqui:

- MongoDB;
- PostgreSQL;
- tabelas;
- collections;
- índices;
- entidades JPA;
- classes Java;
- classes Python.

Essas decisões pertencem ao SDD.

---

## Estados

Quando uma funcionalidade possuir ciclo de vida, documentar seus estados.

Exemplo:

```markdown
## 11. Estados

| Estado | Descrição |
|---|---|
| DRAFT | Em edição |
| APPROVED | Aprovado |
| PUBLISHED | Publicado |
```

Documentar também as transições quando necessário.

---

## Permissões

Documentar permissões conhecidas.

Exemplo:

```markdown
## 12. Permissões

| Ação | Perfil |
|---|---|
| Consultar | Administrador |
| Criar | Administrador |
| Alterar | Administrador |
| Publicar | Gestor |
```

Se a informação não estiver disponível:

```text
UNKNOWN
```

---

## Integrações

Documentar sistemas externos envolvidos.

Quando disponível:

- sistema;
- finalidade;
- dados enviados;
- dados recebidos;
- momento da comunicação;
- comportamento em caso de erro.

Não inventar contratos técnicos.

---

## APIs

APIs podem ser documentadas quando já forem parte conhecida do produto.

Exemplo:

```markdown
### API-001 — Consulta de Oferta

**Método:** GET

**Recurso:** `/offers/{id}`

**Objetivo:**

Consultar uma oferta.
```

Se a API ainda precisar ser definida durante o desenvolvimento, não inventar o contrato.

A definição técnica será realizada na etapa de planejamento do SDD.

---

## Interfaces

Quando a fonte especificar uma interface, documentar seu comportamento.

Exemplo:

```markdown
### Tela — Cadastro de Oferta

Campos:

- Nome
- Produto
- Data inicial
- Data final

Ações:

- Salvar
- Cancelar
```

Não definir framework ou implementação frontend.

---

## Critérios de Aceite

Critérios de aceite devem ser verificáveis.

Formato recomendado:

```markdown
### CA-001 — Criar Oferta

**Dado** que o usuário possui permissão

**E** informou os campos obrigatórios

**Quando** solicitar a criação

**Então** o sistema deve criar a oferta.
```

Cada requisito funcional deve possuir pelo menos um critério de aceite, quando aplicável.

Não criar critérios que introduzam comportamento novo.

---

## Impactos

Identificar possíveis impactos em funcionalidades existentes.

Considerar:

- Features;
- especificações;
- regras;
- fluxos;
- APIs;
- integrações;
- dados;
- permissões.

Exemplo:

```markdown
## 15. Impactos

### Funcionalidades

- Cadastro de Oferta
- Consulta de Oferta

### Integrações

- Sistema de Produtos

### APIs

- Consulta de Oferta
```

Quando não for possível determinar:

```text
Impacto não determinado.
```

---

## Alternativas de Produto e Decisões

Quando houver mais de uma alternativa funcional viável, registre as opções
consideradas, os impactos para usuários/negócio, a decisão e sua justificativa.
Identifique restrições e a fonte/aprovador da decisão. Alternativas técnicas,
como componentes, frameworks, persistência ou topologia, não são decididas aqui;
devem ser analisadas e justificadas na Analysis/Implementation Plan.

Se uma única opção for imposta pelas fontes ou restrições aprovadas, registre
essa condição. Se a decisão funcional ainda estiver pendente, mantenha-a em
Questões em Aberto e não apresente uma opção como aprovada.

---

## Riscos, Limites e Mitigações Funcionais

Registre riscos e limites observáveis para usuários, negócio e operação do
produto, incluindo modos de falha e impactos relevantes de segurança ou escala
quando aplicáveis. Para cada risco conhecido, descreva impacto, mitigacao
funcional ou controle confirmado e eventual decisão/owner pendente. Não invente
probabilidades, métricas ou controles ausentes nas fontes. Riscos técnicos e
mitigações de arquitetura devem ser detalhados na Analysis/Implementation Plan;
vincule-os por referência sem duplicar a especificação funcional.

---

## Rastreabilidade

Toda especificação deve manter relação com suas fontes.

Exemplo:

```markdown
## 19. Rastreabilidade

| Item | Origem |
|---|---|
| REQ-001 | STORY-123 |
| REQ-002 | STORY-123 |
| RN-001 | Manual seção 4.2 |
| RN-002 | Manual seção 4.3 |
| CA-001 | REQ-001 |
```

A rastreabilidade deve permitir responder:

```text
De onde veio este requisito?
```

e:

```text
Quais requisitos são afetados por esta alteração?
```

---

## Histórico

Alterações funcionais relevantes devem ser registradas.

```markdown
## 20. Histórico

| Versão | Data | Alteração |
|---|---|---|
| 1.0 | YYYY-MM-DD | Criação |
| 1.1 | YYYY-MM-DD | Alteração da RN-002 |
```

---

## Terminologia

Utilizar os termos oficiais do produto.

Antes de criar um novo termo:

1. Procurar o termo na documentação.
2. Verificar seu significado.
3. Reutilizar o termo existente.

Não criar sinônimos desnecessários.

Exemplo:

Se o produto utiliza:

```text
Oferta
```

não alternar sem justificativa entre:

```text
Oferta
Plano
Produto Comercial
Proposta
```

# Specification: Funcionalidade de Demonstração

Fixture mínima e válida do contrato em [specification.schema.md](../specification.schema.md).
Usada pelo CI para regressão do validador ([validate_specification.py](../validate_specification.py)).
Não é uma specification de produção.

**Domínio:** demo
**Feature:** minimal-valid
**Status:** aprovada
**Perfil de uso:** to-be
**Fontes:** fixture de teste do kit SDD
**Run SDD:** run-000000-demo

---

## Objetivo

Demonstrar o contrato mínimo aceito pelo validador de specifications.

## Escopo

### Incluído

- Uma regra funcional de exemplo.

### Não incluído

- Integrações e persistência reais.

## Requisitos Funcionais

- **REQ-001**: O sistema deve responder à operação de demonstração com o
  resultado esperado descrito na fixture.

## Critérios de Aceite

- **AC-001**: Dada a fixture aplicada, quando a operação de demonstração for executada, então o sistema deve retornar o resultado esperado (atende REQ-001).

## Questões em Aberto

Nenhuma questão em aberto nesta fixture.

## Rastreabilidade

| Requisito | Critério de aceite | Evidência |
|---|---|---|
| REQ-001 | AC-001 | Fixture de teste do kit SDD |

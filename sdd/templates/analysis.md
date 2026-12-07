# Analysis — `<Nome da Funcionalidade>`

> **Domínio:** `<dominio>` • **Feature:** `<feature>`
> **Specification:** `docs/domains/<dominio>/<feature>/specification.md`
> **Run SDD:** `docs/plan/sdd-runs/<run-id>.json`
>
> A Analysis mapeia a specification aprovada contra o sistema existente.
> Não duplica, não altera e não cria requisitos. Separe fatos observados
> de interpretações.

---

## 1. Referência à Specification

`<IDs dos criterios aprovados pertinentes: AC-###, REQ-###.>`

## 2. Mapa de Impactos

> Critério aprovado -> áreas, componentes, contratos e integrações afetados.

| Critério | Área/Componente afetado | Tipo de impacto |
|----------|-------------------------|-----------------|
| AC-001 | `<componente>` | `<novo | alterado | removido>` |

## 3. Comportamento Atual

> Com evidências verificáveis em código, testes ou documentação
> (caminho de arquivo, teste ou documento). Implementação e evidência,
> nunca regra de negócio.

- `<comportamento atual>` — evidência: `<caminho#loc>`

## 4. Impactos Técnicos, Dependências e Restrições

- `<impacto>` — evidência: `<caminho>`

## 5. Riscos

| Risco | Evidência | Severidade |
|-------|-----------|------------|
| `<risco>` | `<evidencia>` | `<alta | media | baixa>` |

## 6. Alternativas Técnicas Relevantes

> Precisam de avaliação no Implementation Plan. Não escolher arquitetura
> nesta etapa.

- `<alternativa>` — `<contexto em que seria relevante>`

## 7. Lacunas, Conflitos e Decisões Pendentes

> Se a análise revelar comportamento esperado ausente, contraditorio ou
> ambíguo, registre a questão e interrompa as etapas dependentes. A
> specification só e atualizada após decisão do responsável funcional e
> nova aprovação.

| Questão | Quem resolve | Bloqueia |
|---------|--------------|----------|
| `<pergunta>` | `<pessoa/papel>` | `<etapa>` |

## 8. Interpretações (separadas dos fatos)

> Liste aqui tudo que e inferência, hipótese ou leitura do analista,
> nunca confirmado por evidência direta.

- `<interpretacao>`

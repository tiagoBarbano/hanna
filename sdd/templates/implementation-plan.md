# Implementation Plan — `<Nome da Funcionalidade>`

> **Domínio:** `<dominio>` • **Feature:** `<feature>`
> **Specification:** `docs/domains/<dominio>/<feature>/specification.md`
> **Analysis:** `docs/domains/<dominio>/<feature>/analysis.md`
> **Run SDD:** `docs/plan/sdd-runs/<run-id>.json`
>
> O plano deriva da Specification aprovada e usa a Analysis como mapa de
> impactos. Não copie nem crie requisitos. A implementação só começa quando
> `implementationPlan` e `planValidation` estiverem `approved` no run.

---

## 1. Arquitetura Proposta

> Nível suficiente para explicar componentes, fronteiras, fluxos de dados
> e integrações afetados.

## 2. Alternativas Técnicas Consideradas

> Inclua trade-offs de complexidade, custo, desempenho, escalabilidade e
> operação, e a justificativa da opção escolhida.

| Alternativa | Trade-offs | Decisão |
|-------------|------------|---------|
| `<opcao>` | `<prós/contras>` | `<escolhida | descartada>` |

## 3. Riscos Técnicos, Modos de Falha e Limites

> Inclua segurança e escalabilidade quando aplicáveis, com mitigações,
> controles ou decisões pendentes e seus responsáveis.

| Risco | Mitigacao/Controle | Responsável |
|-------|--------------------|-------------|
| `<risco>` | `<mitigacao>` | `<pessoa/papel>` |

## 4. Componentes Envolvidos

- `<componente>` — `<papel na solucao>`

## 5. Arquivos e Classes Afetados

> Separe criacoes de alterações.

### 5.1 Novos

- `<caminho>` — `<responsabilidade>`

### 5.2 Alterados

- `<caminho>` — `<o que muda>`

## 6. Testes Previstos

> Relacione com os critérios de aceite da specification.

| Critério | Teste | Tipo |
|----------|-------|------|
| AC-001 | `<teste>` | `<unitario | integracao | e2e>` |

## 7. Ordem de Implementação

> Passos ordenados, cada um com seu critério de verificação.

1. `<passo>` — verifica com `<teste/evidencia>` (AC-001)

## 8. Decisões Pendentes

> Devem estar resolvidas antes de `planValidation` ser aprovado.

| Questão | Responsável | Status |
|---------|-------------|--------|
| `<pergunta>` | `<pessoa/papel>` | `aberta` |

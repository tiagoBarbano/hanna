# Specification — `<Nome da Funcionalidade>`

> **Domínio:** `<dominio>`
>
> **Feature:** `<feature>`
>
> **Status:** `rascunho` | `em_revisao` | `aguardando_aprovacao` | `aprovada`
>
> **Perfil de uso:** `to-be` (comportamento desejado) | `as-is` (baseline reversa)
>
> **Run SDD:** `docs/plan/sdd-runs/<run-id>.json`
>
> **Fontes:** `<listar documentos, PDFs e decisões que originaram esta spec>`
>
> O status definitivo e a aprovação vivem no run SDD, não neste documento.
> Atualize este cabecalho apenas como espelho legível para humanos.

---

## 1. Objetivo

`<Resultado esperado da funcionalidade, sem detalhes de implementacao.>`

## 2. Contexto

`<Problema, necessidade, contexto do produto e relação com funcionalidades
existentes. Não transformar contexto em requisito sem evidência.>`

## 3. Escopo

### 3.1 Incluído

- `<item>`

### 3.2 Não incluído

- `<item explicitamente fora do escopo>`

## 4. Atores

> Opcional. Se não se aplicar, registre a justificativa.

| Ator | Descrição |
|------|-----------|
| `<ator>` | `<papel>` |

## 5. Pré-condições

> Opcional.

- `<condicao necessaria antes do fluxo>`

## 6. Requisitos Funcionais

> Cada requisito recebe um ID único `REQ-###`. IDs são estáveis: não renumere
> requisitos existentes; ao remover, marque como obsoleto com justificativa.

- **REQ-001** — `<requisito>`
- **REQ-002** — `<requisito>`

## 7. Requisitos Não Funcionais

> Opcional. Use `RNF-###` quando houver.

- **RNF-001** — `<requisito>`

## 8. Regras de Negócio

> Opcional. Use `RN-###` quando houver.

- **RN-001** — `<regra>`

## 9. Fluxos

> Opcional. Fluxo principal e alternativos, com referência aos `REQ-###`.

### 9.1 Fluxo principal

1. `<passo>` (REQ-001)

### 9.2 Fluxos alternativos

- `<descricao>` (REQ-002)

## 10. Dados

> Opcional. Entidades, campos e invariantes — sem schema fisico.

## 11. Estados

> Opcional. Estados da entidade e transições permitidas.

## 12. Permissões

> Opcional. Quem pode o que.

## 13. Integrações

> Opcional. Sistemas externos e contratos esperados, sem decisão de arquitetura.

## 14. Critérios de Aceite

> Cada critério recebe um ID único `AC-###` e deve ser verificável.
> A implementação só começa quando a specification estiver aprovada no run.

- **AC-001** — `<criterio verificavel>` (REQ-001)
- **AC-002** — `<criterio verificavel>` (REQ-001, REQ-002)

## 15. Impactos

> Opcional. Efeitos esperados em usuários, sistemas e operação.

## 16. Alternativas de Produto e Decisões

> Apenas alternativas de comportamento, escopo e resultado do produto.
> Arquitetura e alternativas técnicas pertencem a Analysis e ao
> Implementation Plan.

## 17. Riscos, Limites e Mitigações Funcionais

> Opcional.

## 18. Questões em Aberto

> Obrigatória. Se estiver vazia, registre "Nenhuma" explicitamente.
> Cada questão pendente deve ter um responsável por resolve-la.

| Questão | Responsável | Status |
|---------|-------------|--------|
| `<pergunta>` | `<pessoa/papel>` | `aberta` |

## 19. Rastreabilidade

> Relacione critérios, requisitos e questões. Atualizada pela etapa de
> Traceability do SDD.

| Critério | Requisito | Teste | Status |
|----------|-----------|-------|--------|
| AC-001 | REQ-001 | `<teste>` | `pendente` |
| AC-002 | REQ-001, REQ-002 | `<teste>` | `pendente` |

## 20. Histórico

| Data | Alteração | Autor |
|------|-----------|-------|
| `<aaaa-mm-dd>` | Criação do rascunho | `<autor>` |

# Padrão de Desenvolvimento Front-end

**Identificador:** `FRONTEND-STANDARDS`
**Versão:** 1.0.0
**Origem:** Guia de Front-end — Plataforma Digital de Seguros, versão 0.1.6
**Aplicação:** Projetos front-end gerenciados pelo SDD

---

## 1. Objetivo

Estabelecer padrões técnicos, arquiteturais e de qualidade para o desenvolvimento de aplicações front-end, garantindo consistência, manutenibilidade, segurança e previsibilidade durante o ciclo de desenvolvimento.

Este documento é utilizado como referência obrigatória pelos agentes de IA e desenvolvedores durante as etapas de especificação, planejamento, implementação e validação do SDD.

Os padrões específicos de cada projeto podem complementar este documento, desde que não violem regras globais ou decisões arquiteturais aprovadas.

## 2. Princípios

* **feature-first com fronteiras de micro-frontend:** a aplicação deve ser organizada prioritariamente por domínio/feature.
* **Consistência:** utilizar convenções comuns de código, estrutura e arquitetura.
* **Tipagem forte:** evitar erros em tempo de execução por meio de tipagem estática.
* **Separação de responsabilidades:** distinguir estado local, estado global, dados do servidor e estado da URL.
* **Componentização:** criar componentes reutilizáveis e com responsabilidades bem definidas.
* **Qualidade automatizada:** utilizar testes, análise estática e validações no pipeline.
* **Acessibilidade:** desenvolver interfaces acessíveis e compatíveis com WCAG 2.1 AA.
* **Performance orientada a evidências:** otimizar com base em necessidades reais e profiling.
* **Evolução controlada:** mudanças em versões e tecnologias oficiais devem seguir o processo de governança definido pelo projeto.

## 3. Stack tecnológica

As versões abaixo representam a stack descrita no guia de referência. Devem ser confirmadas antes de serem adotadas como padrão de um novo projeto.

| Tecnologia        | Versão de referência | Responsabilidade                       |
| ----------------- | -------------------- | -------------------------------------- |
| Node.js           | 20.x LTS             | Runtime                                |
| TypeScript        | 5.4.x                | Tipagem estática                       |
| React             | 18.3.x               | Biblioteca de interface                |
| Next.js           | 14.2.x               | Framework e App Router                 |
| Module Federation | 8.x                  | Integração de MFEs                     |
| Zustand           | 4.5.x                | Estado global                          |
| TanStack Query    | 5.x                  | Estado do servidor                     |
| nuqs              | 1.x                  | Estado tipado da URL                   |
| React Hook Form   | 7.x                  | Formulários                            |
| Zod               | 3.x                  | Validação                              |
| Vitest            | 1.x                  | Testes unitários e de integração       |
| Playwright        | 1.x                  | Testes E2E                             |
| Storybook         | 8.x                  | Desenvolvimento isolado de componentes |
| Turborepo         | 2.x                  | Orquestração de monorepo               |
| ESLint            | 8.x                  | Análise estática                       |
| Prettier          | 3.x                  | Formatação                             |

### 3.1 Regras

* O TypeScript deve operar em `strict: true`.
* Atualizações de versões oficiais precisam seguir o processo de aprovação de mudanças arquiteturais do projeto.
* Dependências adicionais devem ter justificativa técnica e ser aprovadas conforme a governança.
* As versões efetivamente adotadas pelo projeto devem estar registradas nos arquivos de configuração e no contexto do workspace.

## 4. Organização do código

### 4.1 Estrutura de arquivos

Os projetos devem organizar os arquivos de forma que seja possível identificar claramente suas responsabilidades.

Convenções obrigatórias:

* Um componente React por arquivo, exceto pequenos auxiliares locais.
* Testes próximos aos componentes e módulos testados.
* Exposição de módulos por `index.ts` nas pastas em que houver necessidade de API pública.
* Evitar importações de caminhos internos de módulos que exponham uma interface pública.
* Priorizar named exports, exceto nos arquivos que exigem default export por convenção do framework.
* Arquivos com mais de 200 linhas devem ser avaliados para possível refatoração.

A estrutura interna detalhada de aplicações Next.js e MFEs deverá ser definida em um padrão complementar ou em uma decisão arquitetural específica do projeto.

### 4.2 Nomenclatura

| Elemento          | Convenção                  | Exemplo             |
| ----------------- | -------------------------- | ------------------- |
| Componente React  | PascalCase                 | `PropostaForm.tsx`  |
| Hook              | camelCase com `use`        | `useClienteData.ts` |
| Store Zustand     | camelCase com `.store`     | `jornada.store.ts`  |
| Serviço de API    | camelCase com `.api`       | `proposta.api.ts`   |
| Schema Zod        | camelCase com `Schema`     | `ofertaSchema.ts`   |
| Interface         | PascalCase com prefixo `I` | `IOferta`           |
| DTO               | PascalCase                 | `OfertaDTO`         |
| Constante         | SCREAMING_SNAKE_CASE       | `MAX_RETRY_COUNT`   |
| Variável e função | camelCase                  | `handleSubmit`      |

## 5. Regras de TypeScript

### 5.1 Regras obrigatórias

* Proibido utilizar `any`.
* Utilizar `unknown` com narrowing ou tipos explícitos quando o tipo não for conhecido.
* Evitar assertions com `as Type`, preferindo type guards e validação nas fronteiras do sistema.
* Proibido utilizar enums nativos. Preferir objetos `as const` ou unions de literais.
* Utilizar interfaces para props e tipos para unions, mapped types e utilitários, conforme o guia de referência.
* Validar dados externos antes de utilizá-los em operações que dependam de suas estruturas.

### 5.2 Fronteiras de dados

Dados provenientes de APIs, parâmetros externos e outras fontes não confiáveis devem ter suas estruturas validadas antes do uso.

O Zod pode ser utilizado para validar contratos e transformar entradas em estruturas tipadas.

## 6. Gerenciamento de estado

A arquitetura deve distinguir quatro categorias de estado.

| Categoria           | Tecnologia            | Uso                                                 |
| ------------------- | --------------------- | --------------------------------------------------- |
| Server State        | TanStack Query        | Dados da API, cache, loading, erros e sincronização |
| URL State           | nuqs                  | Filtros, etapas e identificadores de referência     |
| Client State global | Zustand               | Estado compartilhado entre componentes ou MFEs      |
| Client State local  | useState / useReducer | Estado local de interface e formulários não salvos  |

### 6.1 Zustand

Existem dois escopos:

* **Shared Store:** estado compartilhado entre MFEs, quando aplicável à arquitetura.
* **Local Store:** estado específico de um MFE.

Regras:

* Actions devem ter nomes iniciados por verbos no infinitivo, como `setCliente`, `selectOferta` e `resetJornada`.
* O estado não deve ser alterado diretamente fora das actions.
* Utilizar middleware Immer para objetos aninhados quando isso simplificar a atualização.
* Utilizar middleware DevTools nos stores.
* Persistir somente os dados essenciais, com `partialize`.
* Não persistir dados sensíveis.
* Stores não devem realizar chamadas diretas a APIs.
* Cada store deve exportar um `INITIAL_STATE` para facilitar testes e reinicialização.

### 6.2 TanStack Query

O estado originado do servidor deve ser gerenciado por TanStack Query.

A definição de chaves de cache, políticas de invalidação, retries, stale time e tratamento de erros deve ser documentada em um padrão complementar, pois o guia de referência não detalha esses parâmetros.

### 6.3 Estado da URL

Parâmetros de URL devem utilizar tipagem e validação adequadas.

Filtros, etapas de navegação e identificadores que precisem ser compartilhados por URL devem ser avaliados para uso com nuqs.

## 7. Componentes React e Next.js

### 7.1 Componentização

Os componentes devem apresentar responsabilidades claras, favorecer reutilização quando houver necessidade real e evitar abstrações prematuras.

### 7.2 Server Components

No App Router, utilizar Server Components como padrão.

Transformar componentes em Client Components somente quando houver necessidade de hooks, eventos ou outras funcionalidades exclusivas do cliente.

### 7.3 Performance

* Utilizar `React.memo` somente quando o profiling identificar um problema real.
* Utilizar `useCallback` e `useMemo` quando a estabilidade de referência for relevante.
* Aplicar code splitting nos MFEs, com carregamento dinâmico e Suspense no Shell, quando a arquitetura utilizar Module Federation.
* Utilizar `next/image` para otimização de imagens, evitando a tag `img` nativa, conforme a regra do guia.

## 8. Integração e contratos

Quando o projeto utilizar Module Federation, a integração entre Shell e MFEs deve seguir contratos explícitos.

Os contratos devem identificar as responsabilidades de cada aplicação, as interfaces compartilhadas e as dependências necessárias.

Os detalhes da configuração de Host, Remote, compartilhamento de dependências e compatibilidade ainda precisam ser definidos, pois essas seções estão incompletas no documento de referência.

Até a aprovação desse detalhamento, os agentes não devem inventar configurações ou contratos como se fossem decisões oficiais.

## 9. Estratégia de testes

### 9.1 Tipos de testes

| Tipo       | Ferramenta               | Cobertura de referência | Escopo                               |
| ---------- | ------------------------ | ----------------------- | ------------------------------------ |
| Unitário   | Vitest                   | 90%                     | Hooks, stores, utilitários e schemas |
| Integração | Vitest + Testing Library | 70%                     | Componentes com dependências reais   |
| E2E        | Playwright               | Jornadas críticas       | Fluxos completos de negócio          |

Os percentuais são referências do guia original. A definição da métrica de cobertura, do denominador e dos critérios de exclusão deve ser formalizada no projeto.

### 9.2 Critérios de implementação

Cada história deve identificar:

* Cenários unitários necessários.
* Integrações relevantes.
* Jornadas críticas que precisam de cobertura E2E.
* Comportamentos de erro e condições de contorno.
* Critérios de aceitação verificáveis.

A implementação somente poderá ser considerada concluída quando os testes definidos na especificação forem executados e seus resultados registrados.

## 10. Qualidade e automação

### 10.1 ESLint

As regras de referência incluem:

| Regra                                     | Nível |
| ----------------------------------------- | ----- |
| `no-explicit-any`                         | Error |
| `react-hooks/exhaustive-deps`             | Error |
| `@typescript-eslint/no-floating-promises` | Error |
| `import/no-default-export`                | Warn  |
| `no-console`                              | Warn  |

As exceções para páginas e layouts Next.js devem ser respeitadas.

### 10.2 Formatação e Git Hooks

* Utilizar Prettier com configuração compartilhada.
* Utilizar Git Hooks para executar verificações antes de commits, conforme a configuração do projeto.
* Falhas nas regras obrigatórias devem bloquear a validação correspondente.

Os detalhes de configuração de Prettier e Husky precisam ser definidos no projeto.

## 11. Acessibilidade

As aplicações devem buscar conformidade com WCAG 2.1 nível AA.

Regras:

* Utilizar HTML semântico.
* Não implementar elementos clicáveis com `div` quando houver elementos semânticos apropriados.
* Utilizar atributos ARIA quando necessários e não cobertos pelo Design System.
* Garantir navegação por teclado.
* Manter contraste mínimo de 4,5:1 para textos normais.
* Integrar axe-core ao Storybook e aos testes Playwright, quando aplicável.
* Falhas de acessibilidade identificadas como bloqueantes devem impedir a aprovação do pipeline.

## 12. Aplicação do padrão no SDD

Este padrão deve ser utilizado como referência durante todas as etapas do desenvolvimento.

| Etapa do SDD       | Aplicação do padrão                                       |
| ------------------ | --------------------------------------------------------- |
| Análise da demanda | Identificar impacto técnico e dependências                |
| Especificação      | Definir requisitos funcionais e não funcionais relevantes |
| Planejamento       | Decompor a história em tarefas aderentes à arquitetura    |
| Implementação      | Aplicar convenções, tecnologias e padrões definidos       |
| Testes             | Validar comportamento, qualidade e critérios de aceitação |
| Revisão            | Verificar aderência às regras e registrar desvios         |
| Conclusão          | Consolidar evidências e registrar decisões necessárias    |

### 12.1 Regras para agentes de IA

Os agentes de IA devem:

1. Consultar este padrão antes de gerar ou modificar código front-end.
2. Respeitar os padrões específicos definidos no contexto do projeto.
3. Identificar conflitos entre requisitos, padrões e arquitetura existente.
4. Não criar decisões arquiteturais sem aprovação quando houver lacunas.
5. Incluir testes compatíveis com os requisitos da história.
6. Identificar dependências ou alterações de stack que precisem de aprovação.
7. Reportar desvios e pendências na conclusão da implementação.

### 12.2 Critérios de conformidade

Uma história front-end deve apresentar evidências de:

* Aderência às regras de código aplicáveis.
* Compatibilidade com a arquitetura do projeto.
* Testes executados conforme o escopo especificado.
* Ausência de erros bloqueantes de lint e compilação.
* Verificação dos requisitos de acessibilidade pertinentes.
* Registro de exceções ou decisões pendentes.

## 13. Exceções e evolução

Qualquer exceção a uma regra obrigatória deve ser documentada, incluindo:

* Regra afetada.
* Justificativa.
* Impacto técnico.
* Escopo da exceção.
* Responsável pela aprovação.
* Prazo ou condição para revisão, quando aplicável.

Mudanças nas tecnologias oficiais e nas decisões arquiteturais devem seguir o processo de governança estabelecido pelo projeto.

## 14. Pendências para aprovação

Os seguintes itens não estão completamente especificados no guia de referência e precisam de decisão antes da consolidação deste padrão:

* Estrutura oficial do monorepo e de cada MFE.
* Padrão de estrutura e ordem de declarações dos componentes.
* Arquitetura e exemplos de stores compartilhados.
* Convenções de TanStack Query e nuqs.
* Configurações oficiais de Module Federation.
* Contratos entre Shell e MFEs.
* Configuração de testes de stores.
* Configuração detalhada de Prettier e Husky.
* Lista formal de antipadrões proibidos.
* Definição das métricas de cobertura e dos limites de qualidade.

## Documentação de Código

Utilizar JSDoc quando contribuir para a compreensão e manutenção do código.

Obrigatório principalmente para:

* componentes públicos;
* componentes complexos;
* hooks complexos;
* funções complexas;
* tipos e contratos relevantes;
* APIs públicas de features.

Não adicionar JSDoc redundante para código autoexplicativo.

Exemplo:

```typescript
/**
 * Exibe o resumo das informações do cliente.
 *
 * @component
 * @param props - Propriedades utilizadas para renderização.
 * @returns Elemento visual com o resumo do cliente.
 */
export function CustomerSummary(
  props: CustomerSummaryProps,
): React.JSX.Element {
  ...
}
```

## Reutilização de Bibliotecas

Antes de implementar uma solução nova:

1. Verificar se existe componente, hook, serviço ou utilitário compartilhado que resolva o problema.
2. Verificar se a solução pode ser reutilizada em uma camada compartilhada.
3. Preferir reutilização em vez de duplicação.
4. Caso uma nova abstração compartilhada seja necessária, avaliar seu impacto antes de criá-la.

Não introduzir dependências externas quando uma solução existente no projeto atender ao requisito.

## Complementos do padrão Next.js + TypeScript

Esta seção complementa as diretrizes anteriores com convenções de aplicação do Next.js e de organização por feature. As decisões específicas aprovadas para cada projeto continuam prevalecendo.

### Arquitetura por feature e App Router

* Organizar o código prioritariamente por domínio/feature. Recursos específicos permanecem na feature; diretórios compartilhados na raiz contêm somente recursos realmente compartilhados.
* Manter `src/app/` focado na composição de rotas e layouts, sem regras de negócio da feature. A implementação deve residir na feature correspondente.
* Quando aplicável, cada feature deve expor um ponto de entrada em `entry/` para rotas nativas e um `public-api.ts` como único ponto de importação externa.
* Não importar arquivos internos de outra feature. Dependências entre features devem usar contratos explícitos; preservar os contratos públicos da feature e seu bootstrap quando houver runtime remoto.
* Em aplicações App Router, não adotar `App.tsx`, `pages/` ou `router/` como estrutura padrão.

### Componentes e acesso a dados

* Componentes devem ter responsabilidade única, receber dados por props e manter a lógica de negócio fora da apresentação. Componentes específicos de uma tela ficam próximos dela.
* Server Components são o padrão. Usar Client Components apenas para estado, eventos, APIs do navegador, interações dinâmicas ou hooks que dependam do cliente.
* Centralizar chamadas HTTP em `services/` ou `lib/http/`, incluindo contratos, serialização/parsing, headers e tratamento de erros. Componentes visuais não devem conhecer detalhes do transporte.
* Derivar integrações frontend dos contratos vigentes na specification da feature em `docs/domains/<dominio>/<feature>/specification.md`; quando disponível, OpenAPI é a fonte de verdade. Não inventar endpoints ou contratos. Manter tipos de request/response próximos da feature e validar respostas em runtime quando houver risco de divergência.
* Diferenciar erros de validação, autorização, autenticação, recurso não encontrado, indisponibilidade e falhas inesperadas. Exibir mensagens claras e acionáveis; manter detalhes técnicos em logs e observabilidade.

### Estado e convenções de código

* Antes de manter estado no cliente, avaliar se ele pode permanecer no servidor ou na URL. Preferir, nesta ordem, Server State, URL State, estado local do componente e estado global.
* Usar estado global somente quando houver compartilhamento real. Context, stores e bibliotecas de estado não devem ser introduzidos por convenção; stores não devem executar chamadas de API.
* Quando aplicável, prefixar tipos com `T` e interfaces com `I`. Usar `unknown` para dados sem tipo conhecido e validar dados externos antes de operações dependentes de sua estrutura.
* Usar extensões consistentes para arquivos de tipos, dados, mocks, testes e estilos, como `*.types.ts`, `*.data.ts`, `*.mock.ts`, `*.spec.ts`, `*.spec.tsx` e `*.module.scss`. Criar somente os arquivos necessários.
* Preferir named exports. Usar `index.ts` para centralizar exportações públicas de módulos quando necessário; respeitar as exceções exigidas pelo Next.js. Para consumo externo de uma feature, utilizar seu `public-api.ts`.
* Manter hooks, serviços, validações, tipos e componentes específicos dentro de suas features. Recursos compartilhados devem residir nas respectivas camadas compartilhadas. Usar CSS Modules quando aplicável, classes SCSS em camelCase e variáveis SCSS em kebab-case, priorizando tokens de tema existentes.
* Preferir um objeto de parâmetros quando uma função tiver mais de três parâmetros. Hooks de queries e mutations devem permanecer próximos da feature responsável; quando a convenção já for adotada, usar nomes como `useFetchCustomers`.
* Utilizar `lower_snake_case` em test IDs. Manter assets, constantes, contexts, providers e stores compartilhados em suas camadas próprias somente quando forem de fato compartilhados; os específicos permanecem na feature.

### Ambientes, segurança e experiência

* Centralizar configurações de ambiente. Nunca expor segredos em variáveis `NEXT_PUBLIC_*`; usar esse prefixo somente para valores que possam ser públicos.
* Avaliar exposição de dados sensíveis, autenticação, autorização, XSS, validação de entrada e armazenamento de tokens. Validar entradas do usuário e respostas externas; validação frontend não substitui a validação backend.
* Considerar HTML semântico, labels, foco, navegação por teclado, contraste, mensagens de erro e estados de loading e vazio. As mensagens e controles devem permanecer acessíveis também a leitores de tela quando aplicável.
* Evitar `useMemo` e `useCallback` sem necessidade demonstrável. Avaliar renderizações, bundle, carregamento de imagens, chamadas duplicadas e quantidade de JavaScript enviado ao cliente.

### Cobertura de testes

Manter cobertura mínima global de 85%, conforme a política de qualidade do projeto. Os percentuais por tipo de teste apresentados neste documento são referências e não reduzem o mínimo global; critérios, métricas e exclusões devem seguir a política vigente.

## Regra Final

Em caso de conflito entre uma convenção genérica e uma decisão arquitetural específica do projeto, prevalece a decisão documentada especificamente para o projeto.

Não criar uma nova convenção sem avaliar primeiro os padrões existentes.

O objetivo é manter o frontend consistente, simples, reutilizável, testável e preparado para evolução.

---
